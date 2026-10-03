"""Deterministic application integration: no webcam, model, GUI or network."""

from dataclasses import fields
import importlib
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from musicpower.vision.capture import CaptureController, CaptureState
from musicpower.vision.features import extract_features
from musicpower.vision.models import (
    CameraFrame, HandFeatures, HandFrame, InvalidLandmarksError, normalize_landmarks,
)
from musicpower.vision.motion import MotionEstimator
from musicpower.vision.storage import load_sample
from musicpower.vision.topology import HAND_CONNECTIONS


def hand(timestamp=0.0, *, wrist_x=0.4, pose_offset=0.0, handedness="Right"):
    pose = np.zeros((21, 3), dtype=np.float32)
    pose[5] = (-0.5, 0.8, 0.0)
    pose[9] = (0.0, 1.0, 0.0)
    pose[13] = (0.3, 0.9, 0.0)
    pose[17] = (0.6, 0.7, 0.0)
    for tip, base in ((4, 1), (8, 5), (12, 9), (16, 13), (20, 17)):
        for index in range(base + 1, tip + 1):
            pose[index] = pose[base] + (0.0, (index - base) * 0.3, -0.02)
    pose[4, 0] += pose_offset
    raw = pose * np.float32(0.1) + np.array([wrist_x, 0.5, -0.1], np.float32)
    return HandFrame(timestamp, handedness, raw, normalize_landmarks(raw), raw[0])


def camera_frame(sequence, timestamp):
    return CameraFrame(sequence, timestamp, np.zeros((240, 320, 3), np.uint8))


def stable_frames(count=15, divisor=20):
    return [camera_frame(index, index / divisor) for index in range(count)]


def runtime(monkeypatch, tmp_path, frames, observations, keys=None, *, clocks=None):
    """Replace external boundaries, keeping motion/features/capture/storage real."""
    app = importlib.import_module("musicpower.app")
    keys = list(keys if keys is not None else [-1] * (len(frames) - 1) + [ord("q")])
    probe = SimpleNamespace(
        app=app, cursor=0, now=0.0, rendered=[], windows=[], sleeps=[],
        destroyed=0, tracker_calls=[], after_sequences=[], requests=[],
        updates=[], samples=[], camera_closed=0, tracker_closed=0,
        camera_started=0, model_paths=[], camera_indices=[],
    )
    frame_iterator = iter(frames)
    observation_iterator = iter(observations)

    class Camera:
        def __init__(self, index):
            probe.camera_indices.append(index)

        def start(self):
            probe.camera_started += 1

        def get_latest(self, *, after_sequence):
            probe.after_sequences.append(after_sequence)
            frame = next(frame_iterator)
            probe.cursor += 1
            if clocks is not None:
                probe.now = clocks[probe.cursor - 1]
            elif frame is not None:
                probe.now = frame.timestamp_s
            return frame

        def close(self):
            probe.camera_closed += 1

    class Tracker:
        def __init__(self, model_path):
            probe.model_paths.append(model_path)

        def process_bgr(self, bgr, timestamp_s):
            probe.tracker_calls.append(timestamp_s)
            observation = next(observation_iterator)
            if isinstance(observation, Exception):
                raise observation
            return observation

        def close(self):
            probe.tracker_closed += 1

    class Capture(CaptureController):
        def request(self, label, timestamp_s):
            probe.requests.append((label, timestamp_s))
            return super().request(label, timestamp_s)

        def update(self, features, timestamp_s):
            probe.updates.append((features, timestamp_s))
            sample = super().update(features, timestamp_s)
            if sample is not None:
                probe.samples.append(sample)
            return sample

    def create_capture():
        probe.capture = Capture()
        return probe.capture

    def render(bgr, hand_frame, features, state, label, fps, message=None,
               gesture_update=None, recognizer_mode=None):
        probe.rendered.append(SimpleNamespace(
            hand=hand_frame, features=features, state=state, label=label,
            fps=fps, message=message, gesture_update=gesture_update,
        ))
        return bgr.copy()

    def destroy():
        probe.destroyed += 1

    monkeypatch.setattr(app, "LatestFrameCamera", Camera)
    monkeypatch.setattr(app, "HandTracker", Tracker)
    monkeypatch.setattr(app, "CaptureController", create_capture)
    monkeypatch.setattr(app, "render_debug_frame", render)
    monkeypatch.setattr(app.time, "monotonic", lambda: probe.now)
    monkeypatch.setattr(app.time, "sleep", probe.sleeps.append)
    monkeypatch.setattr(app.cv2, "imshow", lambda title, image: probe.windows.append(title))
    monkeypatch.setattr(app.cv2, "waitKey", lambda delay: keys.pop(0))
    monkeypatch.setattr(app.cv2, "destroyAllWindows", destroy)
    model = tmp_path / "fake-model.task"
    model.touch()  # Only a regular-file preflight fixture; the fake never loads it.
    probe.data_dir = tmp_path / "samples"
    probe.argv = ["--model", str(model), "--data-dir", str(probe.data_dir)]
    return probe


