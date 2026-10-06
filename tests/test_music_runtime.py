"""Resource and musical orchestration tests with accepted algorithms and fake IO."""

from collections import Counter
from dataclasses import replace
from pathlib import Path
import os
import subprocess
import sys
import tomllib
from types import SimpleNamespace

import numpy as np
import pytest

from musicpower import music_app as app
from musicpower.gesture import GestureEventType, GestureLabel, unknown_prediction
from musicpower.gesture.stabilizer import GestureStabilizer as RealStabilizer
from musicpower.music.audio import execute_music_commands as real_execute
from musicpower.music.controller import AirInstrumentController as RealController
from musicpower.music.hand_control import HandRoleRouter as RealRouter
from musicpower.music.models import HandMode, HandRoles, MusicCommand, MusicCommandType, MusicControllerConfig
from musicpower.music import session
from musicpower.vision.features import extract_features as real_extract
from musicpower.vision.models import CameraFrame, InvalidLandmarksError
from musicpower.vision.motion import MotionEstimator as RealMotion
from musicpower.gesture.recognizer import recognize_gesture as real_recognize
from test_gesture_pipeline import gesture_hand


def frame(sequence, timestamp):
    return CameraFrame(sequence, timestamp, np.zeros((48, 64, 3), np.uint8))


def observed_hand(timestamp, handedness="Right", label=GestureLabel.OPEN_PALM):
    return replace(gesture_hand(timestamp, label, wrist_x=0.3 if handedness == "Right" else 0.7),
                   handedness=handedness)


