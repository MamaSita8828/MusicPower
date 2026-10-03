"""Dataset and ML contracts; no collection, fitting or model load at import."""

from .models import (
    DATASET_LABELS, DATASET_SCHEMA_VERSION, FEATURE_DIM, FEATURE_SCHEMA_VERSION,
    KNOWN_CONDITIONS, KNOWN_LABELS, PARTICIPANT_IDS, SESSION_IDS,
    UNKNOWN_CONDITIONS, GestureMlMetadata, GestureMlSample,
)
from .features import extract_ml_vector
from .dataset import discover_dataset, load_dataset_sample, save_dataset_sample
from .artifact import (
    ARTIFACT_SCHEMA_VERSION, CLASS_IDS, GestureMlArtifact,
    validate_artifact, save_artifact, load_artifact,
)
from .training import (
    UNKNOWN_EVAL_ID, UNKNOWN_THRESHOLD_CANDIDATES,
    GestureMlTrainingResult, train_gesture_ml,
)
from .recognizer import recognize_gesture_ml

__all__ = [
    "DATASET_SCHEMA_VERSION", "FEATURE_SCHEMA_VERSION", "FEATURE_DIM",
    "PARTICIPANT_IDS", "SESSION_IDS", "KNOWN_LABELS", "DATASET_LABELS",
    "KNOWN_CONDITIONS", "UNKNOWN_CONDITIONS", "GestureMlMetadata", "GestureMlSample",
    "extract_ml_vector", "save_dataset_sample", "load_dataset_sample", "discover_dataset",
    "ARTIFACT_SCHEMA_VERSION", "CLASS_IDS", "UNKNOWN_EVAL_ID",
    "UNKNOWN_THRESHOLD_CANDIDATES", "GestureMlArtifact", "GestureMlTrainingResult",
    "validate_artifact", "save_artifact", "load_artifact", "train_gesture_ml",
    "recognize_gesture_ml",
]
