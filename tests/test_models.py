"""Camera-free tests for the frozen Vision Core contracts."""

from dataclasses import FrozenInstanceError, is_dataclass

import numpy as np
import pytest

from musicpower.vision.models import (
    CameraFrame,
    HandFeatures,
    HandFrame,
    InvalidLandmarksError,
    MotionState,
    normalize_landmarks,
)
from musicpower.vision.topology import FINGER_TIPS, HAND_CONNECTIONS, PALM_POINTS


def raw_pose() -> np.ndarray:
    points = np.arange(63, dtype=np.float32).reshape(21, 3) / 100
    points[0] = (0.35, 0.45, 0.0)
    points[9] = (0.35, 0.65, -0.01)
    return points


def hand_values() -> dict:
    raw = raw_pose()
    return {
        "timestamp_s": 1.25,
        "handedness": "Left",
        "raw_landmarks": raw,
        "normalized_landmarks": normalize_landmarks(raw),
        "wrist_position": raw[0].copy(),
    }


def motion_values() -> dict:
    return {
        "timestamp_s": 1.25,
        "wrist_velocity": np.zeros(3, dtype=np.float32),
        "wrist_acceleration": None,
    }


def feature_values() -> dict:
    return {
        "timestamp_s": 1.25,
        "handedness": None,
        "normalized_landmarks": normalize_landmarks(raw_pose()),
        "bone_vectors": np.zeros((21, 3), dtype=np.float32),
        "joint_angles_rad": np.zeros(10, dtype=np.float32),
        "finger_distances": np.zeros(9, dtype=np.float32),
        "palm_center": np.zeros(3, dtype=np.float32),
        "palm_normal": np.zeros(3, dtype=np.float32),
        "wrist_position": raw_pose()[0].copy(),
        "wrist_velocity": np.zeros(3, dtype=np.float32),
        "wrist_acceleration": None,
    }


MODEL_ARRAYS = [
    (HandFrame, hand_values, "raw_landmarks", (21, 3)),
    (HandFrame, hand_values, "normalized_landmarks", (21, 3)),
    (HandFrame, hand_values, "wrist_position", (3,)),
    (MotionState, motion_values, "wrist_velocity", (3,)),
    (MotionState, motion_values, "wrist_acceleration", (3,)),
    (HandFeatures, feature_values, "normalized_landmarks", (21, 3)),
    (HandFeatures, feature_values, "bone_vectors", (21, 3)),
    (HandFeatures, feature_values, "joint_angles_rad", (10,)),
    (HandFeatures, feature_values, "finger_distances", (9,)),
    (HandFeatures, feature_values, "palm_center", (3,)),
    (HandFeatures, feature_values, "palm_normal", (3,)),
    (HandFeatures, feature_values, "wrist_position", (3,)),
    (HandFeatures, feature_values, "wrist_velocity", (3,)),
    (HandFeatures, feature_values, "wrist_acceleration", (3,)),
]


def test_topology_has_exact_edge_order() -> None:
    assert isinstance(HAND_CONNECTIONS, tuple)
    assert len(HAND_CONNECTIONS) == 21
    assert HAND_CONNECTIONS == (
        (0, 1), (0, 5), (5, 9), (9, 13), (13, 17), (0, 17),
        (1, 2), (2, 3), (3, 4),
        (5, 6), (6, 7), (7, 8),
        (9, 10), (10, 11), (11, 12),
        (13, 14), (14, 15), (15, 16),
        (17, 18), (18, 19), (19, 20),
    )


def test_finger_tips_are_exact() -> None:
    assert FINGER_TIPS == (4, 8, 12, 16, 20)


def test_palm_points_are_exact() -> None:
    assert PALM_POINTS == (0, 5, 9, 13, 17)


def test_normalization_retains_shape_and_returns_float32() -> None:
    raw = raw_pose().astype(np.float64)
    normalized = normalize_landmarks(raw)
    assert normalized.shape == (21, 3)
    assert normalized.dtype == np.float32
    assert np.isfinite(normalized).all()
    np.testing.assert_array_equal(normalized[0], np.zeros(3))
    assert np.linalg.norm(normalized[9]) == pytest.approx(1.0)
    expected = (raw - raw[0]) / np.linalg.norm(raw[9] - raw[0])
    np.testing.assert_allclose(normalized, expected, rtol=1e-6, atol=1e-6)


