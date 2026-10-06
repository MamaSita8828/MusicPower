"""Reusable runtime contracts with real music decisions and fake external IO."""

from dataclasses import FrozenInstanceError
from pathlib import Path
import os
import subprocess
import sys

import numpy as np
import pytest

from musicpower import music_app as app
from musicpower.music import session as core
from musicpower.gesture import GestureEventType
from musicpower.music.models import (
    HandMode, HandRoles, InstrumentId, INSTRUMENT_PROFILES, MusicCommand, MusicCommandType,
)
from musicpower.music.session import (
    MusicSession, MusicSessionConfig, MusicSessionError, MusicSessionUpdate, SessionLifecycle,
)
from musicpower.vision.models import InvalidLandmarksError
from test_music_runtime import frame, observed_hand, runtime


def config(**changes):
    return MusicSessionConfig(Path("not-opened.task"), Path("not-opened.sf2"), **changes)


def test_config_defaults_paths_and_frozen_fields():
    result = MusicSessionConfig("missing.task", "missing.sf2")
    assert result.model_path == Path("missing.task")
    assert result.soundfont_path == Path("missing.sf2")
    assert result.camera_index == 0
    assert result.hand_mode is HandMode.TWO_HAND
    assert result.hand_roles is HandRoles.NORMAL
    assert result.initial_instrument is InstrumentId.PIANO
    with pytest.raises(FrozenInstanceError):
        result.camera_index = 3


@pytest.mark.parametrize("value", [True, False, -1, 0.0, 1.5, "0", None])
def test_camera_index_rejects_non_integer_bool_and_negative(value):
    with pytest.raises(ValueError, match="camera_index"):
        config(camera_index=value)


@pytest.mark.parametrize("value", [0, 3, np.int64(2)])
def test_nonnegative_integer_camera_index_accepted(value):
    assert config(camera_index=value).camera_index == value


@pytest.mark.parametrize("field,value", [
    ("hand_mode", "TWO_HAND"), ("hand_mode", None),
    ("hand_roles", "NORMAL"), ("hand_roles", None),
    ("initial_instrument", "PIANO"), ("initial_instrument", None),
])
def test_config_requires_public_enums(field, value):
    with pytest.raises(ValueError, match=field):
        config(**{field: value})


@pytest.mark.parametrize("instrument", list(InstrumentId))
def test_all_initial_instruments_are_valid(instrument):
    assert config(initial_instrument=instrument).initial_instrument is instrument


