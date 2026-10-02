"""Command-line reporting for independent static v0.1 gesture samples."""

import argparse
from collections.abc import Sequence
from pathlib import Path
import sys

from musicpower.gesture.evaluation import (
    GROUND_TRUTH_LABELS,
    PREDICTION_LABELS,
    evaluate_directory,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Evaluate stored static gestures with the geometric recognizer."
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data/samples"),
        help="Directory of labeled v0.1 samples (default: data/samples)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = evaluate_directory(args.data_dir)
    except (OSError, ValueError) as cause:
        print(f"Error: {cause}", file=sys.stderr)
        return 1

    print(f"Total: {report.total}")
    print(f"Correct: {report.correct}")
    print(f"Accuracy: {report.accuracy:.4f}")
    print(f"Unknown predictions: {report.unknown_predictions}")
    print(f"Unknown rate: {report.unknown_rate:.4f}")
    print("Per-class accuracy:")
    for label in GROUND_TRUTH_LABELS:
        print(f"{label.value}: {report.per_class_accuracy[label]:.4f} "
              f"({report.per_class_correct[label]}/{report.per_class_total[label]})")
    print("Prediction columns: " + " ".join(label.value for label in PREDICTION_LABELS))
    print("Confusion matrix (rows: " + " ".join(label.value for label in GROUND_TRUTH_LABELS) + ")")
    for label, row in zip(GROUND_TRUTH_LABELS, report.confusion_matrix):
        print(f"{label.value}: " + " ".join(str(int(value)) for value in row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
