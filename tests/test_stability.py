"""Camera-free stability formulas, validity gates and inclusive limits."""

from dataclasses import FrozenInstanceError

import numpy as np
import pytest

from musicpower.vision.models import HandFeatures
from musicpower.vision.stability import StabilityConfig, StabilityMetrics, assess_stability


def make_features(wrist=(0.0, 0.0, 0.0), pose=None) -> HandFeatures:
    if pose is None:
        pose = np.zeros((21, 3), dtype=np.float32)
        pose[9, 1] = 1.0
    return HandFeatures(
        timestamp_s=0.0, handedness="Left", normalized_landmarks=pose,
        bone_vectors=np.zeros((21, 3), dtype=np.float32),
        joint_angles_rad=np.zeros(10, dtype=np.float32),
        finger_distances=np.zeros(9, dtype=np.float32),
        palm_center=np.zeros(3, dtype=np.float32),
        palm_normal=np.array([0.0, 0.0, 1.0], dtype=np.float32),
        wrist_position=np.array(wrist, dtype=np.float32),
        wrist_velocity=np.zeros(3, dtype=np.float32), wrist_acceleration=None,
    )


def stable_frames(count=10) -> list[HandFeatures]:
    return [make_features() for _ in range(count)]


def symmetric_pose_window(offset: float) -> list[HandFeatures]:
    # Every coordinate is +/- offset; point 9 differs from point 0, so each
    # input meets the accepted contract. Every per-frame RMS equals offset.
    pose = np.full((21, 3), offset, dtype=np.float32)
    pose[9] = -offset
    return [make_features(pose=sign * pose) for sign in (-1, 1) for _ in range(5)]


def test_perfectly_stable_window_is_accepted() -> None:
    result = assess_stability(stable_frames(), 10, 0.5, StabilityConfig())
    assert isinstance(result, StabilityMetrics)
    assert result.frame_count == 10
    assert result.valid_fraction == 1.0
    assert result.duration_s == 0.5
    assert result.wrist_radius == 0.0
    assert result.pose_rms == 0.0
    assert result.is_stable


def test_duration_below_window_is_rejected() -> None:
    result = assess_stability(stable_frames(), 10, 0.499, StabilityConfig())
    assert not result.is_stable


def test_duration_exactly_window_is_accepted() -> None:
    assert assess_stability(stable_frames(), 10, 0.5, StabilityConfig()).is_stable


def test_nine_valid_frames_are_rejected() -> None:
    result = assess_stability(stable_frames(9), 9, 0.5, StabilityConfig())
    assert result.frame_count == 9
    assert not result.is_stable


def test_exact_minimum_frame_count_is_accepted() -> None:
    assert assess_stability(stable_frames(10), 10, 0.5, StabilityConfig()).is_stable


def test_fraction_below_minimum_is_rejected() -> None:
    result = assess_stability(stable_frames(10), 13, 0.5, StabilityConfig())
    assert result.valid_fraction == pytest.approx(10 / 13)
    assert not result.is_stable


def test_fraction_exactly_point_eight_is_accepted() -> None:
    result = assess_stability(stable_frames(12), 15, 0.5, StabilityConfig())
    assert result.valid_fraction == 0.80
    assert result.is_stable


def test_wrist_radius_above_default_limit_is_rejected() -> None:
    frames = [make_features((sign * 0.036, 0.0, 0.0))
              for sign in (-1, 1) for _ in range(5)]
    result = assess_stability(frames, 10, 0.5, StabilityConfig())
    assert result.wrist_radius == pytest.approx(0.036)
    assert not result.is_stable


def test_wrist_radius_exactly_limit_is_accepted() -> None:
    # Use the actual float32 coordinate value as the config limit: decimal
    # 0.035 is not exactly representable in the accepted float32 contract.
    limit = float(np.float32(0.035))
    frames = [make_features((sign * limit, 0.0, 0.0))
              for sign in (-1, 1) for _ in range(5)]
    result = assess_stability(frames, 10, 0.5, StabilityConfig(max_wrist_radius=limit))
    assert result.wrist_radius == limit
    assert result.is_stable


def test_wrist_radius_uses_xy_euclidean_distance_and_maximum() -> None:
    frames = stable_frames(9) + [make_features((0.03, 0.04, 0.0))]
    result = assess_stability(frames, 10, 0.5, StabilityConfig())
    assert result.wrist_radius == pytest.approx(0.05, abs=1e-8)
    assert not result.is_stable


def test_wrist_center_is_coordinate_median_rather_than_mean() -> None:
    frames = stable_frames(9) + [make_features((0.25, 0.0, 0.0))]
    result = assess_stability(frames, 10, 0.5, StabilityConfig())
    assert result.wrist_radius == 0.25


def test_pose_rms_above_default_limit_is_rejected() -> None:
    result = assess_stability(symmetric_pose_window(0.061), 10, 0.5, StabilityConfig())
    assert result.pose_rms == pytest.approx(0.061, abs=1e-8)
    assert not result.is_stable


def test_pose_rms_at_point_zero_six_is_accepted() -> None:
    result = assess_stability(symmetric_pose_window(0.060), 10, 0.5, StabilityConfig())
    assert result.pose_rms == pytest.approx(0.060, abs=1e-8)
    assert result.is_stable


def test_pose_rms_exactly_representable_limit_is_accepted() -> None:
    result = assess_stability(symmetric_pose_window(0.0625), 10, 0.5,
                              StabilityConfig(max_pose_rms=0.0625))
    assert result.pose_rms == 0.0625
    assert result.is_stable