def test_normalization_does_not_mutate_or_alias_input() -> None:
    raw = raw_pose()
    before = raw.copy()
    normalized = normalize_landmarks(raw)
    np.testing.assert_array_equal(raw, before)
    assert not np.shares_memory(normalized, raw)


def test_normalization_is_translation_invariant() -> None:
    raw = raw_pose()
    translated = raw + np.array([1.0, -2.0, 0.5], dtype=np.float32)
    np.testing.assert_allclose(
        normalize_landmarks(translated), normalize_landmarks(raw),
        rtol=3e-6, atol=3e-6,
    )


@pytest.mark.parametrize("scale", [0.25, 3.0, 16.0])
def test_normalization_is_uniform_scale_invariant(scale: float) -> None:
    raw = raw_pose()
    np.testing.assert_allclose(
        normalize_landmarks(raw * scale), normalize_landmarks(raw),
        rtol=1e-6, atol=1e-6,
    )


@pytest.mark.parametrize("shape", [(20, 3), (21, 2), (21, 3, 1), (63,), (0, 3)])
def test_normalization_rejects_wrong_shapes(shape: tuple[int, ...]) -> None:
    with pytest.raises(InvalidLandmarksError, match="shape"):
        normalize_landmarks(np.zeros(shape))


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_normalization_rejects_nonfinite_values(value: float) -> None:
    raw = raw_pose()
    raw[4, 2] = value
    with pytest.raises(InvalidLandmarksError, match="finite"):
        normalize_landmarks(raw)


@pytest.mark.parametrize("scale", [0.0, 1e-8, 1e-6])
def test_normalization_rejects_near_zero_scale(scale: float) -> None:
    raw = raw_pose()
    raw[0] = (0.0, 0.0, 0.0)
    raw[9] = (scale, 0.0, 0.0)
    with pytest.raises(InvalidLandmarksError, match="scale"):
        normalize_landmarks(raw)


def test_normalization_honors_custom_epsilon() -> None:
    with pytest.raises(InvalidLandmarksError, match="scale"):
        normalize_landmarks(raw_pose(), eps=0.5)


@pytest.mark.parametrize("eps", [-1.0, 0.0, np.nan, np.inf])
def test_normalization_rejects_unsafe_epsilon(eps: float) -> None:
    with pytest.raises(InvalidLandmarksError, match="eps"):
        normalize_landmarks(raw_pose(), eps=eps)


def test_normalization_rejects_float32_overflow() -> None:
    raw = raw_pose().astype(np.float64)
    raw[4, 2] = 1e300
    with pytest.raises(InvalidLandmarksError, match="finite"):
        normalize_landmarks(raw)


@pytest.mark.parametrize("imaginary", [1.0, np.nan, np.inf, -np.inf])
def test_normalization_rejects_complex_input_without_discarding_imaginary_values(imaginary: float) -> None:
    raw = raw_pose().astype(np.complex128)
    raw[4, 2] = complex(0.25, imaginary)
    with pytest.raises(InvalidLandmarksError, match="real"):
        normalize_landmarks(raw)


@pytest.mark.parametrize("model,values,field", [
    (HandFrame, hand_values, "raw_landmarks"),
    (MotionState, motion_values, "wrist_velocity"),
    (HandFeatures, feature_values, "bone_vectors"),
])
def test_models_reject_complex_arrays(model, values, field) -> None:
    kwargs = values()
    kwargs[field] = kwargs[field].astype(np.complex128) + 1j
    with pytest.raises(ValueError, match="real"):
        model(**kwargs)


def test_normalization_rejects_unsafe_output() -> None:
    raw = np.zeros((21, 3), dtype=np.float32)
    raw[9, 0] = 1e-5
    raw[4, 0] = np.finfo(np.float32).max
    with pytest.raises(InvalidLandmarksError):
        normalize_landmarks(raw)


