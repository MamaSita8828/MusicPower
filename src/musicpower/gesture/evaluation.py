"""Deterministic static evaluation through accepted v0.1 sample storage."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import numpy as np

from musicpower.gesture.models import GestureLabel, GestureRecognizerConfig
from musicpower.gesture.recognizer import recognize_gesture
from musicpower.vision.storage import load_sample


GROUND_TRUTH_LABELS = (
    GestureLabel.OPEN_PALM,
    GestureLabel.FIST,
    GestureLabel.VICTORY,
    GestureLabel.INDEX_UP,
)
PREDICTION_LABELS = (*GROUND_TRUTH_LABELS, GestureLabel.UNKNOWN)


class EvaluationError(ValueError):
    """A stored sample cannot be evaluated; the message identifies its path."""


@dataclass(frozen=True)
class EvaluationReport:
    total: int
    correct: int
    accuracy: float
    unknown_predictions: int
    unknown_rate: float
    per_class_total: Mapping[GestureLabel, int]
    per_class_correct: Mapping[GestureLabel, int]
    per_class_accuracy: Mapping[GestureLabel, float]
    confusion_matrix: np.ndarray


def evaluate_samples(
    metadata_paths: Sequence[Path],
    config: GestureRecognizerConfig = GestureRecognizerConfig(),
) -> EvaluationReport:
    """Evaluate independent samples in supplied order; failures retain causes.

    Only exact known label strings are ground truth. UNKNOWN is an output column,
    never a ground-truth row. No temporal stabilization or calibration is applied.
    """
    matrix = np.zeros((4, 5), dtype=np.int64)
    ground_truth = {label.value: label for label in GROUND_TRUTH_LABELS}
    for metadata_path in metadata_paths:
        path = Path(metadata_path)
        try:
            sample = load_sample(path)
        except Exception as cause:
            # Decoder-specific ordinary failures still need metadata context.
            # Keep the original cause; cancellation via BaseException propagates.
            raise EvaluationError(f"failed to evaluate sample {path}: {cause}") from cause
        label = ground_truth.get(sample.label)
        if label is None:
            raise EvaluationError(
                f"unsupported ground-truth label {sample.label!r} in sample {path}"
            )
        prediction = recognize_gesture(sample.features, config)
        matrix[GROUND_TRUTH_LABELS.index(label), PREDICTION_LABELS.index(prediction.label)] += 1

    per_class_total = {
        label: int(matrix[row].sum()) for row, label in enumerate(GROUND_TRUTH_LABELS)
    }
    per_class_correct = {
        label: int(matrix[row, row]) for row, label in enumerate(GROUND_TRUTH_LABELS)
    }
    per_class_accuracy = {
        label: per_class_correct[label] / per_class_total[label] if per_class_total[label] else 0.0
        for label in GROUND_TRUTH_LABELS
    }
    total = sum(per_class_total.values())
    correct = sum(per_class_correct.values())
    unknown_predictions = int(matrix[:, 4].sum())
    matrix.setflags(write=False)
    return EvaluationReport(
        total=total,
        correct=correct,
        accuracy=correct / total if total else 0.0,
        unknown_predictions=unknown_predictions,
        unknown_rate=unknown_predictions / total if total else 0.0,
        per_class_total=MappingProxyType(per_class_total),
        per_class_correct=MappingProxyType(per_class_correct),
        per_class_accuracy=MappingProxyType(per_class_accuracy),
        confusion_matrix=matrix,
    )


def evaluate_directory(
    data_dir: Path,
    config: GestureRecognizerConfig = GestureRecognizerConfig(),
) -> EvaluationReport:
    """Evaluate direct-child JSON files sorted by filename; an empty set succeeds."""
    data_dir = Path(data_dir)
    if not data_dir.exists():
        raise FileNotFoundError(f"evaluation directory does not exist: {data_dir}")
    if not data_dir.is_dir():
        raise ValueError(f"evaluation path must be a directory: {data_dir}")
    paths = sorted(
        (path for path in data_dir.iterdir() if path.match("*.json") and path.is_file()),
        key=lambda path: path.name,
    )
    return evaluate_samples(paths, config)
