"""Health and data-freshness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text

from ...db import repo
from ...db.schema import gp_elements, satcat
from ..deps import get_store
from ..store import DataStore

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health", summary="Liveness check (always 200 while the process is up)")
def health(store: DataStore = Depends(get_store)):
    db_ok = True
    try:
        with store.engine.connect() as conn:
            conn.execute(text("select 1"))
    except Exception:
        db_ok = False
    return {"status": "ok", "database": db_ok}


@router.get("/meta", summary="Data freshness, counts and attribution")
def meta(store: DataStore = Depends(get_store)):
    with store.engine.connect() as conn:
        latest = repo.latest_refresh(conn)
        runs = repo.recent_runs(conn, 7)
        n_satcat = conn.execute(select(func.count()).select_from(satcat)).scalar_one()
        n_gp = conn.execute(select(func.count()).select_from(gp_elements)).scalar_one()
        oldest, newest = conn.execute(select(func.min(gp_elements.c.epoch), func.max(gp_elements.c.epoch))).one()
    return {
        "last_refresh": latest,
        "recent_runs": [
            {
                "id": r["id"],
                "started_at": r["started_at"],
                "status": r["status"],
                "duration_s": (r["details"] or {}).get("duration_s"),
                "error": (r["details"] or {}).get("error"),
            }
            for r in runs
        ],
        "counts": {"satcat": n_satcat, "elements": n_gp},
        "element_epochs": {"oldest": oldest, "newest": newest},
        "source": {
            "name": "CelesTrak",
            "url": "https://celestrak.org",
            "note": "Orbit data (GP/OMM) and SATCAT courtesy of CelesTrak, derived from US Space Force data.",
        },
    }
