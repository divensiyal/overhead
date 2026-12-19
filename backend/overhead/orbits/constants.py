"""Physical constants used across the orbit code.

Values follow WGS-84 for Earth's shape and the standard gravitational
parameter used by most astrodynamics libraries. SGP4 itself uses WGS-72
internally; that difference (a few metres) is irrelevant at the accuracy
of public orbit data (roughly 1 km at epoch, growing a few km per day).
"""

import math

EARTH_RADIUS_KM = 6378.137  # WGS-84 equatorial radius
EARTH_FLATTENING = 1 / 298.257223563  # WGS-84
EARTH_ECC2 = EARTH_FLATTENING * (2 - EARTH_FLATTENING)  # first eccentricity squared
MU_EARTH_KM3_S2 = 398600.4418  # gravitational parameter GM
J2 = 1.08262668e-3  # Earth's oblateness coefficient

SECONDS_PER_DAY = 86400.0
MINUTES_PER_DAY = 1440.0
SIDEREAL_DAY_MIN = 1436.0682  # one rotation of Earth relative to the stars

# A sun-synchronous orbit's plane must turn eastward by 360 deg per tropical year.
SUN_SYNC_RATE_DEG_PER_DAY = 360.0 / 365.2422

# The Sun must be at least this far below the horizon for the sky to be
# dark enough to see a satellite (end of civil twilight).
CIVIL_TWILIGHT_DEG = -6.0

DEG = math.pi / 180.0
