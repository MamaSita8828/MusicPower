"""Timestamp-driven motion in image/relative-depth feature coordinates."""

import numpy as np
import pytest

from musicpower.vision.models import HandFrame, MotionState
from musicpower.vision.motion import MotionEstimator


def make_frame(timestamp: float, wrist=(0.0, 0.0, 0.0)) -> HandFrame:
    pose = np.zeros((21, 3), dtype=np.float32)
    pose[:, 1] = np.arange(21, dtype=np.float32) / 9.0
    wrist_array = np.array(wrist, dtype=np.float32)
    return HandFrame(
        timestamp_s=timestamp,
        handedness="Left",
        raw_landmarks=pose * np.float32(0.1) + wrist_array,
        normalized_landmarks=pose,
        wrist_position=wrist_array,
    )


def test_first_frame_has_zero_velocity() -> None:
    result = MotionEstimator().update(make_frame(1.25, (0.4, 0.5, -0.2)))
    assert isinstance(result, MotionState)
    np.testing.assert_array_equal(result.wrist_velocity, [0.0, 0.0, 0.0])


def test_first_frame_has_no_acceleration() -> None:
    assert MotionEstimator().update(make_frame(1.25)).wrist_acceleration is None


def test_output_timestamp_is_frame_timestamp() -> None:
    estimator = MotionEstimator()
    for timestamp in (1.25, 1.375, 1.5):
        assert estimator.update(make_frame(timestamp)).timestamp_s == timestamp


def test_velocity_divides_known_displacement_by_elapsed_time() -> None:
    estimator = MotionEstimator()
    estimator.update(make_frame(0.0))
    result = estimator.update(make_frame(0.125, (0.25, 0.0, 0.0)))
    np.testing.assert_array_equal(result.wrist_velocity, [2.0, 0.0, 0.0])


def test_all_three_coordinate_components_use_the_same_interval() -> None:
    estimator = MotionEstimator()
    estimator.update(make_frame(0.0))
    result = estimator.update(make_frame(0.125, (0.25, -0.5, 0.125)))
    np.testing.assert_array_equal(result.wrist_velocity, [2.0, -4.0, 1.0])


def test_first_valid_interval_has_no_acceleration() -> None:
    estimator = MotionEstimator()
    estimator.update(make_frame(0.0))
    assert estimator.update(make_frame(0.125, (0.25, 0.0, 0.0))).wrist_acceleration is None


def test_acceleration_uses_two_consecutive_measured_velocities() -> None:
    estimator = MotionEstimator()
    estimator.update(make_frame(0.0))
    estimator.update(make_frame(0.125, (0.25, -0.5, 0.125)))
    result = estimator.update(make_frame(0.25, (0.625, -0.875, 0.125)))
    np.testing.assert_array_equal(result.wrist_velocity, [3.0, -3.0, 0.0])
    np.testing.assert_array_equal(result.wrist_acceleration, [8.0, 8.0, -8.0])


def test_irregular_intervals_use_actual_timestamps() -> None:
    estimator = MotionEstimator()
    estimator.update(make_frame(1.0))
    first = estimator.update(make_frame(1.0625, (0.0625, 0.0, 0.0)))
    second = estimator.update(make_frame(1.1875, (0.3125, 0.0, 0.0)))
    np.testing.assert_array_equal(first.wrist_velocity, [1.0, 0.0, 0.0])
    np.testing.assert_array_equal(second.wrist_velocity, [2.0, 0.0, 0.0])
    np.testing.assert_array_equal(second.wrist_acceleration, [8.0, 0.0, 0.0])


@pytest.mark.parametrize("timestamp", [1.125, 1.0], ids=["equal", "decreasing"])
def test_non_increasing_time_restarts_history_at_current_frame(timestamp) -> None:
    estimator = MotionEstimator()
    estimator.update(make_frame(1.0))
    estimator.update(make_frame(1.125, (0.125, 0.0, 0.0)))
    with np.errstate(divide="raise", invalid="raise", over="raise"):
        restarted = estimator.update(make_frame(timestamp, (0.5, 0.0, 0.0)))
        following = estimator.update(make_frame(timestamp + 0.125, (0.625, 0.0, 0.0)))
    np.testing.assert_array_equal(restarted.wrist_velocity, [0.0, 0.0, 0.0])
    assert restarted.wrist_acceleration is None
    assert restarted.timestamp_s == timestamp
    np.testing.assert_array_equal(following.wrist_velocity, [1.0, 0.0, 0.0])
    assert following.wrist_acceleration is None


def test_interval_equal_to_maximum_gap_is_valid() -> None:
    estimator = MotionEstimator(max_gap_s=0.25)
    estimator.update(make_frame(0.0))
    result = estimator.update(make_frame(0.25, (0.125, 0.0, 0.0)))
    np.testing.assert_array_equal(result.wrist_velocity, [0.5, 0.0, 0.0])


