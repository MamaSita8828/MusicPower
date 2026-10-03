"""Validated Gesture ML artifacts. Load only trusted local model artifacts.

joblib deserialization uses pickle semantics and can execute code; this module
does not make untrusted model files safe.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import math
from numbers import Real
import os
from pathlib import Path
import tempfile

import joblib
import numpy as np
from sklearn.exceptions import NotFittedError
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.utils.validation import check_is_fitted

from .models import FEATURE_DIM, FEATURE_SCHEMA_VERSION, KNOWN_LABELS


ARTIFACT_SCHEMA_VERSION = 1
CLASS_IDS = (0, 1, 2, 3)


@dataclass(frozen=True)
class GestureMlArtifact:
    artifact_schema_version: int
    feature_schema_version: int
    feature_dim: int
    known_labels: tuple[str, ...]
    unknown_threshold: float
    scaler: StandardScaler
    classifier: MLPClassifier
    training_summary: Mapping[str, object]


def validate_artifact(artifact: GestureMlArtifact) -> None:
    """Reject incompatible or unfitted artifacts without repairing a model."""
    if not isinstance(artifact, GestureMlArtifact):
        raise ValueError("artifact must be a GestureMlArtifact")
    for name, expected in (
        ("artifact_schema_version", ARTIFACT_SCHEMA_VERSION),
        ("feature_schema_version", FEATURE_SCHEMA_VERSION),
        ("feature_dim", FEATURE_DIM),
    ):
        value = getattr(artifact, name)
        if type(value) is not int or value != expected:
            raise ValueError(f"{name} must be {expected}")
    if (type(artifact.known_labels) is not tuple
            or any(type(label) is not str for label in artifact.known_labels)
            or artifact.known_labels != tuple(label.value for label in KNOWN_LABELS)):
        raise ValueError("known_labels must contain the exact four labels in frozen order")
    threshold = artifact.unknown_threshold
    if (isinstance(threshold, bool) or not isinstance(threshold, Real)
            or not 0 <= threshold <= 1 or not math.isfinite(threshold)):
        raise ValueError("unknown_threshold must be finite and in [0, 1]")
    if not isinstance(artifact.scaler, StandardScaler):
        raise ValueError("scaler must be a StandardScaler")
    if not isinstance(artifact.classifier, MLPClassifier):
        raise ValueError("classifier must be an MLPClassifier")
    if not isinstance(artifact.training_summary, Mapping):
        raise ValueError("training_summary must be a mapping")
    for name, attributes in (
        ("scaler", ("mean_", "var_", "scale_", "n_features_in_")),
        ("classifier", ("coefs_", "intercepts_", "classes_", "n_features_in_")),
    ):
        estimator = getattr(artifact, name)
        try:
            check_is_fitted(estimator, attributes=attributes)
        except NotFittedError as cause:
            raise ValueError(f"{name} must be fitted") from cause
        if estimator.n_features_in_ != FEATURE_DIM:
            raise ValueError(f"{name} expected feature dimension must be {FEATURE_DIM}")
    for name in ("mean_", "var_", "scale_"):
        values = getattr(artifact.scaler, name)
        if values is not None and np.shape(values) != (FEATURE_DIM,):
            raise ValueError("scaler learned feature dimension must be 82")
    classes = np.asarray(artifact.classifier.classes_)
    if (classes.dtype.kind not in "iu" or classes.shape != (4,)
            or not np.array_equal(classes, np.array(CLASS_IDS))):
        raise ValueError("classifier classes must be integer IDs [0, 1, 2, 3]")
    weights = artifact.classifier.coefs_
    if (not weights or np.ndim(weights[0]) != 2
            or np.shape(weights[0])[0] != FEATURE_DIM):
        raise ValueError("classifier weight input dimension must be 82")
    if np.ndim(weights[-1]) != 2 or np.shape(weights[-1])[1] != len(CLASS_IDS):
        raise ValueError("classifier output dimension must be four known classes")


def _artifact_path(path: Path) -> Path:
    path = Path(path)
    if path.suffix != ".joblib":
        raise ValueError(f"Gesture ML artifact path must end in .joblib: {path}")
    return path


def save_artifact(artifact: GestureMlArtifact, path: Path) -> None:
    """Validate and publish a complete local artifact without overwrite.

    A temporary direct sibling is serialized before no-clobber publication.
    Filesystems without hard-link support fail explicitly. Cleanup is best
    effort and never masks the original exception. Success returns None.
    """
    validate_artifact(artifact)
    path = _artifact_path(path)
    if os.path.lexists(path):
        raise FileExistsError(f"Gesture ML artifact already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}-", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            try:
                joblib.dump(artifact, stream)
            except Exception as cause:
                raise ValueError(f"Could not serialize Gesture ML artifact {path}: {cause}") from cause
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def load_artifact(path: Path) -> GestureMlArtifact:
    """Load only trusted local Gesture ML model artifacts.

    joblib uses pickle semantics: never load an arbitrary/untrusted model file.
    """
    path = _artifact_path(path)
    if not path.exists():
        raise FileNotFoundError(f"Gesture ML artifact does not exist: {path}")
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Gesture ML artifact must be a regular .joblib file: {path}")
    try:
        loaded = joblib.load(path)
    except Exception as cause:
        raise ValueError(f"Could not load Gesture ML artifact {path}: {cause}") from cause
    try:
        validate_artifact(loaded)
    except ValueError as cause:
        raise ValueError(f"Invalid Gesture ML artifact {path}: {cause}") from cause
    return loaded
