"""Database tables (PostgreSQL; Supabase in production)."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Table,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

# One row per catalogued object (including decayed ones), from SATCAT.
satcat = Table(
    "satcat",
    metadata,
    Column("norad_id", BigInteger, primary_key=True),
    Column("object_name", Text),
    Column("object_id", Text),
    Column("object_type", Text),  # PAY, R/B, DEB, UNK
    Column("ops_status", Text),
    Column("owner", Text),
    Column("country", Text),
    Column("country_group", Text),
    Column("operator", Text),
    Column("launch_date", Date),
    Column("launch_site", Text),
    Column("launch_country", Text),
    Column("decay_date", Date),
    Column("period_min", Float),
    Column("inclination", Float),
    Column("apogee_km", Float),
    Column("perigee_km", Float),
    Column("eccentricity", Float),
    Column("rcs_m2", Float),
    Column("size_bin", Text),
    Column("orbit_class", Text),
    Column("category", Text),
    Column("on_orbit", Boolean),
    Column("is_starlink", Boolean),
    Column("catalog_entry_date", Date),
    Column("data_status", Text),
    Column("orbit_center", Text),
    Column("orbit_type", Text),
)
Index("ix_satcat_name", func.lower(satcat.c.object_name))
Index("ix_satcat_category", satcat.c.category)

# Latest orbital elements (OMM) per object, merged across CelesTrak groups.
gp_elements = Table(
    "gp_elements",
    metadata,
    Column("norad_id", BigInteger, primary_key=True),
    Column("object_name", Text),
    Column("object_id", Text),
    Column("epoch", DateTime(timezone=True)),
    Column("mean_motion", Float),
    Column("eccentricity", Float),
    Column("inclination", Float),
    Column("raan", Float),
    Column("arg_pericenter", Float),
    Column("mean_anomaly", Float),
    Column("bstar", Float),
    Column("mean_motion_dot", Float),
    Column("mean_motion_ddot", Float),
    Column("element_set_no", Integer),
    Column("rev_at_epoch", Integer),
    Column("classification", Text),
    Column("ephemeris_type", Integer),
    Column("groups", Text),  # comma-separated CelesTrak groups, e.g. "active,visual"
)

# Precomputed chart data, keyed by chart name.
stats = Table(
    "stats",
    metadata,
    Column("key", Text, primary_key=True),
    Column("payload", JSONB),
    Column("computed_at", DateTime(timezone=True)),
)

ml_models = Table(
    "ml_models",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
    Column("version", Text),
    Column("metrics", JSONB),
    Column("model", LargeBinary),
    Column("is_active", Boolean, default=False),
)

refresh_runs = Table(
    "refresh_runs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
    Column("status", Text),  # running / success / failed
    Column("details", JSONB),
)
