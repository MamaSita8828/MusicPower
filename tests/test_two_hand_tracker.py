"""Exercise the adjacent adapter with fully fake MediaPipe APIs and no camera."""

import importlib
from pathlib import Path
import sys
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import musicpower.vision.two_hand_tracker as tracker_module
from musicpower.vision.models import HandFrame, InvalidLandmarksError, normalize_landmarks


class FakeLandmarker:
    def __init__(self) -> None:
        self.result = SimpleNamespace(hand_landmarks=[], hand_world_landmarks=[], handedness=[])
        self.calls: list[tuple[SimpleNamespace, int]] = []
        self.close_calls = 0
        self.failure: Exception | None = None

    def detect_for_video(self, image: SimpleNamespace, timestamp_ms: int) -> SimpleNamespace:
        self.calls.append((image, timestamp_ms))
        if self.failure is not None:
            raise self.failure
        return self.result

    def close(self) -> None:
        self.close_calls += 1


@pytest.fixture
def rig(monkeypatch):
    landmarker = FakeLandmarker()
    options, factories, images = [], [], []

    def make_options(**kwargs):
        options.append(kwargs)
        return SimpleNamespace(**kwargs)

    def create(options):
        factories.append(options)
        return landmarker

    def image(*, image_format, data):
        result = SimpleNamespace(image_format=image_format, data=data.copy())
        images.append(result)
        return result

    fake_mp = SimpleNamespace(
        Image=image, ImageFormat=SimpleNamespace(SRGB="SRGB"),
        tasks=SimpleNamespace(
            BaseOptions=lambda **kwargs: SimpleNamespace(**kwargs),
            vision=SimpleNamespace(
                HandLandmarkerOptions=make_options, RunningMode=SimpleNamespace(VIDEO="VIDEO"),
                HandLandmarker=SimpleNamespace(create_from_options=create),
            ),
        ),
    )
    monkeypatch.setattr(tracker_module, "mp", fake_mp)

    def no_camera(*args, **kwargs):
        pytest.fail("TwoHandTracker must never open a camera")

    monkeypatch.setattr(cv2, "VideoCapture", no_camera)
    return SimpleNamespace(landmarker=landmarker, options=options, factories=factories,
                           images=images, mp=fake_mp)


def bgr() -> np.ndarray:
    return np.array([[[10, 20, 30], [40, 50, 60]]], dtype=np.uint8)


def points(raw: np.ndarray) -> list[SimpleNamespace]:
    return [SimpleNamespace(x=float(x), y=float(y), z=float(z), visibility=None, presence=None)
            for x, y, z in raw]


def category(label: str | None) -> SimpleNamespace:
    return SimpleNamespace(category_name=label, display_name=None, score=0.9, index=0)


def hand_result(count: int = 2, labels=("Left", "Right")) -> tuple[SimpleNamespace, list[np.ndarray]]:
    first = np.arange(63, dtype=np.float32).reshape(21, 3) / 100
    first[0], first[9] = (0.25, 0.30, -0.10), (0.25, 0.50, -0.11)
    raws = [first + np.array([0.25 * index, 0.10 * index, 0.02 * index], np.float32)
            for index in range(count)]
    return SimpleNamespace(
        hand_landmarks=[points(raw) for raw in raws],
        # Different world data catches accidentally using world rather than image landmarks.
        hand_world_landmarks=[points(raw * 7) for raw in raws],
        handedness=[[category(labels[index % len(labels)])] for index in range(count)],
    ), raws


def test_video_two_hand_config_and_external_model_match_accepted_defaults(rig, monkeypatch):
    from musicpower.vision import tracker as accepted

    monkeypatch.setattr(accepted, "mp", rig.mp)
    path = Path("models") / "not-a-real-model.task"
    with accepted.HandTracker(path), tracker_module.TwoHandTracker(path):
        old, new = rig.options
        assert old["num_hands"] == 1 and new["num_hands"] == 2
        assert new["running_mode"] == "VIDEO"
        assert new["base_options"].model_asset_path == str(path)
        # No added/overridden confidence options: use the same MediaPipe defaults.
        assert set(new) == set(old) == {"base_options", "running_mode", "num_hands"}
        assert new["base_options"] == old["base_options"]
        assert len(rig.factories) == 2


@pytest.mark.parametrize("count", [0, 1, 2])
def test_zero_one_two_results_are_tuples_in_mediapipe_order(rig, count):
    rig.landmarker.result, raws = hand_result(count, labels=("Right", "Left"))
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        frames = tracker.process_bgr(bgr(), 1.25)
    assert isinstance(frames, tuple) and len(frames) == count
    for index, (frame, raw) in enumerate(zip(frames, raws)):
        assert isinstance(frame, HandFrame)
        assert frame.handedness == ("Right", "Left")[index]
        assert frame.timestamp_s == 1.25
        np.testing.assert_array_equal(frame.raw_landmarks, raw)