@pytest.mark.parametrize("model,values,field,shape", MODEL_ARRAYS)
def test_models_reject_wrong_array_shapes(model, values, field, shape) -> None:
    kwargs = values()
    kwargs[field] = np.zeros((1,) + shape, dtype=np.float32)
    with pytest.raises(ValueError, match=field):
        model(**kwargs)


@pytest.mark.parametrize("model,values,field,shape", MODEL_ARRAYS)
@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_models_reject_nonfinite_arrays(model, values, field, shape, value) -> None:
    kwargs = values()
    array = np.zeros(shape, dtype=np.float32)
    array.flat[0] = value
    kwargs[field] = array
    with pytest.raises(ValueError, match=field):
        model(**kwargs)


@pytest.mark.parametrize("model,values,field,shape", MODEL_ARRAYS)
def test_models_make_float32_arrays_without_mutating_inputs(model, values, field, shape) -> None:
    kwargs = values()
    array = kwargs[field]
    array = np.zeros(shape) if array is None else array.astype(np.float64)
    kwargs[field] = array
    before = array.copy()
    instance = model(**kwargs)
    result = getattr(instance, field)
    assert result.dtype == np.float32
    assert result.shape == shape
    np.testing.assert_array_equal(array, before)
    assert not np.shares_memory(result, array)


@pytest.mark.parametrize("model,values,field", [
    (HandFrame, hand_values, "raw_landmarks"),
    (HandFrame, hand_values, "normalized_landmarks"),
    (HandFeatures, feature_values, "normalized_landmarks"),
])
def test_landmark_models_reject_degenerate_scale(model, values, field) -> None:
    kwargs = values()
    kwargs[field] = np.zeros((21, 3), dtype=np.float32)
    with pytest.raises(InvalidLandmarksError, match="scale"):
        model(**kwargs)


@pytest.mark.parametrize("model,values", [
    (HandFrame, hand_values), (MotionState, motion_values), (HandFeatures, feature_values),
])
def test_models_are_frozen_dataclasses(model, values) -> None:
    instance = model(**values())
    assert is_dataclass(instance)
    with pytest.raises(FrozenInstanceError):
        instance.timestamp_s = 2.0


@pytest.mark.parametrize("model,values", [(MotionState, motion_values), (HandFeatures, feature_values)])
def test_optional_acceleration_accepts_none(model, values) -> None:
    assert model(**values()).wrist_acceleration is None


def test_hand_frame_preserves_raw_global_position() -> None:
    values = hand_values()
    frame = HandFrame(**values)
    np.testing.assert_array_equal(frame.raw_landmarks, values["raw_landmarks"])
    np.testing.assert_array_equal(frame.wrist_position, values["raw_landmarks"][0])
    assert not np.shares_memory(frame.wrist_position, frame.raw_landmarks)


def test_camera_frame_minimal_frozen_contract() -> None:
    pixels = np.zeros((2, 3, 3), dtype=np.uint8)
    frame = CameraFrame(sequence=7, timestamp_s=2.5, bgr=pixels)
    assert frame.sequence == 7
    assert frame.timestamp_s == 2.5
    assert frame.bgr.shape == (2, 3, 3)
    assert frame.bgr.dtype == np.uint8
    np.testing.assert_array_equal(frame.bgr, pixels)
    assert not np.shares_memory(frame.bgr, pixels)
    assert is_dataclass(frame)
    with pytest.raises(FrozenInstanceError):
        frame.sequence = 8


@pytest.mark.parametrize("model,values", [
    (HandFrame, hand_values), (MotionState, motion_values), (HandFeatures, feature_values),
    (CameraFrame, lambda: {"sequence": 0, "timestamp_s": 1.0, "bgr": np.zeros((1, 1, 3), dtype=np.uint8)}),
])
@pytest.mark.parametrize("timestamp", [np.nan, np.inf, -np.inf])
def test_models_reject_nonfinite_timestamps(model, values, timestamp) -> None:
    kwargs = values()
    kwargs["timestamp_s"] = timestamp
    with pytest.raises(ValueError, match="timestamp_s"):
        model(**kwargs)
