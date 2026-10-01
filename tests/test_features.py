"""Deterministic geometry in v0.1 feature coordinates, without a camera."""

import numpy as np
import pytest

from musicpower.vision.features import extract_features
from musicpower.vision.models import HandFeatures, HandFrame, MotionState
from musicpower.vision.topology import FINGER_TIPS, HAND_CONNECTIONS, PALM_POINTS


ARRAY_LAYOUT = (
    ("normalized_landmarks", (21, 3)),
    ("bone_vectors", (21, 3)),
    ("joint_angles_rad", (10,)),
    ("finger_distances", (9,)),
    ("palm_center", (3,)),
    ("palm_normal", (3,)),
    ("wrist_position", (3,)),
    ("wrist_velocity", (3,)),
    ("wrist_acceleration", (3,)),
)


def line_pose() -> np.ndarray:
    points = np.zeros((21, 3), dtype=np.float32)
    points[:, 0] = np.arange(21, dtype=np.float32)
    return points


def distance_pose() -> np.ndarray:
    # The five palm points average to zero. Tip distances are 3,4,5,12,9;
    # adjacent-tip distances are 5,sqrt(41),17,15, derived by hand.
    points = np.zeros((21, 3), dtype=np.float32)
    points[5] = (1.0, 0.0, 0.0)
    points[9] = (0.0, 1.0, 0.0)
    points[13] = (-1.0, 0.0, 0.0)
    points[17] = (0.0, -1.0, 0.0)
    points[4] = (3.0, 0.0, 0.0)
    points[8] = (0.0, 4.0, 0.0)
    points[12] = (0.0, 0.0, 5.0)
    points[16] = (0.0, 0.0, -12.0)
    points[20] = (0.0, -9.0, 0.0)
    return points


def make_frame(
    points: np.ndarray | None = None,
    handedness: str | None = "Left",
) -> HandFrame:
    points = distance_pose() if points is None else points
    wrist = np.array([0.4, 0.5, -0.2], dtype=np.float32)
    return HandFrame(
        timestamp_s=1.25,
        handedness=handedness,
        raw_landmarks=points * np.float32(0.1) + wrist,
        normalized_landmarks=points,
        wrist_position=wrist,
    )


def make_motion(acceleration: np.ndarray | None = None) -> MotionState:
    return MotionState(
        timestamp_s=2.5,
        wrist_velocity=np.array([0.1, -0.2, 0.3], dtype=np.float32),
        wrist_acceleration=acceleration,
    )


def test_extract_features_returns_hand_features() -> None:
    assert isinstance(extract_features(make_frame(), make_motion()), HandFeatures)


def test_timestamp_comes_from_frame() -> None:
    frame, motion = make_frame(), make_motion()
    assert frame.timestamp_s != motion.timestamp_s
    assert extract_features(frame, motion).timestamp_s == frame.timestamp_s


@pytest.mark.parametrize("handedness", ["Left", "Right", None])
def test_handedness_is_preserved(handedness: str | None) -> None:
    result = extract_features(make_frame(handedness=handedness), make_motion())
    assert result.handedness == handedness


@pytest.mark.parametrize("field,shape", ARRAY_LAYOUT)
def test_output_array_shapes_dtypes_and_finiteness(field, shape) -> None:
    motion = make_motion(np.array([1.0, -2.0, 3.0], dtype=np.float32))
    array = getattr(extract_features(make_frame(), motion), field)
    assert array.shape == shape
    assert array.dtype == np.float32
    assert np.isfinite(array).all()


@pytest.mark.parametrize("field,owner", [
    ("normalized_landmarks", "frame"),
    ("wrist_position", "frame"),
    ("wrist_velocity", "motion"),
    ("wrist_acceleration", "motion"),
])
def test_passed_arrays_are_equal_independent_copies(field, owner) -> None:
    frame = make_frame()
    motion = make_motion(np.array([1.0, -2.0, 3.0], dtype=np.float32))
    original = getattr(frame if owner == "frame" else motion, field)
    before = original.copy()
    output = getattr(extract_features(frame, motion), field)
    np.testing.assert_array_equal(output, before)
    assert not np.shares_memory(output, original)
    output.flat[0] += np.float32(7.0)
    np.testing.assert_array_equal(original, before)


def test_none_acceleration_remains_none() -> None:
    assert extract_features(make_frame(), make_motion()).wrist_acceleration is None


def test_bone_vectors_follow_exact_connection_order_without_unit_scaling() -> None:
    index = np.arange(21, dtype=np.float32)
    points = np.column_stack((index, index * index, -index))
    result = extract_features(make_frame(points), make_motion())
    expected = np.array([
        (1, 1, -1), (5, 25, -5), (4, 56, -4), (4, 88, -4),
        (4, 120, -4), (17, 289, -17),
        (1, 3, -1), (1, 5, -1), (1, 7, -1),
        (1, 11, -1), (1, 13, -1), (1, 15, -1),
        (1, 19, -1), (1, 21, -1), (1, 23, -1),
        (1, 27, -1), (1, 29, -1), (1, 31, -1),
        (1, 35, -1), (1, 37, -1), (1, 39, -1),
    ], dtype=np.float32)
    assert result.bone_vectors.shape == (len(HAND_CONNECTIONS), 3) == (21, 3)
    np.testing.assert_array_equal(result.bone_vectors, expected)


