"""Synthetic observations and fake I/O; no camera, model, or participant data."""

from dataclasses import FrozenInstanceError, fields, replace
import importlib
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from musicpower.gesture import GestureLabel
from musicpower.gesture_ml import collector
from musicpower.gesture_ml.dataset import discover_dataset, load_dataset_sample, save_dataset_sample
from musicpower.gesture_ml.collector import (
    CollectionBlock, CollectorConfig, default_collection_plan,
)
from musicpower.vision.features import extract_features
from musicpower.vision.models import (
    CameraFrame, HandFrame, InvalidLandmarksError, MotionState, normalize_landmarks,
)
from musicpower.vision.stability import StabilityConfig, assess_stability


def test_default_plan_exact_order_counts_and_total():
    known = (GestureLabel.OPEN_PALM, GestureLabel.FIST,
             GestureLabel.VICTORY, GestureLabel.INDEX_UP)
    conditions = ("NEAR_FRONT", "MID_FRONT", "FAR_FRONT", "MID_LEFT", "MID_RIGHT")
    expected = [(label, condition, 6) for label in known for condition in conditions]
    expected += [(GestureLabel.UNKNOWN, condition, 10) for condition in (
        "THREE_FINGERS", "MIDDLE_ONLY", "OTHER_UNSUPPORTED",
    )]
    plan = default_collection_plan()
    assert isinstance(plan, tuple) and len(plan) == 23
    assert [(b.label, b.condition, b.target_count) for b in plan] == expected
    assert sum(b.target_count for b in plan) == 150
    assert default_collection_plan() == plan


def test_blocks_and_config_are_immutable():
    block = CollectionBlock(GestureLabel.FIST, "MID_FRONT", 6)
    with pytest.raises(FrozenInstanceError):
        block.target_count = 8
    config = CollectorConfig()
    with pytest.raises(FrozenInstanceError):
        config.min_accept_interval_s = 1


@pytest.mark.parametrize("count", [0, -1, 1.0, True, False, "6", None])
def test_invalid_block_target_rejected(count):
    with pytest.raises(ValueError, match="target_count"):
        CollectionBlock(GestureLabel.FIST, "MID_FRONT", count)


@pytest.mark.parametrize("label,condition", [
    ("FIST", "MID_FRONT"), (None, "MID_FRONT"),
    (GestureLabel.FIST, "THREE_FINGERS"),
    (GestureLabel.UNKNOWN, "MID_FRONT"),
    (GestureLabel.UNKNOWN, "UNSUPPORTED"),
    (GestureLabel.VICTORY, "MID_FRONT "),
    (GestureLabel.OPEN_PALM, None), (GestureLabel.OPEN_PALM, []),
])
def test_invalid_label_condition_rejected(label, condition):
    with pytest.raises(ValueError):
        CollectionBlock(label, condition, 1)


def test_config_defaults_and_valid_custom_values():
    config = CollectorConfig()
    assert config.stability == StabilityConfig()
    assert config.stability.window_s == 0.5
    assert config.min_accept_interval_s == 0.8
    custom = StabilityConfig(min_valid_frames=1, min_valid_fraction=1)
    assert CollectorConfig(custom, 0).stability is custom
    assert CollectorConfig(custom, 2.5).min_accept_interval_s == 2.5
    assert CollectionBlock(GestureLabel.FIST, "MID_FRONT", np.int64(2)).target_count == 2


@pytest.mark.parametrize("interval", [
    -0.001, float("nan"), float("inf"), -float("inf"),
    "0.8", None, True, 1j,
])
def test_invalid_cooldown_rejected(interval):
    with pytest.raises(ValueError, match="min_accept_interval_s"):
        CollectorConfig(min_accept_interval_s=interval)


def observation(sequence, timestamp, *, offset=0.0, wrist_x=0.4, handedness="Right"):
    pose = np.arange(63, dtype=np.float32).reshape(21, 3) / 100
    pose[0], pose[9] = (0, 0, 0), (0, 1, 0)
    pose[4, 0] += offset
    raw = pose * np.float32(0.1) + np.array(
        [wrist_x, 0.5, -0.1], np.float32,
    )
    hand = HandFrame(timestamp, handedness, raw, normalize_landmarks(raw), raw[0])
    features = extract_features(hand, MotionState(timestamp, np.full(3, sequence), None))
    camera = CameraFrame(sequence, timestamp, np.full((12, 17, 3), sequence % 256, np.uint8))
    return camera, hand, features


