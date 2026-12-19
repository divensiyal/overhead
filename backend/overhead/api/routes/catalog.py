"""Catalog endpoints: the element set for the globe, search, and object details."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ...db import repo
from ...orbits import OrbitalElements, ground_track, state_at
from ..deps import blob_response, get_store, load_elements
from ..store import Blob, DataStore

router = APIRouter(prefix="/api", tags=["catalog"])

# Columns in the compact catalog payload. Low-cardinality text columns are
# sent as indexes into lookup lists to keep the download small.
FIELDS = [
    "id",
    "name",
    "intl",
    "epoch",
    "mm",
    "ecc",
    "inc",
    "raan",
    "argp",
    "ma",
    "bstar",
    "type",
    "cat",
    "country",
    "operator",
    "orbit",
    "groups",
    "launch",
]
CODED = ("type", "cat", "country", "operator", "orbit")


def build_catalog(store: DataStore) -> Blob:
    with store.engine.connect() as conn:
        rows = repo.catalog_rows(conn)
    lookups: dict[str, dict[str, int]] = {k: {} for k in CODED}

    def code(field: str, value: str | None) -> int:
        value = value or "Unknown"
        table = lookups[field]
        if value not in table:
            table[value] = len(table)
        return table[value]

    out_rows = []
    for r in rows:
        el = OrbitalElements(
            norad_id=r["norad_id"],
            name=r["object_name"] or "",
            epoch=r["epoch"],
            mean_motion=r["mean_motion"],
            eccentricity=r["eccentricity"],
            inclination=r["inclination"],
            raan=r["raan"],
            arg_pericenter=r["arg_pericenter"],
            mean_anomaly=r["mean_anomaly"],
        )
        orbit = r["orbit_class"] or el.orbit_class  # fall back to elements when SATCAT lacks the object
        out_rows.append(
            [
                r["norad_id"],
                r["object_name"],
                r["object_id"],
                r["epoch"].astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                r["mean_motion"],
                r["eccentricity"],
                r["inclination"],
                r["raan"],
                r["arg_pericenter"],
                r["mean_anomaly"],
                r["bstar"],
                code("type", r["object_type"]),
                code("cat", r["category"]),
                code("country", r["country"]),
                code("operator", r["operator"]),
                code("orbit", orbit),
                r["groups"] or "",
                r["launch_date"].isoformat() if r["launch_date"] else None,
            ]
        )
    return Blob.of(
        {
            "generated_at": datetime.now(UTC).isoformat(),
            "refresh": store.refresh,
            "count": len(out_rows),
            "fields": FIELDS,
            "lookups": {k: list(v) for k, v in lookups.items()},
            "rows": out_rows,
        }
    )


@router.get("/catalog", summary="Orbital elements + metadata for every tracked object (compact)")
def catalog(request: Request, store: DataStore = Depends(get_store)):
    blob = store.get("catalog", lambda: build_catalog(store))
    return blob_response(request, blob, max_age=600)


@router.get("/catalog/search", summary="Search the satellite catalog (SATCAT)")
def search(
    q: str | None = Query(None, max_length=80),
    category: str | None = None,
    orbit_class: str | None = None,
    country: str | None = None,
    include_decayed: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    store: DataStore = Depends(get_store),
):
    with store.engine.connect() as conn:
        total, rows = repo.search_satcat(
            conn, q, category, orbit_class, country, None if include_decayed else True, limit, offset
        )
    return {"total": total, "rows": rows}


def _derived(el: OrbitalElements) -> dict:
    return {
        "period_min": round(el.period_minutes, 3),
        "semi_major_axis_km": round(el.semi_major_axis_km, 1),
        "apogee_km": round(el.apogee_km, 1),
        "perigee_km": round(el.perigee_km, 1),
        "orbit_class": el.orbit_class,
        "nodal_precession_deg_per_day": round(el.nodal_precession_deg_per_day, 4),
        "sun_synchronous": el.is_sun_synchronous,
        "element_age_days": round(el.age_days(), 2),
        "revs_per_day": round(el.mean_motion, 4),
    }


@router.get("/objects/{norad_id}", summary="Everything known about one object, plus where it is now")
def object_detail(norad_id: int, store: DataStore = Depends(get_store)):
    with store.engine.connect() as conn:
        sat = repo.get_satcat(conn, norad_id)
        gp = repo.get_elements(conn, norad_id)
    if not sat and not gp:
        raise HTTPException(404, f"Unknown object {norad_id}")
    out: dict = {"norad_id": norad_id, "satcat": sat, "elements": gp}
    if gp:
        el = OrbitalElements.from_omm(repo.omm_dict(gp))
        out["derived"] = _derived(el)
        out["now"] = state_at(el, datetime.now(UTC))
    return out


@router.get("/objects/{norad_id}/track", summary="Ground track (sub-satellite points) computed with Skyfield")
def object_track(
    norad_id: int,
    minutes: float = Query(100, gt=0, le=1440),
    step_s: float = Query(30, ge=5, le=600),
    start: datetime | None = None,
    store: DataStore = Depends(get_store),
):
    el = load_elements(store, norad_id)
    points = ground_track(el, start or datetime.now(UTC), minutes, step_s)
    return {"norad_id": norad_id, "name": el.name, "points": [p.as_dict() for p in points]}
