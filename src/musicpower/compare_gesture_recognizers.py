"""Offline final S02 comparison with a trusted local Gesture ML artifact."""

import argparse
from pathlib import Path
from collections.abc import Sequence
import sys

from musicpower.gesture_ml.artifact import load_artifact
from musicpower.gesture_ml.comparison import LABELS, compare_s02


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare frozen Rules and ML on the same final S02 stored features.",
        epilog=(
            "Load only trusted local Gesture ML .joblib artifacts. joblib uses pickle "
            "deserialization, which can execute code; untrusted model files are unsafe."
        ),
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data/gesture_ml"),
                        help="private dataset root (default: data/gesture_ml)")
    parser.add_argument("--session", choices=("S02",), default="S02",
                        help="final test session (only S02)")
    parser.add_argument("--gesture-model", type=Path, default=Path("models/gesture_mlp.joblib"),
                        help="trusted local Gesture ML .joblib artifact")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exit_request:
        return int(exit_request.code)
    try:
        artifact = load_artifact(args.gesture_model)
        report = compare_s02(args.data_dir, artifact)
    except (OSError, ValueError) as cause:
        print(f"comparison failed: {cause}", file=sys.stderr)
        return 1

    print("Method      Accuracy    Macro-F1    UNKNOWN accuracy")
    for method, metrics in (("Rules", report.rules), ("ML", report.ml)):
        print(f"{method:<12}{metrics.accuracy:.4f}      {metrics.macro_f1:.4f}      "
              f"{metrics.unknown_accuracy:.4f}")
    print("\nLabels:")
    print(" ".join(label.value for label in LABELS))
    for method, metrics in (("Rules", report.rules), ("ML", report.ml)):
        print(f"\n{method} confusion matrix:")
        for row in metrics.confusion_matrix:
            print(" ".join(str(int(value)) for value in row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
