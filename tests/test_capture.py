"""Explicit capture windows and CR-001 real pose-medoid representatives."""

from dataclasses import replace

import numpy as np
import pytest

from musicpower.vision.capture import CapturedSample, CaptureController, CaptureState
from musicpower.vision.models import HandFeatures
from musicpower.vision.stability import StabilityConfig


ARRAY_FIELDS = (
    "normalized_landmarks", "bone_vectors", "joint_angles_rad", "finger_distances",
    "palm_center", "palm_normal", "wrist_position", "wrist_velocity", "wrist_acceleration",
)


def make_features(value=0.0, handedness="Left", acceleration=None, timestamp=0.0) -> HandFeatures:
    pose = np.zeros((21, 3), dtype=np.float32)
    pose[9, 1] = 1.0
    pose[1, 0] = value
    return HandFeatures(
        timestamp_s=timestamp, handedness=handedness, normalized_landmarks=pose,
        bone_vectors=np.full((21, 3), value + 10.0, dtype=np.float32),
        joint_angles_rad=np.full(10, value + 20.0, dtype=np.float32),
        finger_distances=np.full(9, value + 30.0, dtype=np.float32),
        palm_center=np.full(3, value + 40.0, dtype=np.float32),
        palm_normal=np.array([0.0, 0.0, 1.0], dtype=np.float32),
        wrist_position=np.full(3, value + 50.0, dtype=np.float32),
        wrist_velocity=np.full(3, value + 60.0, dtype=np.float32),
        wrist_acceleration=acceleration,
    )


def finish_window(controller, frames, start=0.0, duration=0.5):
    result = None
    for index, frame in enumerate(frames):
        timestamp = start + duration * index / max(len(frames) - 1, 1)
        if len(frames) == 1:
            timestamp = start + duration
        result = controller.update(frame, timestamp)
        if index < len(frames) - 1:
            assert result is None
            assert controller.state is CaptureState.CAPTURING
    return result


def accept_stable_window(controller=None, label="FIST", start=0.0):
    controller = CaptureController() if controller is None else controller
    controller.request(label, start)
    frames = [make_features(timestamp=start + index / 18) for index in range(10)]
    sample = finish_window(controller, frames, start)
    assert isinstance(sample, CapturedSample)
    return controller, sample


def test_initial_state_is_ready() -> None:
    assert CaptureController().state is CaptureState.READY


def test_request_starts_capturing_without_immediate_sample() -> None:
    controller = CaptureController()
    assert controller.request("FIST", 0.0) is None
    assert controller.state is CaptureState.CAPTURING


def test_updates_without_a_request_do_not_create_samples() -> None:
    controller = CaptureController()
    assert controller.update(make_features(), 10.0) is None
    assert controller.state is CaptureState.READY


def test_before_window_end_remains_capturing_even_with_enough_frames() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    assert finish_window(controller, [make_features() for _ in range(20)], duration=0.499) is None
    assert controller.state is CaptureState.CAPTURING


def test_exactly_half_second_can_complete_capture() -> None:
    controller, sample = accept_stable_window()
    assert controller.state is CaptureState.ACCEPTED
    assert sample.capture_timestamp_s == 0.5
    assert sample.stability.duration_s == 0.5


def test_late_completion_uses_elapsed_time_without_a_fixed_fps() -> None:
    controller = CaptureController()
    controller.request("FIST", 2.0)
    for timestamp in (2.0, 2.01, 2.05, 2.08, 2.15, 2.16, 2.23, 2.3, 2.49):
        assert controller.update(make_features(timestamp=timestamp), timestamp) is None
    sample = controller.update(make_features(timestamp=2.75), 2.75)
    assert sample is not None
    assert sample.capture_timestamp_s == 2.75
    assert sample.features.timestamp_s == 2.0
    assert sample.stability.duration_s == 0.75