def no_hand(sequence, timestamp):
    camera, _, _ = observation(sequence, timestamp)
    return camera, None, None


def controller(*, targets=(1,), config=None, labels=None):
    labels = labels or [GestureLabel.FIST] * len(targets)
    plan = tuple(CollectionBlock(label, "MID_FRONT", count)
                 for label, count in zip(labels, targets))
    config = config or CollectorConfig(stability=StabilityConfig(min_valid_frames=1))
    return collector.CollectorController(plan, config)


def collect_window(control, observations):
    results = [control.update(*item) for item in observations]
    assert all(item is None for item in results[:-1])
    return results[-1]


def reference_medoid(observations):
    valid = [item for item in observations if item[2] is not None]
    poses = np.stack([item[2].normalized_landmarks for item in valid]).astype(np.float64)
    median = np.median(poses, axis=0)
    rms = np.sqrt(np.mean((poses - median) ** 2, axis=(1, 2)))
    return valid[int(np.argmin(rms))]


@pytest.mark.parametrize("offsets", [
    (0.0, 0.003, 0.001, 0.04, 0.02), (0.0, 0.02),
    (0.025, 0.01, 0.05), (0.02, 0.02, 0.02),
])
def test_medoid_parity_with_cr001_formula(offsets):
    control = controller()
    control.start_block()
    items = [observation(i + 1, t, offset=offset)
             for i, (t, offset) in enumerate(zip(np.linspace(0, 0.5, len(offsets)), offsets))]
    sample = collect_window(control, items)
    expected = reference_medoid(items)
    assert sample is not None
    assert sample.observation.sequence == expected[0].sequence
    np.testing.assert_array_equal(sample.observation.features.normalized_landmarks,
                                  expected[2].normalized_landmarks)


def test_medoid_tie_earliest_valid_and_no_handedness_majority_override():
    config = CollectorConfig(StabilityConfig(min_valid_frames=1, min_valid_fraction=0.5))
    control = controller(config=config)
    control.start_block()
    items = [no_hand(0, 0), observation(1, 0.1, handedness=None),
             observation(2, 0.2), observation(3, 0.3), observation(4, 0.5)]
    sample = collect_window(control, items)
    assert sample.observation.sequence == 1
    assert sample.observation.hand_frame.handedness is None
    assert sample.observation.features.handedness is None
    assert sample.stability.frame_count == 4
    assert sample.stability.valid_fraction == 0.8


def test_medoid_image_hand_and_features_share_one_observation_not_completion():
    control = controller()
    control.start_block()
    items = [observation(1, 0, offset=0.01), observation(2, 0.25, offset=0),
             observation(3, 0.5, offset=0.04)]
    sample = collect_window(control, items)
    selected = sample.observation
    assert selected.sequence == 1
    assert np.all(selected.bgr == 1)
    assert selected.timestamp_s == selected.hand_frame.timestamp_s == selected.features.timestamp_s == 0
    assert sample.capture_timestamp_s == 0.5
    assert sample.block.label is GestureLabel.FIST
    for actual, expected in ((selected.hand_frame, items[0][1]),
                             (selected.features, items[0][2])):
        for field in fields(expected):
            left, right = getattr(actual, field.name), getattr(expected, field.name)
            if isinstance(right, np.ndarray):
                np.testing.assert_array_equal(left, right)
            else:
                assert left == right


def test_internal_snapshot_survives_later_source_buffer_and_array_mutation():
    control = controller()
    control.start_block()
    first = observation(1, 0)
    original = {"bgr": first[0].bgr.copy(), "raw": first[1].raw_landmarks.copy(),
                "pose": first[2].normalized_landmarks.copy(),
                "velocity": first[2].wrist_velocity.copy()}
    assert control.update(*first) is None
    first[0].bgr[:] = 255
    first[1].raw_landmarks[:] = -9
    first[1].normalized_landmarks[:] = -9
    first[2].normalized_landmarks[:] = -9
    first[2].wrist_velocity[:] = -9
    sample = control.update(*observation(2, 0.5))
    assert sample.observation.sequence == 1
    np.testing.assert_array_equal(sample.observation.bgr, original["bgr"])
    np.testing.assert_array_equal(sample.observation.hand_frame.raw_landmarks, original["raw"])
    np.testing.assert_array_equal(sample.observation.features.normalized_landmarks, original["pose"])
    np.testing.assert_array_equal(sample.observation.features.wrist_velocity, original["velocity"])
    assert not np.shares_memory(sample.observation.bgr, first[0].bgr)


