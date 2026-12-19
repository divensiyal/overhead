"""Loading a trained classifier and making predictions."""

from __future__ import annotations

import io

import joblib
import pandas as pd

from .features import CLASS_LABELS, feature_frame, features_from_inputs


class ObjectClassifier:
    def __init__(self, model, metrics: dict | None = None, version: str | None = None):
        self.model = model
        self.metrics = metrics or {}
        self.version = version

    @classmethod
    def from_bytes(cls, blob: bytes, metrics: dict | None = None, version: str | None = None):
        return cls(joblib.load(io.BytesIO(blob)), metrics, version)

    def _explain(self, X: pd.DataFrame) -> list[dict]:
        proba = self.model.predict_proba(X)
        classes = list(self.model.classes_)
        out = []
        for row in proba:
            probs = {c: round(float(p), 4) for c, p in zip(classes, row, strict=True)}
            best = max(probs, key=probs.get)
            out.append(
                {
                    "predicted": best,
                    "label": CLASS_LABELS.get(best, best),
                    "confidence": probs[best],
                    "probabilities": probs,
                }
            )
        return out

    def predict_inputs(self, inclination: float, apogee_km: float, perigee_km: float, size: str | None = None) -> dict:
        X = features_from_inputs(inclination, apogee_km, perigee_km, size)
        result = self._explain(X)[0]
        result["features"] = {k: (None if pd.isna(v) else round(float(v), 4)) for k, v in X.iloc[0].items()}
        return result

    def predict_satcat(self, sc_rows: pd.DataFrame) -> list[dict]:
        return self._explain(feature_frame(sc_rows))
