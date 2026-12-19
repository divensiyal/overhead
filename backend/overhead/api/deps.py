"""Shared helpers for route modules."""

from __future__ import annotations

from fastapi import HTTPException, Request
from fastapi.responses import Response

from ..db import repo
from ..orbits import OrbitalElements
from .store import Blob, DataStore


def get_store(request: Request) -> DataStore:
    return request.app.state.store


def blob_response(request: Request, blob: Blob, max_age: int = 300) -> Response:
    """Serve a pre-compressed JSON blob with ETag support (304 if unchanged)."""
    headers = {"ETag": blob.etag, "Cache-Control": f"public, max-age={max_age}", "Vary": "Accept-Encoding"}
    if request.headers.get("if-none-match") == blob.etag:
        return Response(status_code=304, headers=headers)
    if "gzip" in request.headers.get("accept-encoding", ""):
        headers["Content-Encoding"] = "gzip"
        return Response(blob.gz, media_type="application/json", headers=headers)
    return Response(blob.raw, media_type="application/json", headers=headers)


def load_elements(store: DataStore, norad_id: int) -> OrbitalElements:
    with store.engine.connect() as conn:
        row = repo.get_elements(conn, norad_id)
    if not row:
        raise HTTPException(404, f"No orbital elements for object {norad_id}")
    return OrbitalElements.from_omm(repo.omm_dict(row))