def test_custom_window_duration_is_honored() -> None:
    controller = CaptureController(StabilityConfig(window_s=0.75))
    controller.request("FIST", 0.0)
    assert finish_window(controller, [make_features() for _ in range(10)]) is None
    assert controller.state is CaptureState.CAPTURING
    assert controller.update(make_features(), 0.75) is not None


def test_single_frame_cannot_meet_default_minimum_count() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    assert controller.update(make_features(), 0.5) is None
    assert controller.state is CaptureState.REJECTED_NO_HAND


def test_no_hand_entire_window_is_rejected() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    assert finish_window(controller, [None] * 10) is None
    assert controller.state is CaptureState.REJECTED_NO_HAND


def test_insufficient_valid_frames_is_no_hand_rejection() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    assert finish_window(controller, [make_features() for _ in range(9)]) is None
    assert controller.state is CaptureState.REJECTED_NO_HAND


@pytest.mark.parametrize("missing,accepted", [(1, True), (2, True), (3, False)])
def test_each_missing_update_counts_in_fraction_denominator(missing, accepted) -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    sample = finish_window(controller, [None] * missing + [make_features() for _ in range(10)])
    if accepted:
        assert sample is not None
        assert sample.stability.valid_fraction == 10 / (10 + missing)
        assert sample.stability.frame_count == 10
        assert controller.state is CaptureState.ACCEPTED
    else:
        assert sample is None
        assert controller.state is CaptureState.REJECTED_NO_HAND


def test_exact_minimum_valid_fraction_is_accepted() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    sample = finish_window(controller, [None] * 3 + [make_features() for _ in range(12)])
    assert sample is not None
    assert sample.stability.valid_fraction == 0.80


@pytest.mark.parametrize("geometry", ["wrist", "pose"])
def test_sufficient_but_moving_data_is_rejected_as_unstable(geometry) -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    frames = []
    for sign in (-1, 1):
        for _ in range(5):
            frame = make_features()
            if geometry == "wrist":
                frame = replace(frame, wrist_position=np.array([sign * 0.05, 0.0, 0.0]))
            else:
                pose = frame.normalized_landmarks.copy()
                pose[1, 0] = sign * 1.0
                frame = replace(frame, normalized_landmarks=pose)
            frames.append(frame)
    assert finish_window(controller, frames) is None
    assert controller.state is CaptureState.REJECTED_UNSTABLE


@pytest.mark.parametrize("missing,valid", [(0, 9), (3, 10)])
def test_no_hand_rejection_takes_precedence_over_unstable_geometry(missing, valid) -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    frames = [None] * missing + [make_features(float(index)) for index in range(valid)]
    assert finish_window(controller, frames) is None
    assert controller.state is CaptureState.REJECTED_NO_HAND


def test_stable_window_returns_one_labeled_sample() -> None:
    controller, sample = accept_stable_window(label="VICTORY")
    assert controller.state is CaptureState.ACCEPTED
    assert sample.label == "VICTORY"
    assert sample.schema_version == "0.1"
    assert sample.stability.is_stable


def test_later_updates_never_repeat_an_accepted_sample() -> None:
    controller, _ = accept_stable_window()
    for timestamp, features in ((0.5, make_features()), (0.75, None), (1.0, make_features())):
        assert controller.update(features, timestamp) is None
        assert controller.state is CaptureState.ACCEPTED


def test_overlapping_request_preserves_original_timer_and_label() -> None:
    controller = CaptureController()
    controller.request("ORIGINAL", 0.0)
    for _ in range(9):
        assert controller.update(make_features(), 0.1) is None
    controller.request("REPLACEMENT", 0.4)
    sample = controller.update(make_features(), 0.5)
    assert sample is not None
    assert sample.label == "ORIGINAL"
    assert sample.stability.frame_count == 10
    assert sample.stability.duration_s == 0.5