def runtime(monkeypatch, tmp_path, frames=None, observations=None, *, keys=None, failures=None):
    frames = [frame(0, 0.0)] if frames is None else list(frames)
    observations = [()] * len(frames) if observations is None else list(observations)
    keys = iter([-1] * (len(frames) - 1) + [ord("q")] if keys is None else keys)
    frames, observations = iter(frames), iter(observations)
    failures = failures or {}
    model, soundfont = tmp_path / "local.task", tmp_path / "local.sf2"
    model.write_bytes(b"fake model: never loaded")
    soundfont.write_bytes(b"fake SoundFont: never loaded")
    probe = SimpleNamespace(events=[], counts=Counter(), models=[], cameras=[], audios=[], routers=[],
                            motions=[], stabilizers=[], controllers=[], fonts=object(), routed=[],
                            motion_updates=[], features=[], predictions=[], gesture_updates=[],
                            music_updates=[], batches=[], after_sequences=[], sleeps=[], views=[],
                            tracker_calls=[], midi=[], phase=None, order_override=None,
                            argv=["--model", str(model), "--soundfont", str(soundfont)],
                            model=model, soundfont=soundfont)

    def operation(name, *details):
        probe.events.append((name, *details))
        probe.counts[name] += 1
        fault = failures.get(name)
        if fault is not None:
            count, error = fault if isinstance(fault, tuple) else (1, fault)
            if probe.counts[name] == count:
                raise error

    class Audio:
        def __init__(self):
            operation("audio.construct")
            probe.audios.append(self)

        def start(self, path):
            operation("audio.start", path)

        def close(self):
            operation("audio.close")

        def program_change(self, value):
            operation("audio.program_change", value)
            probe.midi.append(("program_change", value))

        def pitch_bend(self, value):
            operation("audio.pitch_bend", value)
            probe.midi.append(("pitch_bend", value))

        def expression(self, value):
            operation("audio.expression", value)
            probe.midi.append(("expression", value))

        def note_on(self, value, velocity):
            operation("audio.note_on", value, velocity)
            probe.midi.append(("note_on", value, velocity))

        def note_off(self, value):
            operation("audio.note_off", value)
            probe.midi.append(("note_off", value))

        def all_notes_off(self):
            operation("audio.all_notes_off")
            probe.midi.append(("all_notes_off",))

    class Tracker:
        def __init__(self, path):
            operation("tracker.construct", path)
            probe.models.append(path)

        def process_bgr(self, bgr, timestamp):
            operation("tracker.process", timestamp)
            probe.tracker_calls.append((bgr, timestamp))
            result = next(observations)
            if isinstance(result, BaseException):
                raise result
            return result

        def close(self):
            operation("tracker.close")

    class Camera:
        def __init__(self, index):
            operation("camera.construct", index)
            probe.cameras.append(index)

        def start(self):
            operation("camera.start")

        def get_latest(self, *, after_sequence):
            operation("camera.get_latest", after_sequence)
            probe.after_sequences.append(after_sequence)
            return next(frames)

        def close(self):
            operation("camera.close")

    class Router(RealRouter):
        def __init__(self):
            operation("router.construct")
            probe.routers.append(self)
            super().__init__()

        def route(self, hands, hand_mode, hand_roles):
            operation("router.route", hands, hand_mode, hand_roles)
            result = super().route(hands, hand_mode, hand_roles)
            probe.routed.append(result)
            return result

    class Motion(RealMotion):
        def __init__(self):
            operation("motion.construct")
            probe.motions.append(self)
            super().__init__()

        def update(self, hand):
            operation("motion.update", hand)
            result = super().update(hand)
            probe.motion_updates.append((hand, result))
            return result

        def reset(self):
            operation("motion.reset")
            return super().reset()

    class Stabilizer(RealStabilizer):
        def __init__(self):
            operation("gesture.construct")
            probe.stabilizers.append(self)
            super().__init__()

        def update(self, prediction, timestamp):
            operation("gesture.update", prediction, timestamp)
            result = super().update(prediction, timestamp)
            probe.gesture_updates.append(result)
            return result

    class Controller(RealController):
        def __init__(self, config):
            operation("controller.construct", config)
            probe.controllers.append(self)
            probe.config = config
            super().__init__(config)

        def bootstrap(self):
            operation("controller.bootstrap")
            probe.phase = "bootstrap"
            result = super().bootstrap()
            probe.bootstrap = result
            return result

        def update(self, *, timestamp_s, hands, gesture):
            operation("controller.update", timestamp_s, hands, gesture)
            probe.phase = "update"
            result = super().update(timestamp_s=timestamp_s, hands=hands, gesture=gesture)
            if probe.order_override is not None:
                result = replace(result, commands=probe.order_override)
            probe.music_updates.append(result)
            return result

        def shutdown(self):
            operation("controller.shutdown")
            probe.phase = "shutdown"
            result = super().shutdown()
            probe.shutdown = result
            return result

    def load_fonts():
        operation("fonts.load")
        return probe.fonts

    def extract(hand, motion):
        operation("features.extract", hand, motion)
        result = real_extract(hand, motion)
        probe.features.append((hand, motion, result))
        return result

    def recognize(features):
        operation("gesture.recognize", features)
        result = real_recognize(features)
        probe.predictions.append((features, result))
        return result

    def unknown():
        operation("gesture.unknown")
        return unknown_prediction()

    def execute(audio, commands):
        operation("execute." + probe.phase, commands)
        probe.batches.append((probe.phase, commands))
        return real_execute(audio, commands)

    def render(bgr, hands, state, fonts):
        operation("hud.render")
        probe.views.append((bgr, hands, state, fonts))
        return bgr.copy()

    def show(title, image):
        operation("window.show", title)

    monkeypatch.setattr(session, "FluidSynthAudioEngine", Audio)
    monkeypatch.setattr(session, "TwoHandTracker", Tracker)
    monkeypatch.setattr(session, "LatestFrameCamera", Camera)
    monkeypatch.setattr(session, "HandRoleRouter", Router)
    monkeypatch.setattr(session, "MotionEstimator", Motion)
    monkeypatch.setattr(session, "GestureStabilizer", Stabilizer)
    monkeypatch.setattr(session, "AirInstrumentController", Controller)
    monkeypatch.setattr(app, "load_music_fonts", load_fonts)
    monkeypatch.setattr(session, "extract_features", extract)
    monkeypatch.setattr(session, "recognize_gesture", recognize)
    monkeypatch.setattr(session, "unknown_prediction", unknown)
    monkeypatch.setattr(session, "execute_music_commands", execute)
    monkeypatch.setattr(app, "render_music_frame", render)
    monkeypatch.setattr(app.cv2, "imshow", show)
    monkeypatch.setattr(app.cv2, "waitKey", lambda delay: next(keys))
    monkeypatch.setattr(app.cv2, "destroyAllWindows", lambda: operation("windows.destroy"))
    monkeypatch.setattr(app.time, "sleep", lambda seconds: probe.sleeps.append(seconds))
    return probe


def assert_cleanup(probe, *, camera=True):
    assert probe.counts["controller.shutdown"] == 1
    assert probe.counts["audio.close"] == probe.counts["tracker.close"] == 1
    assert probe.counts["camera.close"] == int(camera)
    assert probe.counts["windows.destroy"] == 1


