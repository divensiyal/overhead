"""SATCAT parsing and enrichment.

SATCAT is the catalog of every object ever tracked: name, owner, launch,
decay, and a rough orbit summary (period, inclination, apogee, perigee).
It does NOT contain full orbital elements; those come from GP data.
"""

from __future__ import annotations

import io

import numpy as np
import pandas as pd

from ..orbits import classify_orbits, elements_from_apsides
from .codes import launch_country, operator_for, owner_group, owner_name

SATCAT_NUMERIC = ["PERIOD", "INCLINATION", "APOGEE", "PERIGEE", "RCS"]

# OPS_STATUS_CODE values that mean "this payload still works".
#   + operational, P partially operational, B backup/standby,
#   S spare, X extended mission.
# Others: - nonoperational, D decayed, ? unknown.
WORKING_STATUS = {"+", "P", "B", "S", "X"}

CATEGORIES = ("Working satellite", "Inactive satellite", "Rocket body", "Debris", "Unknown")

# Space-Track's published radar cross-section size classes.
RCS_SMALL_MAX = 0.1  # m^2
RCS_MEDIUM_MAX = 1.0


def parse_satcat_csv(text: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    df.columns = [c.strip().upper() for c in df.columns]
    for col in df.columns:
        df[col] = df[col].str.strip()
    df["NORAD_CAT_ID"] = pd.to_numeric(df["NORAD_CAT_ID"], errors="coerce")
    df = df.dropna(subset=["NORAD_CAT_ID"])
    df["NORAD_CAT_ID"] = df["NORAD_CAT_ID"].astype("int64")
    for col in SATCAT_NUMERIC:
        df[col] = pd.to_numeric(df.get(col), errors="coerce")
    for col in ("LAUNCH_DATE", "DECAY_DATE"):
        df[col] = pd.to_datetime(df[col].replace("", None), errors="coerce", format="ISO8601")
    return df.replace({"": None}).reset_index(drop=True)


def size_bin(rcs: pd.Series) -> pd.Series:
    """Map radar cross-section (m^2) to small / medium / large / None."""
    out = pd.Series(None, index=rcs.index, dtype=object)
    out[rcs < RCS_SMALL_MAX] = "small"
    out[(rcs >= RCS_SMALL_MAX) & (rcs < RCS_MEDIUM_MAX)] = "medium"
    out[rcs >= RCS_MEDIUM_MAX] = "large"
    return out.where(out.notna(), None)


def categorize(object_type: pd.Series, ops_status: pd.Series) -> pd.Series:
    ops = ops_status.fillna("")
    cat = pd.Series("Unknown", index=object_type.index, dtype=object)
    is_pay = object_type == "PAY"
    cat[is_pay & ops.isin(WORKING_STATUS)] = "Working satellite"
    cat[is_pay & ~ops.isin(WORKING_STATUS)] = "Inactive satellite"
    cat[object_type == "R/B"] = "Rocket body"
    cat[object_type == "DEB"] = "Debris"
    return cat


def catalog_entry_dates(norad: pd.Series, launch: pd.Series) -> pd.Series:
    """Approximate date each object entered the catalog.

    Debris inherits its parent's launch date (all Fengyun-1C fragments say
    1999 even though the breakup was in 2007). Catalog numbers, however, are
    handed out in time order, so the latest launch date among all objects
    with a smaller-or-equal number is a good estimate of when a given
    number was assigned.
    """
    order = np.argsort(norad.to_numpy(), kind="stable")
    running = pd.Series(launch.to_numpy()[order]).cummax().ffill().to_numpy()
    result = np.empty_like(running)
    result[order] = running  # put values back in the caller's row order
    return pd.Series(result, index=norad.index)


def enrich_satcat(df: pd.DataFrame) -> pd.DataFrame:
    """Add derived columns used by the API, charts and the ML model."""
    out = df.copy()
    out["ON_ORBIT"] = (
        out["DECAY_DATE"].isna()
        & (out["ORBIT_CENTER"].fillna("EA") == "EA")
        & (out["ORBIT_TYPE"].fillna("ORB") == "ORB")
    )
    a, ecc = elements_from_apsides(out["APOGEE"], out["PERIGEE"])
    out["ECCENTRICITY"] = np.round(ecc, 6)
    out["MEAN_ALTITUDE"] = (out["APOGEE"] + out["PERIGEE"]) / 2
    out["ORBIT_CLASS"] = classify_orbits(out["PERIOD"], out["ECCENTRICITY"], out["APOGEE"])
    out["CATEGORY"] = categorize(out["OBJECT_TYPE"], out["OPS_STATUS_CODE"])
    out["COUNTRY"] = out["OWNER"].map(owner_name)
    out["COUNTRY_GROUP"] = out["OWNER"].map(owner_group)
    out["OPERATOR"] = [
        operator_for(n, o, t) for n, o, t in zip(out["OBJECT_NAME"], out["OWNER"], out["OBJECT_TYPE"], strict=True)
    ]
    out["LAUNCH_COUNTRY"] = out["LAUNCH_SITE"].map(launch_country)
    out["LAUNCH_YEAR"] = out["LAUNCH_DATE"].dt.year.astype("Int64")
    out["LAUNCH_DESIGNATOR"] = out["OBJECT_ID"].fillna("").str.slice(0, 8)
    out["SIZE_BIN"] = size_bin(out["RCS"])
    out["CATALOG_ENTRY_DATE"] = catalog_entry_dates(out["NORAD_CAT_ID"], out["LAUNCH_DATE"])
    out["IS_STARLINK"] = out["OBJECT_NAME"].fillna("").str.upper().str.startswith("STARLINK")
    return out