def assert_cleaned(probe):
    assert probe.camera_closed == 1
    assert probe.tracker_closed == 1
    assert probe.destroyed == 1


def assert_features_equal(actual, expected):
    for field in fields(HandFeatures):
        left, right = getattr(actual, field.name), getattr(expected, field.name)
        if isinstance(right, np.ndarray):
            np.testing.assert_array_equal(left, right)
            assert left.dtype == np.float32
        else:
            assert left == right


def test_synthetic_stable_pipeline_round_trip(monkeypatch, tmp_path):
    frames = stable_frames()
    hands = [hand(frame.timestamp_s) for frame in frames]
    keys = [32] + [-1] * (len(frames) - 2) + [ord("q")]
    probe = runtime(monkeypatch, tmp_path, frames, hands, keys)
    assert probe.app.main(probe.argv) == 0
    assert_cleaned(probe)
    assert len(probe.samples) == 1
    assert probe.capture.state is CaptureState.ACCEPTED
    metadata = list(probe.data_dir.glob("*.json"))
    assert len(metadata) == len(list(probe.data_dir.glob("*.npz"))) == 1
    assert sorted(path.suffix for path in probe.data_dir.iterdir()) == [".json", ".npz"]
    loaded = load_sample(metadata[0])  # Real hard-link publication and real load.
    assert loaded.schema_version == "0.1"
    assert loaded.label == "OPEN_PALM"
    assert loaded.handedness == "Right"
    assert loaded.capture_timestamp_s == 0.5
    assert loaded.stability.frame_count == 10
    assert loaded.stability.valid_fraction == 1.0
    assert loaded.stability.duration_s == 0.5
    assert loaded.stability.is_stable
    assert loaded.stability.wrist_radius == loaded.stability.pose_rms == 0.0
    # Identical poses tie: the earliest captured real frame is the representative.
    estimator = MotionEstimator()
    estimator.update(hands[0])
    expected = extract_features(hands[1], estimator.update(hands[1]))
    assert expected.timestamp_s == 0.05
    assert_features_equal(loaded.features, expected)
    assert_features_equal(loaded.features, probe.samples[0].features)


def test_pose_medoid_round_trip_retains_coherent_real_frame(monkeypatch, tmp_path):
    frames = stable_frames(count=14, divisor=26)
    hands = [hand(frame.timestamp_s, pose_offset=index * 0.001)
             for index, frame in enumerate(frames)]
    probe = runtime(monkeypatch, tmp_path, frames, hands,
                    [32] + [-1] * 12 + [ord("q")])
    assert probe.app.main(probe.argv) == 0
    loaded = load_sample(next(probe.data_dir.glob("*.json")))
    # Thirteen monotonically varying poses: the seventh is the exact median.
    assert loaded.features.timestamp_s == 7 / 26
    estimator = MotionEstimator()
    for frame in hands[:7]:
        estimator.update(frame)
    expected = extract_features(hands[7], estimator.update(hands[7]))
    assert_features_equal(loaded.features, expected)
    assert loaded.capture_timestamp_s == 0.5
    assert loaded.stability.frame_count == 13


