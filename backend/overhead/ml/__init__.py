"""Object classifier: working satellite vs rocket body vs debris."""

from .features import CLASS_LABELS, CLASS_NAMES, FEATURES, feature_frame, features_from_inputs
from .predict import ObjectClassifier
from .train import TrainResult, train_and_evaluate

__all__ = [
    "CLASS_LABELS",
    "CLASS_NAMES",
    "FEATURES",
    "ObjectClassifier",
    "TrainResult",
    "feature_frame",
    "features_from_inputs",
    "train_and_evaluate",
]