def test_default_stable_half_second_window_accepted_once():
    control = controller(config=CollectorConfig())
    control.start_block()
    items = [observation(i, t) for i, t in enumerate(np.linspace(0, 0.5, 10))]
    sample = collect_window(control, items)
    assert sample is not None and sample.stability.is_stable
    assert sample.stability.frame_count == 10 and sample.stability.duration_s == 0.5
    assert control.total_accepted == 1 and control.block_counts == (1,)
    assert control.state is collector.CollectorState.SESSION_COMPLETE
    assert control.update(*observation(11, 1)) is None
    assert control.update(*items[-1]) is None
    assert control.block_counts == (1,)


@pytest.mark.parametrize("kind", ["insufficient_count", "insufficient_fraction", "no_hand",
                                      "wrist", "pose"])
def test_rejected_window_does_not_increment_target(kind):
    control = controller(targets=(2,), config=CollectorConfig())
    control.start_block()
    if kind == "insufficient_count":
        items = [observation(0, 0), observation(1, 0.5)]
    else:
        items = [observation(i, t, wrist_x=(0.6 if i % 2 else 0.4) if kind == "wrist" else 0.4,
                             offset=(2 if i % 2 else 0) if kind == "pose" else 0)
                 for i, t in enumerate(np.linspace(0, 0.5, 15))]
        if kind in ("insufficient_fraction", "no_hand"):
            items = [no_hand(i, item[0].timestamp_s) if kind == "no_hand" or i < 4 else item
                     for i, item in enumerate(items)]
    assert collect_window(control, items) is None
    assert control.total_accepted == 0 and control.block_counts == (0,)
    expected_state = (collector.CollectorState.REJECTED_UNSTABLE if kind in ("wrist", "pose")
                      else collector.CollectorState.REJECTED_NO_HAND)
    assert control.state is expected_state


def test_every_new_observation_including_no_hand_counts_denominator(monkeypatch):
    config = CollectorConfig(StabilityConfig(min_valid_frames=10, min_valid_fraction=0.8))
    control = controller(config=config)
    control.start_block()
    items = [no_hand(i, t) if i < 3 else observation(i, t)
             for i, t in enumerate(np.linspace(0, 0.5, 15))]
    calls = []
    real_assess = assess_stability

    def assess(valid, total, duration, passed_config):
        calls.append((len(valid), total, duration, passed_config))
        return real_assess(valid, total, duration, passed_config)

    monkeypatch.setattr(collector, "assess_stability", assess)
    sample = collect_window(control, items)
    assert sample is not None
    assert calls == [(12, 15, 0.5, config.stability)]
    assert sample.stability.valid_fraction == 0.8


@pytest.mark.parametrize("stricter", [None, "wrist", "pose", "fraction", "count"])
def test_stability_threshold_equality_uses_accepted_assessment(stricter):
    items = [no_hand(0, 0), observation(1, 0.1, offset=0.01, wrist_x=0.41),
             observation(2, 0.25, offset=0.02), observation(3, 0.5)]
    valid = [item[2] for item in items if item[2] is not None]
    measured = assess_stability(valid, 4, 0.5, StabilityConfig())
    bounds = dict(min_valid_frames=3, min_valid_fraction=0.75,
                  max_wrist_radius=measured.wrist_radius, max_pose_rms=measured.pose_rms)
    if stricter == "wrist":
        bounds["max_wrist_radius"] -= 1e-6
    elif stricter == "pose":
        bounds["max_pose_rms"] -= 1e-6
    elif stricter == "fraction":
        bounds["min_valid_fraction"] += 1e-6
    elif stricter == "count":
        bounds["min_valid_frames"] += 1
    control = controller(config=CollectorConfig(StabilityConfig(**bounds)))
    control.start_block()
    result = collect_window(control, items)
    assert (result is not None) == (stricter is None)


def test_rejection_starts_fresh_window_without_accepted_cooldown():
    control = controller()
    control.start_block()
    assert collect_window(control, [no_hand(0, 0), no_hand(1, 0.5)]) is None
    assert control.update(*observation(2, 0.51)) is None
    assert control.update(*observation(3, 0.9)) is None
    sample = control.update(*observation(4, 1.01))
    assert sample is not None and sample.stability.duration_s == 0.5
    assert sample.stability.frame_count == 3 and control.total_accepted == 1