def test_each_hand_uses_accepted_normalization_and_its_own_raw_wrist(rig, monkeypatch):
    rig.landmarker.result, raws = hand_result()
    calls = []

    def accepted_normalize(raw):
        calls.append(raw.copy())
        return normalize_landmarks(raw)

    monkeypatch.setattr(tracker_module, "normalize_landmarks", accepted_normalize)
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        frames = tracker.process_bgr(bgr(), 2.0)
    assert len(calls) == 2
    assert [frame.handedness for frame in frames] == ["Left", "Right"]
    for frame, raw, called_raw in zip(frames, raws, calls):
        np.testing.assert_array_equal(called_raw, raw)
        np.testing.assert_array_equal(frame.normalized_landmarks, normalize_landmarks(raw))
        np.testing.assert_array_equal(frame.normalized_landmarks[0], [0, 0, 0])
        assert np.linalg.norm(frame.normalized_landmarks[9]) == pytest.approx(1)
        np.testing.assert_array_equal(frame.wrist_position, raw[0])
        for name, shape in (("raw_landmarks", (21, 3)), ("normalized_landmarks", (21, 3)),
                            ("wrist_position", (3,))):
            array = getattr(frame, name)
            assert array.shape == shape and array.dtype == np.float32


def test_hands_and_raw_normalized_wrist_arrays_are_independent(rig):
    rig.landmarker.result, raws = hand_result()
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        first, second = tracker.process_bgr(bgr(), 2.0)
        repeated = tracker.process_bgr(bgr(), 2.0)
    names = ("raw_landmarks", "normalized_landmarks", "wrist_position")
    for left in names:
        for right in names:
            assert not np.shares_memory(getattr(first, left), getattr(second, right))
            assert not np.shares_memory(getattr(first, left), getattr(repeated[0], right))
        assert not np.shares_memory(getattr(first, left), raws[0])
    assert not np.shares_memory(first.wrist_position, first.raw_landmarks)
    first.raw_landmarks[:] = 99
    first.normalized_landmarks[:] = 88
    first.wrist_position[:] = 77
    np.testing.assert_array_equal(second.raw_landmarks, raws[1])
    np.testing.assert_array_equal(repeated[0].raw_landmarks, raws[0])
    assert rig.landmarker.result.hand_landmarks[0][0].x == float(raws[0][0, 0])


@pytest.mark.parametrize("metadata,expected", [
    ("absent", (None, None)), (None, (None, None)), ([], (None, None)),
    ([[]], (None, None)), ([[], []], (None, None)),
    ([[category("Left")]], ("Left", None)),
    ([[], [category("Right")]], (None, "Right")),
    ([[category("Left")], []], ("Left", None)),
])
def test_handedness_metadata_missing_or_short_is_hand_index_specific(rig, metadata, expected):
    rig.landmarker.result, _ = hand_result()
    if metadata == "absent":
        del rig.landmarker.result.handedness
    else:
        rig.landmarker.result.handedness = metadata
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        frames = tracker.process_bgr(bgr(), 1.0)
    assert tuple(frame.handedness for frame in frames) == expected


@pytest.mark.parametrize("label", ["Left", "Right", " left ", "UNKNOWN_LABEL", "", None])
def test_category_label_is_preserved_without_role_assignment_or_normalization(rig, label):
    rig.landmarker.result, _ = hand_result(1, labels=(label,))
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        assert tracker.process_bgr(bgr(), 1.0)[0].handedness == label


def test_display_name_can_supply_label_when_category_name_is_unavailable(rig):
    rig.landmarker.result, _ = hand_result()
    rig.landmarker.result.handedness = [
        [SimpleNamespace(display_name="custom label", score=0.9, index=0)],
        [SimpleNamespace(category_name="Right", display_name="different display", score=0.9, index=0)],
    ]
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        frames = tracker.process_bgr(bgr(), 1.0)
    assert tuple(frame.handedness for frame in frames) == ("custom label", "Right")


def test_bgr_becomes_rgb_without_mutating_input(rig):
    pixels = bgr()
    before = pixels.copy()
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        assert tracker.process_bgr(pixels, 0.0) == ()
    image, timestamp = rig.landmarker.calls[0]
    assert image.image_format == "SRGB" and timestamp == 0
    np.testing.assert_array_equal(image.data, [[[30, 20, 10], [60, 50, 40]]])
    np.testing.assert_array_equal(pixels, before)


@pytest.mark.parametrize("seconds,milliseconds", [(0.0, 0), (1.234, 1234), (1.2346, 1235)])
def test_seconds_to_integer_milliseconds_preserves_public_seconds(rig, seconds, milliseconds):
    rig.landmarker.result, _ = hand_result()
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        frames = tracker.process_bgr(bgr(), seconds)
    assert rig.landmarker.calls[0][1] == milliseconds
    assert type(rig.landmarker.calls[0][1]) is int
    assert [frame.timestamp_s for frame in frames] == [seconds, seconds]


def test_equal_close_observations_keep_public_time_and_advance_internal_ms(rig):
    rig.landmarker.result, _ = hand_result()
    observations = [1.234, 1.234, 1.2344, 1.235, 1.237]
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        groups = [tracker.process_bgr(bgr(), seconds) for seconds in observations]
    assert [timestamp for _, timestamp in rig.landmarker.calls] == [1234, 1235, 1236, 1237, 1238]
    assert [[frame.timestamp_s for frame in group] for group in groups] == [[t, t] for t in observations]


