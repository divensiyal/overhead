"""Features for the object classifier.

The model may only use what the task allows: orbital elements and size.
No names, owners, launch dates or catalog numbers (those would let it
"cheat", e.g. by learning that objects named DEB are debris).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..orbits import elements_from_apsides, mean_motion_from_semi_major_axis, period_minutes

FEATURES = [
    "inclination",
    "apogee_km",
    "perigee_km",
    "period_min",
    "eccentricity",
    "mean_altitude_km",
    "size_code",
]
CLASS_NAMES = ["working_satellite", "rocket_body", "debris"]
CLASS_LABELS = {
    "working_satellite": "Working satellite",
    "rocket_body": "Rocket body",
    "debris": "Debris",
}
CATEGORY_TO_CLASS = {
    "Working satellite": "working_satellite",
    "Rocket body": "rocket_body",
    "Debris": "debris",
}
SIZE_CODES = {"small": 0.0, "medium": 1.0, "large": 2.0}


def feature_frame(sc: pd.DataFrame) -> pd.DataFrame:
    """Model inputs from (enriched) SATCAT columns."""
    return pd.DataFrame(
        {
            "inclination": sc["INCLINATION"].astype(float),
            "apogee_km": sc["APOGEE"].astype(float),
            "perigee_km": sc["PERIGEE"].astype(float),
            "period_min": sc["PERIOD"].astype(float),
            "eccentricity": sc["ECCENTRICITY"].astype(float),
            "mean_altitude_km": sc["MEAN_ALTITUDE"].astype(float),
            "size_code": sc["SIZE_BIN"].map(SIZE_CODES).astype(float),
        },
        index=sc.index,
    )[FEATURES]


def features_from_inputs(
    inclination: float, apogee_km: float, perigee_km: float, size: str | None = None
) -> pd.DataFrame:
    """One feature row from what a user types into the classifier form."""
    a, ecc = elements_from_apsides(apogee_km, perigee_km)
    period = float(period_minutes(mean_motion_from_semi_major_axis(a)))
    return pd.DataFrame(
        [
            {
                "inclination": float(inclination),
                "apogee_km": float(apogee_km),
                "perigee_km": float(perigee_km),
                "period_min": period,
                "eccentricity": float(ecc),
                "mean_altitude_km": (apogee_km + perigee_km) / 2,
                "size_code": SIZE_CODES.get(size or "", math.nan),
            }
        ]
    )[FEATURES]


def labelled_objects(sc: pd.DataFrame) -> pd.DataFrame:
    """On-orbit objects whose class is known and whose orbit is complete."""
    on = sc[sc["ON_ORBIT"] & sc["CATEGORY"].isin(CATEGORY_TO_CLASS)]
    on = on.dropna(subset=["INCLINATION", "APOGEE", "PERIGEE", "PERIOD"])
    return on[(on["PERIGEE"] > 0) & np.isfinite(on["APOGEE"])]