def test_cooldown_boundary_duplicates_and_independent_windows():
    control = controller(targets=(2,))
    control.start_block()
    assert collect_window(control, [observation(0, 0), observation(1, 0.5)]) is not None
    assert control.state is collector.CollectorState.COOLDOWN
    for item in (observation(2, 0.5), observation(3, 0.5), observation(4, 1.299999)):
        assert control.update(*item) is None
        assert control.state is collector.CollectorState.COOLDOWN
    assert control.update(*observation(5, 1.3)) is None
    assert control.state is collector.CollectorState.COLLECTING_WINDOW
    assert control.update(*observation(6, 1.3)) is None
    assert control.update(*observation(7, 1.799999)) is None
    sample = control.update(*observation(8, 1.8))
    assert sample is not None
    assert sample.stability.frame_count == 4 and sample.stability.duration_s == 0.5
    assert control.block_counts == (2,)


def test_new_sequence_equal_timestamp_counts_once_but_replay_and_old_are_ignored():
    control = controller()
    control.start_block()
    assert control.update(*observation(10, 0)) is None
    assert control.update(*observation(11, 0)) is None
    assert control.update(*no_hand(11, 100)) is None
    assert control.update(*no_hand(9, -100)) is None
    sample = control.update(*observation(12, 0.5))
    assert sample.stability.frame_count == 3 and sample.stability.valid_fraction == 1
    assert sample.stability.duration_s == 0.5


def test_enter_starts_block_and_repeated_enter_does_not_reset_window():
    control = controller()
    assert control.state is collector.CollectorState.IDLE_BLOCK
    assert control.update(*observation(0, 0)) is None
    control.start_block()
    assert control.update(*observation(1, 0.1)) is None
    control.start_block()
    assert control.update(*observation(2, 0.35)) is None
    control.start_block()
    sample = control.update(*observation(3, 0.6))
    assert sample is not None and sample.stability.frame_count == 3


def test_target_completion_advances_but_requires_enter_for_next_block():
    control = controller(targets=(1, 1), labels=[GestureLabel.FIST, GestureLabel.VICTORY])
    control.start_block()
    first = collect_window(control, [observation(0, 0), observation(1, 0.5)])
    assert first.block.label is GestureLabel.FIST
    assert control.state is collector.CollectorState.IDLE_BLOCK
    assert control.current_block.label is GestureLabel.VICTORY
    assert control.accepted_count == 0 and control.block_counts == (1, 0)
    assert control.update(*observation(2, 10)) is None
    assert control.update(*observation(3, 11)) is None
    control.start_block()
    second = collect_window(control, [observation(4, 11.1), observation(5, 11.6)])
    assert second.block.label is GestureLabel.VICTORY
    assert control.state is collector.CollectorState.SESSION_COMPLETE
    assert control.current_block is None and control.block_counts == (1, 1)
    control.start_block()
    assert control.update(*observation(6, 100)) is None
    assert control.total_accepted == control.total_target == 2


def test_cooldown_still_applies_when_enter_starts_next_block_early():
    control = controller(targets=(1, 1))
    control.start_block()
    assert collect_window(control, [observation(0, 0), observation(1, 0.5)]) is not None
    control.start_block()
    assert control.update(*observation(2, 0.6)) is None
    assert control.state is collector.CollectorState.COOLDOWN
    assert collect_window(control, [observation(3, 1.3), observation(4, 1.8)]) is not None
    assert control.block_counts == (1, 1)


def test_zero_cooldown_still_requires_separate_windows():
    control = controller(targets=(2,), config=CollectorConfig(
        StabilityConfig(min_valid_frames=1), min_accept_interval_s=0,
    ))
    control.start_block()
    assert collect_window(control, [observation(0, 0), observation(1, 0.5)]) is not None
    assert control.update(*observation(2, 0.5)) is None
    assert control.update(*observation(3, 1)) is not None
    assert control.block_counts == (2,)


@pytest.mark.parametrize("invalid", [-0.1, float("nan"), float("inf"), -float("inf")])
def test_invalid_new_timestamp_rejected_without_mutating_window_or_sequence(invalid):
    control = controller()
    control.start_block()
    assert control.update(*observation(0, 0)) is None
    broken = no_hand(1, 0)[0]
    object.__setattr__(broken, "timestamp_s", invalid)
    with pytest.raises(ValueError, match="timestamp_s"):
        control.update(broken, None, None)
    sample = control.update(*observation(1, 0.5))
    assert sample is not None and sample.stability.frame_count == 2
    assert control.block_counts == (1,)


