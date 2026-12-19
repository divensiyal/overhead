"""All database reads and writes live here, so the rest of the code never writes SQL."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy import Connection, Engine, create_engine, delete, func, insert, or_, select, update

from .schema import gp_elements, metadata, ml_models, refresh_runs, satcat, stats

# fmt: off
SATCAT_COLUMNS = {
    "NORAD_CAT_ID": "norad_id", "OBJECT_NAME": "object_name", "OBJECT_ID": "object_id",
    "OBJECT_TYPE": "object_type", "OPS_STATUS_CODE": "ops_status", "OWNER": "owner",
    "COUNTRY": "country", "COUNTRY_GROUP": "country_group", "OPERATOR": "operator",
    "LAUNCH_DATE": "launch_date", "LAUNCH_SITE": "launch_site", "LAUNCH_COUNTRY": "launch_country",
    "DECAY_DATE": "decay_date", "PERIOD": "period_min", "INCLINATION": "inclination",
    "APOGEE": "apogee_km", "PERIGEE": "perigee_km", "ECCENTRICITY": "eccentricity", "RCS": "rcs_m2",
    "SIZE_BIN": "size_bin", "ORBIT_CLASS": "orbit_class", "CATEGORY": "category", "ON_ORBIT": "on_orbit",
    "IS_STARLINK": "is_starlink", "CATALOG_ENTRY_DATE": "catalog_entry_date",
    "DATA_STATUS_CODE": "data_status", "ORBIT_CENTER": "orbit_center", "ORBIT_TYPE": "orbit_type",
}
SATCAT_DATES = ("LAUNCH_DATE", "DECAY_DATE", "CATALOG_ENTRY_DATE")
GP_COLUMNS = {
    "NORAD_CAT_ID": "norad_id", "OBJECT_NAME": "object_name", "OBJECT_ID": "object_id", "EPOCH": "epoch",
    "MEAN_MOTION": "mean_motion", "ECCENTRICITY": "eccentricity", "INCLINATION": "inclination",
    "RA_OF_ASC_NODE": "raan", "ARG_OF_PERICENTER": "arg_pericenter", "MEAN_ANOMALY": "mean_anomaly",
    "BSTAR": "bstar", "MEAN_MOTION_DOT": "mean_motion_dot", "MEAN_MOTION_DDOT": "mean_motion_ddot",
    "ELEMENT_SET_NO": "element_set_no", "REV_AT_EPOCH": "rev_at_epoch",
    "CLASSIFICATION_TYPE": "classification", "EPHEMERIS_TYPE": "ephemeris_type", "GROUPS": "groups",
}
# fmt: on
# Map DB columns back to the OMM keys used by OrbitalElements.from_omm().
DB_TO_OMM = {v: k for k, v in GP_COLUMNS.items()}
KEEP_MODELS = 5


def make_engine(url: str) -> Engine:
    # Small pool: Supabase's free pooler allows few connections, and Render
    # runs a single small instance.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_recycle=300,
        connect_args={"connect_timeout": 15},
    )


def init_db(engine: Engine) -> None:
    metadata.create_all(engine)


# ---- writes -----------------------------------------------------------------


def _clean(value):
    """Convert pandas/numpy scalars into plain Python values psycopg understands."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if value is pd.NaT:
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if hasattr(value, "item"):  # numpy scalar
        return value.item()
    return value


def _rows(df: pd.DataFrame, mapping: dict[str, str], date_cols: Iterable[str] = ()) -> tuple[list[str], list[tuple]]:
    frame = df[[c for c in mapping if c in df.columns]].copy()
    for col in date_cols:
        if col in frame.columns:
            frame[col] = pd.to_datetime(frame[col]).dt.date
    frame = frame.astype(object).where(frame.notna(), None)
    columns = [mapping[c] for c in frame.columns]
    rows = [tuple(_clean(v) for v in rec) for rec in frame.itertuples(index=False, name=None)]
    return columns, rows


def _copy_replace(conn: Connection, table_name: str, columns: Sequence[str], rows: Sequence[tuple]) -> None:
    """Replace a table's contents inside the caller's transaction using COPY.

    DELETE (not TRUNCATE) keeps readers on the old rows until commit, so the
    API never sees a half-loaded table.
    """
    raw = conn.connection.driver_connection
    with raw.cursor() as cur:
        cur.execute(f"DELETE FROM {table_name}")
        cols = ", ".join(columns)
        with cur.copy(f"COPY {table_name} ({cols}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)


def save_catalog(engine: Engine, satcat_df: pd.DataFrame, gp_df: pd.DataFrame, chart_stats: dict[str, Any]) -> None:
    """Atomically replace catalog, elements and chart data."""
    now = datetime.now(UTC)
    sc_cols, sc_rows = _rows(satcat_df, SATCAT_COLUMNS, SATCAT_DATES)
    gp_cols, gp_rows = _rows(gp_df, GP_COLUMNS)
    with engine.begin() as conn:
        _copy_replace(conn, "satcat", sc_cols, sc_rows)
        _copy_replace(conn, "gp_elements", gp_cols, gp_rows)
        conn.execute(delete(stats))
        conn.execute(
            insert(stats),
            [{"key": k, "payload": v, "computed_at": now} for k, v in chart_stats.items() if isinstance(v, dict)],
        )


def save_model(engine: Engine, model_bytes: bytes, metrics: dict, version: str) -> int:
    with engine.begin() as conn:
        conn.execute(update(ml_models).values(is_active=False))
        new_id = conn.execute(
            insert(ml_models)
            .values(version=version, metrics=metrics, model=model_bytes, is_active=True)
            .returning(ml_models.c.id)
        ).scalar_one()
        old = conn.execute(select(ml_models.c.id).order_by(ml_models.c.id.desc()).offset(KEEP_MODELS)).scalars().all()
        if old:
            conn.execute(delete(ml_models).where(ml_models.c.id.in_(old)))
    return int(new_id)


def start_run(engine: Engine) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                insert(refresh_runs)
                .values(started_at=datetime.now(UTC), status="running", details={})
                .returning(refresh_runs.c.id)
            ).scalar_one()
        )


