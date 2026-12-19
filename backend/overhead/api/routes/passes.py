"""Pass prediction endpoints.

Location privacy: the frontend rounds coordinates to 2 decimals (~1 km)
before sending them, and the bulk "visible tonight" search rounds to 1
decimal (~11 km), which changes pass times by only a few seconds and lets
nearby users share cached results.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from ...config import get_settings
from ...db import repo
from ...orbits import Observer, OrbitalElements, find_passes, find_visible_passes, twilight_segments
from ..deps import get_store, load_elements
from ..store import DataStore

router = APIRouter(prefix="/api/passes", tags=["passes"])
BRIGHT_GROUPS = ("visual", "stations")


def _now_minute() -> datetime:
    return datetime.now(UTC).replace(second=0, microsecond=0)


def _bright(store: DataStore) -> list[OrbitalElements]:
    def build():
        with store.engine.connect() as conn:
            rows = repo.elements_by_group(conn, BRIGHT_GROUPS)
        return [OrbitalElements.from_omm(repo.omm_dict(r)) for r in rows]

    return store.get("bright_elements", build)


@router.get("/bright", summary="Objects bright enough to see (CelesTrak 'visual' + space stations)")
def bright_objects(store: DataStore = Depends(get_store)):
    return {
        "objects": [
            {
                "norad_id": e.norad_id,
                "name": e.name,
                "orbit_class": e.orbit_class,
                "inclination": round(e.inclination, 2),
                "apogee_km": round(e.apogee_km),
            }
            for e in _bright(store)
        ]
    }


@router.get("", summary="All passes of one object over a location")
def passes(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    elevation_m: float = Query(0, ge=-500, le=9000),
    norad_id: int = 25544,
    days: float = Query(5, gt=0, le=10),
    min_elevation: float = Query(10, ge=0, le=60),
    store: DataStore = Depends(get_store),
):
    el = load_elements(store, norad_id)
    if el.orbit_class not in ("LEO", "HEO"):
        return {
            "object": {"norad_id": el.norad_id, "name": el.name},
            "passes": [],
            "note": f"{el.orbit_class} objects don't make passes in the usual sense: they move slowly across "
            "the sky or hang almost still (GEO).",
        }
    obs = Observer(round(lat, 2), round(lon, 2), elevation_m)
    start = _now_minute() - timedelta(minutes=15)  # include a pass happening right now
    key = ("passes", el.norad_id, obs, start.replace(minute=start.minute // 10 * 10), days, min_elevation)
    result = store.memo(key, lambda: find_passes(el, obs, start, start + timedelta(days=days), min_elevation))
    now = datetime.now(UTC)
    upcoming = [p for p in result if p.set > now]
    return {
        "object": {
            "norad_id": el.norad_id,
            "name": el.name,
            "element_epoch": el.epoch.isoformat(),
            "element_age_days": round(el.age_days(), 2),
        },
        "observer": {"lat": obs.latitude, "lon": obs.longitude, "elevation_m": obs.elevation_m},
        "min_elevation": min_elevation,
        "passes": [p.as_dict() for p in upcoming],
    }


@router.get("/visible", summary="Naked-eye-visible passes of all bright objects")
def visible_passes(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    elevation_m: float = Query(0, ge=-500, le=9000),
    hours: float = Query(24, gt=0),
    min_elevation: float = Query(10, ge=0, le=60),
    store: DataStore = Depends(get_store),
):
    max_h = get_settings().max_visible_window_h
    if hours > max_h:
        raise HTTPException(422, f"hours must be <= {max_h}")
    obs = Observer(round(lat, 1), round(lon, 1), round(elevation_m, -2))
    start = _now_minute().replace(minute=_now_minute().minute // 30 * 30)
    key = ("visible", obs, start, hours, min_elevation)
    bright = _bright(store)
    result = store.memo(
        key, lambda: find_visible_passes(bright, obs, start, start + timedelta(hours=hours), min_elevation)
    )
    twilight = store.memo(
        ("twilight", obs, start, hours), lambda: twilight_segments(obs, start, start + timedelta(hours=hours))
    )
    now = datetime.now(UTC)
    return {
        "observer": {"lat": obs.latitude, "lon": obs.longitude, "elevation_m": obs.elevation_m},
        "window": {"start": start.isoformat(), "hours": hours},
        "twilight": [
            {"start": t["start"].isoformat(), "end": t["end"].isoformat(), "phase": t["phase"]} for t in twilight
        ],
        "objects_considered": len(bright),
        "passes": [p.as_dict() for p in result if (p.visible_end or p.set) > now],
    }
