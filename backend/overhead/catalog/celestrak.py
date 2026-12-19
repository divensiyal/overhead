"""Downloading public data from CelesTrak, following its usage policy.

Policy points this client implements (celestrak.org/usage-policy.php):
  * ask for compressed responses and the CSV format (JSON is ~3x larger);
  * download each data set once per run (the refresh job runs daily, GP
    data updates every 2 hours, SATCAT once or twice a day);
  * stop all further requests after any non-200 response and report it,
    instead of retrying (retrying after 403s gets IPs firewalled).
Only plain network failures (timeouts, resets) get one retry.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class GPSource:
    """One CelesTrak GP data set, e.g. GROUP=active or SPECIAL=GPZ-PLUS."""

    key: str
    group: str | None = None
    special: str | None = None
    required: bool = False

    def params(self) -> dict[str, str]:
        if self.group:
            return {"GROUP": self.group, "FORMAT": "csv"}
        return {"SPECIAL": str(self.special), "FORMAT": "csv"}


# Everything we show on the globe. CelesTrak publishes no single "whole
# catalog" GP set, so active satellites are combined with the debris clouds
# and special sets that cover rocket bodies and dead objects.
DEFAULT_GP_SOURCES: tuple[GPSource, ...] = (
    GPSource("active", group="active", required=True),
    GPSource("visual", group="visual"),  # the ~100-150 brightest objects
    GPSource("stations", group="stations"),
    GPSource("last-30-days", group="last-30-days"),
    GPSource("fengyun-1c-debris", group="fengyun-1c-debris"),
    GPSource("iridium-33-debris", group="iridium-33-debris"),
    GPSource("cosmos-2251-debris", group="cosmos-2251-debris"),
    GPSource("gpz-plus", special="GPZ-PLUS"),  # GEO belt incl. dead sats & rocket bodies
    GPSource("decaying", special="DECAYING"),
)


class CelesTrakError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, url: str | None = None):
        super().__init__(message)
        self.status = status
        self.url = url


class DataSource(Protocol):
    """Anything that can supply raw GP and SATCAT CSV text."""

    def gp_csv(self, source: GPSource) -> str: ...

    def satcat_csv(self) -> str: ...


class CelesTrakClient:
    def __init__(
        self,
        base_url: str = "https://celestrak.org",
        user_agent: str = "Overhead/1.0",
        timeout_s: float = 120.0,
        transport: httpx.BaseTransport | None = None,
        retry_delay_s: float = 20.0,
    ):
        self._http = httpx.Client(
            base_url=base_url,
            headers={"User-Agent": user_agent, "Accept-Encoding": "gzip"},
            timeout=timeout_s,
            follow_redirects=False,  # a 301 means "update your URL", not "follow me"
            transport=transport,
        )
        self.retry_delay_s = retry_delay_s
        self.halted: CelesTrakError | None = None

    def close(self) -> None:
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _get(self, path: str, params: dict[str, str] | None = None) -> str:
        if self.halted is not None:
            raise CelesTrakError(f"not querying after earlier error: {self.halted}", self.halted.status)
        for attempt in (1, 2):
            try:
                resp = self._http.get(path, params=params)
                break
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise CelesTrakError(f"network error for {path}: {exc}") from exc
                log.warning("network error for %s (%s); retrying once", path, exc)
                time.sleep(self.retry_delay_s)
        if resp.status_code != 200:
            err = CelesTrakError(
                f"CelesTrak answered HTTP {resp.status_code} for {resp.request.url}: {resp.text[:200]!r}",
                resp.status_code,
                str(resp.request.url),
            )
            self.halted = err  # stop all further queries this run
            raise err
        return resp.text

    def gp_csv(self, source: GPSource) -> str:
        text = self._get("/NORAD/elements/gp.php", source.params())
        if not text.lstrip().upper().startswith("OBJECT_NAME"):
            # CelesTrak answers 200 with a short message for empty/invalid sets.
            raise CelesTrakError(f"unexpected GP response for {source.key}: {text[:120]!r}")
        return text

    def satcat_csv(self) -> str:
        text = self._get("/pub/satcat.csv")
        if not text.lstrip().upper().startswith("OBJECT_NAME"):
            raise CelesTrakError(f"unexpected SATCAT response: {text[:120]!r}")
        return text


class LocalDirSource:
    """Reads the same CSV files from a folder (offline dev, tests, CI).

    Expects `<dir>/satcat.csv` and `<dir>/gp/<source.key>.csv`.
    """

    def __init__(self, directory: str | Path):
        self.dir = Path(directory)

    def gp_csv(self, source: GPSource) -> str:
        path = self.dir / "gp" / f"{source.key}.csv"
        if not path.exists():
            raise CelesTrakError(f"missing local file {path}")
        return path.read_text()

    def satcat_csv(self) -> str:
        return (self.dir / "satcat.csv").read_text()