def test_exact_cli_defaults_and_options():
    parser = app.build_parser()
    args = parser.parse_args([])
    assert vars(args) == dict(model=Path("models/hand_landmarker.task"),
                             soundfont=Path("soundfonts/default.sf2"), camera=0,
                             hand_mode="two", hand_roles="normal")
    assert {option for action in parser._actions for option in action.option_strings} == {
        "-h", "--help", "--model", "--soundfont", "--camera", "--hand-mode", "--hand-roles",
    }


@pytest.mark.parametrize("option,value", [("--hand-mode", "three"), ("--hand-roles", "random"),
                                          ("--camera", "zero"), ("--recognizer", "ml")])
def test_invalid_cli_values_are_rejected(option, value, capsys):
    with pytest.raises(SystemExit) as error:
        app.build_parser().parse_args([option, value])
    assert error.value.code != 0 and "Traceback" not in capsys.readouterr().err


@pytest.mark.parametrize("target,kind", [("model", "missing"), ("model", "directory"), ("model", "suffix"),
                                         ("soundfont", "missing"), ("soundfont", "directory"),
                                         ("soundfont", "suffix")])
def test_file_preflight_fails_before_fonts_and_resources(monkeypatch, tmp_path, capsys, target, kind):
    probe = runtime(monkeypatch, tmp_path)
    path = getattr(probe, target)
    if kind == "missing":
        path.unlink()
    elif kind == "directory":
        path.unlink()
        path.mkdir()
    else:
        path = tmp_path / (target + ".txt")
        path.write_bytes(b"keep")
        probe.argv[probe.argv.index("--" + target) + 1] = str(path)
    assert app.main(probe.argv) == 1
    assert probe.counts["fonts.load"] == probe.counts["audio.construct"] == 0
    assert probe.counts["tracker.construct"] == probe.counts["camera.construct"] == 0
    error = capsys.readouterr().err
    assert "MusicPower error:" in error and str(path) in error and "Traceback" not in error


def test_case_insensitive_file_suffixes_are_accepted(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path)
    model, sf2 = tmp_path / "UPPER.TASK", tmp_path / "UPPER.SF2"
    model.write_bytes(b"fake")
    sf2.write_bytes(b"fake")
    assert app.main(["--model", str(model), "--soundfont", str(sf2)]) == 0
    assert probe.models == [model]


def test_successful_startup_order_and_single_session_instances(monkeypatch, tmp_path):
    frames = [frame(index, index / 10) for index in range(3)]
    probe = runtime(monkeypatch, tmp_path, frames)
    assert app.main(probe.argv) == 0
    names = [event[0] for event in probe.events]
    expected = ["fonts.load", "audio.construct", "audio.start", "tracker.construct", "router.construct",
                "motion.construct", "gesture.construct", "controller.construct", "controller.bootstrap",
                "execute.bootstrap", "camera.construct", "camera.start", "tracker.process"]
    assert [names.index(name) for name in expected] == sorted(names.index(name) for name in expected)
    for collection in (probe.audios, probe.models, probe.cameras, probe.routers, probe.motions,
                       probe.stabilizers, probe.controllers):
        assert len(collection) == 1
    assert probe.counts["fonts.load"] == probe.counts["audio.start"] == probe.counts["camera.start"] == 1
    assert probe.config == MusicControllerConfig()
    assert all(fonts is probe.fonts for _, _, _, fonts in probe.views)
    assert_cleanup(probe)


@pytest.mark.parametrize("point", ["fonts.load", "audio.construct", "audio.start", "tracker.construct",
                                   "router.construct", "motion.construct", "gesture.construct",
                                   "controller.construct", "controller.bootstrap", "execute.bootstrap"])
def test_startup_failure_never_constructs_camera(monkeypatch, tmp_path, capsys, point):
    probe = runtime(monkeypatch, tmp_path, failures={point: RuntimeError("primary " + point)})
    assert app.main(probe.argv) == 1
    assert probe.counts["camera.construct"] == probe.counts["camera.start"] == 0
    assert probe.counts["audio.close"] == len(probe.audios)
    assert probe.counts["tracker.close"] == len(probe.models)
    assert probe.counts["controller.shutdown"] == len(probe.controllers)
    error = capsys.readouterr().err
    assert "primary " + point in error and "Traceback" not in error


@pytest.mark.parametrize("point", ["camera.construct", "camera.start"])
def test_camera_startup_failure_closes_earlier_resources(monkeypatch, tmp_path, capsys, point):
    probe = runtime(monkeypatch, tmp_path, failures={point: RuntimeError("primary " + point)})
    assert app.main(probe.argv) == 1
    assert_cleanup(probe, camera=point == "camera.start")
    assert "primary " + point in capsys.readouterr().err


