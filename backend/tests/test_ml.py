import numpy as np
import pytest

from overhead.ml import CLASS_NAMES, ObjectClassifier, features_from_inputs, train_and_evaluate
from overhead.ml.features import feature_frame, labelled_objects


@pytest.fixture(scope="module")
def trained(satcat_df):
    return train_and_evaluate(satcat_df, cv_folds=3)


def test_features_exclude_identity_columns(satcat_df):
    X = feature_frame(labelled_objects(satcat_df))
    banned = {"OBJECT_NAME", "NORAD_CAT_ID", "OWNER", "LAUNCH_DATE", "OBJECT_ID"}
    assert not banned & set(X.columns)
    assert X.shape[1] == 7


def test_inactive_and_unknown_are_not_training_labels(satcat_df):
    cats = set(labelled_objects(satcat_df)["CATEGORY"])
    assert cats <= {"Working satellite", "Rocket body", "Debris"}


def test_report_has_honest_sections(trained):
    m = trained.metrics
    for key in (
        "model_comparison",
        "cross_validation",
        "random_split",
        "test_without_starlink",
        "permutation_importance",
        "inactive_satellites_predicted_as",
        "data",
    ):
        assert key in m
    gb = m["model_comparison"]["gradient_boosting"]
    base = m["model_comparison"]["majority_class"]
    assert gb["macro_f1"] > base["macro_f1"]
    cm = np.array(gb["confusion_matrix"]["counts"])
    assert cm.sum() == m["data"]["test_size"]


def test_model_round_trip_and_probabilities(trained):
    clf = ObjectClassifier.from_bytes(trained.model_bytes(), trained.metrics, "test")
    out = clf.predict_inputs(51.64, 422, 413, "large")
    assert out["predicted"] in CLASS_NAMES
    assert sum(out["probabilities"].values()) == pytest.approx(1.0, abs=1e-3)
    # unknown size is allowed (model handles missing values)
    assert clf.predict_inputs(98.6, 900, 800, None)["predicted"] in CLASS_NAMES


def test_feature_derivation_from_inputs():
    row = features_from_inputs(0.05, 35800, 35770, "large").iloc[0]
    assert row["period_min"] == pytest.approx(1436, abs=3)
    assert row["eccentricity"] < 0.001
