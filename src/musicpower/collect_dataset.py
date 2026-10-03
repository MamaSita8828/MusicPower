"""Guided local dataset collection; importing creates no runtime resources.

Each run appends records and starts block counts at zero. Condition names are
protocol prompts, not measured distances or angles. ENTER starts each block;
stable windows are saved automatically without Space.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path
import sys
import tempfile

import cv2
import numpy as np

from .gesture_ml.collector import (
    CollectorConfig, CollectorController, CollectorState, default_collection_plan,
)
from .gesture_ml.dataset import save_dataset_sample
from .gesture_ml.models import PARTICIPANT_IDS, SESSION_IDS
from .vision.features import extract_features
from .vision.models import InvalidLandmarksError
from .vision.motion import MotionEstimator
from .vision.tracker import HandTracker, LatestFrameCamera


_WINDOW_TITLE = "MusicPower Guided Dataset Collector"
_CONDITION_INSTRUCTIONS = {
    "NEAR_FRONT": "Move closer and face the camera",
    "MID_FRONT": "Use a comfortable middle position, facing the camera",
    "FAR_FRONT": "Move farther away while facing the camera",
    "MID_LEFT": "Turn the hand slightly to the left",
    "MID_RIGHT": "Turn the hand slightly to the right",
    "THREE_FINGERS": "Show three fingers",
    "MIDDLE_ONLY": "Show only the middle finger",
    "OTHER_UNSUPPORTED": "Show another unsupported hand pose",
}


class _CollectorError(RuntimeError):
    """An actionable startup or dataset persistence failure."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="MusicPower guided automatic dataset collector")
    parser.add_argument("--participant", required=True, choices=PARTICIPANT_IDS)
    parser.add_argument("--session", required=True, choices=SESSION_IDS)
    parser.add_argument("--data-dir", type=Path, default=Path("data/gesture_ml"),
                        help="Private local dataset directory; append without resuming counts")
    parser.add_argument("--model", type=Path, default=Path("models/hand_landmarker.task"),
                        help="External MediaPipe Hand Landmarker .task file")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    return parser


def _preflight(args: argparse.Namespace) -> None:
    if not args.model.is_file() or args.model.suffix != ".task":
        raise _CollectorError(f"Model must exist and be a regular .task file: {args.model}")
    try:
        args.data_dir.mkdir(parents=True, exist_ok=True)
        # A real temporary write checks usability on Windows too. It leaves no
        # dataset record and is closed/deleted before any camera is constructed.
        with tempfile.TemporaryFile(dir=args.data_dir):
            pass
    except OSError as cause:
        raise _CollectorError(f"Cannot use data directory {args.data_dir}: {cause}") from cause


def _render_overlay(
    bgr: np.ndarray, args: argparse.Namespace, control: CollectorController,
) -> np.ndarray:
    image = bgr.copy()
    block = control.current_block
    state = control.state
    status = {
        CollectorState.IDLE_BLOCK: "Paused",
        CollectorState.COLLECTING_WINDOW: "Collecting",
        CollectorState.COOLDOWN: "Stable / Cooldown",
        CollectorState.REJECTED_NO_HAND: "Rejected: insufficient hand observations",
        CollectorState.REJECTED_UNSTABLE: "Rejected: unstable hand",
        CollectorState.SESSION_COMPLETE: "Session complete",
    }[state]
    lines = [f"Participant: {args.participant} | Session: {args.session}"]
    if block is not None:
        lines += [f"Gesture: {block.label.value}", f"Condition: {block.condition}",
                  f"Target: {block.target_count} | Accepted: {control.accepted_count} / {block.target_count}"]
    lines += [f"Status: {status}", f"Total progress: {control.total_accepted} / {control.total_target}"]
    if block is not None:
        lines.append(_CONDITION_INSTRUCTIONS[block.condition])
        if state is CollectorState.IDLE_BLOCK:
            lines.append("Press ENTER when ready")
    lines.append("Q/q/Esc: exit")
    for row, text in enumerate(lines):
        origin = (8, 20 + row * 22)
        cv2.putText(image, text, origin, cv2.FONT_HERSHEY_SIMPLEX, 0.48,
                    (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(image, text, origin, cv2.FONT_HERSHEY_SIMPLEX, 0.48,
                    (255, 255, 255), 1, cv2.LINE_AA)
    return image


def _run(args: argparse.Namespace, control: CollectorController) -> int:
    with ExitStack() as resources:
        camera = LatestFrameCamera(args.camera)
        resources.callback(camera.close)
        try:
            camera.start()
        except (RuntimeError, OSError, cv2.error) as cause:
            raise _CollectorError(f"Cannot start camera {args.camera}: {cause}") from cause
        try:
            tracker = HandTracker(args.model)
        except (RuntimeError, ValueError, OSError) as cause:
            raise _CollectorError(f"Cannot load Hand Landmarker {args.model}: {cause}") from cause
        resources.callback(tracker.close)
        motion_estimator = MotionEstimator()
        last_sequence = -1
        displayed = np.zeros((480, 640, 3), np.uint8)
        while True:
            frame = camera.get_latest(after_sequence=last_sequence)
            if frame is not None and frame.sequence > last_sequence:
                last_sequence = frame.sequence
                displayed = frame.bgr
                hand_frame, features = None, None
                try:
                    hand_frame = tracker.process_bgr(frame.bgr, frame.timestamp_s)
                    if hand_frame is not None:
                        features = extract_features(hand_frame, motion_estimator.update(hand_frame))
                except InvalidLandmarksError:
                    hand_frame, features = None, None
                if hand_frame is None:
                    motion_estimator.reset()
                sample = control.update(frame, hand_frame, features)
                if sample is not None:
                    selected = sample.observation
                    try:
                        saved = save_dataset_sample(
                            root=args.data_dir,
                            participant_id=args.participant,
                            session_id=args.session,
                            label=sample.block.label,
                            condition=sample.block.condition,
                            capture_timestamp_s=sample.capture_timestamp_s,
                            hand_frame=selected.hand_frame,
                            features=selected.features,
                            stability=sample.stability,
                            bgr=selected.bgr,
                        )
                    except OSError as cause:
                        raise _CollectorError(f"Cannot save dataset sample to {args.data_dir}: {cause}") from cause
                    print(f"Saved dataset sample: {saved}")
            # Polling without a new sequence only redraws UI and handles keys.
            # It never contributes an observation or changes timestamp history.
            cv2.imshow(_WINDOW_TITLE, _render_overlay(displayed, args, control))
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                return 0
            if key in (10, 13):
                control.start_block()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        control = CollectorController(default_collection_plan(), CollectorConfig())
        _preflight(args)
        return _run(args, control)
    except (_CollectorError, cv2.error) as cause:
        print(f"MusicPower collector error: {cause}", file=sys.stderr)
        return 1
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    raise SystemExit(main())