@pytest.mark.parametrize("kind", ["unstable", "no_hand", "insufficient"])
def test_rejected_pipeline_creates_no_storage_record(monkeypatch, tmp_path, kind):
    frames = stable_frames(count=12)
    observations = [hand(frame.timestamp_s, wrist_x=0.1 + 0.05 * index)
                    if kind == "unstable" else None
                    for index, frame in enumerate(frames)]
    if kind == "insufficient":
        observations[:5] = [hand(frame.timestamp_s) for frame in frames[:5]]
    probe = runtime(monkeypatch, tmp_path, frames, observations,
                    [32] + [-1] * 10 + [ord("q")])
    saves = []
    monkeypatch.setattr(probe.app, "save_sample", lambda *args: saves.append(args))
    assert probe.app.main(probe.argv) == 0
    expected = (CaptureState.REJECTED_UNSTABLE if kind == "unstable"
                else CaptureState.REJECTED_NO_HAND)
    assert probe.capture.state is expected
    assert saves == probe.samples == []
    assert not probe.data_dir.exists()


def test_new_sequences_only_duplicates_and_gaps_are_safe(monkeypatch, tmp_path):
    first, second, third = [camera_frame(sequence, timestamp)
                            for sequence, timestamp in ((0, 0.0), (4, 0.1), (19, 0.2))]
    probe = runtime(monkeypatch, tmp_path, [first, second, second, None, first, third],
                    [hand(0.0), hand(0.1), hand(0.2)])
    assert probe.app.main(probe.argv) == 0
    assert probe.tracker_calls == [0.0, 0.1, 0.2]
    assert probe.after_sequences == [-1, 0, 4, 4, 4, 4]
    assert len(probe.rendered) == 3
    assert len(probe.updates) == 3
    assert len(probe.sleeps) == 3 and all(delay >= 0.001 for delay in probe.sleeps)


@pytest.mark.parametrize("lost", [None, InvalidLandmarksError("unsafe scale")])
def test_hand_loss_clears_motion_features_and_active_observation(monkeypatch, tmp_path, lost):
    frames = stable_frames(count=4)
    probe = runtime(monkeypatch, tmp_path, frames,
                    [hand(0.0), hand(0.05, wrist_x=0.5), lost, hand(0.15, wrist_x=0.8)],
                    [32, -1, -1, ord("q")])
    assert probe.app.main(probe.argv) == 0
    assert np.linalg.norm(probe.rendered[1].features.wrist_velocity) > 0
    assert probe.rendered[2].hand is probe.rendered[2].features is None
    assert probe.updates[2] == (None, 0.1)
    np.testing.assert_array_equal(probe.rendered[3].features.wrist_velocity, [0, 0, 0])
    assert probe.rendered[3].features.wrist_acceleration is None
    assert probe.capture.state is CaptureState.CAPTURING


def test_space_requests_window_without_immediate_save(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path, stable_frames(count=2),
                    [hand(0.0), hand(0.05)], [32, ord("q")])
    saves = []
    monkeypatch.setattr(probe.app, "save_sample", lambda *args: saves.append(args))
    assert probe.app.main(probe.argv) == 0
    assert probe.requests == [("OPEN_PALM", 0.0)]
    assert probe.capture.state is CaptureState.CAPTURING
    assert saves == []


def test_accepted_sample_saves_once_despite_subsequent_frames(monkeypatch, tmp_path):
    frames = stable_frames(count=20)
    probe = runtime(monkeypatch, tmp_path, frames,
                    [hand(frame.timestamp_s) for frame in frames],
                    [32] + [-1] * 18 + [ord("q")])
    real_save, saves = probe.app.save_sample, []

    def save(sample, root):
        saves.append((sample, root))
        return real_save(sample, root)

    monkeypatch.setattr(probe.app, "save_sample", save)
    assert probe.app.main(probe.argv) == 0
    assert len(saves) == len(probe.samples) == 1
    assert saves[0][1] == probe.data_dir
    assert probe.rendered[-1].state is CaptureState.ACCEPTED


def test_storage_failure_is_fatal_without_success_message(monkeypatch, tmp_path, capsys):
    frames = stable_frames(count=12)
    probe = runtime(monkeypatch, tmp_path, frames,
                    [hand(frame.timestamp_s) for frame in frames],
                    [32] + [-1] * 10 + [ord("q")])

    def failing_save(sample, root):
        raise OSError("hard links unavailable")

    monkeypatch.setattr(probe.app, "save_sample", failing_save)
    assert probe.app.main(probe.argv) != 0
    output = capsys.readouterr()
    assert "hard links unavailable" in output.err
    assert "sav" in output.err.lower()
    assert "Traceback" not in output.err
    assert "saved" not in output.out.lower()
    assert all("saved" not in (view.message or "").lower() for view in probe.rendered)
    assert_cleaned(probe)


