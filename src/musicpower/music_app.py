"""Separate Air Instrument session; importing creates no external resources."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
import sys
import time

import cv2

from .music.hud import load_music_fonts, render_music_frame
from .music.models import HandMode, HandRoles
from .music.session import MusicSession, MusicSessionConfig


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


def _cleanup(session: MusicSession | None, primary: BaseException | None) -> None:
    errors = []

    def attempt(name, operation):
        try:
            return operation()
        except BaseException as cause:
            # Continue even when a safety command/close is interrupted. The
            # original session exception is raised after all owned resources.
            errors.append((name, cause))
            return None

    if session is not None:
        attempt("session.stop", session.stop)
    attempt("cv2.destroyAllWindows", cv2.destroyAllWindows)
    if errors:
        messages = [f"Cleanup {name} failed: {cause}" for name, cause in errors]
        if primary is not None:
            for message in messages:
                primary.add_note(message)
        else:
            raise _ApplicationError("; ".join(messages)) from errors[0][1]


def _run(args: argparse.Namespace) -> int:
    session = None
    primary = None
    try:
        _require_file(args.model, "Hand Landmarker model", ".task", "--model")
        _require_file(args.soundfont, "General MIDI SoundFont", ".sf2", "--soundfont")
        fonts = load_music_fonts()
        session = MusicSession(MusicSessionConfig(
            model_path=args.model,
            soundfont_path=args.soundfont,
            camera_index=args.camera,
            hand_mode=HandMode.TWO_HAND if args.hand_mode == "two" else HandMode.ONE_HAND,
            hand_roles=HandRoles.NORMAL if args.hand_roles == "normal" else HandRoles.SWAPPED,
        ))
        session.start()

        while True:
            update = session.process_latest()
            if update is not None:
                rendered = render_music_frame(update.frame_bgr, update.routed_hands, update.state, fonts)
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
        _cleanup(session, primary)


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
