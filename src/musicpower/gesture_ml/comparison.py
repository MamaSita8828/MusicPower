"""Final S02 comparison using stored features and the accepted recognizers."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import numpy as np
from sklearn.metrics import confusion_matrix, f1_score

from musicpower.gesture.models import GestureLabel
from musicpower.gesture.recognizer import recognize_gesture
from .artifact import GestureMlArtifact, validate_artifact
from .dataset import discover_dataset, load_dataset_sample
from .models import GestureMlSample
from .recognizer import recognize_gesture_ml


LABELS = (
    GestureLabel.OPEN_PALM,
    GestureLabel.FIST,
    GestureLabel.VICTORY,
    GestureLabel.INDEX_UP,
    GestureLabel.UNKNOWN,
)


@dataclass(frozen=True)
class RecognizerMetrics:
    total: int
    correct: int
    accuracy: float
    macro_f1: float
    per_class_total: Mapping[GestureLabel, int]
    per_class_correct: Mapping[GestureLabel, int]
    per_class_accuracy: Mapping[GestureLabel, float]
    unknown_accuracy: float
    confusion_matrix: np.ndarray


@dataclass(frozen=True)
class GestureRecognizerComparison:
    rules: RecognizerMetrics
    ml: RecognizerMetrics


def _require_s02(sample: GestureMlSample, context: str) -> None:
    if sample.metadata.session_id != "S02":
        raise ValueError(
            f"final comparison requires S02; {context} has session "
            f"{sample.metadata.session_id!r}"
        )


def _metrics(truth: Sequence[int], predicted: Sequence[int]) -> RecognizerMetrics:
    matrix = confusion_matrix(truth, predicted, labels=[0, 1, 2, 3, 4])
    per_class_total = {label: int(matrix[row].sum()) for row, label in enumerate(LABELS)}
    per_class_correct = {label: int(matrix[row, row]) for row, label in enumerate(LABELS)}
    per_class_accuracy = {
        label: per_class_correct[label] / per_class_total[label] if per_class_total[label] else 0.0
        for label in LABELS
    }
    total = len(truth)
    correct = sum(per_class_correct.values())
    # An immutable bytes backing also prevents re-enabling writes on this array.
    frozen_matrix = np.frombuffer(matrix.tobytes(), dtype=matrix.dtype).reshape(5, 5)
    return RecognizerMetrics(
        total=total,
        correct=correct,
        accuracy=correct / total,
        macro_f1=float(f1_score(
            truth, predicted, labels=[0, 1, 2, 3, 4], average="macro", zero_division=0,
        )),
        per_class_total=MappingProxyType(per_class_total),
        per_class_correct=MappingProxyType(per_class_correct),
        per_class_accuracy=MappingProxyType(per_class_accuracy),
        unknown_accuracy=per_class_accuracy[GestureLabel.UNKNOWN],
        confusion_matrix=frozen_matrix,
    )


def compare_samples(
    samples: Iterable[GestureMlSample], artifact: GestureMlArtifact,
) -> GestureRecognizerComparison:
    """Compare explicit S02 samples; reject any development sample before prediction.

    Both backends receive each sample's original HandFeatures object. The artifact
    is validated without fitting, tuning, or writing it.
    """
    validate_artifact(artifact)
    samples = tuple(samples)
    if not samples:
        raise ValueError("no S02 samples to compare; collect final S02 records first")
    truth = []
    for sample in samples:
        _require_s02(sample, f"sample {sample.metadata.sample_id}")
        truth.append(LABELS.index(sample.metadata.label))

    rules_ids, ml_ids = [], []
    for sample in samples:
        features = sample.features
        rules_ids.append(LABELS.index(recognize_gesture(features).label))
        ml_ids.append(LABELS.index(recognize_gesture_ml(features, artifact).label))
    return GestureRecognizerComparison(_metrics(truth, rules_ids), _metrics(truth, ml_ids))


def compare_s02(data_dir: Path, artifact: GestureMlArtifact) -> GestureRecognizerComparison:
    """Load only P01/P02/P03 S02 records through the accepted dataset API.

    Invalid records fail with their metadata path and original decoder cause.
    Stored images are never decoded and stored features are never recomputed.
    """
    data_dir = Path(data_dir)
    paths = discover_dataset(data_dir, sessions=("S02",))
    if not paths:
        raise ValueError(f"no S02 records in {data_dir}; collect final S02 records first")
    samples = []
    for path in paths:
        try:
            sample = load_dataset_sample(path)
        except Exception as cause:
            # ZIP/NumPy decoders use several ordinary exception types. Retain
            # the metadata path and original cause; BaseException propagates.
            raise ValueError(f"failed to load S02 sample {path}: {cause}") from cause
        _require_s02(sample, str(path))
        samples.append(sample)
    return compare_samples(samples, artifact)