def test_new_request_after_acceptance_clears_previous_window() -> None:
    controller, _ = accept_stable_window(label="FIRST")
    controller.request("SECOND", 1.0)
    assert controller.state is CaptureState.CAPTURING
    sample = finish_window(controller, [make_features() for _ in range(10)], start=1.0)
    assert sample is not None
    assert sample.label == "SECOND"
    assert sample.stability.frame_count == 10


@pytest.mark.parametrize("unstable", [False, True])
def test_new_request_after_rejection_clears_missing_and_moving_data(unstable) -> None:
    controller = CaptureController()
    controller.request("FIRST", 0.0)
    frames = [make_features(float(index)) for index in range(10)] if unstable else [None] * 10
    assert finish_window(controller, frames) is None
    terminal_state = controller.state
    assert controller.update(make_features(), 0.75) is None
    assert controller.state is terminal_state
    controller.request("SECOND", 1.0)
    sample = finish_window(controller, [make_features() for _ in range(10)], start=1.0)
    assert sample is not None
    assert sample.label == "SECOND"
    assert sample.stability.valid_fraction == 1.0


@pytest.mark.parametrize("label", ["", " ", "\t\n", None, 123])
def test_empty_or_non_string_labels_are_rejected(label) -> None:
    controller = CaptureController()
    with pytest.raises(ValueError):
        controller.request(label, 0.0)
    assert controller.state is CaptureState.READY


def test_basic_label_validation_strips_outer_whitespace() -> None:
    _, sample = accept_stable_window(label="  FIST  ")
    assert sample.label == "FIST"


@pytest.mark.parametrize("timestamp", [np.nan, np.inf, -np.inf])
def test_non_finite_request_timestamp_is_rejected(timestamp) -> None:
    controller = CaptureController()
    with pytest.raises(ValueError):
        controller.request("FIST", timestamp)
    assert controller.state is CaptureState.READY


@pytest.mark.parametrize("timestamp", [np.nan, np.inf, -np.inf])
@pytest.mark.parametrize("capturing", [False, True])
def test_non_finite_update_timestamp_is_rejected_without_changing_state(timestamp, capturing) -> None:
    controller = CaptureController()
    if capturing:
        controller.request("FIST", 0.0)
    state = controller.state
    with pytest.raises(ValueError):
        controller.update(make_features(), timestamp)
    assert controller.state is state


def test_update_before_request_time_is_rejected_without_counting_observation() -> None:
    controller = CaptureController()
    controller.request("FIST", 2.0)
    with pytest.raises(ValueError):
        controller.update(None, 1.99)
    assert controller.state is CaptureState.CAPTURING
    sample = finish_window(controller, [make_features() for _ in range(10)], start=2.0)
    assert sample is not None
    assert sample.stability.valid_fraction == 1.0


def test_repeated_timestamps_are_separate_observations_without_elapsed_time() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    for _ in range(9):
        assert controller.update(make_features(), 0.0) is None
        assert controller.state is CaptureState.CAPTURING
    sample = controller.update(make_features(), 0.5)
    assert sample is not None
    assert sample.stability.frame_count == 10


def test_backward_update_time_within_request_window_does_not_invent_elapsed_time() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    assert controller.update(make_features(), 0.4) is None
    assert controller.update(make_features(), 0.3) is None
    assert controller.state is CaptureState.CAPTURING