@pytest.mark.parametrize("mismatch", ["missing_features", "missing_hand", "timestamp",
                                          "handedness", "pose", "wrist"])
def test_incoherent_observation_rejected_without_consuming_sequence(mismatch):
    control = controller()
    control.start_block()
    camera, hand, features = observation(0, 0)
    if mismatch == "missing_features":
        features = None
    elif mismatch == "missing_hand":
        hand = None
    elif mismatch == "timestamp":
        features = replace(features, timestamp_s=1)
    elif mismatch == "handedness":
        features = replace(features, handedness="Left")
    elif mismatch == "pose":
        features = replace(features, normalized_landmarks=observation(1, 0, offset=0.1)[2].normalized_landmarks)
    else:
        features = replace(features, wrist_position=features.wrist_position + 1)
    with pytest.raises(ValueError):
        control.update(camera, hand, features)
    assert control.update(*observation(0, 0)) is None
    assert control.update(*observation(1, 0.5)) is not None


@pytest.mark.parametrize("plan", [(), ("FIST",), [None]])
def test_invalid_plan_rejected(plan):
    with pytest.raises(ValueError, match="plan"):
        collector.CollectorController(plan)


def cli_module():
    return importlib.import_module("musicpower.collect_dataset")


def runtime(monkeypatch, tmp_path, items, keys, *, plan=None, config=None, real_save=False):
    """Fake external resources; keep controller, motion, geometry and stability real."""
    cli = cli_module()
    probe = SimpleNamespace(cli=cli, camera_constructed=0, camera_started=0,
                            camera_closed=0, tracker_constructed=0, tracker_closed=0,
                            destroyed=0, tracked=[], updates=[], samples=[], texts=[],
                            displayed=[], after_sequences=[], resets=0)
    item_iterator, key_iterator = iter(items), iter(keys)
    current = None

    class Camera:
        def __init__(self, index):
            probe.camera_constructed += 1
            probe.camera_index = index

        def start(self):
            probe.camera_started += 1

        def get_latest(self, *, after_sequence):
            nonlocal current
            probe.after_sequences.append(after_sequence)
            current = next(item_iterator)
            return None if current is None else current[0]

        def close(self):
            probe.camera_closed += 1

    class Tracker:
        def __init__(self, model_path):
            probe.tracker_constructed += 1
            probe.model_path = model_path

        def process_bgr(self, bgr, timestamp_s):
            probe.tracked.append((current[0].sequence, timestamp_s))
            if isinstance(current[1], Exception):
                raise current[1]
            return current[1]

        def close(self):
            probe.tracker_closed += 1

    class Controller(collector.CollectorController):
        def update(self, camera, hand, features):
            probe.updates.append((camera.sequence, camera.timestamp_s, hand, features))
            return super().update(camera, hand, features)

    def create_controller(default_plan, default_config):
        probe.control = Controller(plan or default_plan, config or default_config)
        return probe.control

    actual_motion = cli.MotionEstimator

    class Motion(actual_motion):
        def reset(self):
            probe.resets += 1
            super().reset()

    real_saver = cli.save_dataset_sample

    def save(**kwargs):
        probe.samples.append(kwargs)
        return real_saver(**kwargs) if real_save else Path("sample-synthetic.json")

    def forbid_recognizer(*args, **kwargs):
        pytest.fail("A collector must use requested ground truth, never a recognizer")

    def render(image, args, control, fonts):
        probe.texts.extend(cli._build_ui_copy(args, control).lines)
        return image.copy()

    monkeypatch.setattr(cli, "LatestFrameCamera", Camera)
    monkeypatch.setattr(cli, "HandTracker", Tracker)
    monkeypatch.setattr(cli, "MotionEstimator", Motion)
    monkeypatch.setattr(cli, "CollectorController", create_controller)
    monkeypatch.setattr(cli, "save_dataset_sample", save)
    monkeypatch.setattr(cli, "recognize_gesture", forbid_recognizer, raising=False)
    monkeypatch.setattr(cli, "recognize_gesture_ml", forbid_recognizer, raising=False)
    monkeypatch.setattr(importlib.import_module("musicpower.gesture"), "recognize_gesture", forbid_recognizer)
    monkeypatch.setattr(importlib.import_module("musicpower.gesture.recognizer"), "recognize_gesture", forbid_recognizer)
    monkeypatch.setattr(cli, "_render_overlay", render)
    monkeypatch.setattr(cli.cv2, "imshow", lambda title, image: probe.displayed.append(image.copy()))
    monkeypatch.setattr(cli.cv2, "waitKey", lambda delay: next(key_iterator))
    monkeypatch.setattr(cli.cv2, "destroyAllWindows", lambda: setattr(probe, "destroyed", probe.destroyed + 1))
    model = tmp_path / "fake-model.task"
    model.touch()  # A regular preflight file; the fake tracker never opens it.
    probe.data_dir = tmp_path / "data"
    probe.argv = ["--participant", "P01", "--session", "S01", "--data-dir", str(probe.data_dir),
                  "--model", str(model), "--camera", "2"]
    return probe


