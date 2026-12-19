"""In-process cache in front of the database.

The data only changes once a day, so expensive payloads (the full element
set for the globe, chart data, the ML model) are built once and reused
until a newer successful refresh appears in the database. The API checks
for that at most every `ttl_s` seconds with one tiny query.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import Engine

from ..db import repo

log = logging.getLogger(__name__)


def _json_default(o):
    if isinstance(o, datetime | date):
        return o.isoformat()
    raise TypeError(f"not JSON serialisable: {type(o)}")


def dumps(obj: Any) -> bytes:
    return json.dumps(obj, default=_json_default, separators=(",", ":")).encode()


@dataclass
class Blob:
    """A JSON payload pre-serialised and pre-compressed once."""

    raw: bytes
    gz: bytes
    etag: str

    @classmethod
    def of(cls, obj: Any) -> Blob:
        raw = dumps(obj)
        return cls(raw, gzip.compress(raw, compresslevel=6), '"' + hashlib.sha1(raw).hexdigest()[:16] + '"')


class DataStore:
    def __init__(self, engine: Engine, ttl_s: int = 300):
        self.engine = engine
        self.ttl_s = ttl_s
        self._lock = threading.RLock()
        self._checked_at = -1e9
        self.refresh: dict | None = None
        self._cache: dict[str, Any] = {}
        self._lru: OrderedDict[Any, tuple[float, Any]] = OrderedDict()

    def _sync(self) -> None:
        now = time.monotonic()
        if now - self._checked_at < self.ttl_s:
            return
        self._checked_at = now
        try:
            with self.engine.connect() as conn:
                latest = repo.latest_refresh(conn)
        except Exception as exc:  # DB hiccup: keep serving what we have
            log.warning("could not check latest refresh: %s", exc)
            return
        new_id = latest["id"] if latest else None
        old_id = self.refresh["id"] if self.refresh else None
        if new_id != old_id:
            log.info("data refresh %s -> %s; clearing caches", old_id, new_id)
            self._cache.clear()
            self._lru.clear()
        self.refresh = latest

    def get(self, key: str, build: Callable[[], Any]) -> Any:
        with self._lock:
            self._sync()
            if key not in self._cache:
                self._cache[key] = build()
            return self._cache[key]

    def memo(self, key: Any, build: Callable[[], Any], ttl_s: float = 1800, max_items: int = 256) -> Any:
        """Small LRU cache for per-request results (e.g. passes for a location)."""
        with self._lock:
            self._sync()
            hit = self._lru.get(key)
            if hit and time.monotonic() - hit[0] < ttl_s:
                self._lru.move_to_end(key)
                return hit[1]
        value = build()  # computed outside the lock so requests don't queue
        with self._lock:
            self._lru[key] = (time.monotonic(), value)
            self._lru.move_to_end(key)
            while len(self._lru) > max_items:
                self._lru.popitem(last=False)
        return value

    def invalidate(self) -> None:
        with self._lock:
            self._checked_at = -1e9
            self._cache.clear()
            self._lru.clear()