def test_constructors_and_stop_new_have_no_resource_or_file_side_effects(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("constructor/NEW stop opened a file or constructed a runtime resource")

    for name in ("FluidSynthAudioEngine", "TwoHandTracker", "LatestFrameCamera",
                 "HandRoleRouter", "MotionEstimator", "GestureStabilizer", "AirInstrumentController"):
        monkeypatch.setattr(core, name, forbidden)
    monkeypatch.setattr(Path, "is_file", forbidden)
    instance = MusicSession(config())
    assert instance.lifecycle is SessionLifecycle.NEW
    with pytest.raises(RuntimeError):
        instance.process_latest()
    instance.stop()
    assert instance.lifecycle is SessionLifecycle.STOPPED
    instance.stop()
    with pytest.raises(RuntimeError):
        instance.start()


def test_exact_lifecycle_values():
    assert tuple(item.value for item in SessionLifecycle) == (
        "NEW", "STARTING", "RUNNING", "STOPPING", "STOPPED",
    )


def session_runtime(monkeypatch, tmp_path, *args, **kwargs):
    """Share the accepted IO recorder; router/motion/gesture/music stay real."""
    probe = runtime(monkeypatch, tmp_path, *args, **kwargs)
    probe.instance = MusicSession(MusicSessionConfig(probe.model, probe.soundfont))
    return probe


def test_start_exact_order_state_and_single_bootstrap(monkeypatch, tmp_path):
    probe = session_runtime(monkeypatch, tmp_path)
    instance = probe.instance
    states = []
    audio_start = core.FluidSynthAudioEngine.start
    camera_start = core.LatestFrameCamera.start

    def audio(self, path):
        states.append(instance.lifecycle)
        return audio_start(self, path)

    def camera(self):
        states.append(instance.lifecycle)
        with pytest.raises(RuntimeError):
            instance.start()
        with pytest.raises(RuntimeError):
            instance.process_latest()
        return camera_start(self)

    monkeypatch.setattr(core.FluidSynthAudioEngine, "start", audio)
    monkeypatch.setattr(core.LatestFrameCamera, "start", camera)
    initial = instance.start()
    assert initial is probe.bootstrap.state
    assert instance.lifecycle is SessionLifecycle.RUNNING
    assert states == [SessionLifecycle.STARTING] * 2
    assert [event[0] for event in probe.events] == [
        "audio.construct", "audio.start", "tracker.construct", "router.construct", "motion.construct",
        "motion.reset", "gesture.construct", "controller.construct", "controller.bootstrap",
        "execute.bootstrap", "audio.program_change", "audio.pitch_bend", "audio.expression",
        "camera.construct", "camera.start",
    ]
    assert probe.models == [probe.model] and probe.cameras == [0]
    assert probe.batches == [("bootstrap", probe.bootstrap.commands)]
    with pytest.raises(RuntimeError):
        instance.start()
    assert probe.counts["controller.bootstrap"] == 1
    instance.stop()


@pytest.mark.parametrize("profile", INSTRUMENT_PROFILES, ids=lambda p: p.id.value)
def test_selected_instrument_reaches_real_controller_bootstrap(monkeypatch, tmp_path, profile):
    probe = session_runtime(monkeypatch, tmp_path)
    instance = MusicSession(MusicSessionConfig(
        probe.model, probe.soundfont, camera_index=4, hand_mode=HandMode.ONE_HAND,
        hand_roles=HandRoles.SWAPPED, initial_instrument=profile.id,
    ))
    initial = instance.start()
    assert probe.config.initial_instrument is profile.id
    assert probe.config.hand_mode is HandMode.ONE_HAND
    assert probe.config.hand_roles is HandRoles.SWAPPED
    assert initial.instrument is profile.id and initial.pitch_mode is profile.default_pitch_mode
    assert initial.expression_value == 100
    assert probe.midi[:3] == [("program_change", profile.midi_program),
                              ("pitch_bend", 8192), ("expression", 100)]
    assert probe.cameras == [4]
    instance.stop()


@pytest.mark.parametrize("target", ["model", "soundfont"])
@pytest.mark.parametrize("kind", ["missing", "directory", "suffix"])
def test_static_file_failure_terminal_before_any_resource(monkeypatch, tmp_path, target, kind):
    probe = session_runtime(monkeypatch, tmp_path)
    path = getattr(probe, target)
    if kind == "missing":
        path.unlink()
    elif kind == "directory":
        path.unlink()
        path.mkdir()
    else:
        path = tmp_path / (target + ".wrong")
        path.write_bytes(b"not an asset")
        probe.instance = MusicSession(MusicSessionConfig(
            path if target == "model" else probe.model,
            path if target == "soundfont" else probe.soundfont,
        ))
    with pytest.raises(MusicSessionError) as caught:
        probe.instance.start()
    assert str(path) in str(caught.value)
    assert probe.events == []
    assert probe.instance.lifecycle is SessionLifecycle.STOPPED
    with pytest.raises(RuntimeError):
        probe.instance.start()
    probe.instance.stop()


def test_file_check_os_error_is_actionable_and_creates_no_resources(monkeypatch, tmp_path):
    probe = session_runtime(monkeypatch, tmp_path)

    def inaccessible(path):
        raise PermissionError("cannot inspect asset")

    monkeypatch.setattr(Path, "is_file", inaccessible)
    with pytest.raises(MusicSessionError, match="cannot inspect asset") as caught:
        probe.instance.start()
    assert str(probe.model) in str(caught.value)
    assert isinstance(caught.value.__cause__, PermissionError)
    assert probe.events == [] and probe.instance.lifecycle is SessionLifecycle.STOPPED


def test_case_insensitive_asset_suffixes(monkeypatch, tmp_path):
    probe = session_runtime(monkeypatch, tmp_path)
    model, sf2 = tmp_path / "UPPER.TASK", tmp_path / "UPPER.SF2"
    model.write_bytes(b"fake")
    sf2.write_bytes(b"fake")
    instance = MusicSession(MusicSessionConfig(model, sf2))
    instance.start()
    assert probe.models == [model]
    assert next(e for e in probe.events if e[0] == "audio.start")[1] == sf2
    instance.stop()


@pytest.mark.parametrize("point,wrapped", [
    ("audio.construct", True), ("audio.start", True), ("tracker.construct", True),
    ("router.construct", False), ("motion.construct", False), ("gesture.construct", False),
    ("controller.construct", False), ("controller.bootstrap", False), ("execute.bootstrap", False),
    ("camera.construct", True), ("camera.start", True),
])
def test_startup_failure_matrix_preserves_primary_and_closes_owned_resources(
    monkeypatch, tmp_path, point, wrapped,
):
    primary = ValueError("primary " + point)
    probe = session_runtime(monkeypatch, tmp_path, failures={point: primary})
    with pytest.raises(MusicSessionError if wrapped else ValueError) as caught:
        probe.instance.start()
    if wrapped:
        assert caught.value.__cause__ is primary
    else:
        assert caught.value is primary
    assert "primary " + point in str(caught.value)
    assert probe.instance.lifecycle is SessionLifecycle.STOPPED
    assert probe.counts["audio.close"] == len(probe.audios)
    assert probe.counts["tracker.close"] == len(probe.models)
    assert probe.counts["controller.shutdown"] == len(probe.controllers)
    assert probe.counts["camera.close"] == len(probe.cameras)
    if point not in ("camera.construct", "camera.start"):
        assert probe.counts["camera.construct"] == 0
    counts = probe.counts.copy()
    probe.instance.stop()
    assert probe.counts == counts
    with pytest.raises(RuntimeError):
        probe.instance.start()


@pytest.mark.parametrize("point", ["tracker.construct", "controller.bootstrap", "camera.start"])
def test_startup_primary_keeps_all_partial_cleanup_notes(monkeypatch, tmp_path, point):
    primary = LookupError("primary " + point)
    failures = {point: primary, "audio.close": RuntimeError("audio cleanup"),
                "tracker.close": RuntimeError("tracker cleanup"),
                "execute.shutdown": RuntimeError("MIDI cleanup"),
                "camera.close": RuntimeError("camera cleanup")}
    probe = session_runtime(monkeypatch, tmp_path, failures=failures)
    with pytest.raises(RuntimeError if point != "controller.bootstrap" else LookupError) as caught:
        probe.instance.start()
    assert caught.value is primary or caught.value.__cause__ is primary
    notes = " ".join(caught.value.__notes__)
    assert "audio cleanup" in notes
    if probe.models:
        assert "tracker cleanup" in notes
    if probe.controllers:
        assert "MIDI cleanup" in notes
    if probe.cameras:
        assert "camera cleanup" in notes
    assert probe.instance.lifecycle is SessionLifecycle.STOPPED


def test_interrupted_startup_still_closes_owned_resources(monkeypatch, tmp_path):
    primary = KeyboardInterrupt()
    probe = session_runtime(monkeypatch, tmp_path, failures={"camera.start": primary})
    with pytest.raises(KeyboardInterrupt) as caught:
        probe.instance.start()
    assert caught.value is primary
    assert probe.counts["controller.shutdown"] == probe.counts["audio.close"] == 1
    assert probe.counts["tracker.close"] == probe.counts["camera.close"] == 1
    assert probe.instance.lifecycle is SessionLifecycle.STOPPED


def test_no_frame_does_not_advance_pipeline_or_execute_commands(monkeypatch, tmp_path):
    probe = session_runtime(monkeypatch, tmp_path, frames=[None])
    probe.instance.start()
    before = probe.counts.copy()
    assert probe.instance.process_latest() is None
    assert probe.after_sequences == [-1]
    assert probe.counts - before == {"camera.get_latest": 1}
    assert probe.instance.lifecycle is SessionLifecycle.RUNNING
    probe.instance.stop()


def test_new_equal_time_frames_replays_and_old_sequences_use_real_dwell(monkeypatch, tmp_path):
    first, second, third = frame(0, 1.0), frame(4, 1.0), frame(19, 1.12)
    frames = [None, first, first, None, second, first, third]
    hands = [(observed_hand(t),) for t in (1.0, 1.0, 1.12)]
    probe = session_runtime(monkeypatch, tmp_path, frames, hands)
    probe.instance.start()
    results = [probe.instance.process_latest() for _ in frames]
    assert [r is None for r in results] == [True, False, True, True, False, True, False]
    assert probe.after_sequences == [-1, -1, 0, 0, 0, 4, 4]
    assert [timestamp for _, timestamp in probe.tracker_calls] == [1.0, 1.0, 1.12]
    assert [g.timestamp_s for g in probe.gesture_updates] == [1.0, 1.0, 1.12]
    assert probe.gesture_updates[1].event is None
    assert probe.gesture_updates[2].event.type is GestureEventType.ENTER
    assert len(probe.music_updates) == 3 and results[-1].state.is_playing
    probe.instance.stop()


@pytest.mark.parametrize("mode", list(HandMode))
@pytest.mark.parametrize("roles", list(HandRoles))
def test_only_exact_routed_play_hand_is_recognized(monkeypatch, tmp_path, mode, roles):
    source = tuple(observed_hand(0, handedness) for handedness in ("Left", "Right"))
    probe = session_runtime(monkeypatch, tmp_path, observations=[source])
    instance = MusicSession(MusicSessionConfig(probe.model, probe.soundfont, hand_mode=mode, hand_roles=roles))
    instance.start()
    update = instance.process_latest()
    expected = "Right" if roles is HandRoles.NORMAL else "Left"
    assert update.routed_hands is probe.routed[0]
    assert update.routed_hands.play is next(h for h in source if h.handedness == expected)
    assert len(probe.motion_updates) == len(probe.features) == len(probe.predictions) == 1
    hand, motion, features = probe.features[0]
    assert hand is update.routed_hands.play and motion is probe.motion_updates[0][1]
    assert features is probe.predictions[0][0]
    assert update.state is probe.music_updates[0].state
    if mode is HandMode.ONE_HAND:
        assert update.routed_hands.expression is None
    instance.stop()


@pytest.mark.parametrize("observation", [(), (observed_hand(0, "Left"),), InvalidLandmarksError("bad")])
def test_missing_or_invalid_play_resets_motion_and_uses_unknown(monkeypatch, tmp_path, observation):
    probe = session_runtime(monkeypatch, tmp_path, observations=[observation])
    probe.instance.start()
    update = probe.instance.process_latest()
    assert update.routed_hands.play is None
    assert probe.counts["motion.reset"] == 2  # Constructor reset plus missing Play.
    assert probe.counts["gesture.unknown"] == 1
    assert not probe.motion_updates and not probe.features and not probe.predictions
    assert len(probe.gesture_updates) == len(probe.music_updates) == 1
    probe.instance.stop()


def test_commands_preserve_identity_order_and_duplicates(monkeypatch, tmp_path):
    probe = session_runtime(monkeypatch, tmp_path)
    commands = (MusicCommand(MusicCommandType.NOTE_OFF, 60),
                MusicCommand(MusicCommandType.PROGRAM_CHANGE, 40),
                MusicCommand(MusicCommandType.PROGRAM_CHANGE, 40),
                MusicCommand(MusicCommandType.PITCH_BEND, 8192))
    probe.order_override = commands
    probe.instance.start()
    probe.instance.process_latest()
    assert next(batch for phase, batch in probe.batches if phase == "update") is commands
    assert probe.midi[3:] == [("note_off", 60), ("program_change", 40),
                             ("program_change", 40), ("pitch_bend", 8192)]
    probe.instance.stop()


def test_update_frame_is_owned_undrawn_copy_and_dataclass_is_frozen(monkeypatch, tmp_path):
    source = frame(0, 0)
    source.bgr[:] = (13, 29, 41)
    expected = source.bgr.copy()
    probe = session_runtime(monkeypatch, tmp_path, frames=[source])
    probe.instance.start()
    result = probe.instance.process_latest()
    assert isinstance(result, MusicSessionUpdate)
    np.testing.assert_array_equal(result.frame_bgr, expected)
    assert result.frame_bgr.dtype == source.bgr.dtype and result.frame_bgr.shape == source.bgr.shape
    assert not np.shares_memory(result.frame_bgr, source.bgr)
    assert probe.counts["hud.render"] == probe.counts["window.show"] == 0
    source.bgr[:] = 255
    np.testing.assert_array_equal(result.frame_bgr, expected)
    result.frame_bgr[:] = 0
    assert np.all(source.bgr == 255)
    with pytest.raises(FrozenInstanceError):
        result.state = probe.bootstrap.state
    probe.instance.stop()


@pytest.mark.parametrize("point", ["camera.get_latest", "tracker.process", "router.route", "motion.update",
                                   "features.extract", "gesture.recognize", "gesture.update",
                                   "controller.update", "execute.update"])
def test_processing_error_propagates_exact_primary_for_caller_to_stop(monkeypatch, tmp_path, point):
    primary = LookupError("primary " + point)
    probe = session_runtime(monkeypatch, tmp_path, observations=[(observed_hand(0),)], failures={point: primary})
    probe.instance.start()
    with pytest.raises(LookupError) as caught:
        probe.instance.process_latest()
    assert caught.value is primary
    assert probe.instance.lifecycle is SessionLifecycle.RUNNING
    assert probe.counts["audio.close"] == 0
    probe.instance.stop()
    assert probe.counts["audio.close"] == probe.counts["tracker.close"] == probe.counts["camera.close"] == 1


def test_stop_sends_active_note_safety_before_resources_and_is_terminal(monkeypatch, tmp_path):
    frames = [frame(0, 0), frame(1, 0.12)]
    probe = session_runtime(monkeypatch, tmp_path, frames, [(observed_hand(f.timestamp_s),) for f in frames])
    probe.instance.start()
    for _ in frames:
        last = probe.instance.process_latest()
    assert last.state.is_playing
    states = []
    close = core.FluidSynthAudioEngine.close

    def record_close(self):
        states.append(probe.instance.lifecycle)
        with pytest.raises(RuntimeError):
            probe.instance.start()
        with pytest.raises(RuntimeError):
            probe.instance.process_latest()
        return close(self)

    monkeypatch.setattr(core.FluidSynthAudioEngine, "close", record_close)
    before = len(probe.events)
    probe.instance.stop()
    assert [event[0] for event in probe.events[before:]] == [
        "controller.shutdown", "execute.shutdown", "audio.note_off", "audio.all_notes_off",
        "audio.pitch_bend", "audio.close", "tracker.close", "camera.close",
    ]
    assert states == [SessionLifecycle.STOPPING]
    assert probe.instance.lifecycle is SessionLifecycle.STOPPED
    assert not probe.shutdown.state.is_playing
    counts = probe.counts.copy()
    probe.instance.stop()
    assert probe.counts == counts
    with pytest.raises(RuntimeError):
        probe.instance.start()
    with pytest.raises(RuntimeError):
        probe.instance.process_latest()
    assert probe.counts["windows.destroy"] == 0


@pytest.mark.parametrize("point", ["controller.shutdown", "execute.shutdown", "audio.close",
                                   "tracker.close", "camera.close"])
def test_cleanup_error_is_reported_after_all_attempts_and_stop_is_terminal(monkeypatch, tmp_path, point):
    primary = RuntimeError("failure " + point)
    probe = session_runtime(monkeypatch, tmp_path, failures={point: primary})
    probe.instance.start()
    with pytest.raises(MusicSessionError, match="failure " + point) as caught:
        probe.instance.stop()
    assert caught.value.__cause__ is primary
    assert probe.counts["controller.shutdown"] == 1
    assert probe.counts["audio.close"] == probe.counts["tracker.close"] == probe.counts["camera.close"] == 1
    assert probe.instance.lifecycle is SessionLifecycle.STOPPED
    before = probe.counts.copy()
    probe.instance.stop()
    assert probe.counts == before


def test_cleanup_combines_errors_in_order_and_continues_after_interrupt(monkeypatch, tmp_path):
    failures = {"execute.shutdown": KeyboardInterrupt("MIDI interrupted"),
                "audio.close": RuntimeError("audio cleanup"), "tracker.close": RuntimeError("tracker cleanup"),
                "camera.close": RuntimeError("camera cleanup")}
    probe = session_runtime(monkeypatch, tmp_path, failures=failures)
    probe.instance.start()
    with pytest.raises(MusicSessionError) as caught:
        probe.instance.stop()
    message = str(caught.value)
    assert [message.index(s) for s in ("MIDI interrupted", "audio cleanup", "tracker cleanup", "camera cleanup")] == sorted(
        message.index(s) for s in ("MIDI interrupted", "audio cleanup", "tracker cleanup", "camera cleanup")
    )
    assert probe.counts["audio.close"] == probe.counts["tracker.close"] == probe.counts["camera.close"] == 1
    assert probe.instance.lifecycle is SessionLifecycle.STOPPED


def test_import_needs_no_qt_hud_windows_or_resource_creation():
    root = Path(__file__).resolve().parents[1]
    script = r'''
import importlib.abc
import sys
import cv2
import musicpower.music.audio as audio
import musicpower.vision.tracker as tracker
import musicpower.vision.two_hand_tracker as two
def forbidden(*args, **kwargs):
    raise AssertionError('import started a resource or window')
audio.FluidSynthAudioEngine = forbidden
audio._load_fluidsynth_module = forbidden
tracker.LatestFrameCamera = forbidden
two.TwoHandTracker = forbidden
cv2.VideoCapture = forbidden
cv2.imshow = cv2.waitKey = cv2.destroyAllWindows = forbidden
class NoPresentation(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(('PySide6', 'PyQt', 'musicpower.gui', 'musicpower.music.hud')):
            forbidden()
sys.meta_path.insert(0, NoPresentation())
import musicpower.music.session
print('session import is inert and Qt-independent')
'''
    result = subprocess.run([sys.executable, "-c", script], cwd=root,
                            env={**os.environ, "PYTHONPATH": str(root / "src"), "PYTHONDONTWRITEBYTECODE": "1"},
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "session import is inert and Qt-independent"


def test_legacy_cli_uses_real_session_after_file_and_font_preflight(monkeypatch, tmp_path):
    probe = session_runtime(monkeypatch, tmp_path)
    calls = []

    class Session(MusicSession):
        def __init__(self, config):
            assert probe.counts["fonts.load"] == 1
            assert probe.counts["audio.construct"] == 0
            calls.append(("construct", config))
            super().__init__(config)

        def start(self):
            calls.append(("start",))
            return super().start()

        def process_latest(self):
            calls.append(("process",))
            return super().process_latest()

        def stop(self):
            calls.append(("stop",))
            return super().stop()

    def forbidden_direct_audio():
        raise AssertionError("legacy CLI still owns audio instead of MusicSession")

    monkeypatch.setattr(app, "MusicSession", Session, raising=False)
    # Guard the pre-refactor path so RED never attempts real native audio.
    monkeypatch.setattr(app, "FluidSynthAudioEngine", forbidden_direct_audio, raising=False)
    assert app.main(probe.argv) == 0
    assert [call[0] for call in calls] == ["construct", "start", "process", "stop"]
    assert calls[0][1] == MusicSessionConfig(probe.model, probe.soundfont)
    assert probe.counts["controller.bootstrap"] == 1
    assert probe.counts["windows.destroy"] == 1


@pytest.mark.parametrize("failure", ["model", "soundfont", "fonts.load"])
def test_cli_preflight_failure_does_not_construct_session(monkeypatch, tmp_path, failure):
    probe = session_runtime(monkeypatch, tmp_path, failures=(
        {failure: RuntimeError("bad fonts")} if failure == "fonts.load" else {}
    ))
    if failure != "fonts.load":
        getattr(probe, failure).unlink()
    created = []

    def forbidden_session(config):
        created.append(config)
        raise AssertionError("session constructed before CLI preflight")

    monkeypatch.setattr(app, "MusicSession", forbidden_session, raising=False)
    assert app.main(probe.argv) == 1
    assert created == []
    assert probe.counts["audio.construct"] == 0
    assert probe.counts["windows.destroy"] == 1