def test_replay_older_idle_and_equal_timestamp_sequences(monkeypatch, tmp_path):
    first, second, third = frame(0, 1.0), frame(4, 1.0), frame(19, 1.12)
    frames = [None, first, first, None, second, first, third]
    observations = [(observed_hand(timestamp),) for timestamp in (1.0, 1.0, 1.12)]
    probe = runtime(monkeypatch, tmp_path, frames, observations)
    assert app.main(probe.argv) == 0
    assert [timestamp for _, timestamp in probe.tracker_calls] == [1.0, 1.0, 1.12]
    assert [update.timestamp_s for update in probe.gesture_updates] == [1.0, 1.0, 1.12]
    assert len(probe.routed) == len(probe.music_updates) == len(probe.views) == 3
    assert probe.after_sequences == [-1, -1, 0, 0, 0, 4, 4]
    assert len(probe.sleeps) == 4 and all(0 < seconds <= 0.05 for seconds in probe.sleeps)
    assert probe.gesture_updates[1].event is None
    assert probe.gesture_updates[2].event.type is GestureEventType.ENTER


@pytest.mark.parametrize("mode,roles,play_label", [("two", "normal", "Right"), ("two", "swapped", "Left"),
                                                  ("one", "normal", "Right"), ("one", "swapped", "Left")])
def test_accepted_role_routing_and_play_only_features(monkeypatch, tmp_path, mode, roles, play_label):
    frames = [frame(index, timestamp) for index, timestamp in enumerate((0.0, 0.12))]
    hands = [tuple(observed_hand(timestamp, label) for label in ("Left", "Right")) for timestamp in (0.0, 0.12)]
    probe = runtime(monkeypatch, tmp_path, frames, hands)
    assert app.main([*probe.argv, "--hand-mode", mode, "--hand-roles", roles, "--camera", "3"]) == 0
    assert probe.config.hand_mode is (HandMode.TWO_HAND if mode == "two" else HandMode.ONE_HAND)
    assert probe.config.hand_roles is (HandRoles.NORMAL if roles == "normal" else HandRoles.SWAPPED)
    assert probe.config == MusicControllerConfig(hand_mode=probe.config.hand_mode, hand_roles=probe.config.hand_roles)
    assert probe.cameras == [3]
    for source, routed, (sent, motion), (feature_hand, feature_motion, features), (recognized, _) in zip(
        hands, probe.routed, probe.motion_updates, probe.features, probe.predictions,
    ):
        assert routed.play is next(hand for hand in source if hand.handedness == play_label)
        assert sent is feature_hand is routed.play and feature_motion is motion
        assert recognized is features and recognized.handedness == play_label
        assert routed.expression is (None if mode == "one" else next(hand for hand in source if hand.handedness != play_label))
    assert all(view[1] is routed and view[2] is update.state
               for view, routed, update in zip(probe.views, probe.routed, probe.music_updates))
    assert probe.music_updates[-1].state.is_playing
    if mode == "one":
        assert all(update.state.expression_value == 100 for update in probe.music_updates)


def test_one_hand_works_with_only_configured_play_hand(monkeypatch, tmp_path):
    frames = [frame(index, timestamp) for index, timestamp in enumerate((0.0, 0.12))]
    probe = runtime(monkeypatch, tmp_path, frames, [(observed_hand(f.timestamp_s),) for f in frames])
    assert app.main([*probe.argv, "--hand-mode", "one"]) == 0
    assert all(routed.expression is None for routed in probe.routed)
    assert probe.music_updates[-1].state.expression_value == 100


def test_missing_play_resets_motion_and_preserves_release_dwell(monkeypatch, tmp_path):
    timestamps = (0.0, 0.12, 0.13, 0.30, 0.31)
    frames = [frame(index, timestamp) for index, timestamp in enumerate(timestamps)]
    observations = [(observed_hand(timestamp),) if index < 2 else (observed_hand(timestamp, "Left"),)
                    for index, timestamp in enumerate(timestamps)]
    probe = runtime(monkeypatch, tmp_path, frames, observations)
    assert app.main(probe.argv) == 0
    assert len(probe.features) == len(probe.predictions) == 2
    assert probe.counts["motion.reset"] == 4  # Constructor, then three missing Play observations.
    assert probe.counts["gesture.unknown"] == 3
    assert probe.music_updates[2].state.is_playing and probe.music_updates[3].state.is_playing
    assert probe.gesture_updates[-1].event.type is GestureEventType.EXIT
    assert not probe.music_updates[-1].state.is_playing


