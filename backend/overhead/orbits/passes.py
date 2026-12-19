"""Pass prediction: when an object rises over an observer, and whether it can be seen.

A satellite is visible to the naked eye when three things are true at once:
  1. it is above the horizon (we use a minimum elevation, default 10 deg,
     because trees and buildings hide the lowest part of the sky),
  2. it is in sunlight (satellites shine by reflected sunlight), and
  3. the observer's sky is dark: the Sun is more than 6 deg below the
     horizon (past civil twilight).
That combination mostly happens in the hour or two after sunset and before
sunrise, which is why satellite spotting is a dawn/dusk activity.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import numpy as np
from skyfield import almanac
from skyfield.api import wgs84

from .constants import CIVIL_TWILIGHT_DEG
from .elements import OrbitalElements, max_visible_latitude
from .propagate import get_ephemeris, get_timescale, to_earth_satellite


@dataclass(frozen=True, slots=True)
class Observer:
    latitude: float  # degrees, north positive
    longitude: float  # degrees, east positive
    elevation_m: float = 0.0

    def topos(self):
        return wgs84.latlon(self.latitude, self.longitude, elevation_m=self.elevation_m)


@dataclass(slots=True)
class SatellitePass:
    norad_id: int
    name: str
    rise: datetime
    rise_azimuth: float
    peak: datetime
    peak_elevation: float
    peak_azimuth: float
    set: datetime
    set_azimuth: float
    visible: bool
    visible_start: datetime | None
    visible_end: datetime | None
    visible_peak_elevation: float | None
    sunlit_fraction: float
    sun_altitude_at_peak: float
    min_range_km: float
    in_progress: bool = False
    # (azimuth deg, elevation deg, visible?) every ~20 s, for sky plots
    path: list[tuple[float, float, bool]] = field(default_factory=list)

    @property
    def duration_s(self) -> float:
        return (self.set - self.rise).total_seconds()

    def as_dict(self) -> dict:
        iso = lambda d: d.isoformat() if d else None  # noqa: E731
        return {
            "norad_id": self.norad_id,
            "name": self.name,
            "rise": iso(self.rise),
            "rise_azimuth": round(self.rise_azimuth, 1),
            "peak": iso(self.peak),
            "peak_elevation": round(self.peak_elevation, 1),
            "peak_azimuth": round(self.peak_azimuth, 1),
            "set": iso(self.set),
            "set_azimuth": round(self.set_azimuth, 1),
            "duration_s": round(self.duration_s),
            "visible": self.visible,
            "visible_start": iso(self.visible_start),
            "visible_end": iso(self.visible_end),
            "visible_peak_elevation": (
                round(self.visible_peak_elevation, 1) if self.visible_peak_elevation is not None else None
            ),
            "sunlit_fraction": round(self.sunlit_fraction, 3),
            "sun_altitude_at_peak": round(self.sun_altitude_at_peak, 1),
            "min_range_km": round(self.min_range_km, 1),
            "in_progress": self.in_progress,
            "path": [[round(a, 1), round(e, 1), v] for a, e, v in self.path],
        }


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _pass_windows(times, events, start: datetime):
    """Group Skyfield's rise(0)/culminate(1)/set(2) events into passes.

    Returns (rise, peak_or_None, set, in_progress) tuples. A pass already in
    progress when the search window opens gets rise = window start. A pass
    that has not set by the end of the window is dropped.
    """
    windows = []
    rise = peak = None
    for t, kind in zip(times, events, strict=True):
        if kind == 0:
            rise, peak = t, None
        elif kind == 1:
            peak = t  # if several culminations, keep the last; we resample anyway
        elif kind == 2:
            in_progress = rise is None
            windows.append((rise or start, peak, t, in_progress))
            rise = peak = None
    return windows


def observer_sun_altitude(observer: Observer, t) -> np.ndarray:
    """Altitude of the Sun (deg) seen by the observer at Skyfield times `t`."""
    eph = get_ephemeris()
    here = eph["earth"] + observer.topos()
    alt, _, _ = here.at(t).observe(eph["sun"]).apparent().altaz()
    return np.atleast_1d(alt.degrees)


TWILIGHT_PHASES = {0: "night", 1: "astronomical", 2: "nautical", 3: "civil", 4: "day"}


def twilight_segments(observer: Observer, start: datetime, end: datetime) -> list[dict]:
    """Split [start, end] into day / civil / nautical / astronomical twilight / night.

    Civil twilight: Sun 0-6 deg below the horizon; nautical 6-12; astronomical
    12-18; night below 18. Satellites become visible once civil twilight ends.
    """
    ts = get_timescale()
    eph = get_ephemeris()
    start, end = _utc(start), _utc(end)
    t0, t1 = ts.from_datetime(start), ts.from_datetime(end)
    f = almanac.dark_twilight_day(eph, observer.topos())
    times, codes = almanac.find_discrete(t0, t1, f)
    edges = [start] + [_utc(t) for t in times.utc_datetime()] + [end]
    states = [int(f(t0))] + [int(c) for c in codes]
    return [
        {"start": edges[k], "end": edges[k + 1], "phase": TWILIGHT_PHASES[states[k]], "code": states[k]}
        for k in range(len(states))
        if edges[k] < edges[k + 1]
    ]


def dark_intervals(observer: Observer, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """Periods when the Sun is below civil twilight (-6 deg) for the observer."""
    out: list[tuple[datetime, datetime]] = []
    for seg in twilight_segments(observer, start, end):
        if seg["code"] > 2:  # civil twilight or day
            continue
        if out and out[-1][1] == seg["start"]:
            out[-1] = (out[-1][0], seg["end"])
        else:
            out.append((seg["start"], seg["end"]))
    return out


def find_passes(
    el: OrbitalElements,
    observer: Observer,
    start: datetime,
    end: datetime,
    min_elevation: float = 10.0,
    sample_step_s: float = 10.0,
    path_every: int = 2,
    only_visible: bool = False,
    dark: Sequence[tuple[datetime, datetime]] | None = None,
) -> list[SatellitePass]:
    """All passes of one object above `min_elevation` between start and end.

    Skyfield's `find_events` locates rise/culmination/set precisely (it
    root-finds on the elevation curve). Each pass is then sampled every
    `sample_step_s` seconds to work out which part, if any, is visible.
    All samples of all passes are evaluated in one vectorised batch.
    `dark` (optional) lets callers that handle many objects pass in
    precomputed dark intervals so passes in daylight are skipped early.
    """
    start, end = _utc(start), _utc(end)
    ts = get_timescale()
    eph = get_ephemeris()
    sat = to_earth_satellite(el, ts)
    topos = observer.topos()

    t_events, kinds = sat.find_events(
        topos, ts.from_datetime(start), ts.from_datetime(end), altitude_degrees=min_elevation
    )
    windows = _pass_windows([_utc(t) for t in t_events.utc_datetime()], list(kinds), start)
    if dark is not None:
        windows = [w for w in windows if any(w[0] < b and w[2] > a for a, b in dark)]
    if not windows:
        return []

    # Build one time array holding the samples of every pass.
    sample_times: list[datetime] = []
    slices: list[slice] = []
    for rise, peak, set_, _ in windows:
        n = max(2, int((set_ - rise).total_seconds() // sample_step_s) + 1)
        offsets = np.linspace(0.0, (set_ - rise).total_seconds(), n)
        pts = [rise + timedelta(seconds=float(s)) for s in offsets]
        if peak is not None:
            pts.append(peak)
        pts = sorted(set(pts))
        slices.append(slice(len(sample_times), len(sample_times) + len(pts)))
        sample_times.extend(pts)

    t = ts.from_datetimes(sample_times)
    alt, az, dist = (sat - topos).at(t).altaz()
    alt_d, az_d, dist_km = alt.degrees, az.degrees, dist.km
    sunlit = np.asarray(sat.at(t).is_sunlit(eph), dtype=bool)
    sun_alt = observer_sun_altitude(observer, t)
    visible_mask = sunlit & (sun_alt < CIVIL_TWILIGHT_DEG) & (alt_d >= min_elevation - 0.05)

    passes: list[SatellitePass] = []
    for (rise, _peak, set_, in_progress), sl in zip(windows, slices, strict=True):
        a, z, d = alt_d[sl], az_d[sl], dist_km[sl]
        lit, vis, sun = sunlit[sl], visible_mask[sl], sun_alt[sl]
        times = sample_times[sl]
        k_peak = int(np.argmax(a))
        vis_idx = np.flatnonzero(vis)
        is_visible = vis_idx.size > 0
        if only_visible and not is_visible:
            continue
        path = [(float(z[k]), float(a[k]), bool(vis[k])) for k in range(0, len(times), path_every)]
        if path and times[-1] != times[(len(times) - 1) // path_every * path_every]:
            path.append((float(z[-1]), float(a[-1]), bool(vis[-1])))
        passes.append(
            SatellitePass(
                norad_id=el.norad_id,
                name=el.name,
                rise=rise,
                rise_azimuth=float(z[0]),
                peak=times[k_peak],
                peak_elevation=float(a[k_peak]),
                peak_azimuth=float(z[k_peak]),
                set=set_,
                set_azimuth=float(z[-1]),
                visible=is_visible,
                visible_start=times[vis_idx[0]] if is_visible else None,
                visible_end=times[vis_idx[-1]] if is_visible else None,
                visible_peak_elevation=float(a[vis_idx].max()) if is_visible else None,
                sunlit_fraction=float(lit.mean()),
                sun_altitude_at_peak=float(sun[k_peak]),
                min_range_km=float(d.min()),
                in_progress=in_progress,
                path=path,
            )
        )
    return passes


def find_visible_passes(
    elements: Iterable[OrbitalElements],
    observer: Observer,
    start: datetime,
    end: datetime,
    min_elevation: float = 10.0,
) -> list[SatellitePass]:
    """Naked-eye-visible passes for many objects, sorted by time.

    Two cheap filters run before any propagation:
      * objects whose orbit can never reach the observer's latitude are skipped;
      * only passes overlapping a dark interval are sampled.
    """
    dark = dark_intervals(observer, start, end)
    if not dark:
        return []
    out: list[SatellitePass] = []
    for el in elements:
        if el.orbit_class not in ("LEO", "HEO"):
            continue  # MEO/GEO objects are far too faint for the naked eye
        if abs(observer.latitude) > max_visible_latitude(el.inclination, el.apogee_km, min_elevation):
            continue
        out.extend(find_passes(el, observer, start, end, min_elevation, only_visible=True, dark=dark))
    out.sort(key=lambda p: p.visible_start or p.rise)
    return out