def test_interval_above_maximum_gap_restarts_history() -> None:
    estimator = MotionEstimator(max_gap_s=0.25)
    estimator.update(make_frame(0.0))
    estimator.update(make_frame(0.125, (0.125, 0.0, 0.0)))
    restarted = estimator.update(make_frame(0.5, (10.0, 0.0, 0.0)))
    following = estimator.update(make_frame(0.625, (10.125, 0.0, 0.0)))
    np.testing.assert_array_equal(restarted.wrist_velocity, [0.0, 0.0, 0.0])
    assert restarted.wrist_acceleration is None
    np.testing.assert_array_equal(following.wrist_velocity, [1.0, 0.0, 0.0])
    assert following.wrist_acceleration is None


def test_custom_maximum_gap_controls_interval_acceptance() -> None:
    estimator = MotionEstimator(max_gap_s=0.5)
    estimator.update(make_frame(0.0))
    result = estimator.update(make_frame(0.5, (0.5, 0.0, 0.0)))
    np.testing.assert_array_equal(result.wrist_velocity, [1.0, 0.0, 0.0])


def test_reset_clears_position_and_measured_velocity_history() -> None:
    estimator = MotionEstimator()
    estimator.update(make_frame(0.0))
    estimator.update(make_frame(0.125, (0.25, 0.0, 0.0)))
    estimator.reset()
    restarted = estimator.update(make_frame(0.25, (0.5, 0.0, 0.0)))
    following = estimator.update(make_frame(0.375, (0.625, 0.0, 0.0)))
    np.testing.assert_array_equal(restarted.wrist_velocity, [0.0, 0.0, 0.0])
    assert restarted.wrist_acceleration is None
    np.testing.assert_array_equal(following.wrist_velocity, [1.0, 0.0, 0.0])
    assert following.wrist_acceleration is None


def test_repeated_reset_is_safe_before_and_after_updates() -> None:
    estimator = MotionEstimator()
    for _ in range(3):
        estimator.reset()
    estimator.update(make_frame(1.0))
    estimator.reset()
    estimator.reset()
    result = estimator.update(make_frame(2.0))
    np.testing.assert_array_equal(result.wrist_velocity, [0.0, 0.0, 0.0])
    assert result.wrist_acceleration is None


@pytest.mark.parametrize("max_gap", [0.0, -0.25, np.nan, np.inf, -np.inf])
def test_invalid_maximum_gap_is_rejected(max_gap) -> None:
    with pytest.raises(ValueError):
        MotionEstimator(max_gap_s=max_gap)


def test_motion_arrays_are_finite_float32() -> None:
    estimator = MotionEstimator()
    with np.errstate(divide="raise", invalid="raise", over="raise"):
        for timestamp, wrist in ((0.0, (0.0, 0.0, 0.0)),
                                 (0.125, (0.25, -0.5, 0.125)),
                                 (0.25, (0.625, -0.875, 0.125))):
            result = estimator.update(make_frame(timestamp, wrist))
            for array in (result.wrist_velocity, result.wrist_acceleration):
                if array is not None:
                    assert array.shape == (3,)
                    assert array.dtype == np.float32
                    assert np.isfinite(array).all()


def test_update_preserves_all_input_arrays() -> None:
    frames = [make_frame(0.0), make_frame(0.125, (0.25, 0.0, 0.0))]
    arrays = [getattr(frame, field) for frame in frames
              for field in ("raw_landmarks", "normalized_landmarks", "wrist_position")]
    snapshots = [array.copy() for array in arrays]
    estimator = MotionEstimator()
    for frame in frames:
        estimator.update(frame)
    for array, snapshot in zip(arrays, snapshots):
        np.testing.assert_array_equal(array, snapshot)


def test_history_does_not_alias_input_wrist() -> None:
    estimator = MotionEstimator()
    first = make_frame(0.0)
    estimator.update(first)
    first.wrist_position[:] = 5.0
    result = estimator.update(make_frame(0.125, (0.125, 0.0, 0.0)))
    np.testing.assert_array_equal(result.wrist_velocity, [1.0, 0.0, 0.0])


def test_history_does_not_alias_returned_velocity() -> None:
    estimator = MotionEstimator()
    estimator.update(make_frame(0.0))
    previous = estimator.update(make_frame(0.125, (0.125, 0.0, 0.0)))
    previous.wrist_velocity[:] = 5.0
    result = estimator.update(make_frame(0.25, (0.25, 0.0, 0.0)))
    np.testing.assert_array_equal(result.wrist_acceleration, [0.0, 0.0, 0.0])
