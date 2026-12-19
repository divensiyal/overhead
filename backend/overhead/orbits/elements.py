"""Orbital elements: parsing OMM records and deriving physical quantities.

An OMM (Orbit Mean-Elements Message) record is the modern, CSV/JSON form of
a TLE. It carries the same six classical elements plus SGP4's drag term,
but has no 5-digit catalog number limit (CelesTrak ran out of 5-digit
numbers in July 2026, so new objects only exist in OMM form).

Everything here is pure Python/numpy with no web or database dependency,
so other projects can import it directly.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np

from .constants import (
    DEG,
    EARTH_RADIUS_KM,
    J2,
    MINUTES_PER_DAY,
    MU_EARTH_KM3_S2,
    SECONDS_PER_DAY,
    SUN_SYNC_RATE_DEG_PER_DAY,
)

# Orbit regimes, in the order they are checked by classify_orbit().
ORBIT_CLASSES = ("LEO", "MEO", "GEO", "HEO", "Beyond GEO")


def parse_epoch(value: str | datetime) -> datetime:
    """Parse an OMM EPOCH ("2026-12-19T06:12:30.123456") into aware UTC."""
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _f(rec: Mapping[str, Any], key: str, default: float = 0.0) -> float:
    value = rec.get(key)
    if value is None or value == "":
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return default if math.isnan(number) else number


def _i(rec: Mapping[str, Any], key: str, default: int = 0) -> int:
    return int(_f(rec, key, float(default)))


@dataclass(frozen=True, slots=True)
class OrbitalElements:
    """One set of SGP4 mean elements for one object."""

    norad_id: int
    name: str
    epoch: datetime
    mean_motion: float  # revolutions per day
    eccentricity: float
    inclination: float  # degrees
    raan: float  # right ascension of the ascending node, degrees
    arg_pericenter: float  # argument of perigee, degrees
    mean_anomaly: float  # degrees
    bstar: float = 0.0  # drag term, 1/earth radii
    mean_motion_dot: float = 0.0
    mean_motion_ddot: float = 0.0
    object_id: str | None = None  # international designator, e.g. 1998-067A
    element_set_no: int = 999
    rev_at_epoch: int = 0
    classification: str = "U"
    ephemeris_type: int = 0

    # ---- construction -------------------------------------------------
    @classmethod
    def from_omm(cls, rec: Mapping[str, Any]) -> OrbitalElements:
        """Build from an OMM dict (CelesTrak CSV/JSON keys, any value types)."""
        return cls(
            norad_id=_i(rec, "NORAD_CAT_ID"),
            name=str(rec.get("OBJECT_NAME") or "").strip(),
            epoch=parse_epoch(rec["EPOCH"]),
            mean_motion=_f(rec, "MEAN_MOTION"),
            eccentricity=_f(rec, "ECCENTRICITY"),
            inclination=_f(rec, "INCLINATION"),
            raan=_f(rec, "RA_OF_ASC_NODE"),
            arg_pericenter=_f(rec, "ARG_OF_PERICENTER"),
            mean_anomaly=_f(rec, "MEAN_ANOMALY"),
            bstar=_f(rec, "BSTAR"),
            mean_motion_dot=_f(rec, "MEAN_MOTION_DOT"),
            mean_motion_ddot=_f(rec, "MEAN_MOTION_DDOT"),
            object_id=(str(rec.get("OBJECT_ID")).strip() or None) if rec.get("OBJECT_ID") else None,
            element_set_no=_i(rec, "ELEMENT_SET_NO", 999),
            rev_at_epoch=_i(rec, "REV_AT_EPOCH"),
            classification=str(rec.get("CLASSIFICATION_TYPE") or "U"),
            ephemeris_type=_i(rec, "EPHEMERIS_TYPE"),
        )

    def to_omm(self) -> dict[str, Any]:
        """Return OMM keys (the inverse of from_omm)."""
        return {
            "OBJECT_NAME": self.name,
            "OBJECT_ID": self.object_id,
            "NORAD_CAT_ID": self.norad_id,
            "EPOCH": self.epoch.strftime("%Y-%m-%dT%H:%M:%S.%f"),
            "MEAN_MOTION": self.mean_motion,
            "ECCENTRICITY": self.eccentricity,
            "INCLINATION": self.inclination,
            "RA_OF_ASC_NODE": self.raan,
            "ARG_OF_PERICENTER": self.arg_pericenter,
            "MEAN_ANOMALY": self.mean_anomaly,
            "BSTAR": self.bstar,
            "MEAN_MOTION_DOT": self.mean_motion_dot,
            "MEAN_MOTION_DDOT": self.mean_motion_ddot,
            "ELEMENT_SET_NO": self.element_set_no,
            "REV_AT_EPOCH": self.rev_at_epoch,
            "CLASSIFICATION_TYPE": self.classification,
            "EPHEMERIS_TYPE": self.ephemeris_type,
        }

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["epoch"] = self.epoch.isoformat()
        return d

    # ---- derived quantities --------------------------------------------
    @property
    def period_minutes(self) -> float:
        return period_minutes(self.mean_motion)

    @property
    def semi_major_axis_km(self) -> float:
        return float(semi_major_axis_km(self.mean_motion))

    @property
    def apogee_km(self) -> float:
        return float(apsides_altitude_km(self.semi_major_axis_km, self.eccentricity)[0])

    @property
    def perigee_km(self) -> float:
        return float(apsides_altitude_km(self.semi_major_axis_km, self.eccentricity)[1])

    @property
    def orbit_class(self) -> str:
        return classify_orbit(self.period_minutes, self.eccentricity, self.apogee_km)

    @property
    def nodal_precession_deg_per_day(self) -> float:
        return float(
            nodal_precession_deg_per_day(self.semi_major_axis_km, self.eccentricity, self.inclination)
        )

    @property
    def is_sun_synchronous(self) -> bool:
        return is_sun_synchronous(self.semi_major_axis_km, self.eccentricity, self.inclination)

    def age_days(self, now: datetime | None = None) -> float:
        now = now or datetime.now(UTC)
        return (now - self.epoch).total_seconds() / SECONDS_PER_DAY


# ---- Kepler's third law and friends (all work on scalars or numpy arrays) ----


def period_minutes(mean_motion_rev_per_day):
    """Orbital period in minutes from mean motion in revolutions/day."""
    return MINUTES_PER_DAY / np.asarray(mean_motion_rev_per_day, dtype=float)


def semi_major_axis_km(mean_motion_rev_per_day):
    """Kepler's third law: a^3 = mu / n^2, with n in radians per second."""
    n = np.asarray(mean_motion_rev_per_day, dtype=float) * 2 * math.pi / SECONDS_PER_DAY
    return np.cbrt(MU_EARTH_KM3_S2 / n**2)


