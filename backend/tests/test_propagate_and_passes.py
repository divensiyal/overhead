from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from overhead.orbits import (
    Observer,
    OrbitalElements,
    dark_intervals,
    ecef_to_geodetic,
    find_passes,
    find_visible_passes,
    get_ephemeris,
    get_timescale,
    ground_track,
    observer_sun_altitude,
    propagate_batch,
    state_at,
    teme_to_ecef,
    to_earth_satellite,
    to_satrec,
)
from overhead.orbits.passes import _pass_windows

T0 = datetime(2026, 12, 20, tzinfo=UTC)
BANGALORE = Observer(12.97, 77.59, 900)


def iss(raan=0.0, norad_id=25544):
    return OrbitalElements(norad_id, "ISS", T0 - timedelta(hours=3), 15.50, 0.0005, 51.64, raan, 90, 10, 0.0002)


def test_batch_propagation_matches_skyfield():
    els = [iss(r, 1000 + k) for k, r in enumerate((0, 60, 120, 240))]
    times = [T0 + timedelta(minutes=m) for m in (0, 17, 45)]
    batch = propagate_batch(els, times)
    assert batch.position_teme_km.shape == (4, 3, 3)
    assert (batch.error == 0).all()
    lat, lon, alt = ecef_to_geodetic(teme_to_ecef(batch.position_teme_km, times))
    for i, el in enumerate(els):
        for k, t in enumerate(times):
            ref = state_at(el, t)
            assert lat[i, k] == pytest.approx(ref["lat"], abs=1e-5)
            assert lon[i, k] == pytest.approx(ref["lon"], abs=1e-5)
            assert alt[i, k] == pytest.approx(ref["alt_km"], abs=0.01)


def test_six_digit_and_oversized_catalog_numbers_propagate():
    for norad in (100123, 999999):
        sat = to_earth_satellite(iss(norad_id=norad))
        assert np.isfinite(sat.at(get_timescale().from_datetime(T0)).position.km).all()
    assert to_satrec(iss(norad_id=999999)).satnum == 0


def test_ground_track_spacing_and_speed():
    pts = ground_track(iss(), T0, duration_min=10, step_s=60)
    assert len(pts) == 11
    assert all(410 < p.altitude_km < 440 for p in pts)
    assert state_at(iss(), T0)["speed_km_s"] == pytest.approx(7.66, abs=0.05)


def test_pass_window_grouping():
    s = T0
    t = [s + timedelta(minutes=m) for m in range(10)]
    # in-progress pass (culminate, set), full pass, then a trailing rise
    windows = _pass_windows(t[:6], [1, 2, 0, 1, 2, 0], s)
    assert len(windows) == 2
    assert windows[0][0] == s and windows[0][3] is True
    assert windows[1][0] == t[2] and windows[1][2] == t[4] and windows[1][3] is False


def brute_force_segments(el, obs, start, hours, min_el=10.0, step_s=5.0):
    ts = get_timescale()
    sat = to_earth_satellite(el, ts)
    secs = np.arange(0, hours * 3600, step_s)
    t = ts.from_datetimes([start + timedelta(seconds=float(x)) for x in secs])
    alt = (sat - obs.topos()).at(t).altaz()[0].degrees
    above = alt >= min_el
    edges = np.flatnonzero(np.diff(above.astype(int)))
    rises = [start + timedelta(seconds=float(secs[k + 1])) for k in edges if not above[k]]
    return rises


def test_passes_agree_with_brute_force_sampling():
    el = iss(raan=40)
    passes = find_passes(el, BANGALORE, T0, T0 + timedelta(hours=36))
    rises = brute_force_segments(el, BANGALORE, T0, 36)
    full = [p for p in passes if not p.in_progress]
    assert len(full) == len(rises) and len(full) > 3
    for p, r in zip(full, rises, strict=True):
        assert abs((p.rise - r).total_seconds()) <= 6
        assert p.rise < p.peak < p.set
        assert p.peak_elevation >= 10
        assert 0 <= p.rise_azimuth < 360


def test_visibility_rule_is_respected():
    el = iss(raan=0)
    passes = find_passes(el, BANGALORE, T0, T0 + timedelta(days=4))
    visible = [p for p in passes if p.visible]
    assert visible, "expected at least one visible pass in this geometry"
    ts = get_timescale()
    eph = get_ephemeris()
    sat = to_earth_satellite(el, ts)
    for p in visible:
        mid = p.visible_start + (p.visible_end - p.visible_start) / 2
        t = ts.from_datetime(mid)
        assert bool(sat.at(t).is_sunlit(eph))
        assert observer_sun_altitude(BANGALORE, t)[0] < -6
    for p in passes:
        if not p.visible:
            assert p.visible_start is None


def test_dark_intervals_bangalore_december():
    dark = dark_intervals(BANGALORE, T0, T0 + timedelta(days=2))
    durations = [(b - a).total_seconds() / 3600 for a, b in dark if (b - a) > timedelta(hours=6)]
    assert durations and all(11 < h < 12.5 for h in durations)


def test_visible_search_skips_unreachable_latitudes():
    arctic = Observer(80.0, 15.0)
    assert find_visible_passes([iss()], arctic, T0, T0 + timedelta(hours=24)) == []


def test_pass_serialisation():
    p = find_passes(iss(raan=40), BANGALORE, T0, T0 + timedelta(hours=24))[0]
    d = p.as_dict()
    assert {"rise", "peak", "set", "visible", "path", "duration_s"} <= d.keys()
    assert all(len(pt) == 3 for pt in d["path"])
