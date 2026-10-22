"""One terminal musical runtime; presentation shells own fonts and windows."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from numbers import Integral
from pathlib import Path
import time
from typing import TYPE_CHECKING

import numpy as np

from musicpower.gesture import GestureStabilizer, recognize_gesture, unknown_prediction
from musicpower.vision.features import extract_features
from musicpower.vision.models import InvalidLandmarksError
from musicpower.vision.motion import MotionEstimator
from musicpower.vision.tracker import LatestFrameCamera
from musicpower.vision.two_hand_tracker import TwoHandTracker

from .audio import FluidSynthAudioEngine, execute_music_commands
from .controller import AirInstrumentController
from .hand_control import HandRoleRouter
if TYPE_CHECKING:
    from musicpower.config.models import ProfileConfig
from .models import (
    HandMode, HandRoles, InstrumentId, MusicControllerConfig, MusicState, RoutedHands,
)


class MusicSessionError(RuntimeError):
    """Actionable MusicSession startup/cleanup error."""


@dataclass(frozen=True)
class MusicSessionConfig:
    model_path: Path
    soundfont_path: Path
    camera_index: int = 0
    hand_mode: HandMode = HandMode.TWO_HAND
    hand_roles: HandRoles = HandRoles.NORMAL
    initial_instrument: InstrumentId = InstrumentId.PIANO
    profile: ProfileConfig | None = None

    def __post_init__(self) -> None:
        if (isinstance(self.camera_index, bool) or not isinstance(self.camera_index, Integral)
                or self.camera_index < 0):
            raise ValueError("camera_index must be a non-negative integer, not bool")
        for name, enum in (("hand_mode", HandMode), ("hand_roles", HandRoles),
                           ("initial_instrument", InstrumentId)):
            if not isinstance(getattr(self, name), enum):
                raise ValueError(f"{name} must be {enum.__name__}")
        if self.profile is not None:
            from musicpower.config.models import ProfileConfig
            if type(self.profile) is not ProfileConfig:
                raise ValueError("profile must be ProfileConfig or None")
        object.__setattr__(self, "model_path", Path(self.model_path))
        object.__setattr__(self, "soundfont_path", Path(self.soundfont_path))


class SessionLifecycle(str, Enum):
    NEW = "NEW"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"


@dataclass(frozen=True)
class MusicSessionUpdate:
    """Authoritative hands/state and an independently owned, undrawn BGR frame."""

    frame_bgr: np.ndarray
    routed_hands: RoutedHands
    state: object


def _require_file(path: Path, name: str, suffix: str) -> None:
    try:
        valid = path.is_file() and path.suffix.lower() == suffix
    except OSError as cause:
        raise MusicSessionError(f"Cannot inspect {name} {path}: {cause}") from cause
    if not valid:
        raise MusicSessionError(
            f"{name} must exist and be a regular {suffix} file: {path}. "
            "Provide the external file; files are not downloaded automatically."
        )


class MusicSession:
    """A sequential runtime: construct freely, start once, then stop terminally.

    RUNNING processing errors propagate unchanged. The caller owns stopping
    after an error and preserving that error if stop also reports a failure.
    """

    def __init__(self, config: MusicSessionConfig) -> None:
        self._config = config
        self._lifecycle = SessionLifecycle.NEW
        self._audio = self._tracker = self._camera = self._controller = None
        self._router = self._motion = self._stabilizer = self._scheduler = None
        self._last_sequence = -1

    @property
    def lifecycle(self) -> SessionLifecycle:
        return self._lifecycle

    def start(self) -> MusicState:
        if self._lifecycle is not SessionLifecycle.NEW:
            raise RuntimeError("MusicSession.start() requires NEW lifecycle")
        self._lifecycle = SessionLifecycle.STARTING
        config = self._config
        try:
            _require_file(config.model_path, "Hand Landmarker model", ".task")
            _require_file(config.soundfont_path, "General MIDI SoundFont", ".sf2")
            try:
                self._audio = FluidSynthAudioEngine()
                self._audio.start(config.soundfont_path)
            except Exception as cause:
                raise MusicSessionError(
                    f"Cannot start FluidSynth with {config.soundfont_path}: {cause}"
                ) from cause
            try:
                self._tracker = TwoHandTracker(config.model_path)
            except Exception as cause:
                raise MusicSessionError(
                    f"Cannot load Hand Landmarker model {config.model_path}: {cause}"
                ) from cause

            self._router = HandRoleRouter()
            self._motion = MotionEstimator()
            self._stabilizer = GestureStabilizer()
            from musicpower.config import ProfileMode
            if config.profile is not None and config.profile.mode is ProfileMode.GESTURE_PAD:
                from .pad import GesturePadController, NoteScheduler
                self._scheduler = NoteScheduler(
                    on_commands=lambda cmds: execute_music_commands(self._audio, cmds) if self._audio else None,
                    clock=time.monotonic,
                    auto_start=True,
                )
                self._controller = GesturePadController(
                    config.profile,
                    scheduler=self._scheduler,
                )
            elif config.profile is not None:
                self._controller = AirInstrumentController(profile=config.profile)
            else:
                self._controller = AirInstrumentController(MusicControllerConfig(
                    hand_mode=config.hand_mode, hand_roles=config.hand_roles,
                    initial_instrument=config.initial_instrument,
                ))
            bootstrap = self._controller.bootstrap()
            execute_music_commands(self._audio, bootstrap.commands)
            try:
                self._camera = LatestFrameCamera(config.camera_index)
                self._camera.start()
            except Exception as cause:
                raise MusicSessionError(f"Cannot start camera {config.camera_index}: {cause}") from cause
            self._last_sequence = -1
            self._lifecycle = SessionLifecycle.RUNNING
            return bootstrap.state
        except BaseException as primary:
            try:
                self.stop()
            except MusicSessionError as cleanup:
                primary.add_note(str(cleanup))
            raise

    def process_latest(self) -> MusicSessionUpdate | None:
        if self._lifecycle is not SessionLifecycle.RUNNING:
            raise RuntimeError("MusicSession.process_latest() requires RUNNING lifecycle")
        frame = self._camera.get_latest(after_sequence=self._last_sequence)
        if frame is None or frame.sequence <= self._last_sequence:
            return None
        self._last_sequence = frame.sequence
        try:
            hands = self._tracker.process_bgr(frame.bgr, frame.timestamp_s)
        except InvalidLandmarksError:
            hands = ()
        routed = self._router.route(hands, self._config.hand_mode, self._config.hand_roles)
        if routed.play is None:
            self._motion.reset()
            prediction = unknown_prediction()
        else:
            motion = self._motion.update(routed.play)
            features = extract_features(routed.play, motion)
            prediction = recognize_gesture(features)
        gesture = self._stabilizer.update(prediction, frame.timestamp_s)
        update = self._controller.update(timestamp_s=frame.timestamp_s, hands=routed, gesture=gesture)
        execute_music_commands(self._audio, update.commands)
        return MusicSessionUpdate(frame.bgr.copy(), routed, update.state)

    def service_pending(self) -> tuple[MusicCommand, ...]:
        if self._lifecycle is not SessionLifecycle.RUNNING:
            return ()
        if self._controller is not None and hasattr(self._controller, "service_pending"):
            cmds = self._controller.service_pending()
            if cmds and self._audio is not None:
                execute_music_commands(self._audio, cmds)
            return tuple(cmds)
        return ()

    def stop(self) -> None:
        if self._lifecycle in (SessionLifecycle.STOPPED, SessionLifecycle.STOPPING):
            return
        self._lifecycle = SessionLifecycle.STOPPING
        errors: list[tuple[str, BaseException]] = []

        def attempt(name, operation):
            try:
                return operation()
            except BaseException as cause:
                # Continue through all owned resources, including interrupted
                # safety commands. The session becomes terminal before raising.
                errors.append((name, cause))
                return None

        try:
            if self._controller is not None:
                update = attempt("controller.shutdown", self._controller.shutdown)
                if update is not None:
                    attempt("shutdown MIDI commands", lambda: execute_music_commands(self._audio, update.commands))
            for name, resource in (("audio.close", self._audio), ("tracker.close", self._tracker),
                                   ("camera.close", self._camera)):
                if resource is not None:
                    attempt(name, resource.close)
        finally:
            if self._scheduler is not None:
                attempt("scheduler.stop", self._scheduler.stop)
            self._audio = self._tracker = self._camera = self._controller = self._scheduler = None
            self._router = self._motion = self._stabilizer = None
            self._lifecycle = SessionLifecycle.STOPPED
        if errors:
            messages = [f"Cleanup {name} failed: {cause}" for name, cause in errors]
            raise MusicSessionError("; ".join(messages)) from errors[0][1]