def assert_cleaned(probe):
    assert probe.camera_closed == probe.tracker_closed == probe.destroyed == 1


def test_parser_required_ids_and_defaults():
    args = cli_module().build_parser().parse_args(["--participant", "P01", "--session", "S01"])
    assert args.participant == "P01" and args.session == "S01"
    assert args.model == Path("models/hand_landmarker.task")
    assert args.data_dir == Path("data/gesture_ml") and args.camera == 0
    assert not hasattr(args, "real_name")


@pytest.mark.parametrize("argv", [[], ["--participant", "P01"],
    ["--participant", "P04", "--session", "S01"],
    ["--participant", "P01", "--session", "S03"],
    ["--participant", "P01", "--session", "S01", "--real-name", "Person"]])
def test_parser_rejects_invalid_ids_missing_args_and_real_names(argv):
    with pytest.raises(SystemExit) as failure:
        cli_module().build_parser().parse_args(argv)
    assert failure.value.code == 2


@pytest.mark.parametrize("model_kind", ["missing", "directory", "wrong_suffix"])
def test_model_preflight_fails_before_camera(monkeypatch, tmp_path, capsys, model_kind):
    probe = runtime(monkeypatch, tmp_path, [], [])
    path = tmp_path / ("bad.txt" if model_kind == "wrong_suffix" else "missing.task")
    if model_kind == "directory":
        path.mkdir()
    elif model_kind == "wrong_suffix":
        path.touch()
    probe.argv[probe.argv.index("--model") + 1] = str(path)
    assert probe.cli.main(probe.argv) != 0
    assert "Model" in capsys.readouterr().err
    assert probe.camera_constructed == probe.tracker_constructed == 0
    assert not probe.data_dir.exists()


def test_unusable_data_directory_fails_before_camera(monkeypatch, tmp_path, capsys):
    probe = runtime(monkeypatch, tmp_path, [], [])
    probe.data_dir.write_text("preserve existing file", encoding="utf-8")
    assert probe.cli.main(probe.argv) != 0
    assert "data" in capsys.readouterr().err
    assert probe.camera_constructed == probe.tracker_constructed == 0
    assert probe.data_dir.read_text(encoding="utf-8") == "preserve existing file"


def test_import_creates_no_camera_tracker_or_window(monkeypatch):
    cli = cli_module()
    tracker = importlib.import_module("musicpower.vision.tracker")
    original_camera, original_tracker = cli.LatestFrameCamera, cli.HandTracker

    def forbidden(*args, **kwargs):
        pytest.fail("Resource construction during import")

    monkeypatch.setattr(tracker, "LatestFrameCamera", forbidden)
    monkeypatch.setattr(tracker, "HandTracker", forbidden)
    monkeypatch.setattr(cv2, "VideoCapture", forbidden)
    monkeypatch.setattr(cv2, "namedWindow", forbidden)
    monkeypatch.setattr(cv2, "imshow", forbidden)
    try:
        importlib.reload(cli)
    finally:
        cli.LatestFrameCamera, cli.HandTracker = original_camera, original_tracker


@pytest.mark.parametrize("exit_key", [ord("q"), ord("Q"), 27])
def test_q_and_escape_clean_exit_even_without_new_frames(monkeypatch, tmp_path, exit_key):
    probe = runtime(monkeypatch, tmp_path, [None], [exit_key])
    assert probe.cli.main(probe.argv) == 0
    assert probe.tracked == probe.samples == []
    assert probe.camera_started == 1 and probe.camera_index == 2
    assert_cleaned(probe)