def test_no_hand_observation_also_advances_internal_timestamp(rig):
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        assert tracker.process_bgr(bgr(), 1.0) == ()
        rig.landmarker.result, _ = hand_result()
        assert len(tracker.process_bgr(bgr(), 1.0)) == 2
    assert [timestamp for _, timestamp in rig.landmarker.calls] == [1000, 1001]


@pytest.mark.parametrize("timestamp", [np.nan, np.inf, -np.inf, -1.0, 1e20, 1e308])
def test_invalid_or_unsafe_timestamp_rejected_before_inference_without_consuming_ms(rig, timestamp):
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        with pytest.raises(ValueError, match="timestamp"):
            tracker.process_bgr(bgr(), timestamp)
        assert rig.landmarker.calls == [] and rig.images == []
        tracker.process_bgr(bgr(), 0.0)
    assert rig.landmarker.calls[0][1] == 0


def test_monotonic_increment_cannot_overflow_mediapipe_microseconds(rig):
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        tracker._previous_timestamp_ms = (2**63 - 1) // 1000
        with pytest.raises(ValueError, match="timestamp"):
            tracker.process_bgr(bgr(), 0.0)
        assert rig.landmarker.calls == []


@pytest.mark.parametrize("pixels", [
    None, [], np.zeros((2, 3), np.uint8), np.zeros((2, 3, 1), np.uint8),
    np.zeros((2, 3, 4), np.uint8), np.zeros((0, 3, 3), np.uint8), np.zeros((2, 0, 3), np.uint8),
    np.zeros((2, 3, 3), np.float32), np.zeros((2, 3, 3), np.uint16),
])
def test_accepted_bgr_contract_rejects_invalid_frames_before_inference(rig, pixels):
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        with pytest.raises(ValueError, match="BGR|bgr"):
            tracker.process_bgr(pixels, 1.0)
    assert rig.landmarker.calls == [] and rig.images == []


@pytest.mark.parametrize("hand_index", [0, 1])
@pytest.mark.parametrize("invalid", ["empty", "20_points", "22_points", "nan", "inf", "degenerate"])
def test_invalid_hand_propagates_accepted_validation_error_without_partial_output(rig, hand_index, invalid):
    rig.landmarker.result, _ = hand_result()
    hand = rig.landmarker.result.hand_landmarks[hand_index]
    if invalid == "empty":
        hand.clear()
    elif invalid == "20_points":
        hand.pop()
    elif invalid == "22_points":
        hand.append(hand[-1])
    elif invalid in ("nan", "inf"):
        hand[4].x = float(invalid)
    else:
        hand[9] = hand[0]
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        with pytest.raises(InvalidLandmarksError):
            tracker.process_bgr(bgr(), 1.0)


@pytest.mark.parametrize("count", [3, 4])
def test_excess_hands_rejected_instead_of_returning_more_than_two(rig, count):
    rig.landmarker.result, _ = hand_result(count)
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        with pytest.raises(ValueError, match="two|2"):
            tracker.process_bgr(bgr(), 1.0)


def test_close_is_idempotent_and_closed_tracker_cannot_process_or_reenter(rig):
    tracker = tracker_module.TwoHandTracker("missing.task")
    tracker.close()
    tracker.close()
    assert rig.landmarker.close_calls == 1
    with pytest.raises(RuntimeError, match="closed"):
        tracker.process_bgr(bgr(), 1.0)
    with pytest.raises(RuntimeError, match="closed"):
        tracker.__enter__()
    assert rig.landmarker.calls == []


def test_context_manager_closes_on_normal_exit(rig):
    tracker = tracker_module.TwoHandTracker("missing.task")
    with tracker as opened:
        assert opened is tracker
    assert rig.landmarker.close_calls == 1


def test_context_manager_closes_on_consumer_exception(rig):
    failure = RuntimeError("consumer failed")
    with pytest.raises(RuntimeError) as caught:
        with tracker_module.TwoHandTracker("missing.task"):
            raise failure
    assert caught.value is failure and rig.landmarker.close_calls == 1


def test_inference_exception_propagates_and_attempted_ms_is_not_reused(rig):
    failure = RuntimeError("fake inference failed")
    with tracker_module.TwoHandTracker("missing.task") as tracker:
        rig.landmarker.failure = failure
        with pytest.raises(RuntimeError) as caught:
            tracker.process_bgr(bgr(), 1.0)
        assert caught.value is failure
        rig.landmarker.failure = None
        assert tracker.process_bgr(bgr(), 1.0) == ()
    assert [timestamp for _, timestamp in rig.landmarker.calls] == [1000, 1001]


def test_import_has_no_camera_or_landmarker_or_image_side_effect(rig, monkeypatch):
    monkeypatch.setitem(sys.modules, "mediapipe", rig.mp)
    reloaded = importlib.reload(tracker_module)
    assert reloaded.TwoHandTracker is not None
    assert rig.options == rig.factories == rig.images == []
    assert rig.landmarker.calls == [] and rig.landmarker.close_calls == 0
