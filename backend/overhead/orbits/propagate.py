"""SGP4 propagation: where an object is at a given time.

Two paths:
  * `to_earth_satellite()` gives a Skyfield `EarthSatellite`, used for
    anything involving observers, the Sun or precise events (passes, ground
    tracks). Skyfield handles time scales and frame rotations correctly.
  * `propagate_batch()` runs the C++ SGP4 over many objects at once with
    `SatrecArray`, for bulk work (catalog-wide snapshots, and later,
    conjunction screening in the Kessler project).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
from sgp4.api import WGS72, Satrec, SatrecArray
from skyfield.api import EarthSatellite, Loader, load, wgs84
from skyfield.sgp4lib import theta_GMST1982

from .constants import EARTH_ECC2, EARTH_RADIUS_KM
from .elements import OrbitalElements

# SGP4 counts epoch days from 1949-12-31 00:00 UTC.
_SGP4_EPOCH0 = datetime(1949, 12, 31, tzinfo=UTC)
_NDOT_UNITS = 1036800.0 / math.pi  # rev/day^2 -> rad/min^2 (sgp4.omm convention)
_NDDOT_UNITS = 2985984000.0 / 2.0 / math.pi
_MAX_ALPHA5_SATNUM = 339999


@lru_cache(maxsize=1)
def get_timescale():
    """Skyfield timescale using its built-in leap-second and Delta-T tables."""
    return load.timescale()


@lru_cache(maxsize=1)
def get_ephemeris():
    """JPL DE421 planetary ephemeris, shipped inside the skyfield-data wheel.

    Bundling it means no download at runtime (good for cold starts and for
    hosts that block outbound traffic).
    """
    import skyfield_data

    data_dir = Path(skyfield_data.__file__).parent / "data"
    return Loader(str(data_dir), verbose=False)("de421.bsp")


def to_satrec(el: OrbitalElements) -> Satrec:
    """Initialise the C++ SGP4 propagator from mean elements."""
    sat = Satrec()
    epoch_days = (el.epoch - _SGP4_EPOCH0).total_seconds() / 86400.0
    # The satellite number is only a label inside SGP4; it cannot exceed the
    # Alpha-5 range, so very large catalog numbers are stored as 0 here.
    satnum = el.norad_id if 0 < el.norad_id <= _MAX_ALPHA5_SATNUM else 0
    sat.sgp4init(
        WGS72,
        "i",  # improved mode
        satnum,
        epoch_days,
        el.bstar,
        el.mean_motion_dot / _NDOT_UNITS,
        el.mean_motion_ddot / _NDDOT_UNITS,
        el.eccentricity,
        math.radians(el.arg_pericenter),
        math.radians(el.inclination),
        math.radians(el.mean_anomaly),
        el.mean_motion / 720.0 * math.pi,  # rev/day -> rad/min
        math.radians(el.raan),
    )
    return sat


def to_earth_satellite(el: OrbitalElements, ts=None) -> EarthSatellite:
    ts = ts or get_timescale()
    sat = EarthSatellite.from_satrec(to_satrec(el), ts)
    sat.name = el.name
    return sat


@dataclass(frozen=True, slots=True)
class GeoPoint:
    time: datetime
    latitude: float
    longitude: float
    altitude_km: float

    def as_dict(self) -> dict:
        return {
            "time": self.time.isoformat(),
            "lat": round(self.latitude, 4),
            "lon": round(self.longitude, 4),
            "alt_km": round(self.altitude_km, 2),
        }


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def state_at(el: OrbitalElements, when: datetime) -> dict:
    """Position (geodetic) and speed of one object at one instant."""
    ts = get_timescale()
    sat = to_earth_satellite(el, ts)
    t = ts.from_datetime(_as_utc(when))
    geo = sat.at(t)
    sub = wgs84.subpoint_of(geo)
    height = wgs84.height_of(geo).km
    speed = float(np.linalg.norm(geo.velocity.km_per_s))
    return {
        "time": _as_utc(when).isoformat(),
        "lat": float(sub.latitude.degrees),
        "lon": float(sub.longitude.degrees),
        "alt_km": float(height),
        "speed_km_s": speed,
        "sunlit": bool(geo.is_sunlit(get_ephemeris())),
    }


def ground_track(
    el: OrbitalElements, start: datetime, duration_min: float = 100.0, step_s: float = 30.0
) -> list[GeoPoint]:
    """Sub-satellite points (latitude/longitude below the object) over time."""
    ts = get_timescale()
    sat = to_earth_satellite(el, ts)
    start = _as_utc(start)
    offsets = np.arange(0.0, duration_min * 60.0 + 1e-9, step_s)
    times = [start + timedelta(seconds=float(s)) for s in offsets]
    t = ts.from_datetimes(times)
    geo = sat.at(t)
    lat, lon = wgs84.latlon_of(geo)
    height = wgs84.height_of(geo).km
    return [
        GeoPoint(times[k], float(lat.degrees[k]), float(lon.degrees[k]), float(height[k]))
        for k in range(len(times))
    ]


# ---- bulk propagation -----------------------------------------------------


@dataclass
class BatchState:
    """Positions for many objects at many times.

    Arrays have shape (n_objects, n_times, 3); `error` is SGP4's error code
    per sample (0 = fine; non-zero usually means the object has decayed or
    its elements are too old to trust).
    """

    times: list[datetime]
    position_teme_km: np.ndarray
    velocity_teme_km_s: np.ndarray
    error: np.ndarray


def propagate_batch(elements: Sequence[OrbitalElements], times: Sequence[datetime]) -> BatchState:
    """Vectorised SGP4 for many objects and times (C++ inner loop)."""
    times = [_as_utc(x) for x in times]
    arr = SatrecArray([to_satrec(e) for e in elements])
    jd = np.array([_jd_utc(t)[0] for t in times])
    fr = np.array([_jd_utc(t)[1] for t in times])
    err, r, v = arr.sgp4(jd, fr)
    return BatchState(times, r, v, err)


def _jd_utc(t: datetime) -> tuple[float, float]:
    """UTC Julian date split in two parts, as SGP4 expects."""
    t = _as_utc(t)
    midnight = t.replace(hour=0, minute=0, second=0, microsecond=0)
    days = (midnight - datetime(2000, 1, 1, 12, tzinfo=UTC)).total_seconds() / 86400.0
    jd_midnight = 2451545.0 + days
    frac = (t - midnight).total_seconds() / 86400.0
    return jd_midnight, frac


def teme_to_ecef(r_teme_km: np.ndarray, times: Sequence[datetime]) -> np.ndarray:
    """Rotate TEME (SGP4's frame) into the Earth-fixed frame.

    TEME and the Earth-fixed frame differ (to within polar motion, a few
    metres) by Earth's rotation angle, Greenwich Mean Sidereal Time. So the
    conversion is one rotation about the z axis per time step.
    `r_teme_km` has shape (n_objects, n_times, 3).
    """
    ts = get_timescale()
    t = ts.from_datetimes([_as_utc(x) for x in times])
    theta, _ = theta_GMST1982(np.atleast_1d(t.ut1))
    c, s = np.cos(theta), np.sin(theta)  # shape (n_times,)
    x, y, z = r_teme_km[..., 0], r_teme_km[..., 1], r_teme_km[..., 2]
    return np.stack([c * x + s * y, -s * x + c * y, z], axis=-1)


def ecef_to_geodetic(r_ecef_km: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """WGS-84 latitude/longitude (deg) and altitude (km) from ECEF xyz (km).

    Uses Bowring's closed-form approximation, accurate to millimetres for
    orbital altitudes.
    """
    x, y, z = r_ecef_km[..., 0], r_ecef_km[..., 1], r_ecef_km[..., 2]
    a = EARTH_RADIUS_KM
    e2 = EARTH_ECC2
    b = a * math.sqrt(1 - e2)
    ep2 = (a**2 - b**2) / b**2
    p = np.hypot(x, y)
    theta = np.arctan2(z * a, p * b)
    lat = np.arctan2(z + ep2 * b * np.sin(theta) ** 3, p - e2 * a * np.cos(theta) ** 3)
    lon = np.arctan2(y, x)
    n = a / np.sqrt(1 - e2 * np.sin(lat) ** 2)
    alt = p / np.cos(lat) - n
    return np.degrees(lat), np.degrees(lon), alt
