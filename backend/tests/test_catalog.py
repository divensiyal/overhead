from datetime import UTC, datetime

import httpx
import pandas as pd
import pytest

from overhead.catalog import (
    CelesTrakClient,
    CelesTrakError,
    GPSource,
    build_stats,
    merge_gp_sources,
    parse_gp_csv,
)
from overhead.catalog.codes import launch_country, operator_for, owner_name
from overhead.catalog.satcat import catalog_entry_dates, categorize, size_bin

# ruff: noqa: E501

GP_CSV = """OBJECT_NAME,OBJECT_ID,EPOCH,MEAN_MOTION,ECCENTRICITY,INCLINATION,RA_OF_ASC_NODE,ARG_OF_PERICENTER,MEAN_ANOMALY,EPHEMERIS_TYPE,CLASSIFICATION_TYPE,NORAD_CAT_ID,ELEMENT_SET_NO,REV_AT_EPOCH,BSTAR,MEAN_MOTION_DOT,MEAN_MOTION_DDOT
ISS (ZARYA),1998-067A,2026-12-19T12:00:00.000000,15.5,0.0005,51.64,10,20,30,0,U,25544,999,1,0.0002,0.0001,0
NEW SAT,2026-300A,2026-12-19T12:00:00.000000,15.1,0.001,53,10,20,30,0,U,100001,999,1,0.0001,0,0
"""


def test_parse_gp_is_column_order_agnostic():
    df = parse_gp_csv(GP_CSV)
    shuffled = df[df.columns[::-1]].to_csv(index=False)
    df2 = parse_gp_csv(shuffled)
    assert list(df["NORAD_CAT_ID"]) == list(df2["NORAD_CAT_ID"]) == [25544, 100001]
    assert df["EPOCH"].dt.tz is not None


def test_parse_gp_rejects_missing_columns():
    with pytest.raises(ValueError):
        parse_gp_csv("OBJECT_NAME,NORAD_CAT_ID\nX,1\n")


def test_merge_keeps_newest_and_records_groups():
    a = parse_gp_csv(GP_CSV)
    b = a.copy()
    b.loc[0, "EPOCH"] = pd.Timestamp("2026-12-19T18:00:00Z")
    b.loc[0, "MEAN_MOTION"] = 15.6
    merged = merge_gp_sources({"active": a, "stations": b.iloc[[0]]})
    iss = merged[merged.NORAD_CAT_ID == 25544].iloc[0]
    assert iss["MEAN_MOTION"] == 15.6
    assert iss["GROUPS"] == "active,stations"
    assert len(merged) == 2


def test_categories_and_size_bins():
    types = pd.Series(["PAY", "PAY", "PAY", "R/B", "DEB", "UNK"])
    ops = pd.Series(["+", "-", "X", None, None, None])
    assert list(categorize(types, ops)) == [
        "Working satellite",
        "Inactive satellite",
        "Working satellite",
        "Rocket body",
        "Debris",
        "Unknown",
    ]
    assert list(size_bin(pd.Series([0.05, 0.5, 5.0, float("nan")]))) == ["small", "medium", "large", None]


def test_catalog_entry_dates_follow_number_sequence():
    norad = pd.Series([3, 1, 2, 4])
    launch = pd.to_datetime(pd.Series(["1999-01-01", "2000-01-01", "2007-01-11", "1999-05-10"]))
    entry = catalog_entry_dates(norad, launch)
    # object 3 (launched 1999) gets its number after object 2 was catalogued in 2007
    assert entry.tolist() == list(pd.to_datetime(["2007-01-11", "2000-01-01", "2007-01-11", "2007-01-11"]))


def test_code_lookups():
    assert owner_name("PRC") == "China"
    assert owner_name("XYZ") == "XYZ"
    assert launch_country("SRILR") == "India"
    assert launch_country("TYMSC") == "Russia"
    assert operator_for("STARLINK-1234", "US", "PAY") == "SpaceX (Starlink)"
    assert operator_for("GSAT0101 (GALILEO-PFM)", "ESA", "PAY") == "EU (Galileo)"
    assert operator_for("FALCON 9 R/B", "US", "R/B") == "Rocket body"
    assert operator_for("MYSAT", "IND", "PAY") == "Other (India)"


def _client(handler):
    return CelesTrakClient(transport=httpx.MockTransport(handler), retry_delay_s=0)


def test_client_requests_csv_and_gzip():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["enc"] = request.headers.get("accept-encoding")
        return httpx.Response(200, text=GP_CSV)

    text = _client(handler).gp_csv(GPSource("active", group="active"))
    assert text.startswith("OBJECT_NAME")
    assert "GROUP=active" in seen["url"] and "FORMAT=csv" in seen["url"]
    assert "gzip" in seen["enc"]


def test_client_stops_after_http_error():
    calls = []

    def handler(request):
        calls.append(request.url)
        return httpx.Response(403, text="Too many requests")

    client = _client(handler)
    with pytest.raises(CelesTrakError) as err:
        client.gp_csv(GPSource("active", group="active"))
    assert err.value.status == 403
    with pytest.raises(CelesTrakError):
        client.satcat_csv()
    assert len(calls) == 1  # the second call never reached the server


def test_client_rejects_non_csv_body():
    client = _client(lambda r: httpx.Response(200, text="No GP data found"))
    with pytest.raises(CelesTrakError):
        client.gp_csv(GPSource("x", group="nope"))


def test_stats_invariants(satcat_df):
    st = build_stats(satcat_df, gp_count=10, now=datetime(2026, 12, 20, tzinfo=UTC))
    on_orbit = int(satcat_df["ON_ORBIT"].sum())
    assert st["summary"]["on_orbit"] == on_orbit
    assert sum(r["total"] for r in st["orbit_crowding"]["rows"]) == on_orbit
    launches = sum(sum(v for k, v in r.items() if k != "year") for r in st["launches_by_year"]["rows"])
    assert launches == satcat_df["LAUNCH_DESIGNATOR"].nunique()
    last = st["population_over_time"]["rows"][-1]
    assert sum(v for k, v in last.items() if k != "year") == on_orbit
    growth = st["starlink_growth"]["rows"][-1]
    assert growth["in_orbit"] == growth["launched"] - growth["reentered"]
