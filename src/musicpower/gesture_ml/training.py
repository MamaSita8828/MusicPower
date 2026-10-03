"""Deterministic S01 development training; S02 is never a tuning input."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import math
from numbers import Real
from pathlib import Path

import numpy as np
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

from musicpower.gesture.models import GestureLabel
from .artifact import (
    ARTIFACT_SCHEMA_VERSION, CLASS_IDS, GestureMlArtifact, validate_artifact,
)
from .dataset import discover_dataset, load_dataset_sample
from .features import extract_ml_vector
from .models import FEATURE_DIM, FEATURE_SCHEMA_VERSION, KNOWN_LABELS, GestureMlSample


UNKNOWN_EVAL_ID = 4
UNKNOWN_THRESHOLD_CANDIDATES = (
    0.40, 0.45, 0.50, 0.55, 0.60, 0.65,
    0.70, 0.75, 0.80, 0.85, 0.90,
)


@dataclass(frozen=True)
class GestureMlTrainingResult:
    artifact: GestureMlArtifact
    validation_accuracy: float
    validation_macro_f1: float
    selected_unknown_threshold: float
    development_record_count: int


def load_development_samples(metadata_paths: Sequence[Path]) -> tuple[GestureMlSample, ...]:
    """Load explicit development paths, rejecting S02 before feature use."""
    samples = []
    seen = set()
    for supplied in metadata_paths:
        path = Path(supplied)
        if path.parent.name != "S01":
            raise ValueError(f"Development training requires S01 metadata paths: {path}")
        try:
            sample = load_dataset_sample(path)
        except Exception as cause:
            raise ValueError(f"Failed to load development sample {path}: {cause}") from cause
        if sample.metadata.session_id != "S01":
            raise ValueError(f"Development training requires S01 records: {path}")
        identity = (sample.metadata.participant_id, sample.metadata.session_id,
                    sample.metadata.sample_id)
        if identity in seen:
            raise ValueError(f"duplicate development record: {path}")
        seen.add(identity)
        samples.append(sample)
    return tuple(samples)


def apply_unknown_threshold(
    probabilities: np.ndarray, classes: np.ndarray, threshold: float,
) -> np.ndarray:
    """Map probability columns through class IDs; equality retains a known ID."""
    probabilities = np.asarray(probabilities)
    classes = np.asarray(classes)
    if (probabilities.ndim != 2 or probabilities.shape[1] != len(CLASS_IDS)
            or not np.isfinite(probabilities).all()
            or np.any(probabilities < 0) or np.any(probabilities > 1)):
        raise ValueError("probabilities must be a finite N x 4 matrix in [0, 1]")
    if (classes.shape != (4,) or classes.dtype.kind not in "iu"
            or not np.array_equal(np.sort(classes), np.array(CLASS_IDS))):
        raise ValueError("classes must map four columns to integer IDs 0, 1, 2, 3")
    if (isinstance(threshold, bool) or not isinstance(threshold, Real)
            or not 0 <= threshold <= 1 or not math.isfinite(threshold)):
        raise ValueError("threshold must be finite and in [0, 1]")
    columns = np.argmax(probabilities, axis=1)
    # Match the Python float score exposed by the recognizer; do not round the
    # threshold down to float32 through NumPy scalar promotion.
    best_scores = probabilities[np.arange(len(probabilities)), columns].astype(np.float64)
    return np.where(best_scores < threshold, UNKNOWN_EVAL_ID, classes[columns]).astype(np.int64)


def select_unknown_threshold(
    y_true: np.ndarray, probabilities: np.ndarray, classes: np.ndarray,
) -> tuple[float, float, float]:
    """Return threshold, development accuracy and five-label macro-F1."""
    y_true = np.asarray(y_true)
    if (y_true.ndim != 1 or not len(y_true) or y_true.dtype.kind not in "iu"
            or np.any(y_true < 0) or np.any(y_true > UNKNOWN_EVAL_ID)):
        raise ValueError("validation labels must be a non-empty integer vector of IDs 0..4")
    if len(y_true) != len(probabilities):
        raise ValueError("validation labels and probabilities must have matching row counts")
    best_threshold, best_accuracy, best_f1 = UNKNOWN_THRESHOLD_CANDIDATES[0], 0.0, -1.0
    for threshold in UNKNOWN_THRESHOLD_CANDIDATES:
        predicted = apply_unknown_threshold(probabilities, classes, threshold)
        macro_f1 = float(f1_score(y_true, predicted, labels=[0, 1, 2, 3, 4],
                                  average="macro", zero_division=0))
        if macro_f1 > best_f1:
            best_threshold = threshold
            best_f1 = macro_f1
            best_accuracy = float(accuracy_score(y_true, predicted))
    return best_threshold, best_accuracy, best_f1


def train_gesture_ml(data_dir: Path) -> GestureMlTrainingResult:
    """Fit known S01 training records and select rejection on S01 validation.

    The result is not saved automatically. Validation scores are development
    metrics, not final S02 results or calibrated real-world probabilities.
    """
    data_dir = Path(data_dir)
    paths = discover_dataset(data_dir, sessions=("S01",))
    if not paths:
        raise ValueError(f"No S01 development records found: {data_dir}")
    samples = load_development_samples(paths)
    known = [sample for sample in samples if sample.metadata.label in KNOWN_LABELS]
    unknown = [sample for sample in samples if sample.metadata.label is GestureLabel.UNKNOWN]
    class_counts = {
        label.value: sum(sample.metadata.label is label for sample in known)
        for label in KNOWN_LABELS
    }
    missing = [label for label, count in class_counts.items() if count == 0]
    if missing:
        raise ValueError(f"S01 development data is missing known classes {missing}; collect each class")
    if not unknown:
        raise ValueError("No S01 UNKNOWN records; collect UNKNOWN examples for threshold validation")
    x_known = np.stack([extract_ml_vector(sample.features) for sample in known])
    y_known = np.array([KNOWN_LABELS.index(sample.metadata.label) for sample in known], dtype=np.int64)
    x_unknown = np.stack([extract_ml_vector(sample.features) for sample in unknown])
    try:
        x_train, x_validation, y_train, y_validation = train_test_split(
            x_known, y_known, test_size=0.20, stratify=y_known, random_state=42,
        )
    except ValueError as cause:
        raise ValueError(
            f"S01 known data is insufficient for a stratified 80/20 split; "
            f"collect more examples of every known class (counts {class_counts}): {cause}"
        ) from cause
    if (set(y_train) != set(CLASS_IDS) or set(y_validation) != set(CLASS_IDS)):
        raise ValueError(
            "S01 stratified 80/20 split must represent every known class in both "
            f"train and validation; collect more examples (counts {class_counts})"
        )
    scaler = StandardScaler()
    scaler.fit(x_train)
    classifier = MLPClassifier(
        hidden_layer_sizes=(64, 32), activation="relu", solver="adam",
        random_state=42, max_iter=500,
    )
    classifier.fit(scaler.transform(x_train), y_train)
    if not np.array_equal(classifier.classes_, np.array(CLASS_IDS)):
        raise ValueError("Fitted classifier classes must be integer IDs [0, 1, 2, 3]")
    validation_x = np.vstack((scaler.transform(x_validation), scaler.transform(x_unknown)))
    validation_y = np.concatenate((y_validation, np.full(len(unknown), UNKNOWN_EVAL_ID, dtype=np.int64)))
    probabilities = classifier.predict_proba(validation_x)
    threshold, accuracy, macro_f1 = select_unknown_threshold(validation_y, probabilities, classifier.classes_)
    summary = {
        "development_record_count": len(samples), "known_record_count": len(known),
        "unknown_record_count": len(unknown), "train_known_count": len(x_train),
        "validation_known_count": len(x_validation),
        "selected_unknown_threshold": threshold,
        "validation_accuracy": accuracy, "validation_macro_f1": macro_f1,
        "known_class_counts": class_counts, "random_state": 42,
    }
    artifact = GestureMlArtifact(
        artifact_schema_version=ARTIFACT_SCHEMA_VERSION,
        feature_schema_version=FEATURE_SCHEMA_VERSION, feature_dim=FEATURE_DIM,
        known_labels=tuple(label.value for label in KNOWN_LABELS),
        unknown_threshold=threshold, scaler=scaler, classifier=classifier,
        training_summary=summary,
    )
    validate_artifact(artifact)
    return GestureMlTrainingResult(artifact, accuracy, macro_f1, threshold, len(samples))
