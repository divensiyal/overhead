"""Train and honestly evaluate the object classifier.

Honest means:
  * Group split by launch. Objects from one launch (60 Starlinks, or 3,000
    fragments of one breakup) have nearly identical orbits. A random split
    puts siblings in both train and test, so the model "recognises" them
    instead of generalising. We split by launch designator and also report
    the random-split score to show how much that leakage inflates results.
  * Baselines. A model is only good relative to something simple: always
    predicting the most common class, and a linear model.
  * Hard slices. Starlink dominates working satellites and is easy to spot
    by its orbit, so we report scores with Starlink removed, and on objects
    catalogued after the training period (a time-based holdout).
  * Out-of-scope objects. Dead satellites are excluded from training (the
    label "working" is about radio contact, which orbit and size cannot
    show), so we report what the model says about them.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from .features import CATEGORY_TO_CLASS, CLASS_NAMES, FEATURES, feature_frame, labelled_objects

log = logging.getLogger(__name__)
SEED = 0
TEMPORAL_CUTOFF = pd.Timestamp("2023-01-01")


def make_model() -> HistGradientBoostingClassifier:
    """Gradient-boosted trees: handles missing size natively, no scaling needed."""
    return HistGradientBoostingClassifier(
        max_iter=300,
        learning_rate=0.08,
        max_leaf_nodes=31,
        l2_regularization=1.0,
        class_weight="balanced",
        random_state=SEED,
    )


def _log_altitudes(X):
    X = np.array(X, dtype=float, copy=True)
    for col in (1, 2, 3, 5):  # apogee, perigee, period, mean altitude
        X[:, col] = np.log1p(np.clip(X[:, col], 0, None))
    return X


def make_linear_baseline():
    return make_pipeline(
        SimpleImputer(strategy="median", add_indicator=True),
        FunctionTransformer(_log_altitudes),
        StandardScaler(),
        LogisticRegression(max_iter=3000, class_weight="balanced"),
    )


def _metrics(y_true, y_pred) -> dict[str, Any]:
    report = classification_report(y_true, y_pred, labels=CLASS_NAMES, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_true, y_pred, labels=CLASS_NAMES)
    return {
        "n": int(len(y_true)),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, labels=CLASS_NAMES, average="macro", zero_division=0)), 4),
        "per_class": {
            c: {k: round(float(report[c][k]), 4) for k in ("precision", "recall", "f1-score")}
            | {"support": int(report[c]["support"])}
            for c in CLASS_NAMES
        },
        "confusion_matrix": {"labels": CLASS_NAMES, "counts": cm.tolist()},
    }


@dataclass
class TrainResult:
    model: Any
    metrics: dict[str, Any]
    trained_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def model_bytes(self) -> bytes:
        buf = io.BytesIO()
        joblib.dump(self.model, buf, compress=3)
        return buf.getvalue()


def _distribution(pred: np.ndarray) -> dict[str, int]:
    values, counts = np.unique(pred, return_counts=True)
    out = {c: 0 for c in CLASS_NAMES}
    out.update({str(v): int(n) for v, n in zip(values, counts, strict=True)})
    return out


def train_and_evaluate(sc: pd.DataFrame, cv_folds: int = 5) -> TrainResult:
    data = labelled_objects(sc).copy()
    X = feature_frame(data)
    y = data["CATEGORY"].map(CATEGORY_TO_CLASS).to_numpy()
    groups = data["LAUNCH_DESIGNATOR"].fillna(data["NORAD_CAT_ID"].astype(str)).to_numpy()
    starlink = data["IS_STARLINK"].to_numpy()
    entry = pd.to_datetime(data["CATALOG_ENTRY_DATE"])

    # 1) Main evaluation: hold out 25% of launches.
    gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=SEED)
    tr, te = next(gss.split(X, y, groups))
    models = {
        "majority_class": DummyClassifier(strategy="most_frequent"),
        "logistic_regression": make_linear_baseline(),
        "gradient_boosting": make_model(),
    }
    comparison = {}
    fitted = {}
    for name, m in models.items():
        m.fit(X.iloc[tr], y[tr])
        fitted[name] = m
        comparison[name] = _metrics(y[te], m.predict(X.iloc[te]))
    main = fitted["gradient_boosting"]
    y_pred = main.predict(X.iloc[te])

    # 2) Cross-validated stability (group K-fold).
    cv_scores = []
    for f_tr, f_te in GroupKFold(n_splits=cv_folds).split(X, y, groups):
        m = make_model().fit(X.iloc[f_tr], y[f_tr])
        cv_scores.append(f1_score(y[f_te], m.predict(X.iloc[f_te]), average="macro"))

    # 3) Leakage demo: random split (siblings on both sides).
    r_tr, r_te = train_test_split(np.arange(len(y)), test_size=0.25, random_state=SEED, stratify=y)
    rnd = make_model().fit(X.iloc[r_tr], y[r_tr])
    random_split = _metrics(y[r_te], rnd.predict(X.iloc[r_te]))

    # 4) Same test set without Starlink.
    keep = ~starlink[te]
    no_starlink = _metrics(y[te][keep], y_pred[keep]) if keep.any() else None

    # 5) Temporal holdout: train on older catalog entries, test on newer.
    old = (entry < TEMPORAL_CUTOFF).to_numpy()
    temporal = None
    if old.sum() > 100 and (~old).sum() > 50 and len(set(y[old])) == len(CLASS_NAMES):
        tm = make_model().fit(X[old], y[old])
        temporal = _metrics(y[~old], tm.predict(X[~old])) | {"cutoff": TEMPORAL_CUTOFF.date().isoformat()}

    # 6) Which features matter (on held-out data).
    pi = permutation_importance(
        main, X.iloc[te], y[te], n_repeats=5, random_state=SEED, scoring="f1_macro", n_jobs=1
    )
    importances = sorted(
        (
            {"feature": f, "importance": round(float(m), 4), "std": round(float(s), 4)}
            for f, m, s in zip(FEATURES, pi.importances_mean, pi.importances_std, strict=True)
        ),
        key=lambda d: -d["importance"],
    )

    # Final model: refit on everything labelled.
    final = make_model().fit(X, y)

    # 7) Out-of-scope objects.
    on = sc[sc["ON_ORBIT"]].dropna(subset=["INCLINATION", "APOGEE", "PERIGEE", "PERIOD"])
    inactive = on[on["CATEGORY"] == "Inactive satellite"]
    unknown = on[on["CATEGORY"] == "Unknown"]
    inactive_dist = _distribution(final.predict(feature_frame(inactive))) if len(inactive) else {}
    unknown_examples: list[dict] = []
    unknown_dist: dict[str, int] = {}
    if len(unknown):
        proba = final.predict_proba(feature_frame(unknown))
        classes = list(final.classes_)
        best = proba.argmax(axis=1)
        unknown_dist = _distribution(np.array(classes)[best])
        order = np.argsort(-proba.max(axis=1))[:40]
        for k in order:
            row = unknown.iloc[k]
            unknown_examples.append(
                {
                    "norad_id": int(row["NORAD_CAT_ID"]),
                    "name": row["OBJECT_NAME"],
                    "predicted": classes[best[k]],
                    "confidence": round(float(proba[k].max()), 3),
                }
            )

    counts = pd.Series(y).value_counts()
    metrics = {
        "trained_at": datetime.now(UTC).isoformat(),
        "sklearn_version": sklearn.__version__,
        "features": FEATURES,
        "classes": CLASS_NAMES,
        "data": {
            "n_labelled": int(len(y)),
            "class_counts": {c: int(counts.get(c, 0)) for c in CLASS_NAMES},
            "n_launch_groups": int(len(set(groups))),
            "size_missing_rate": round(float(X["size_code"].isna().mean()), 4),
            "starlink_share_of_working": round(
                float(starlink[y == "working_satellite"].mean()) if (y == "working_satellite").any() else 0.0, 4
            ),
            "test_size": int(len(te)),
        },
        "model_comparison": comparison,
        "cross_validation": {
            "folds": cv_folds,
            "macro_f1_mean": round(float(np.mean(cv_scores)), 4),
            "macro_f1_std": round(float(np.std(cv_scores)), 4),
        },
        "random_split": random_split,
        "test_without_starlink": no_starlink,
        "temporal_holdout": temporal,
        "permutation_importance": importances,
        "inactive_satellites_predicted_as": inactive_dist,
        "unknown_objects_predicted_as": unknown_dist,
        "unknown_examples": unknown_examples,
    }
    log.info(
        "classifier: macro-F1 %.3f (group split) vs %.3f (random split); baseline %.3f",
        comparison["gradient_boosting"]["macro_f1"],
        random_split["macro_f1"],
        comparison["majority_class"]["macro_f1"],
    )
    return TrainResult(final, metrics)