def finish_run(engine: Engine, run_id: int, status: str, details: dict) -> None:
    with engine.begin() as conn:
        conn.execute(
            update(refresh_runs)
            .where(refresh_runs.c.id == run_id)
            .values(finished_at=datetime.now(UTC), status=status, details=details)
        )


# ---- reads --------------------------------------------------------------------


def latest_refresh(conn: Connection) -> dict | None:
    row = (
        conn.execute(
            select(refresh_runs).where(refresh_runs.c.status == "success").order_by(refresh_runs.c.id.desc()).limit(1)
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def recent_runs(conn: Connection, limit: int = 10) -> list[dict]:
    rows = conn.execute(select(refresh_runs).order_by(refresh_runs.c.id.desc()).limit(limit)).mappings().all()
    return [dict(r) for r in rows]


CATALOG_FIELDS = [
    gp_elements.c.norad_id,
    gp_elements.c.object_name,
    gp_elements.c.object_id,
    gp_elements.c.epoch,
    gp_elements.c.mean_motion,
    gp_elements.c.eccentricity,
    gp_elements.c.inclination,
    gp_elements.c.raan,
    gp_elements.c.arg_pericenter,
    gp_elements.c.mean_anomaly,
    gp_elements.c.bstar,
    gp_elements.c.groups,
    satcat.c.object_type,
    satcat.c.category,
    satcat.c.country,
    satcat.c.operator,
    satcat.c.orbit_class,
    satcat.c.launch_date,
]


def catalog_rows(conn: Connection) -> list[dict]:
    """Every object with elements, plus the metadata the globe filters on."""
    q = (
        select(*CATALOG_FIELDS)
        .select_from(gp_elements.outerjoin(satcat, satcat.c.norad_id == gp_elements.c.norad_id))
        .order_by(gp_elements.c.norad_id)
    )
    return [dict(r) for r in conn.execute(q).mappings()]


def get_elements(conn: Connection, norad_id: int) -> dict | None:
    row = conn.execute(select(gp_elements).where(gp_elements.c.norad_id == norad_id)).mappings().first()
    return dict(row) if row else None


def get_satcat(conn: Connection, norad_id: int) -> dict | None:
    row = conn.execute(select(satcat).where(satcat.c.norad_id == norad_id)).mappings().first()
    return dict(row) if row else None


def elements_by_group(conn: Connection, groups: Sequence[str]) -> list[dict]:
    conds = [gp_elements.c.groups.like(f"%{g}%") for g in groups]
    rows = conn.execute(select(gp_elements).where(or_(*conds)).order_by(gp_elements.c.norad_id)).mappings()
    return [dict(r) for r in rows]


def omm_dict(row: dict) -> dict:
    """DB gp_elements row -> OMM keys for OrbitalElements.from_omm()."""
    return {DB_TO_OMM[k]: v for k, v in row.items() if k in DB_TO_OMM}


def search_satcat(
    conn: Connection,
    q: str | None = None,
    category: str | None = None,
    orbit_class: str | None = None,
    country: str | None = None,
    on_orbit: bool | None = True,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[dict]]:
    conds = []
    if q:
        text = q.strip()
        if text.isdigit():
            conds.append(or_(satcat.c.norad_id == int(text), satcat.c.object_name.ilike(f"%{text}%")))
        else:
            conds.append(or_(satcat.c.object_name.ilike(f"%{text}%"), satcat.c.object_id.ilike(f"{text}%")))
    if category:
        conds.append(satcat.c.category == category)
    if orbit_class:
        conds.append(satcat.c.orbit_class == orbit_class)
    if country:
        conds.append(satcat.c.country == country)
    if on_orbit is not None:
        conds.append(satcat.c.on_orbit.is_(on_orbit))
    total = conn.execute(select(func.count()).select_from(satcat).where(*conds)).scalar_one()
    rows = (
        conn.execute(select(satcat).where(*conds).order_by(satcat.c.norad_id.desc()).limit(limit).offset(offset))
        .mappings()
        .all()
    )
    return int(total), [dict(r) for r in rows]


def get_stats(conn: Connection) -> dict[str, Any]:
    rows = conn.execute(select(stats.c.key, stats.c.payload, stats.c.computed_at)).all()
    out: dict[str, Any] = {k: p for k, p, _ in rows}
    if rows:
        out["computed_at"] = max(c for _, _, c in rows).isoformat()
    return out


def active_model(conn: Connection) -> dict | None:
    row = (
        conn.execute(
            select(ml_models.c.id, ml_models.c.version, ml_models.c.metrics, ml_models.c.model, ml_models.c.created_at)
            .where(ml_models.c.is_active.is_(True))
            .order_by(ml_models.c.id.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def satcat_frame(conn: Connection, norad_ids: Sequence[int]) -> pd.DataFrame:
    """SATCAT rows with the upper-case column names the ML features expect."""
    rows = conn.execute(select(satcat).where(satcat.c.norad_id.in_(list(norad_ids)))).mappings().all()
    inv = {v: k for k, v in SATCAT_COLUMNS.items()}
    df = pd.DataFrame([dict(r) for r in rows])
    if df.empty:
        return df
    df = df.rename(columns=inv)
    df["MEAN_ALTITUDE"] = (df["APOGEE"] + df["PERIGEE"]) / 2
    return df