@pytest.fixture
def medoid_window():
    controller = CaptureController(StabilityConfig(max_pose_rms=2.0))
    controller.request("MEDOID", 1.0)
    # Coordinate median at p1.x=5 is absent from the source poses. Poses 4
    # and 6 tie at minimum RMS; index 4 is the first closest observation.
    # Numerical arrays encode source identity independently of pose values.
    frames = []
    for index, value in enumerate((8, 0, 2, 2, 4, 4, 6, 6, 6, 8)):
        frame = make_features(value, handedness="Left" if index == 4 else "Right",
                              timestamp=1.0 + index / 18)
        frames.append(replace(
            frame,
            bone_vectors=np.full((21, 3), 10.0 + index, dtype=np.float32),
            joint_angles_rad=np.full(10, 20.0 + index, dtype=np.float32),
            finger_distances=np.full(9, 30.0 + index, dtype=np.float32),
            palm_center=np.array([40.0 + index, index, -index], dtype=np.float32),
            palm_normal=np.array([0.0, 1.0, 0.0] if index == 4 else [1.0, 0.0, 0.0],
                                 dtype=np.float32),
            wrist_position=np.array([index * 0.001, 0.0, 0.0], dtype=np.float32),
            wrist_velocity=np.array([60.0 + index, 2.0 * index, -index], dtype=np.float32),
            wrist_acceleration=np.array([index, -index, 0.5 * index], dtype=np.float32),
        ))
    sample = finish_window(controller, frames, start=1.0)
    assert sample is not None
    return sample, frames


def test_median_pose_is_only_selection_reference_and_closest_real_frame_wins(medoid_window) -> None:
    sample, frames = medoid_window
    expected = np.zeros((21, 3), dtype=np.float32)
    expected[9, 1] = 1.0
    expected[1, 0] = 4.0
    np.testing.assert_array_equal(sample.features.normalized_landmarks, expected)
    np.testing.assert_array_equal(sample.features.normalized_landmarks, frames[4].normalized_landmarks)
    # The reference's p1.x=5 is intentionally absent from the returned pose.
    assert np.median([frame.normalized_landmarks[1, 0] for frame in frames]) == 5.0


@pytest.mark.parametrize("field,shape,expected", [
    ("bone_vectors", (21, 3), 14.0),
    ("joint_angles_rad", (10,), 24.0),
    ("finger_distances", (9,), 34.0),
    ("palm_center", (3,), [44.0, 4.0, -4.0]),
    ("palm_normal", (3,), [0.0, 1.0, 0.0]),
    ("wrist_position", (3,), [0.004, 0.0, 0.0]),
    ("wrist_velocity", (3,), [64.0, 8.0, -4.0]),
    ("wrist_acceleration", (3,), [4.0, -4.0, 2.0]),
])
def test_representative_arrays_come_from_same_selected_real_frame(
    medoid_window, field, shape, expected,
) -> None:
    sample, frames = medoid_window
    array = getattr(sample.features, field)
    expected_array = np.broadcast_to(np.array(expected, dtype=np.float32), shape)
    np.testing.assert_array_equal(array, expected_array)
    np.testing.assert_array_equal(array, getattr(frames[4], field))


@pytest.mark.parametrize("field", ARRAY_FIELDS)
def test_selected_frame_arrays_are_independent_copies(medoid_window, field) -> None:
    sample, frames = medoid_window
    output_array, source_array = getattr(sample.features, field), getattr(frames[4], field)
    assert not np.shares_memory(output_array, source_array)
    snapshot = output_array.copy()
    source_array[:] = 999.0
    np.testing.assert_array_equal(output_array, snapshot)


def test_medoid_tie_selects_earliest_closest_frame_in_capture_order(medoid_window) -> None:
    sample, frames = medoid_window
    assert sample.features.timestamp_s == frames[4].timestamp_s
    np.testing.assert_array_equal(sample.features.bone_vectors, frames[4].bone_vectors)
    assert frames[4].timestamp_s != frames[5].timestamp_s
    np.testing.assert_array_equal(frames[4].normalized_landmarks, frames[5].normalized_landmarks)