def mean_motion_from_semi_major_axis(a_km):
    """Inverse of semi_major_axis_km(): revolutions per day."""
    n = np.sqrt(MU_EARTH_KM3_S2 / np.asarray(a_km, dtype=float) ** 3)
    return n * SECONDS_PER_DAY / (2 * math.pi)


def apsides_altitude_km(a_km, eccentricity):
    """(apogee, perigee) altitudes above the equatorial radius, in km."""
    a = np.asarray(a_km, dtype=float)
    e = np.asarray(eccentricity, dtype=float)
    return a * (1 + e) - EARTH_RADIUS_KM, a * (1 - e) - EARTH_RADIUS_KM


def elements_from_apsides(apogee_km, perigee_km):
    """(semi-major axis km, eccentricity) from apogee/perigee altitudes."""
    ra = np.asarray(apogee_km, dtype=float) + EARTH_RADIUS_KM
    rp = np.asarray(perigee_km, dtype=float) + EARTH_RADIUS_KM
    return (ra + rp) / 2, (ra - rp) / (ra + rp)


def nodal_precession_deg_per_day(a_km, eccentricity, inclination_deg):
    """How fast the orbit plane turns because Earth bulges at the equator (J2).

    dOmega/dt = -3/2 * n * J2 * (R / p)^2 * cos(i), with p = a (1 - e^2).
    Negative = westward drift (prograde orbits); positive = eastward
    (retrograde orbits, e.g. sun-synchronous ones near 98 deg).
    """
    a = np.asarray(a_km, dtype=float)
    e = np.asarray(eccentricity, dtype=float)
    i = np.asarray(inclination_deg, dtype=float) * DEG
    n = np.sqrt(MU_EARTH_KM3_S2 / a**3)  # rad/s
    p = a * (1 - e**2)
    rate = -1.5 * n * J2 * (EARTH_RADIUS_KM / p) ** 2 * np.cos(i)  # rad/s
    return rate / DEG * SECONDS_PER_DAY