@pytest.mark.parametrize("key", [ord("Q"), ord("q"), 27])
def test_exit_keys_release_all_resources(monkeypatch, tmp_path, key):
    probe = runtime(monkeypatch, tmp_path, [camera_frame(0, 0.0)], [None], [key])
    assert probe.app.main(probe.argv) == 0
    assert_cleaned(probe)


@pytest.mark.parametrize("failure", [ValueError("programming defect"), RuntimeError("unexpected")])
def test_unrelated_tracker_exceptions_propagate_after_cleanup(monkeypatch, tmp_path, failure):
    probe = runtime(monkeypatch, tmp_path, [camera_frame(0, 0.0)], [failure])
    with pytest.raises(type(failure), match=str(failure)):
        probe.app.main(probe.argv)
    assert_cleaned(probe)


def test_space_debounce_counts_quiet_time_since_every_event():
    app = importlib.import_module("musicpower.app")
    last_seen = None
    intentions = []
    for timestamp in (0.0, 0.1, 0.29, 0.31, 0.6, 0.9, 1.01, 1.35):
        intentional, last_seen = app._space_event(timestamp, last_seen)
        intentions.append(intentional)
        assert last_seen == timestamp  # Ignored repeats extend the quiet deadline.
    assert intentions == [True, False, False, False, False, True, False, True]


def test_space_debounce_allows_exact_quiet_interval():
    app = importlib.import_module("musicpower.app")
    assert app._space_event(0.3, 0.0) == (True, 0.3)
    assert app._space_event(0.299, 0.0) == (False, 0.299)


def test_held_space_does_not_restart_after_acceptance(monkeypatch, tmp_path):
    frames = stable_frames(count=40)
    keys = [32] * 20 + [-1] * 6 + [32] + [-1] * 12 + [ord("q")]
    probe = runtime(monkeypatch, tmp_path, frames,
                    [hand(frame.timestamp_s) for frame in frames], keys)
    assert probe.app.main(probe.argv) == 0
    assert probe.requests == [("OPEN_PALM", 0.0), ("OPEN_PALM", 1.3)]
    assert len(probe.samples) == 2
    assert len(list(probe.data_dir.glob("*.json"))) == 2


def test_debounce_uses_monotonic_events_even_without_new_frames(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path,
                    [camera_frame(0, 0.0), None, None, camera_frame(7, 0.8)],
                    [None, None], [32, 32, 32, 32], clocks=[0.0, 0.2, 0.4, 0.8])
    # End on the next idle loop after the later intentional event.
    probe_frames = probe.app.LatestFrameCamera.get_latest
    calls = 0

    def latest(camera, *, after_sequence):
        nonlocal calls
        calls += 1
        if calls == 5:
            return None
        return probe_frames(camera, after_sequence=after_sequence)

    original_wait = probe.app.cv2.waitKey
    monkeypatch.setattr(probe.app.LatestFrameCamera, "get_latest", latest)
    monkeypatch.setattr(probe.app.cv2, "waitKey",
                        lambda delay: ord("q") if calls == 5 else original_wait(delay))
    assert probe.app.main(probe.argv) == 0
    assert probe.requests == [("OPEN_PALM", 0.0), ("OPEN_PALM", 0.8)]
    assert len(probe.updates) == 2  # Idle iterations never fabricate observations.


def test_processing_fps_uses_actual_processing_clock(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path, stable_frames(count=4), [None] * 4,
                    clocks=[1.0, 1.0, 0.9, 1.4])
    assert probe.app.main(probe.argv) == 0
    assert [view.fps for view in probe.rendered] == pytest.approx([0, 0, 0, 2])
    assert all(title == "MusicPower Vision Core v0.1" for title in probe.windows)


@pytest.mark.parametrize("path_kind", ["missing", "directory"])
def test_model_preflight_rejects_invalid_path_before_resource_creation(
    monkeypatch, tmp_path, capsys, path_kind,
):
    probe = runtime(monkeypatch, tmp_path, [], [])
    path = tmp_path / "model-path"
    if path_kind == "directory":
        path.mkdir()
    assert probe.app.main(["--model", str(path)]) != 0
    output = capsys.readouterr()
    assert "model" in output.err.lower()
    assert str(path) in output.err
    assert "--model" in output.err and ".task" in output.err
    assert "Traceback" not in output.err
    assert probe.model_paths == probe.camera_indices == []
    assert probe.destroyed == 1