@pytest.mark.parametrize("index,triplet", [
    (0, (1, 2, 3)), (1, (2, 3, 4)),
    (2, (5, 6, 7)), (3, (6, 7, 8)),
    (4, (9, 10, 11)), (5, (10, 11, 12)),
    (6, (13, 14, 15)), (7, (14, 15, 16)),
    (8, (17, 18, 19)), (9, (18, 19, 20)),
])
def test_joint_angle_uses_frozen_index_and_middle_vertex(index, triplet) -> None:
    points = line_pose()
    a, b, c = triplet
    points[a] = (19.0, -30.0, 40.0)
    points[b] = (20.0, -30.0, 40.0)
    points[c] = (20.0, -29.0, 40.0)
    angles = extract_features(make_frame(points), make_motion()).joint_angles_rad
    assert angles[index] == pytest.approx(np.pi / 2, abs=1e-6)
    other_angles = np.delete(angles, index)
    assert not np.isclose(other_angles, np.pi / 2, rtol=1e-6, atol=1e-6).any()


@pytest.mark.parametrize("first,second,expected", [
    ((-1.0, 0.0, 0.0), (1.0, 0.0, 0.0), np.pi),
    ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), np.pi / 2),
    ((1.0, 0.0, 0.0), (2.0, 0.0, 0.0), 0.0),
    ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.0),
    ((1.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.0),
    ((1e-20, 0.0, 0.0), (0.0, 1.0, 0.0), 0.0),
    ((1.0, 0.0, 0.0), (0.0, 1e-20, 0.0), 0.0),
], ids=["opposite", "right-angle", "same-direction", "zero-first", "zero-second",
        "near-zero-first", "near-zero-second"])
def test_joint_angles_handle_known_and_unsafe_vectors(first, second, expected) -> None:
    points = line_pose()
    points[1], points[2], points[3] = first, (0.0, 0.0, 0.0), second
    with np.errstate(invalid="raise", divide="raise", over="raise"):
        angles = extract_features(make_frame(points), make_motion()).joint_angles_rad
    assert angles[0] == pytest.approx(expected, abs=1e-6)
    assert np.isfinite(angles).all()


@pytest.mark.parametrize("direction,expected", [(1.0, 0.0), (-1.0, np.pi)])
def test_cosine_roundoff_at_both_bounds_cannot_produce_nan(direction, expected) -> None:
    # dot([1,1,1],[1,1,1]) / (sqrt(3)*sqrt(3)) can round above 1;
    # the opposite ray exercises the corresponding value below -1.
    points = line_pose()
    points[1] = (1.0, 1.0, 1.0)
    points[2] = (0.0, 0.0, 0.0)
    points[3] = (direction, direction, direction)
    with np.errstate(invalid="raise", divide="raise", over="raise"):
        angles = extract_features(make_frame(points), make_motion()).joint_angles_rad
    assert angles[0] == pytest.approx(expected, abs=1e-6)
    assert np.isfinite(angles).all()


def test_finger_distances_have_frozen_nine_item_order() -> None:
    result = extract_features(make_frame(distance_pose()), make_motion())
    expected = np.array([3.0, 4.0, 5.0, 12.0, 9.0, 5.0, np.sqrt(41), 17.0, 15.0])
    assert result.finger_distances.shape == (2 * len(FINGER_TIPS) - 1,) == (9,)
    np.testing.assert_allclose(result.finger_distances, expected, rtol=1e-6, atol=1e-6)
    assert np.isfinite(result.finger_distances).all()


def test_distances_use_computed_palm_center_rather_than_wrist() -> None:
    points = distance_pose()
    points[5] = (5.0, 0.0, 0.0)
    points[9] = (0.0, 5.0, 0.0)
    points[13] = (0.0, 0.0, 5.0)
    points[17] = (5.0, 5.0, 5.0)
    points[list(FINGER_TIPS)] += np.array([2.0, 2.0, 2.0], dtype=np.float32)
    result = extract_features(make_frame(points), make_motion())
    np.testing.assert_array_equal(result.palm_center, [2.0, 2.0, 2.0])
    np.testing.assert_allclose(result.finger_distances[:5], [3.0, 4.0, 5.0, 12.0, 9.0],
                               rtol=1e-6, atol=1e-6)


def test_palm_center_is_mean_of_only_palm_points() -> None:
    points = line_pose()
    points[list(PALM_POINTS)] = np.array([
        (0.0, 0.0, 0.0), (5.0, 0.0, 0.0), (0.0, 5.0, 0.0),
        (0.0, 0.0, 5.0), (5.0, 5.0, 5.0),
    ], dtype=np.float32)
    points[list(FINGER_TIPS)] = (100.0, -200.0, 300.0)
    center = extract_features(make_frame(points), make_motion()).palm_center
    np.testing.assert_array_equal(center, [2.0, 2.0, 2.0])
    assert np.isfinite(center).all()