def test_medoid_scores_include_z_across_all_normalized_coordinates() -> None:
    # Median at p1.(x,z)=(0.5,1). Source index 1 is nearest in XYZ RMS;
    # excluding Z would tie indices 0 and 1 and incorrectly choose index 0.
    coordinates = [(0.0, 4.0), (1.0, 0.0)] + [(-2.0, -2.0)] * 4 + [(2.0, 2.0)] * 4
    frames = []
    for index, (x, z) in enumerate(coordinates):
        frame = make_features(timestamp=index / 18)
        pose = frame.normalized_landmarks.copy()
        pose[1] = (x, 0.0, z)
        frames.append(replace(frame, normalized_landmarks=pose))
    controller = CaptureController(StabilityConfig(max_pose_rms=1.0))
    controller.request("MEDOID", 0.0)
    sample = finish_window(controller, frames)
    assert sample is not None
    np.testing.assert_array_equal(sample.features.normalized_landmarks, frames[1].normalized_landmarks)
    assert sample.features.timestamp_s == frames[1].timestamp_s


def test_representative_arrays_are_float32_and_finite(medoid_window) -> None:
    sample, _ = medoid_window
    for field in ARRAY_FIELDS:
        array = getattr(sample.features, field)
        if array is not None:
            assert array.dtype == np.float32
            assert np.isfinite(array).all()


def test_acceleration_remains_none_when_all_frames_lack_it() -> None:
    _, sample = accept_stable_window()
    assert sample.features.wrist_acceleration is None


def test_acceleration_is_selected_frame_value_without_window_aggregation() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    frames = [make_features(acceleration=np.array(vector, dtype=np.float32)) for vector in (
        (1.0, 9.0, -3.0), (3.0, 1.0, -1.0), (9.0, 3.0, -9.0),
    )] + [make_features() for _ in range(7)]
    sample = finish_window(controller, frames)
    assert sample is not None
    np.testing.assert_array_equal(sample.features.wrist_acceleration, [1.0, 9.0, -3.0])
    assert not np.shares_memory(sample.features.wrist_acceleration, frames[0].wrist_acceleration)


def test_medoid_acceleration_none_stays_none_despite_other_available_arrays() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    frames = [make_features()] + [make_features(acceleration=np.full(3, index, dtype=np.float32))
                                for index in range(1, 10)]
    sample = finish_window(controller, frames)
    assert sample is not None
    assert sample.features.wrist_acceleration is None


def test_non_pose_features_are_selected_observation_values_not_median_midpoints() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    frames = [replace(make_features(), wrist_velocity=np.full(3, value))
              for value in (1, 1, 1, 1, 1, 3, 3, 3, 3, 3)]
    sample = finish_window(controller, frames)
    assert sample is not None
    np.testing.assert_array_equal(sample.features.wrist_velocity, [1.0, 1.0, 1.0])


def test_palm_normal_is_selected_frame_value_without_median_or_renormalization() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    frames = [replace(make_features(), palm_normal=np.array(normal))
              for normal in ((1.0, 0.0, 0.0),) * 5 + ((0.0, 1.0, 0.0),) * 5]
    sample = finish_window(controller, frames)
    assert sample is not None
    np.testing.assert_array_equal(sample.features.palm_normal, [1.0, 0.0, 0.0])
    assert not np.shares_memory(sample.features.palm_normal, frames[0].palm_normal)


@pytest.mark.parametrize("near_zero", [False, True])
def test_degenerate_window_normal_median_does_not_change_selected_source_normal(near_zero) -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    normals = [(1e-20, 0.0, 0.0)] * 10 if near_zero else (
        [(1.0, 0.0, 0.0)] * 5 + [(-1.0, 0.0, 0.0)] * 5)
    frames = [replace(make_features(), palm_normal=np.array(normal)) for normal in normals]
    sample = finish_window(controller, frames)
    assert sample is not None
    expected = np.array([1e-20, 0.0, 0.0] if near_zero else [1.0, 0.0, 0.0], dtype=np.float32)
    np.testing.assert_array_equal(sample.features.palm_normal, expected)


def test_zero_selected_palm_normal_remains_zero() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    frames = [replace(make_features(), palm_normal=np.zeros(3, dtype=np.float32))]
    frames += [make_features() for _ in range(9)]
    sample = finish_window(controller, frames)
    assert sample is not None
    np.testing.assert_array_equal(sample.features.palm_normal, [0.0, 0.0, 0.0])


