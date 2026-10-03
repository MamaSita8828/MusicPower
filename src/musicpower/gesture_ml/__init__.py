"""Gesture ML dataset contracts; no training or collection at import time."""

from .models import (
    DATASET_LABELS, DATASET_SCHEMA_VERSION, FEATURE_DIM, FEATURE_SCHEMA_VERSION,
    KNOWN_CONDITIONS, KNOWN_LABELS, PARTICIPANT_IDS, SESSION_IDS,
    UNKNOWN_CONDITIONS, GestureMlMetadata, GestureMlSample,
)
from .features import extract_ml_vector
from .dataset import discover_dataset, load_dataset_sample, save_dataset_sample

__all__ = [
    "DATASET_SCHEMA_VERSION", "FEATURE_SCHEMA_VERSION", "FEATURE_DIM",
    "PARTICIPANT_IDS", "SESSION_IDS", "KNOWN_LABELS", "DATASET_LABELS",
    "KNOWN_CONDITIONS", "UNKNOWN_CONDITIONS", "GestureMlMetadata", "GestureMlSample",
    "extract_ml_vector", "save_dataset_sample", "load_dataset_sample", "discover_dataset",
]
