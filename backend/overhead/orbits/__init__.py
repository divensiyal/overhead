"""Orbit mechanics toolkit (no web or database dependencies).

Reusable across Overhead, Solarstorm and Kessler:

    from overhead.orbits import OrbitalElements, find_passes, Observer
"""

from .elements import (
    ORBIT_CLASSES,
    OrbitalElements,
    apsides_altitude_km,
    classify_orbit,
    classify_orbits,
    elements_from_apsides,
    horizon_reach_deg,
    is_sun_synchronous,
    max_visible_latitude,
    mean_motion_from_semi_major_axis,
    nodal_precession_deg_per_day,
    parse_epoch,
    period_minutes,
    semi_major_axis_km,
)
from .passes import (
    Observer,
    SatellitePass,
    dark_intervals,
    find_passes,
    find_visible_passes,
    observer_sun_altitude,
    twilight_segments,
)
from .propagate import (
    BatchState,
    GeoPoint,
    ecef_to_geodetic,
    get_ephemeris,
    get_timescale,
    ground_track,
    propagate_batch,
    state_at,
    teme_to_ecef,
    to_earth_satellite,
    to_satrec,
)

__all__ = [
    "ORBIT_CLASSES",
    "BatchState",
    "GeoPoint",
    "Observer",
    "OrbitalElements",
    "SatellitePass",
    "apsides_altitude_km",
    "classify_orbit",
    "classify_orbits",
    "dark_intervals",
    "ecef_to_geodetic",
    "elements_from_apsides",
    "find_passes",
    "find_visible_passes",
    "get_ephemeris",
    "get_timescale",
    "ground_track",
    "horizon_reach_deg",
    "is_sun_synchronous",
    "max_visible_latitude",
    "mean_motion_from_semi_major_axis",
    "nodal_precession_deg_per_day",
    "observer_sun_altitude",
    "parse_epoch",
    "period_minutes",
    "propagate_batch",
    "semi_major_axis_km",
    "state_at",
    "teme_to_ecef",
    "to_earth_satellite",
    "to_satrec",
    "twilight_segments",
]