@pytest.mark.parametrize("labels,expected", [
    ([None] * 4 + ["Left"] * 2 + ["Right"] * 4, "Right"),
    ([None] * 10, None),
    ([None, "Left"] + ["Right"] * 4 + ["Left"] * 3 + [None], "Left"),
    (["Left"] + ["Other"] * 4 + ["Right"] * 4 + [None], "Other"),
    (["Right"] * 5 + ["Left"] * 5, "Right"),
])
def test_handedness_uses_non_none_majority_and_first_tied_label(labels, expected) -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    sample = finish_window(controller, [make_features(handedness=label) for label in labels])
    assert sample is not None
    assert sample.handedness == sample.features.handedness == expected


def test_representative_timestamp_is_selected_source_timestamp(medoid_window) -> None:
    sample, frames = medoid_window
    assert sample.features.timestamp_s == frames[4].timestamp_s == 1.0 + 4 / 18
    assert sample.features.timestamp_s != sample.capture_timestamp_s


def test_capture_timestamp_is_completion_timestamp(medoid_window) -> None:
    sample, _ = medoid_window
    assert sample.capture_timestamp_s == 1.5
    assert sample.stability.duration_s == 0.5


def test_window_majority_handedness_overrides_selected_frame_metadata(medoid_window) -> None:
    sample, frames = medoid_window
    assert frames[4].handedness == "Left"
    assert sample.features.handedness == sample.handedness == "Right"


def test_medoid_ties_use_capture_order_rather_than_source_timestamp_order() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    frames = [make_features(timestamp=10.0)] + [make_features(timestamp=1.0) for _ in range(9)]
    sample = finish_window(controller, frames)
    assert sample is not None
    assert sample.features.timestamp_s == 10.0
    assert sample.capture_timestamp_s == 0.5


def test_repeated_identical_sequences_select_identical_non_first_medoid(medoid_window) -> None:
    first, frames = medoid_window
    controller = CaptureController(StabilityConfig(max_pose_rms=2.0))
    controller.request("MEDOID", 1.0)
    second = finish_window(controller, frames, start=1.0)
    assert second is not None
    assert first.features.timestamp_s == second.features.timestamp_s == frames[4].timestamp_s
    assert first.handedness == second.handedness
    assert first.stability == second.stability
    for field in ARRAY_FIELDS:
        np.testing.assert_array_equal(getattr(first.features, field), getattr(second.features, field))


def test_negative_finite_capture_timestamps_are_valid() -> None:
    _, sample = accept_stable_window(start=-1.0)
    assert sample.capture_timestamp_s == -0.5
    assert sample.features.timestamp_s == -1.0


def test_repeated_identical_sequences_produce_identical_samples() -> None:
    _, first = accept_stable_window(label="FIST", start=1.0)
    _, second = accept_stable_window(label="FIST", start=1.0)
    assert first.schema_version == second.schema_version
    assert first.label == second.label
    assert first.capture_timestamp_s == second.capture_timestamp_s
    assert first.features.timestamp_s == second.features.timestamp_s
    assert first.handedness == second.handedness
    assert first.stability == second.stability
    for field in ARRAY_FIELDS:
        first_array, second_array = getattr(first.features, field), getattr(second.features, field)
        if first_array is None:
            assert second_array is None
        else:
            np.testing.assert_array_equal(first_array, second_array)
            assert not np.shares_memory(first_array, second_array)