def test_invalid_landmarks_are_one_no_hand_observation_then_session_continues(monkeypatch, tmp_path):
    frames = [frame(index, timestamp) for index, timestamp in enumerate((0.0, 0.12, 0.13, 0.14))]
    observations = [(observed_hand(f.timestamp_s),) for f in frames]
    observations[2] = InvalidLandmarksError("bad one-off landmarks")
    probe = runtime(monkeypatch, tmp_path, frames, observations)
    assert app.main(probe.argv) == 0
    assert probe.routed[2].play is probe.routed[2].expression is None
    assert probe.counts["gesture.unknown"] == 1
    assert probe.music_updates[-1].state.is_playing
    assert len(probe.music_updates) == 4


def test_no_new_frame_does_not_advance_expression_fade(monkeypatch, tmp_path):
    observations = [(observed_hand(0, "Left"),), (), ()]
    frames = [frame(0, 0), frame(1, 0.1), None, frame(1, 0.1), frame(2, 0.1)]
    probe = runtime(monkeypatch, tmp_path, frames, observations)
    assert app.main(probe.argv) == 0
    assert len(probe.music_updates) == 3
    assert len({update.state.expression_value for update in probe.music_updates}) == 1
    assert len(probe.sleeps) == 2


def test_bootstrap_commands_are_sent_once_without_manual_duplicates(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path)
    assert app.main(probe.argv) == 0
    assert probe.counts["controller.bootstrap"] == probe.counts["execute.bootstrap"] == 1
    assert probe.batches[0][1] is probe.bootstrap.commands
    assert probe.midi[:3] == [("program_change", 0), ("pitch_bend", 8192), ("expression", 0)]
    assert probe.counts["audio.program_change"] == 1


def test_original_command_tuple_and_order_reach_accepted_executor(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path)
    commands = (MusicCommand(MusicCommandType.NOTE_OFF, 60), MusicCommand(MusicCommandType.PITCH_BEND, 8192),
                MusicCommand(MusicCommandType.PROGRAM_CHANGE, 40))
    probe.order_override = commands
    assert app.main(probe.argv) == 0
    assert next(batch for phase, batch in probe.batches if phase == "update") is commands
    assert probe.midi[3:6] == [("note_off", 60), ("pitch_bend", 8192), ("program_change", 40)]


@pytest.mark.parametrize("key", [ord("q"), ord("Q"), 27])
def test_exit_keys_stop_active_note_and_close_in_musical_order(monkeypatch, tmp_path, key):
    frames = [frame(index, timestamp) for index, timestamp in enumerate((0.0, 0.12))]
    probe = runtime(monkeypatch, tmp_path, frames, [(observed_hand(f.timestamp_s),) for f in frames], keys=[-1, key])
    assert app.main(probe.argv) == 0
    assert_cleanup(probe)
    names = [event[0] for event in probe.events]
    start = names.index("controller.shutdown")
    assert names[start:] == ["controller.shutdown", "execute.shutdown", "audio.note_off",
                             "audio.all_notes_off", "audio.pitch_bend", "audio.close", "tracker.close",
                             "camera.close", "windows.destroy"]
    assert not probe.shutdown.state.is_playing and probe.shutdown.state.active_note is None
    assert probe.midi[-3:] == [("note_off", probe.music_updates[-1].state.active_note),
                             ("all_notes_off",), ("pitch_bend", 8192)]


def test_space_has_no_capture_behavior(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path, [None, frame(0, 0.0)], [()], keys=[32, ord("q")])
    assert app.main(probe.argv) == 0
    assert probe.counts["tracker.process"] == probe.counts["controller.update"] == 1


@pytest.mark.parametrize("point", ["camera.get_latest", "tracker.process", "features.extract",
                                   "gesture.recognize", "gesture.update", "controller.update",
                                   "execute.update", "hud.render", "window.show"])
def test_runtime_exception_uses_safe_shutdown_and_no_traceback(monkeypatch, tmp_path, capsys, point):
    probe = runtime(monkeypatch, tmp_path, observations=[(observed_hand(0),)],
                    failures={point: RuntimeError("primary " + point)})
    assert app.main(probe.argv) == 1
    assert_cleanup(probe)
    assert probe.counts["execute.shutdown"] == 1
    error = capsys.readouterr().err
    assert error.splitlines()[0] == "MusicPower error: primary " + point
    assert "Traceback" not in error