def test_ui_prompts_per_block_and_total_protocol_progress(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path, [None], [27])
    assert probe.cli.main(probe.argv) == 0
    text = "\n".join(probe.texts)
    for expected in ("Участник: P01", "Сессия: S01", "Жест: ОТКРЫТАЯ ЛАДОНЬ",
                     "Положение: БЛИЗКО К КАМЕРЕ", "Поворот кисти: ПРЯМО К КАМЕРЕ", "Записано: 0 / 6",
                     "0 / 150", "ENTER", "Q", "Esc"):
        assert expected in text
    assert "cm" not in text and "degrees" not in text


def test_runtime_save_coherence_medoid_not_completion_and_no_recognizer(monkeypatch, tmp_path):
    items = [None, observation(1, 0, offset=0.01), observation(2, 0.25),
             observation(3, 0.5, offset=0.04)]
    plan = (CollectionBlock(GestureLabel.UNKNOWN, "MIDDLE_ONLY", 1),)
    probe = runtime(monkeypatch, tmp_path, items, [13, -1, 13, 27], plan=plan,
                    config=CollectorConfig(StabilityConfig(min_valid_frames=1)))
    assert probe.cli.main(probe.argv) == 0
    assert len(probe.samples) == 1
    saved = probe.samples[0]
    assert np.all(saved["bgr"] == 1)
    np.testing.assert_array_equal(saved["hand_frame"].raw_landmarks, items[1][1].raw_landmarks)
    assert saved["hand_frame"].timestamp_s == saved["features"].timestamp_s == 0
    np.testing.assert_array_equal(saved["features"].wrist_velocity, np.zeros(3))
    assert saved["capture_timestamp_s"] == 0.5
    assert saved["label"] is GestureLabel.UNKNOWN and saved["condition"] == "MIDDLE_ONLY"
    assert saved["root"] == probe.data_dir and saved["participant_id"] == "P01" and saved["session_id"] == "S01"
    assert saved.get("consent_confirmed", True) is True
    assert probe.control.total_accepted == 1
    assert_cleaned(probe)


def test_runtime_processes_distinct_equal_time_sequences_ignores_replay_and_idle(monkeypatch, tmp_path):
    items = [None, observation(10, 0), observation(11, 0), observation(11, 0),
             no_hand(9, -1), None, observation(12, 0.499999), observation(13, 0.5)]
    plan = (CollectionBlock(GestureLabel.VICTORY, "MID_LEFT", 1),)
    probe = runtime(monkeypatch, tmp_path, items, [10, -1, -1, -1, -1, -1, -1, 27],
                    plan=plan, config=CollectorConfig(StabilityConfig(min_valid_frames=1)))
    assert probe.cli.main(probe.argv) == 0
    assert probe.tracked == [(10, 0), (11, 0), (12, 0.499999), (13, 0.5)]
    assert [(row[0], row[1]) for row in probe.updates] == probe.tracked
    assert len(probe.samples) == 1 and probe.samples[0]["stability"].frame_count == 4
    assert probe.samples[0]["stability"].duration_s == 0.5
    assert probe.control.total_accepted == 1
    assert_cleaned(probe)


def test_runtime_invalid_landmarks_and_no_hand_count_and_reset_motion(monkeypatch, tmp_path):
    broken = observation(1, 0.1)
    broken = (broken[0], InvalidLandmarksError("synthetic invalid hand"), None)
    items = [None, observation(0, 0), broken, no_hand(2, 0.2), observation(3, 0.5)]
    plan = (CollectionBlock(GestureLabel.FIST, "FAR_FRONT", 1),)
    config = CollectorConfig(StabilityConfig(min_valid_frames=2, min_valid_fraction=0.5))
    probe = runtime(monkeypatch, tmp_path, items, [13, -1, -1, -1, 27], plan=plan, config=config)
    assert probe.cli.main(probe.argv) == 0
    assert len(probe.samples) == 1
    assert probe.samples[0]["stability"].frame_count == 2
    assert probe.samples[0]["stability"].valid_fraction == 0.5
    assert probe.updates[1][2:] == probe.updates[2][2:] == (None, None)
    np.testing.assert_array_equal(probe.updates[-1][3].wrist_velocity, np.zeros(3))
    assert probe.resets == 3  # Construction plus two no-hand observations.
    assert_cleaned(probe)


