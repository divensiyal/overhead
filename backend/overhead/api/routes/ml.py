"""Object classifier endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from ...db import repo
from ...db.schema import satcat
from ...ml import ObjectClassifier
from ..deps import get_store
from ..store import DataStore

router = APIRouter(prefix="/api/ml", tags=["ml"])


class PredictRequest(BaseModel):
    inclination: float = Field(..., ge=0, le=180, description="degrees")
    apogee_km: float = Field(..., ge=80, le=500_000)
    perigee_km: float = Field(..., ge=80, le=500_000)
    size: Literal["small", "medium", "large"] | None = Field(
        None, description="radar size class: small <0.1 m2, medium 0.1-1 m2, large >1 m2"
    )

    @model_validator(mode="after")
    def check_apsides(self):
        if self.apogee_km < self.perigee_km:
            raise ValueError("apogee must be at least the perigee")
        return self


def get_classifier(store: DataStore) -> ObjectClassifier:
    def build():
        with store.engine.connect() as conn:
            row = repo.active_model(conn)
        if not row:
            return None
        return ObjectClassifier.from_bytes(row["model"], row["metrics"], row["version"])

    clf = store.get("classifier", build)
    if clf is None:
        raise HTTPException(503, "No trained model yet; the first data refresh hasn't run")
    return clf


@router.get("/metrics", summary="Evaluation report for the current model")
def metrics(store: DataStore = Depends(get_store)):
    clf = get_classifier(store)
    return {"version": clf.version, **clf.metrics}


@router.post("/predict", summary="Classify an orbit + size as working satellite, rocket body or debris")
def predict(req: PredictRequest, store: DataStore = Depends(get_store)):
    clf = get_classifier(store)
    return clf.predict_inputs(req.inclination, req.apogee_km, req.perigee_km, req.size) | {"model_version": clf.version}


def _truth(category: str | None) -> str | None:
    return {"Working satellite": "working_satellite", "Rocket body": "rocket_body", "Debris": "debris"}.get(
        category or ""
    )


@router.get("/objects/{norad_id}", summary="Model prediction vs. catalog truth for one object")
def predict_object(norad_id: int, store: DataStore = Depends(get_store)):
    clf = get_classifier(store)
    with store.engine.connect() as conn:
        df = repo.satcat_frame(conn, [norad_id])
    if df.empty or df[["INCLINATION", "APOGEE", "PERIGEE", "PERIOD"]].isna().any(axis=None):
        raise HTTPException(404, "Object not found or its orbit summary is incomplete")
    row = df.iloc[0]
    pred = clf.predict_satcat(df)[0]
    return {
        "norad_id": norad_id,
        "name": row["OBJECT_NAME"],
        "catalog_category": row["CATEGORY"],
        "truth": _truth(row["CATEGORY"]),
        "inputs": {
            "inclination": row["INCLINATION"],
            "apogee_km": row["APOGEE"],
            "perigee_km": row["PERIGEE"],
            "size": row["SIZE_BIN"],
        },
        **pred,
    }


@router.get("/examples", summary="A few real objects to try in the classifier")
def examples(store: DataStore = Depends(get_store)):
    def build():
        picks = [
            ("Space station", satcat.c.norad_id == 25544),
            ("Starlink satellite", satcat.c.is_starlink & (satcat.c.category == "Working satellite")),
            ("Fengyun-1C debris", satcat.c.object_name.like("FENGYUN 1C DEB%")),
            ("Old Soviet rocket body", satcat.c.object_name.like("SL-16 R/B%")),
            (
                "GEO communications satellite",
                (satcat.c.orbit_class == "GEO") & (satcat.c.category == "Working satellite"),
            ),
            ("Dead satellite", satcat.c.category == "Inactive satellite"),
        ]
        out = []
        with store.engine.connect() as conn:
            for label, cond in picks:
                r = (
                    conn.execute(
                        select(satcat)
                        .where(cond, satcat.c.on_orbit.is_(True), satcat.c.apogee_km.is_not(None))
                        .order_by(satcat.c.norad_id)
                        .limit(1)
                    )
                    .mappings()
                    .first()
                )
                if r:
                    out.append(
                        {
                            "label": label,
                            "norad_id": r["norad_id"],
                            "name": r["object_name"],
                            "inclination": r["inclination"],
                            "apogee_km": r["apogee_km"],
                            "perigee_km": r["perigee_km"],
                            "size": r["size_bin"],
                            "category": r["category"],
                        }
                    )
        return out

    return {"examples": store.get("ml_examples", build)}
