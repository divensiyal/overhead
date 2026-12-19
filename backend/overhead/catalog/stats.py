"""Aggregates behind the catalog explorer charts.

Computed once per refresh by the daily job and stored as JSON, so the API
serves charts instantly instead of crunching 60k+ rows per request.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from .satcat import CATEGORIES

LAUNCH_COUNTRIES = ["USA", "China", "Russia", "Europe", "India", "Japan", "Other"]
POP_TYPES = {"PAY": "Payloads", "R/B": "Rocket bodies", "DEB": "Debris", "UNK": "Unknown"}


def _int(x) -> int:
    return int(x) if pd.notna(x) else 0


def summary(sc: pd.DataFrame, gp_count: int | None = None) -> dict[str, Any]:
    on = sc[sc["ON_ORBIT"]]
    cats = on["CATEGORY"].value_counts()
    working = _int(cats.get("Working satellite"))
    starlink_on = int((on["IS_STARLINK"] & (on["OBJECT_TYPE"] == "PAY")).sum())
    starlink_working = int((on["IS_STARLINK"] & (on["CATEGORY"] == "Working satellite")).sum())
    return {
        "total_cataloged": int(len(sc)),
        "on_orbit": int(len(on)),
        "working": working,
        "inactive": _int(cats.get("Inactive satellite")),
        "rocket_bodies": _int(cats.get("Rocket body")),
        "debris": _int(cats.get("Debris")),
        "unknown": _int(cats.get("Unknown")),
        "reentered": int(sc["DECAY_DATE"].notna().sum()),
        "starlink_on_orbit": starlink_on,
        "starlink_share_of_working": round(starlink_working / working, 4) if working else 0.0,
        "owners_with_objects": int(on["OWNER"].nunique()),
        "latest_launch": (sc["LAUNCH_DATE"].max().date().isoformat() if sc["LAUNCH_DATE"].notna().any() else None),
        "gp_tracked": gp_count,
    }


def launches_by_year(sc: pd.DataFrame) -> dict[str, Any]:
    """Successful orbital launches per year, by launching country.

    One launch = one international designator (YYYY-NNN). SATCAT only
    holds objects that reached orbit, so failed launches are not counted.
    """
    launches = (
        sc.dropna(subset=["LAUNCH_DATE"])
        .sort_values("NORAD_CAT_ID")
        .drop_duplicates("LAUNCH_DESIGNATOR")[["LAUNCH_DESIGNATOR", "LAUNCH_YEAR", "LAUNCH_COUNTRY"]]
    )
    launches = launches[launches["LAUNCH_DESIGNATOR"].str.len() == 8].copy()
    launches.loc[~launches["LAUNCH_COUNTRY"].isin(LAUNCH_COUNTRIES), "LAUNCH_COUNTRY"] = "Other"
    table = (
        launches.groupby(["LAUNCH_YEAR", "LAUNCH_COUNTRY"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=LAUNCH_COUNTRIES, fill_value=0)
    )
    years = range(int(table.index.min()), int(table.index.max()) + 1)
    table = table.reindex(years, fill_value=0)
    rows = [{"year": int(y), **{c: int(table.loc[y, c]) for c in LAUNCH_COUNTRIES}} for y in table.index]
    return {"series": LAUNCH_COUNTRIES, "rows": rows}


def orbit_crowding(sc: pd.DataFrame) -> dict[str, Any]:
    on = sc[sc["ON_ORBIT"]]
    table = on.groupby(["ORBIT_CLASS", "CATEGORY"]).size().unstack(fill_value=0)
    table = table.reindex(columns=list(CATEGORIES), fill_value=0)
    order = [c for c in ("LEO", "MEO", "GEO", "HEO", "Beyond GEO", "Unknown") if c in table.index]
    rows = [
        {"orbit": o, **{c: int(table.loc[o, c]) for c in CATEGORIES}, "total": int(table.loc[o].sum())} for o in order
    ]
    return {"series": list(CATEGORIES), "rows": rows}


def leo_altitude_histogram(sc: pd.DataFrame, bin_km: int = 25, lo: int = 150, hi: int = 2000) -> dict[str, Any]:
    on = sc[sc["ON_ORBIT"] & (sc["ORBIT_CLASS"] == "LEO")].dropna(subset=["MEAN_ALTITUDE"])
    edges = np.arange(lo, hi + bin_km, bin_km)
    on = on[(on["MEAN_ALTITUDE"] >= lo) & (on["MEAN_ALTITUDE"] < hi)]
    bins = pd.cut(on["MEAN_ALTITUDE"], edges, right=False, labels=edges[:-1])
    table = on.groupby([bins, "CATEGORY"], observed=False).size().unstack(fill_value=0)
    table = table.reindex(columns=list(CATEGORIES), fill_value=0)
    rows = [{"altitude": int(b), **{c: int(table.loc[b, c]) for c in CATEGORIES}} for b in table.index]
    return {"series": list(CATEGORIES), "bin_km": bin_km, "rows": rows}


def starlink_growth(sc: pd.DataFrame, now: datetime) -> dict[str, Any]:
    st = sc[sc["IS_STARLINK"] & (sc["OBJECT_TYPE"] == "PAY")].dropna(subset=["LAUNCH_DATE"])
    if st.empty:
        return {"rows": []}
    first = st["LAUNCH_DATE"].min().to_period("M")
    months = pd.period_range(first, pd.Timestamp(now).tz_localize(None).to_period("M"), freq="M")
    launch_m = st["LAUNCH_DATE"].dt.to_period("M").value_counts()
    decay_m = st["DECAY_DATE"].dropna().dt.to_period("M").value_counts()
    launched = launch_m.reindex(months, fill_value=0).cumsum()
    reentered = decay_m.reindex(months, fill_value=0).cumsum()
    rows = [
        {
            "month": str(m),
            "launched": int(launched[m]),
            "reentered": int(reentered[m]),
            "in_orbit": int(launched[m] - reentered[m]),
        }
        for m in months
    ]
    return {"rows": rows}


def population_over_time(sc: pd.DataFrame, now: datetime) -> dict[str, Any]:
    """Objects in orbit at the end of each year, by object type.

    Uses CATALOG_ENTRY_DATE (see satcat.catalog_entry_dates) so breakup
    debris appears when it was catalogued, not at its parent's launch date.
    Current status (working vs dead) is only known for today, so the history
    is split by object type rather than by working status.
    """
    df = sc[sc["ORBIT_CENTER"].fillna("EA").eq("EA")].dropna(subset=["CATALOG_ENTRY_DATE"])
    entry = df["CATALOG_ENTRY_DATE"].to_numpy(dtype="datetime64[ns]")
    decay = df["DECAY_DATE"].to_numpy(dtype="datetime64[ns]")
    types = df["OBJECT_TYPE"].map(POP_TYPES).fillna("Unknown").to_numpy()
    first = int(pd.Timestamp(entry.min()).year)
    rows = []
    now_naive = pd.Timestamp(now).tz_localize(None)
    for year in range(first, now_naive.year + 1):
        cutoff = min(pd.Timestamp(year=year, month=12, day=31, hour=23, minute=59), now_naive)
        cut = np.datetime64(cutoff)
        alive = (entry <= cut) & (np.isnat(decay) | (decay > cut))
        counts = pd.Series(types[alive]).value_counts()
        rows.append({"year": year, **{v: int(counts.get(v, 0)) for v in POP_TYPES.values()}})
    return {"series": list(POP_TYPES.values()), "rows": rows}


def by_country(sc: pd.DataFrame, top: int = 12) -> dict[str, Any]:
    on = sc[sc["ON_ORBIT"]]
    table = on.groupby(["COUNTRY", "CATEGORY"]).size().unstack(fill_value=0)
    table = table.reindex(columns=list(CATEGORIES), fill_value=0)
    table["total"] = table.sum(axis=1)
    table = table.sort_values("total", ascending=False).head(top)
    rows = [{"country": c, **{k: int(v) for k, v in table.loc[c].items()}} for c in table.index]
    return {"series": list(CATEGORIES), "rows": rows}


def top_operators(sc: pd.DataFrame, top: int = 12) -> dict[str, Any]:
    working = sc[sc["ON_ORBIT"] & (sc["CATEGORY"] == "Working satellite")]
    counts = working["OPERATOR"].value_counts().head(top)
    return {"rows": [{"operator": k, "working": int(v)} for k, v in counts.items()]}


def orbit_map_sample(sc: pd.DataFrame, n: int = 4000, seed: int = 7) -> dict[str, Any]:
    """Inclination vs altitude for a sample of LEO objects (a 'map' of LEO)."""
    on = sc[sc["ON_ORBIT"] & (sc["ORBIT_CLASS"] == "LEO")].dropna(subset=["INCLINATION", "MEAN_ALTITUDE"])
    if len(on) > n:
        on = on.sample(n, random_state=seed)
    rows = [
        {"inc": round(float(i), 2), "alt": round(float(a), 1), "cat": c}
        for i, a, c in zip(on["INCLINATION"], on["MEAN_ALTITUDE"], on["CATEGORY"], strict=True)
    ]
    return {"series": list(CATEGORIES), "rows": rows}


def build_stats(sc: pd.DataFrame, gp_count: int | None = None, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    return {
        "summary": summary(sc, gp_count),
        "launches_by_year": launches_by_year(sc),
        "orbit_crowding": orbit_crowding(sc),
        "leo_altitude": leo_altitude_histogram(sc),
        "starlink_growth": starlink_growth(sc, now),
        "population_over_time": population_over_time(sc, now),
        "by_country": by_country(sc),
        "top_operators": top_operators(sc),
        "orbit_map": orbit_map_sample(sc),
        "computed_at": now.isoformat(),
    }