@pytest.mark.parametrize("handedness", ["Left", "Right", None])
@pytest.mark.parametrize("index,pinky,expected", [
    ((2.0, 0.0, 0.0), (0.0, 3.0, 0.0), (0.0, 0.0, 1.0)),
    ((0.0, 3.0, 0.0), (2.0, 0.0, 0.0), (0.0, 0.0, -1.0)),
])
def test_palm_normal_is_unit_cross_product_without_handedness_flip(
    handedness, index, pinky, expected,
) -> None:
    points = distance_pose()
    points[5], points[17] = index, pinky
    normal = extract_features(make_frame(points, handedness), make_motion()).palm_normal
    np.testing.assert_allclose(normal, expected, rtol=1e-6, atol=1e-6)
    assert np.linalg.norm(normal) == pytest.approx(1.0, abs=1e-6)
    assert np.isfinite(normal).all()


@pytest.mark.parametrize("index,pinky", [
    ((1.0, 0.0, 0.0), (2.0, 0.0, 0.0)),
    ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    ((1.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    ((1.0, 0.0, 0.0), (1.0, 1e-20, 0.0)),
], ids=["collinear", "zero-index", "zero-pinky", "near-collinear"])
def test_degenerate_palm_normal_is_exact_zero(index, pinky) -> None:
    points = distance_pose()
    points[5], points[17] = index, pinky
    with np.errstate(invalid="raise", divide="raise", over="raise"):
        normal = extract_features(make_frame(points), make_motion()).palm_normal
    np.testing.assert_array_equal(normal, np.zeros(3, dtype=np.float32))
    assert np.isfinite(normal).all()


@pytest.mark.parametrize("acceleration", [None, np.array([1.0, -2.0, 3.0], dtype=np.float32)])
def test_all_inputs_remain_unchanged(acceleration) -> None:
    frame, motion = make_frame(), make_motion(acceleration)
    inputs = [frame.raw_landmarks, frame.normalized_landmarks, frame.wrist_position,
              motion.wrist_velocity]
    if motion.wrist_acceleration is not None:
        inputs.append(motion.wrist_acceleration)
    snapshots = [array.copy() for array in inputs]
    extract_features(frame, motion)
    for array, snapshot in zip(inputs, snapshots):
        np.testing.assert_array_equal(array, snapshot)


@pytest.mark.parametrize("acceleration", [None, np.array([1.0, -2.0, 3.0], dtype=np.float32)])
def test_identical_calls_have_identical_independent_outputs(acceleration) -> None:
    frame, motion = make_frame(), make_motion(acceleration)
    first, second = extract_features(frame, motion), extract_features(frame, motion)
    for field, _ in ARRAY_LAYOUT:
        first_array, second_array = getattr(first, field), getattr(second, field)
        if first_array is None:
            assert second_array is None
        else:
            np.testing.assert_array_equal(first_array, second_array)
            assert not np.shares_memory(first_array, second_array)


def test_new_call_reads_current_landmarks_without_changing_previous_output() -> None:
    frame, motion = make_frame(), make_motion()
    first = extract_features(frame, motion)
    frame.normalized_landmarks[4] = (6.0, 0.0, 0.0)
    second = extract_features(frame, motion)
    assert first.finger_distances[0] == pytest.approx(3.0)
    assert second.finger_distances[0] == pytest.approx(6.0)


def test_numpy_contracts_need_no_mediapipe_objects_or_image_dimensions() -> None:
    frame, motion = make_frame(), make_motion()
    # Different raw image coordinates must not trigger renormalization or
    # image-size/depth corrections of the already accepted feature input.
    other_frame = HandFrame(
        timestamp_s=frame.timestamp_s,
        handedness=frame.handedness,
        raw_landmarks=frame.raw_landmarks * np.array([2.0, 3.0, 4.0], dtype=np.float32),
        normalized_landmarks=frame.normalized_landmarks,
        wrist_position=frame.wrist_position,
    )
    first = extract_features(frame, motion)
    second = extract_features(other_frame, motion)
    for field, _ in ARRAY_LAYOUT:
        first_array, second_array = getattr(first, field), getattr(second, field)
        if first_array is None:
            assert second_array is None
        else:
            np.testing.assert_array_equal(first_array, second_array)


@pytest.mark.parametrize("sign", [-1.0, 1.0])
def test_signed_z_is_an_ordinary_feature_coordinate(sign) -> None:
    points = distance_pose()
    points[4], points[8] = (0.0, 0.0, 3.0 * sign), (0.0, 0.0, -4.0 * sign)
    result = extract_features(make_frame(points), make_motion())
    np.testing.assert_array_equal(result.normalized_landmarks, points)
    np.testing.assert_array_equal(result.bone_vectors[8], [0.0, 0.0, 3.0 * sign])
    assert result.finger_distances[0] == pytest.approx(3.0, abs=1e-6)
    assert result.finger_distances[5] == pytest.approx(7.0, abs=1e-6)
