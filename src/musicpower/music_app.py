"""Separate Air Instrument session; importing creates no external resources."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
import sys
import time

import cv2

from .gesture import GestureStabilizer, recognize_gesture, unknown_prediction
from .music.audio import FluidSynthAudioEngine, execute_music_commands
from .music.controller import AirInstrumentController
from .music.hand_control import HandRoleRouter
from .music.hud import load_music_fonts, render_music_frame
from .music.models import HandMode, HandRoles, MusicControllerConfig
from .vision.features import extract_features
from .vision.models import InvalidLandmarksError
from .vision.motion import MotionEstimator
from .vision.tracker import LatestFrameCamera
from .vision.two_hand_tracker import TwoHandTracker


_WINDOW_TITLE = "MusicPower Air Instrument v0.4"


class _ApplicationError(RuntimeError):
    """An actionable startup or cleanup failure at the CLI boundary."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="MusicPower Air Instrument v0.4")
    parser.add_argument("--model", type=Path, default=Path("models/hand_landmarker.task"),
                        help="External MediaPipe Hand Landmarker .task bundle")
    parser.add_argument("--soundfont", type=Path, default=Path("soundfonts/default.sf2"),
                        help="External General MIDI .sf2 SoundFont")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument("--hand-mode", choices=("two", "one"), default="two")
    parser.add_argument("--hand-roles", choices=("normal", "swapped"), default="normal")
    return parser


def _require_file(path: Path, name: str, suffix: str, option: str) -> None:
    if not path.is_file() or path.suffix.lower() != suffix:
        raise _ApplicationError(
            f"{name} must exist and be a regular {suffix} file: {path}. "
            f"Provide the external file with {option} PATH; files are not downloaded automatically."
        )


def _cleanup(controller, audio, tracker, camera, primary: BaseException | None) -> None:
    errors = []

    def attempt(name, operation):
        try:
            return operation()
        except BaseException as cause:
            # Continue even when a safety command/close is interrupted. The
            # original session exception is raised after all owned resources.
            errors.append((name, cause))
            return None

    if controller is not None:
        update = attempt("controller.shutdown", controller.shutdown)
        if update is not None:
            attempt("shutdown MIDI commands", lambda: execute_music_commands(audio, update.commands))
    for name, resource in (("audio.close", audio), ("tracker.close", tracker), ("camera.close", camera)):
        if resource is not None:
            attempt(name, resource.close)
    attempt("cv2.destroyAllWindows", cv2.destroyAllWindows)
    if errors:
        messages = [f"Cleanup {name} failed: {cause}" for name, cause in errors]
        if primary is not None:
            for message in messages:
                primary.add_note(message)
        else:
            raise _ApplicationError("; ".join(messages)) from errors[0][1]


def _run(args: argparse.Namespace) -> int:
    audio = tracker = camera = controller = None
    primary = None
    try:
        _require_file(args.model, "Hand Landmarker model", ".task", "--model")
        _require_file(args.soundfont, "General MIDI SoundFont", ".sf2", "--soundfont")
        fonts = load_music_fonts()
        try:
            audio = FluidSynthAudioEngine()
            audio.start(args.soundfont)
        except Exception as cause:
            raise _ApplicationError(f"Cannot start FluidSynth with {args.soundfont}: {cause}") from cause
        try:
            tracker = TwoHandTracker(args.model)
        except Exception as cause:
            raise _ApplicationError(f"Cannot load Hand Landmarker model {args.model}: {cause}") from cause

        config = MusicControllerConfig(
            hand_mode=HandMode.TWO_HAND if args.hand_mode == "two" else HandMode.ONE_HAND,
            hand_roles=HandRoles.NORMAL if args.hand_roles == "normal" else HandRoles.SWAPPED,
        )
        router = HandRoleRouter()
        motion_estimator = MotionEstimator()
        gesture_stabilizer = GestureStabilizer()
        controller = AirInstrumentController(config)
        bootstrap = controller.bootstrap()
        execute_music_commands(audio, bootstrap.commands)
        try:
            camera = LatestFrameCamera(args.camera)
            camera.start()
        except Exception as cause:
            raise _ApplicationError(f"Cannot start camera {args.camera}: {cause}") from cause

        last_sequence = -1
        while True:
            frame = camera.get_latest(after_sequence=last_sequence)
            if frame is not None and frame.sequence > last_sequence:
                last_sequence = frame.sequence
                try:
                    hands = tracker.process_bgr(frame.bgr, frame.timestamp_s)
                except InvalidLandmarksError:
                    hands = ()
                routed = router.route(hands, config.hand_mode, config.hand_roles)
                if routed.play is None:
                    motion_estimator.reset()
                    prediction = unknown_prediction()
                else:
                    motion = motion_estimator.update(routed.play)
                    features = extract_features(routed.play, motion)
                    prediction = recognize_gesture(features)
                gesture_update = gesture_stabilizer.update(prediction, frame.timestamp_s)
                music_update = controller.update(timestamp_s=frame.timestamp_s, hands=routed,
                                                 gesture=gesture_update)
                execute_music_commands(audio, music_update.commands)
                rendered = render_music_frame(frame.bgr, routed, music_update.state, fonts)
                cv2.imshow(_WINDOW_TITLE, rendered)
            else:
                time.sleep(0.01)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                return 0
    except BaseException as cause:
        primary = cause
        raise
    finally:
        _cleanup(controller, audio, tracker, camera, primary)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except Exception as cause:
        print(f"MusicPower error: {cause}", file=sys.stderr)
        for note in getattr(cause, "__notes__", ()):
            print(note, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
