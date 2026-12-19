import math
from datetime import UTC, datetime

import numpy as np
import pytest

from overhead.orbits import (
    OrbitalElements,
    classify_orbit,
    classify_orbits,
    elements_from_apsides,
    horizon_reach_deg,
    max_visible_latitude,
    mean_motion_from_semi_major_axis,
    nodal_precession_deg_per_day,
    parse_epoch,
    semi_major_axis_km,
)
from overhead.orbits.constants import EARTH_RADIUS_KM, SUN_SYNC_RATE_DEG_PER_DAY


def make(mm=15.5, ecc=0.0005, inc=51.6, **kw):
    return OrbitalElements(
        norad_id=kw.pop("norad_id", 25544),
        name="TEST",
        epoch=datetime(2026, 12, 20, tzinfo=UTC),
        mean_motion=mm,
        eccentricity=ecc,
        inclination=inc,
        raan=10,
        arg_pericenter=20,
        mean_anomaly=30,
        **kw,
    )


def test_keplers_third_law_iss():
    el = make(mm=15.5)
    assert el.period_minutes == pytest.approx(92.9, abs=0.05)
    assert el.semi_major_axis_km == pytest.approx(6794.9, abs=1.0)
    assert 400 < el.perigee_km < el.apogee_km < 430


def test_geostationary_radius():
    # One revolution per sidereal day puts you ~35,786 km above the equator.
    a = float(semi_major_axis_km(1440 / 1436.0682))
    assert a - EARTH_RADIUS_KM == pytest.approx(35786, abs=2)


def test_mean_motion_round_trip():
    for mm in (1.0027, 2.0056, 13.0, 15.9):
        assert float(mean_motion_from_semi_major_axis(semi_major_axis_km(mm))) == pytest.approx(mm, rel=1e-12)


def test_apsides_round_trip():
    a, e = elements_from_apsides(39800, 600)  # Molniya-like
    assert e == pytest.approx(0.737, abs=0.002)
    assert a == pytest.approx((39800 + 600) / 2 + EARTH_RADIUS_KM)


@pytest.mark.parametrize(
    "period,ecc,apogee,expected",
    [
        (92.9, 0.0005, 420, "LEO"),
        (718.0, 0.01, 20400, "MEO"),
        (1436.1, 0.0002, 35800, "GEO"),
        (1450.0, 0.001, 36100, "GEO"),  # graveyard orbit is still in the GEO region
        (717.0, 0.72, 39800, "HEO"),  # Molniya
        (630.0, 0.73, 35786, "HEO"),  # transfer orbit
        (3000.0, 0.05, 80000, "Beyond GEO"),
        (float("nan"), 0.1, 500, "Unknown"),
    ],
)
def test_orbit_classes(period, ecc, apogee, expected):
    assert classify_orbit(period, ecc, apogee) == expected
    assert classify_orbits([period], [ecc], [apogee])[0] == expected


def test_sun_synchronous_detection():
    sso = make(mm=14.57, ecc=0.001, inc=98.2)
    rate = sso.nodal_precession_deg_per_day
    assert rate == pytest.approx(SUN_SYNC_RATE_DEG_PER_DAY, abs=0.1)
    assert make(mm=15.5, inc=51.6).is_sun_synchronous is False
    # Prograde orbits drift west (negative), polar orbits barely move.
    assert make(mm=15.5, inc=51.6).nodal_precession_deg_per_day < -4
    assert abs(float(nodal_precession_deg_per_day(7000, 0, 90))) < 1e-9


def test_visibility_geometry():
    # ISS at ~420 km above 10 deg elevation: about 12.5 deg of Earth-central angle.
    assert horizon_reach_deg(420, 10) == pytest.approx(12.5, abs=0.3)
    assert max_visible_latitude(51.6, 420, 10) == pytest.approx(64.1, abs=0.4)
    assert max_visible_latitude(98.0, 700, 10) == 90.0  # polar-ish orbits are visible everywhere
    assert max_visible_latitude(28.5, 540, 10) == pytest.approx(28.5 + horizon_reach_deg(540, 10))


def test_parse_epoch_variants():
    a = parse_epoch("2026-12-19T06:12:30.123456")
    b = parse_epoch("2026-12-19T06:12:30.123456Z")
    c = parse_epoch("2026-12-19T06:12:30")
    assert a == b and a.tzinfo is not None
    assert c.microsecond == 0


def test_omm_round_trip():
    el = make(norad_id=100123, bstar=1.2e-4)
    back = OrbitalElements.from_omm(el.to_omm())
    assert back == el
    assert math.isclose(back.bstar, 1.2e-4)


def test_from_omm_tolerates_blank_values():
    rec = make().to_omm() | {"BSTAR": "", "MEAN_MOTION_DDOT": None, "OBJECT_ID": ""}
    el = OrbitalElements.from_omm(rec)
    assert el.bstar == 0.0 and el.object_id is None


def test_vectorised_classification_matches_scalar():
    rng = np.random.default_rng(0)
    p = rng.uniform(85, 2000, 500)
    e = rng.uniform(0, 0.8, 500)
    ap = rng.uniform(200, 60000, 500)
    vec = classify_orbits(p, e, ap)
    assert all(vec[k] == classify_orbit(p[k], e[k], ap[k]) for k in range(500))