@pytest.mark.parametrize("point", ["controller.shutdown", "execute.shutdown", "audio.close",
                                   "tracker.close", "camera.close", "windows.destroy"])
def test_each_cleanup_failure_does_not_skip_later_cleanup(monkeypatch, tmp_path, capsys, point):
    probe = runtime(monkeypatch, tmp_path, failures={point: RuntimeError("cleanup " + point)})
    assert app.main(probe.argv) == 1
    assert_cleanup(probe)
    assert "cleanup " + point in capsys.readouterr().err


def test_primary_exception_identity_survives_multiple_cleanup_failures(monkeypatch, tmp_path):
    primary = RuntimeError("primary tracker failure")
    failures = {"tracker.process": primary, "execute.shutdown": RuntimeError("shutdown failure"),
                "audio.close": RuntimeError("audio cleanup failure"),
                "tracker.close": RuntimeError("tracker cleanup failure"),
                "camera.close": RuntimeError("camera cleanup failure"),
                "windows.destroy": RuntimeError("window cleanup failure")}
    probe = runtime(monkeypatch, tmp_path, failures=failures)
    with pytest.raises(RuntimeError) as error:
        app._run(app.build_parser().parse_args(probe.argv))
    assert error.value is primary
    assert all(text in " ".join(primary.__notes__) for text in ("shutdown failure", "audio cleanup failure",
                                                               "tracker cleanup failure", "camera cleanup failure",
                                                               "window cleanup failure"))
    assert_cleanup(probe)


def test_primary_error_stays_first_in_cli_diagnostics(monkeypatch, tmp_path, capsys):
    probe = runtime(monkeypatch, tmp_path, failures={"tracker.process": RuntimeError("primary tracker failure"),
                                                   "audio.close": RuntimeError("secondary close failure")})
    assert app.main(probe.argv) == 1
    error = capsys.readouterr().err
    assert error.splitlines()[0] == "MusicPower error: primary tracker failure"
    assert "secondary close failure" in error and "Traceback" not in error


def test_keyboard_interrupt_still_attempts_all_musical_cleanup(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path, failures={"tracker.process": KeyboardInterrupt()})
    with pytest.raises(KeyboardInterrupt):
        app._run(app.build_parser().parse_args(probe.argv))
    assert_cleanup(probe)


def test_pillow_is_direct_and_foundation_dependencies_are_preserved():
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as stream:
        dependencies = tomllib.load(stream)["project"]["dependencies"]
    assert dependencies == ["mediapipe==0.10.35", "numpy", "opencv-contrib-python>=4,<5",
                            "pyFluidSynth==1.4.0", "Pillow>=11,<13", "PySide6==6.11.2"]


def test_runtime_and_hud_imports_have_no_resource_or_write_side_effects():
    root = Path(__file__).resolve().parents[1]
    script = r"""
import builtins
import cv2
from PIL import ImageFont
import musicpower.music.audio as audio
import musicpower.vision.tracker as tracker
import musicpower.vision.two_hand_tracker as two
def forbidden(*args, **kwargs):
    raise AssertionError('import performed a resource operation')
cv2.VideoCapture = forbidden
cv2.imshow = forbidden
cv2.namedWindow = forbidden
cv2.destroyAllWindows = forbidden
ImageFont.truetype = forbidden
audio.FluidSynthAudioEngine = forbidden
audio._load_fluidsynth_module = forbidden
tracker.LatestFrameCamera = forbidden
two.TwoHandTracker = forbidden
original_open = builtins.open
def read_only_open(file, mode='r', *args, **kwargs):
    if any(flag in mode for flag in 'wax+'):
        forbidden()
    return original_open(file, mode, *args, **kwargs)
builtins.open = read_only_open
import musicpower.music.hud
import musicpower.music_app
print('music runtime import is inert')
"""
    result = subprocess.run([sys.executable, "-c", script], cwd=root,
                            env={**os.environ, "PYTHONPATH": str(root / "src"), "PYTHONDONTWRITEBYTECODE": "1"},
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "music runtime import is inert"


def test_module_help_needs_no_hardware_model_or_soundfont():
    result = subprocess.run([sys.executable, "-m", "musicpower.music_app", "--help"],
                            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert "--hand-mode {two,one}" in result.stdout and "--hand-roles {normal,swapped}" in result.stdout