def is_sun_synchronous(a_km, eccentricity, inclination_deg, tolerance=0.05) -> bool:
    rate = float(nodal_precession_deg_per_day(a_km, eccentricity, inclination_deg))
    return abs(rate - SUN_SYNC_RATE_DEG_PER_DAY) <= tolerance


def classify_orbit(period_min: float, eccentricity: float, apogee_km: float) -> str:
    """Put an orbit into one regime.

    Rules (checked in order):
      HEO        eccentricity >= 0.25 (Molniya, Tundra, transfer orbits)
      LEO        apogee <= 2,000 km
      GEO        period 1,300-1,600 min (the geosynchronous belt incl. inclined
                 and graveyard orbits; a sidereal day is 1,436 min)
      MEO        anything else with a period under 1,300 min (GPS, Galileo...)
      Beyond GEO everything higher
    """
    if any(map(_is_missing, (period_min, eccentricity, apogee_km))):
        return "Unknown"
    if eccentricity >= 0.25:
        return "HEO"
    if apogee_km <= 2000:
        return "LEO"
    if 1300 <= period_min <= 1600:
        return "GEO"
    if period_min < 1300:
        return "MEO"
    return "Beyond GEO"


def classify_orbits(period_min, eccentricity, apogee_km) -> np.ndarray:
    """Vectorised classify_orbit() for numpy arrays / pandas columns."""
    p = np.asarray(period_min, dtype=float)
    e = np.asarray(eccentricity, dtype=float)
    ap = np.asarray(apogee_km, dtype=float)
    out = np.full(p.shape, "Beyond GEO", dtype=object)
    out[p < 1300] = "MEO"
    out[(p >= 1300) & (p <= 1600)] = "GEO"
    out[ap <= 2000] = "LEO"
    out[e >= 0.25] = "HEO"
    out[np.isnan(p) | np.isnan(e) | np.isnan(ap)] = "Unknown"
    return out


def _is_missing(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def horizon_reach_deg(altitude_km: float, min_elevation_deg: float = 10.0) -> float:
    """Earth-central angle from the sub-satellite point to the edge of visibility.

    A satellite at this altitude appears above `min_elevation_deg` for anyone
    within this many degrees (great-circle) of the point directly below it.
    """
    el = min_elevation_deg * DEG
    ratio = EARTH_RADIUS_KM / (EARTH_RADIUS_KM + altitude_km) * math.cos(el)
    return (math.acos(min(1.0, ratio)) - el) / DEG


def max_visible_latitude(inclination_deg: float, apogee_km: float, min_elevation_deg: float = 10.0) -> float:
    """Highest observer latitude (absolute) that can ever see this orbit.

    The ground track never goes poleward of the inclination (or 180 - i for
    retrograde orbits), and an observer can see a satellite up to
    horizon_reach_deg() away from its ground track.
    """
    track_limit = inclination_deg if inclination_deg <= 90 else 180 - inclination_deg
    return min(90.0, track_limit + horizon_reach_deg(apogee_km, min_elevation_deg))
