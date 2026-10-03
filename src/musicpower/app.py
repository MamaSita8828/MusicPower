"""Runnable one-hand Vision Core pipeline. Importing creates no resources."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path
import sys
import time

import cv2

from .gesture import GestureStabilizer, recognize_gesture, unknown_prediction
from .gesture_ml import GestureMlArtifact, load_artifact, recognize_gesture_ml
from .vision.capture import CaptureController, CaptureState
from .vision.debug_view import render_debug_frame
from .vision.features import extract_features
from .vision.models import InvalidLandmarksError
from .vision.motion import MotionEstimator
from .vision.storage import save_sample
from .vision.tracker import HandTracker, LatestFrameCamera


_WINDOW_TITLE = "MusicPower Vision Core v0.1"


class _ApplicationError(RuntimeError):
    """An actionable startup or persistence failure at the CLI boundary."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="MusicPower Vision Core v0.1")
    parser.add_argument("--model", type=Path, default=Path("models/hand_landmarker.task"),
                        help="External MediaPipe Hand Landmarker .task bundle")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument("--label", default="OPEN_PALM", help="Explicit sample label")
    parser.add_argument("--data-dir", type=Path, default=Path("data/samples"),
                        help="Sample directory on a hard-link-capable local filesystem")
    parser.add_argument("--recognizer", choices=("rules", "ml"), default="rules",
                        help="Gesture decision backend (default: rules)")
    parser.add_argument("--gesture-model", type=Path, default=None,
                        help="Trusted local .joblib artifact; required for ml, ignored for rules")
    return parser


def _space_event(
    now_s: float, last_seen_s: float | None, quiet_s: float = 0.30,
) -> tuple[bool, float]:
    """Accept an intention after quiet time; every repeat advances last-seen."""
    intentional = last_seen_s is None or now_s - last_seen_s >= quiet_s
    return intentional, now_s


def _run(args: argparse.Namespace, ml_artifact: GestureMlArtifact | None = None) -> int:
    """Own camera/tracker resources and consume only the latest new frame."""
    with ExitStack() as resources:
        camera = LatestFrameCamera(args.camera)
        resources.callback(camera.close)
        # Same monotonic timebase as CameraFrame; overwritten by each new frame.
        current_timestamp = time.monotonic()
        try:
            camera.start()
        except (RuntimeError, OSError, cv2.error) as cause:
            raise _ApplicationError(f"Cannot start camera {args.camera}: {cause}") from cause
        try:
            tracker = HandTracker(args.model)
        except (RuntimeError, ValueError, OSError) as cause:
            raise _ApplicationError(
                f"Cannot load Hand Landmarker model {args.model}: {cause}"
            ) from cause
        resources.callback(tracker.close)
        motion_estimator = MotionEstimator()
        capture_controller = CaptureController()
        gesture_stabilizer = GestureStabilizer()
        last_sequence = -1
        last_processed_at = None
        last_space_event = None
        message = "Space: 0.5 s capture | Q/Esc: exit"

        while True:
            frame = camera.get_latest(after_sequence=last_sequence)
            if frame is not None and frame.sequence > last_sequence:
                last_sequence = frame.sequence
                current_timestamp = frame.timestamp_s
                try:
                    hand_frame = tracker.process_bgr(frame.bgr, frame.timestamp_s)
                except InvalidLandmarksError:
                    hand_frame = None
                    message = "Invalid hand landmarks"

                features = None
                previous_state = capture_controller.state
                if hand_frame is None:
                    motion_estimator.reset()
                    sample = capture_controller.update(None, frame.timestamp_s)
                    prediction = unknown_prediction()
                else:
                    motion = motion_estimator.update(hand_frame)
                    features = extract_features(hand_frame, motion)
                    sample = capture_controller.update(features, hand_frame.timestamp_s)
                    prediction = (recognize_gesture(features) if ml_artifact is None
                                  else recognize_gesture_ml(features, ml_artifact))

                # Hand loss uses UNKNOWN observations, preserving release dwell.
                gesture_update = gesture_stabilizer.update(prediction, frame.timestamp_s)

                if sample is not None:
                    try:
                        saved = save_sample(sample, args.data_dir)
                    except OSError as cause:
                        raise _ApplicationError(
                            f"Cannot save sample to {args.data_dir}: {cause}"
                        ) from cause
                    message = f"Saved: {saved.metadata_path.name}"
                    print(f"Saved sample: {saved.metadata_path}")
                elif (capture_controller.state is not previous_state
                      and capture_controller.state in (
                          CaptureState.REJECTED_UNSTABLE, CaptureState.REJECTED_NO_HAND,
                      )):
                    message = capture_controller.state.value

                processed_at = time.monotonic()
                dt = (0.0 if last_processed_at is None
                      else processed_at - last_processed_at)
                fps = 1.0 / dt if dt > 0 else 0.0
                last_processed_at = processed_at
                rendered = render_debug_frame(
                    frame.bgr, hand_frame, features, capture_controller.state,
                    args.label, fps, message, gesture_update, args.recognizer,
                )
                cv2.imshow(_WINDOW_TITLE, rendered)
            else:
                # No observation or replay when the camera has no newer sequence.
                time.sleep(0.01)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("Q"), ord("q"), 27):
                return 0
            if key == 32:
                intentional, last_space_event = _space_event(
                    time.monotonic(), last_space_event,
                )
                if intentional:
                    # Anchor the window to the currently displayed frame time.
                    capture_controller.request(args.label, current_timestamp)
                    message = "Capturing (0.5 s stability window)"


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if not args.model.is_file():
            raise _ApplicationError(
                f"Model must exist and be a regular .task file: {args.model}. "
                "Obtain the official MediaPipe Hand Landmarker bundle and pass --model PATH."
            )
        if not args.label.strip():
            raise _ApplicationError("--label must be a non-empty sample label")
        ml_artifact = None
        if args.recognizer == "ml":
            if args.gesture_model is None:
                raise _ApplicationError("--gesture-model PATH is required with --recognizer ml")
            try:
                ml_artifact = load_artifact(args.gesture_model)
            except (OSError, ValueError) as cause:
                raise _ApplicationError(
                    f"Cannot load Gesture ML model {args.gesture_model}: {cause}"
                ) from cause
        return _run(args, ml_artifact)
    except (_ApplicationError, cv2.error) as cause:
        print(f"MusicPower error: {cause}", file=sys.stderr)
        return 1
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    raise SystemExit(main())