def test_capture_preserves_source_arrays_and_output_does_not_alias_them() -> None:
    frames = [make_features(value=index * 0.001,
                            acceleration=np.full(3, index, dtype=np.float32))
              for index in range(10)]
    arrays = [getattr(frame, field) for frame in frames for field in ARRAY_FIELDS]
    snapshots = [array.copy() for array in arrays]
    controller = CaptureController()
    controller.request("FIST", 0.0)
    sample = finish_window(controller, frames)
    assert sample is not None
    for array, snapshot in zip(arrays, snapshots):
        np.testing.assert_array_equal(array, snapshot)
    for field in ARRAY_FIELDS:
        for frame in frames:
            assert not np.shares_memory(getattr(sample.features, field), getattr(frame, field))


def test_observation_history_does_not_alias_later_mutated_feature_arrays() -> None:
    controller = CaptureController()
    controller.request("FIST", 0.0)
    first = make_features()
    assert controller.update(first, 0.0) is None
    first.wrist_position[:] = 500.0
    for _ in range(8):
        assert controller.update(make_features(), 0.25) is None
    sample = controller.update(make_features(), 0.5)
    assert sample is not None
    assert sample.stability.wrist_radius == 0.0
    np.testing.assert_array_equal(sample.features.wrist_position, [50.0, 50.0, 50.0])


def test_invalid_overlapping_request_preserves_active_capture() -> None:
    controller = CaptureController()
    controller.request("ORIGINAL", 0.0)
    with pytest.raises(ValueError):
        controller.request("", 0.4)
    sample = finish_window(controller, [make_features() for _ in range(10)])
    assert sample is not None
    assert sample.label == "ORIGINAL"


def test_pose_medoid_accepts_stable_window_with_degenerate_median_pose() -> None:
    """CR-001: valid producer poses need not have a valid synthetic median."""
    from musicpower.vision.features import extract_features
    from musicpower.vision.models import HandFrame, MotionState, normalize_landmarks
    from musicpower.vision.stability import assess_stability

    frames = []
    for index in range(10):
        timestamp = index / 18
        raw = np.zeros((21, 3), dtype=np.float32)
        raw[9, 1] = -0.1 if index < 5 else 0.1
        hand = HandFrame(timestamp, "Left", raw, normalize_landmarks(raw),
                         np.zeros(3, dtype=np.float32))
        motion = MotionState(timestamp, np.zeros(3, dtype=np.float32), None)
        frames.append(extract_features(hand, motion))

    for frame in frames:
        np.testing.assert_array_equal(frame.normalized_landmarks[0], [0.0, 0.0, 0.0])
        assert np.linalg.norm(frame.normalized_landmarks[9]) == pytest.approx(1.0)
    median_pose = np.median(np.stack([frame.normalized_landmarks for frame in frames]), axis=0)
    np.testing.assert_array_equal(median_pose[9] - median_pose[0], [0.0, 0.0, 0.0])
    config = StabilityConfig(max_pose_rms=0.2)
    metrics = assess_stability(frames, 10, 0.5, config)
    assert metrics.is_stable
    assert metrics.pose_rms == pytest.approx(1 / np.sqrt(63), abs=1e-12)

    controller = CaptureController(config)
    controller.request("POSE", 0.0)
    sample = finish_window(controller, frames)
    assert isinstance(sample, CapturedSample)
    assert controller.state is CaptureState.ACCEPTED
    # Both sides tie around the degenerate reference. Earliest real frame wins.
    source = frames[0]
    assert sample.features.timestamp_s == source.timestamp_s
    assert sample.capture_timestamp_s == 0.5
    assert np.linalg.norm(sample.features.normalized_landmarks[9]
                          - sample.features.normalized_landmarks[0]) == pytest.approx(1.0)
    for field in ARRAY_FIELDS:
        output_array, source_array = getattr(sample.features, field), getattr(source, field)
        if source_array is None:
            assert output_array is None
        else:
            np.testing.assert_array_equal(output_array, source_array)
            assert not np.shares_memory(output_array, source_array)
    assert controller.update(frames[-1], 0.75) is None
    controller.request("NEXT", 1.0)
    assert controller.state is CaptureState.CAPTURING