@pytest.mark.parametrize("field", ["max_wrist_radius", "max_pose_rms"])
def test_exceeding_a_maximum_by_one_float64_step_is_rejected(field) -> None:
    limit = np.nextafter(0.0625, 0.0)
    if field == "max_wrist_radius":
        frames = [make_features((sign * 0.0625, 0.0, 0.0))
                  for sign in (-1, 1) for _ in range(5)]
    else:
        frames = symmetric_pose_window(0.0625)
    result = assess_stability(frames, 10, 0.5, StabilityConfig(**{field: limit}))
    assert not result.is_stable


def test_pose_rms_is_linear_ninety_fifth_percentile() -> None:
    pose = make_features().normalized_landmarks.copy()
    frames = stable_frames(19) + [make_features(pose=pose + 1.0)]
    # N=20 gives percentile index 18.05: 19 zero RMSs and one RMS=1 -> 0.05.
    result = assess_stability(frames, 20, 0.5, StabilityConfig())
    assert result.pose_rms == pytest.approx(0.05, abs=1e-12)
    assert result.is_stable


def test_zero_valid_frames_has_deterministic_zero_geometry() -> None:
    result = assess_stability([], 5, 0.5, StabilityConfig())
    assert result.frame_count == 0
    assert result.valid_fraction == 0.0
    assert result.wrist_radius == result.pose_rms == 0.0
    assert not result.is_stable


def test_zero_total_observations_has_zero_fraction() -> None:
    result = assess_stability([], 0, 0.5, StabilityConfig())
    assert result.valid_fraction == 0.0
    assert not result.is_stable


@pytest.mark.parametrize("total", [-1, 0, 9])
def test_impossible_observation_counts_are_rejected(total) -> None:
    with pytest.raises(ValueError):
        assess_stability(stable_frames(), total, 0.5, StabilityConfig())


@pytest.mark.parametrize("total", [0.5, np.nan, np.inf])
def test_observation_count_must_be_an_integer(total) -> None:
    with pytest.raises(ValueError):
        assess_stability([], total, 0.5, StabilityConfig())


@pytest.mark.parametrize("duration", [-0.1, np.nan, np.inf, -np.inf])
def test_invalid_duration_is_rejected(duration) -> None:
    with pytest.raises(ValueError):
        assess_stability([], 0, duration, StabilityConfig())


def test_metrics_are_finite_and_repeated_calls_are_identical() -> None:
    frames = symmetric_pose_window(0.0625)
    first = assess_stability(frames, 12, 0.75, StabilityConfig())
    second = assess_stability(frames, 12, 0.75, StabilityConfig())
    assert first == second
    assert np.isfinite([first.valid_fraction, first.duration_s,
                       first.wrist_radius, first.pose_rms]).all()


def test_input_feature_arrays_are_not_mutated() -> None:
    frames = stable_frames()
    arrays = [getattr(frame, field) for frame in frames for field in (
        "normalized_landmarks", "bone_vectors", "joint_angles_rad", "finger_distances",
        "palm_center", "palm_normal", "wrist_position", "wrist_velocity",
    )]
    snapshots = [array.copy() for array in arrays]
    assess_stability(frames, 10, 0.5, StabilityConfig())
    for array, snapshot in zip(arrays, snapshots):
        np.testing.assert_array_equal(array, snapshot)


def test_wrist_z_movement_does_not_affect_xy_radius() -> None:
    frames = [make_features((0.0, 0.0, float(index))) for index in range(10)]
    result = assess_stability(frames, 10, 0.5, StabilityConfig())
    assert result.wrist_radius == 0.0
    assert result.is_stable


def test_pose_rms_includes_z_and_averages_all_sixty_three_coordinates() -> None:
    base = make_features().normalized_landmarks.copy()
    frames = [make_features(pose=base + [0.0, 0.0, sign * 0.125])
              for sign in (-1, 1) for _ in range(5)]
    result = assess_stability(frames, 10, 0.5, StabilityConfig())
    assert result.pose_rms == pytest.approx(0.125 / np.sqrt(3), abs=1e-12)
    assert not result.is_stable


@pytest.mark.parametrize("options", [
    {"window_s": 0.0}, {"window_s": -0.5}, {"window_s": np.nan}, {"window_s": np.inf},
    {"min_valid_frames": 0}, {"min_valid_frames": -1}, {"min_valid_frames": 1.5},
    {"min_valid_frames": np.nan}, {"min_valid_frames": np.inf},
    {"min_valid_fraction": 0.0}, {"min_valid_fraction": -0.1},
    {"min_valid_fraction": 1.01}, {"min_valid_fraction": np.nan},
    {"min_valid_fraction": np.inf},
    {"max_wrist_radius": -0.001}, {"max_wrist_radius": np.nan},
    {"max_wrist_radius": np.inf},
    {"max_pose_rms": -0.001}, {"max_pose_rms": np.nan}, {"max_pose_rms": np.inf},
])
def test_invalid_config_is_rejected(options) -> None:
    with pytest.raises(ValueError):
        StabilityConfig(**options)


def test_zero_geometry_limits_accept_perfect_stability() -> None:
    config = StabilityConfig(max_wrist_radius=0.0, max_pose_rms=0.0,
                             min_valid_fraction=1.0)
    assert assess_stability(stable_frames(), 10, 0.5, config).is_stable


def test_config_is_frozen() -> None:
    config = StabilityConfig()
    with pytest.raises(FrozenInstanceError):
        config.window_s = 1.0
