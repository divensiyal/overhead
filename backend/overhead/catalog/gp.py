"""Parsing CelesTrak GP (OMM CSV) data into tidy tables and element objects."""

from __future__ import annotations

import io
from collections.abc import Mapping

import pandas as pd

from ..orbits import OrbitalElements

GP_NUMERIC = [
    "MEAN_MOTION", "ECCENTRICITY", "INCLINATION", "RA_OF_ASC_NODE", "ARG_OF_PERICENTER",
    "MEAN_ANOMALY", "BSTAR", "MEAN_MOTION_DOT", "MEAN_MOTION_DDOT",
]
GP_INT = ["NORAD_CAT_ID", "ELEMENT_SET_NO", "REV_AT_EPOCH", "EPHEMERIS_TYPE"]
GP_REQUIRED = ["OBJECT_NAME", "NORAD_CAT_ID", "EPOCH", *GP_NUMERIC[:6]]


def parse_gp_csv(text: str) -> pd.DataFrame:
    """CelesTrak OMM CSV -> DataFrame with proper dtypes (column order agnostic)."""
    df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    df.columns = [c.strip().upper() for c in df.columns]
    missing = [c for c in GP_REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"GP CSV is missing columns: {missing}")
    for col in GP_NUMERIC:
        df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0.0)
    for col in GP_INT:
        df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0).astype("int64")
    df["EPOCH"] = pd.to_datetime(df["EPOCH"], utc=True, format="ISO8601")
    for col in ("OBJECT_NAME", "OBJECT_ID", "CLASSIFICATION_TYPE"):
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].astype(str).str.strip()
    df = df[(df["NORAD_CAT_ID"] > 0) & (df["MEAN_MOTION"] > 0)]
    return df.reset_index(drop=True)


def merge_gp_sources(frames: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Combine several GP sets into one row per object.

    Objects appear in several groups (the ISS is in active, stations and
    visual). We keep the newest element set per object and record every
    group it came from, which later drives filters like "bright objects".
    """
    parts = []
    for key, df in frames.items():
        if df is None or df.empty:
            continue
        part = df.copy()
        part["SOURCE"] = key
        parts.append(part)
    if not parts:
        return pd.DataFrame()
    allrows = pd.concat(parts, ignore_index=True)
    groups = (
        allrows.groupby("NORAD_CAT_ID")["SOURCE"]
        .agg(lambda s: ",".join(sorted(set(s))))
        .rename("GROUPS")
    )
    newest = (
        allrows.sort_values("EPOCH")
        .drop_duplicates("NORAD_CAT_ID", keep="last")
        .drop(columns=["SOURCE"])
        .set_index("NORAD_CAT_ID")
    )
    out = newest.join(groups).reset_index()
    return out.sort_values("NORAD_CAT_ID").reset_index(drop=True)


def row_to_elements(row: Mapping) -> OrbitalElements:
    rec = dict(row)
    epoch = rec.get("EPOCH")
    if isinstance(epoch, pd.Timestamp):
        rec["EPOCH"] = epoch.to_pydatetime()
    return OrbitalElements.from_omm(rec)


def frame_to_elements(df: pd.DataFrame) -> list[OrbitalElements]:
    return [row_to_elements(r) for r in df.to_dict("records")]