def test_camera_open_failure_is_clear_and_releases_camera(monkeypatch, tmp_path, capsys):
    probe = runtime(monkeypatch, tmp_path, [], [])

    def fail_start(camera):
        raise RuntimeError("Could not open camera 0")

    monkeypatch.setattr(probe.app.LatestFrameCamera, "start", fail_start)
    assert probe.app.main(probe.argv) != 0
    error = capsys.readouterr().err
    assert "camera 0" in error.lower()
    assert "Traceback" not in error
    assert probe.camera_closed == probe.destroyed == 1
    assert probe.tracker_closed == 0
    assert probe.model_paths == []


@pytest.mark.parametrize("failure", [OSError("unreadable model"), ValueError("bad model bundle")])
def test_tracker_construction_failure_cleans_camera(monkeypatch, tmp_path, capsys, failure):
    probe = runtime(monkeypatch, tmp_path, [], [])

    def fail_create(path):
        raise failure

    monkeypatch.setattr(probe.app, "HandTracker", fail_create)
    assert probe.app.main(probe.argv) != 0
    assert str(failure) in capsys.readouterr().err
    assert probe.camera_closed == probe.destroyed == 1
    assert probe.tracker_closed == 0


def test_ui_failure_is_clear_after_resource_cleanup(monkeypatch, tmp_path, capsys):
    probe = runtime(monkeypatch, tmp_path, [camera_frame(0, 0.0)], [None])

    def fail_show(*args):
        raise cv2.error("display unavailable")

    monkeypatch.setattr(probe.app.cv2, "imshow", fail_show)
    assert probe.app.main(probe.argv) != 0
    assert "display unavailable" in capsys.readouterr().err
    assert_cleaned(probe)


def test_cleanup_failure_does_not_prevent_other_cleanup(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path, [camera_frame(0, 0.0)], [None])

    def fail_close(tracker):
        probe.tracker_closed += 1
        raise RuntimeError("close failed")

    monkeypatch.setattr(probe.app.HandTracker, "close", fail_close)
    with pytest.raises(RuntimeError, match="close failed"):
        probe.app.main(probe.argv)
    assert_cleaned(probe)


def test_imports_have_no_camera_model_or_window_side_effects():
    script = """
import cv2
import mediapipe as mp
def forbidden(*args, **kwargs):
    raise AssertionError("import performed a runtime operation")
cv2.VideoCapture = forbidden
cv2.imshow = forbidden
cv2.waitKey = forbidden
cv2.waitKeyEx = forbidden
cv2.namedWindow = forbidden
cv2.destroyAllWindows = forbidden
mp.tasks.vision.HandLandmarker.create_from_options = forbidden
import musicpower
import musicpower.app
import musicpower.vision.debug_view
print("side-effect-free imports OK")
"""
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "side-effect-free imports OK"


def test_cli_defaults_match_contract():
    app = importlib.import_module("musicpower.app")
    args = app.build_parser().parse_args([])
    assert args.model == Path("models/hand_landmarker.task")
    assert args.camera == 0 and type(args.camera) is int
    assert args.label == "OPEN_PALM"
    assert args.data_dir == Path("data/samples")


def test_cli_explicit_values_are_preserved():
    app = importlib.import_module("musicpower.app")
    args = app.build_parser().parse_args([
        "--model", "custom/model.task", "--camera", "3", "--label", "CUSTOM_LABEL",
        "--data-dir", "custom/data",
    ])
    assert args.model == Path("custom/model.task")
    assert args.camera == 3 and type(args.camera) is int
    assert args.label == "CUSTOM_LABEL"
    assert args.data_dir == Path("custom/data")


def test_cli_camera_rejects_non_integer():
    app = importlib.import_module("musicpower.app")
    with pytest.raises(SystemExit) as error:
        app.build_parser().parse_args(["--camera", "webcam"])
    assert error.value.code == 2


def test_empty_label_fails_before_resource_creation(monkeypatch, tmp_path, capsys):
    probe = runtime(monkeypatch, tmp_path, [], [])
    assert probe.app.main(probe.argv + ["--label", "  "]) != 0
    assert "label" in capsys.readouterr().err.lower()
    assert probe.camera_indices == []


