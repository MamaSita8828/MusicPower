"""S01 development training CLI. Load only trusted local Gesture ML artifacts.

joblib uses pickle semantics; never load an arbitrary/untrusted model file.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import os
from pathlib import Path
import sys

from musicpower.gesture_ml.artifact import save_artifact
from musicpower.gesture_ml.training import train_gesture_ml


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Train the fixed Gesture ML pipeline using S01 development records.",
        epilog=(
            "Load only trusted local Gesture ML model artifacts. joblib uses pickle "
            "semantics; never load untrusted model files. MLP scores are not "
            "guaranteed to be calibrated probabilities."
        ),
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data/gesture_ml"))
    parser.add_argument("--output", type=Path, default=Path("models/gesture_mlp.joblib"))
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.output.suffix != ".joblib":
            raise ValueError(f"Artifact output must end in .joblib: {args.output}")
        if os.path.lexists(args.output):
            raise FileExistsError(f"Gesture ML artifact already exists: {args.output}")
        result = train_gesture_ml(args.data_dir)
        save_artifact(result.artifact, args.output)
    except (OSError, ValueError) as cause:
        print(f"Error: {cause}", file=sys.stderr)
        return 1
    summary = result.artifact.training_summary
    print(f"S01 known count: {summary['known_record_count']}")
    print(f"S01 UNKNOWN count: {summary['unknown_record_count']}")
    print(f"Train known count: {summary['train_known_count']}")
    print(f"Validation known count: {summary['validation_known_count']}")
    print(f"Selected threshold: {result.selected_unknown_threshold:.2f}")
    print(f"Validation accuracy: {result.validation_accuracy:.4f}")
    print(f"Validation macro-F1: {result.validation_macro_f1:.4f}")
    print(f"Artifact output: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