def test_runtime_appends_without_resume_or_overwriting_existing_data(monkeypatch, tmp_path):
    plan = (CollectionBlock(GestureLabel.FIST, "MID_RIGHT", 1),)
    items = [None, observation(1, 0), observation(2, 0.5)]
    probe = runtime(monkeypatch, tmp_path, items, [13, -1, 27], plan=plan,
                    config=CollectorConfig(StabilityConfig(min_valid_frames=1)), real_save=True)
    existing = probe.data_dir / "P01" / "S01"
    existing.mkdir(parents=True)
    sentinel = existing / "existing-private-record.txt"
    sentinel.write_bytes(b"preserved synthetic bytes")
    seed_camera, seed_hand, seed_features = observation(0, -1)
    seed = save_dataset_sample(
        root=probe.data_dir, participant_id="P01", session_id="S01",
        label=GestureLabel.FIST, condition="MID_RIGHT", capture_timestamp_s=-0.5,
        hand_frame=seed_hand, features=seed_features, bgr=seed_camera.bgr,
        stability=assess_stability([seed_features], 1, 0.5, StabilityConfig(min_valid_frames=1)),
    )
    before = {path: path.read_bytes() for path in (seed, seed.with_suffix(".jpg"), seed.with_suffix(".npz"))}
    assert probe.cli.main(probe.argv) == 0
    assert probe.control.block_counts == (1,) and sentinel.read_bytes() == b"preserved synthetic bytes"
    assert len(probe.samples) == 1
    assert all(path.read_bytes() == content for path, content in before.items())
    records = discover_dataset(probe.data_dir)
    assert len(records) == 2
    restored = next(load_dataset_sample(path) for path in records if path != seed)
    assert restored.metadata.capture_timestamp_s == 0.5
    assert restored.metadata.feature_timestamp_s == 0
    assert restored.metadata.condition == "MID_RIGHT"
    np.testing.assert_array_equal(restored.hand_frame.raw_landmarks, items[1][1].raw_landmarks)
    np.testing.assert_array_equal(restored.features.normalized_landmarks, items[1][2].normalized_landmarks)
    decoded = cv2.imread(str(restored.image_path))
    assert decoded.shape == items[1][0].bgr.shape and np.all(decoded == 1)
    assert_cleaned(probe)


def test_runtime_next_block_remains_paused_until_enter(monkeypatch, tmp_path):
    plan = (CollectionBlock(GestureLabel.FIST, "MID_FRONT", 1),
            CollectionBlock(GestureLabel.INDEX_UP, "MID_FRONT", 1))
    items = [None, observation(0, 0), observation(1, 0.5), observation(2, 2),
             observation(3, 3), observation(4, 3.5)]
    probe = runtime(monkeypatch, tmp_path, items, [13, -1, -1, 13, -1, 27], plan=plan,
                    config=CollectorConfig(StabilityConfig(min_valid_frames=1)))
    assert probe.cli.main(probe.argv) == 0
    assert [sample["label"] for sample in probe.samples] == [GestureLabel.FIST, GestureLabel.INDEX_UP]
    assert [sample["capture_timestamp_s"] for sample in probe.samples] == [0.5, 3.5]
    assert probe.control.block_counts == (1, 1)
    assert_cleaned(probe)


def test_space_has_no_capture_action(monkeypatch, tmp_path):
    probe = runtime(monkeypatch, tmp_path, [observation(0, 0), observation(1, 0.5)], [32, 27])
    assert probe.cli.main(probe.argv) == 0
    assert probe.control.state is collector.CollectorState.IDLE_BLOCK and probe.samples == []
    assert_cleaned(probe)


def test_processing_exception_closes_resources_without_camera_cleanup_redesign(monkeypatch, tmp_path):
    camera, _, _ = observation(0, 0)
    probe = runtime(monkeypatch, tmp_path, [(camera, RuntimeError("unexpected processing failure"), None)], [-1])
    with pytest.raises(RuntimeError, match="unexpected processing failure"):
        probe.cli.main(probe.argv)
    assert_cleaned(probe)


def test_save_failure_is_clear_and_closes_resources(monkeypatch, tmp_path, capsys):
    items = [None, observation(0, 0), observation(1, 0.5)]
    probe = runtime(monkeypatch, tmp_path, items, [13, -1, -1],
                    plan=(CollectionBlock(GestureLabel.FIST, "MID_FRONT", 1),),
                    config=CollectorConfig(StabilityConfig(min_valid_frames=1)))

    def fail_save(**kwargs):
        raise OSError("synthetic disk failure")

    monkeypatch.setattr(probe.cli, "save_dataset_sample", fail_save)
    assert probe.cli.main(probe.argv) != 0
    assert "synthetic disk failure" in capsys.readouterr().err
    assert_cleaned(probe)