def drawing_calls(monkeypatch):
    calls = SimpleNamespace(points=[], lines=[], texts=[])
    monkeypatch.setattr(cv2, "circle",
                        lambda image, center, *args, **kwargs: calls.points.append(center))
    monkeypatch.setattr(cv2, "line",
                        lambda image, start, end, *args, **kwargs: calls.lines.append((start, end)))
    monkeypatch.setattr(cv2, "putText",
                        lambda image, text, *args, **kwargs: calls.texts.append(text))
    monkeypatch.setattr(cv2, "imshow", lambda *args: pytest.fail("pure render opened a window"))
    return calls


@pytest.mark.parametrize("state", list(CaptureState))
def test_debug_no_hand_tolerates_optional_features_and_every_capture_state(
    monkeypatch, state,
):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    image = np.zeros((240, 320, 3), np.uint8)
    result = debug.render_debug_frame(image, None, None, state, "OPEN_PALM", 0.0)
    assert result.shape == image.shape and result.dtype == np.uint8
    assert not np.shares_memory(result, image)
    assert calls.points == calls.lines == []
    text = "\n".join(calls.texts)
    assert "NO HAND" in text and state.value in text and "OPEN_PALM" in text
    assert "processing fps" in text.lower()


def test_debug_draws_all_raw_points_and_topology_without_mutating_inputs(monkeypatch):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    frame = hand(0.0)
    features = extract_features(frame, MotionEstimator().update(frame))
    image = np.full((240, 320, 3), 42, np.uint8)
    image_before, raw_before = image.copy(), frame.raw_landmarks.copy()
    normalized_before = frame.normalized_landmarks.copy()
    rendered = debug.render_debug_frame(
        image, frame, features, CaptureState.CAPTURING, "OPEN_PALM", 12.5, "Capturing",
    )
    np.testing.assert_array_equal(image, image_before)
    np.testing.assert_array_equal(frame.raw_landmarks, raw_before)
    np.testing.assert_array_equal(frame.normalized_landmarks, normalized_before)
    assert not np.shares_memory(rendered, image)
    assert len(calls.points) == 21
    assert calls.lines == [(calls.points[a], calls.points[b]) for a, b in HAND_CONNECTIONS]
    # Wrist is at raw image x=0.4/y=0.5, not normalized x=0/y=0.
    assert calls.points[0][0] > 100 and calls.points[0][1] > 100
    text = "\n".join(calls.texts)
    assert "Tracking: HAND" in text and "Right" in text
    assert "wrist" in text.lower() and "velocity" in text.lower()
    assert "12.5" in text and "Capturing" in text
    assert "relative" in text.lower()
    assert "m/s" not in text and "meters" not in text and "distance" not in text


@pytest.mark.parametrize("size", [(240, 320), (1, 1)])
def test_debug_clamps_out_of_range_coordinates_to_visible_bounds(monkeypatch, size):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    frame = hand(0.0, handedness=None)
    frame.raw_landmarks[1] = (-1e38, 1e38, 0)
    frame.raw_landmarks[2] = (1e38, -1e38, 0)
    before = frame.raw_landmarks.copy()
    height, width = size
    image = np.zeros((height, width, 3), np.uint8)
    debug.render_debug_frame(image, frame, None, CaptureState.READY, "LABEL", 0)
    assert len(calls.points) == 21
    assert calls.points[1] == (0, height - 1)
    assert calls.points[2] == (width - 1, 0)
    assert all(0 <= x < width and 0 <= y < height for x, y in calls.points)
    np.testing.assert_array_equal(frame.raw_landmarks, before)


def test_debug_no_hand_never_draws_stale_features(monkeypatch):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    frame = hand(0.0)
    stale = extract_features(frame, MotionEstimator().update(frame))
    debug.render_debug_frame(
        np.zeros((240, 320, 3), np.uint8), None, stale,
        CaptureState.REJECTED_NO_HAND, "OPEN_PALM", 0,
    )
    assert calls.points == calls.lines == []
    assert "NO HAND" in "\n".join(calls.texts)
    velocity = next(text for text in calls.texts if "velocity" in text.lower())
    assert "n/a" in velocity.lower()
