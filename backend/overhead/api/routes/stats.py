"""Chart data for the catalog explorer (precomputed by the daily job)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from ...db import repo
from ..deps import blob_response, get_store
from ..store import Blob, DataStore

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/stats", summary="All explorer chart datasets")
def all_stats(request: Request, store: DataStore = Depends(get_store)):
    def build() -> Blob:
        with store.engine.connect() as conn:
            return Blob.of(repo.get_stats(conn))

    return blob_response(request, store.get("stats", build), max_age=600)
