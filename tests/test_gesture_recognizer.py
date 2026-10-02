"""Deterministic recognition from synthetic, validated v0.1 HandFeatures."""

from dataclasses import fields, replace
from math import pi

import numpy as np
import pytest

from musicpower.gesture import (
    FingerState,
    FingerStates,
    GestureLabel,
    GesturePrediction,
    GestureRecognizerConfig,
    recognize_gesture,
    unknown_prediction,
)
from musicpower.vision.models import HandFeatures


E = FingerState.EXTENDED
C = FingerState.CURLED
A = FingerState.AMBIGUOUS

FINGER_MAP = (
    ("index", (2, 3), (5, 6, 7, 8)),
    ("middle", (4, 5), (9, 10, 11, 12)),
    ("ring", (6, 7), (13, 14, 15, 16)),
    ("pinky", (8, 9), (17, 18, 19, 20)),
)
SEGMENTS = (
    ("index", 5, 6), ("index", 6, 7), ("index", 7, 8),
    ("middle", 9, 10), ("middle", 10, 11), ("middle", 11, 12),
    ("ring", 13, 14), ("ring", 14, 15), ("ring", 15, 16),
    ("pinky", 17, 18), ("pinky", 18, 19), ("pinky", 19, 20),
)


def make_features(bends=(3.0, 3.0, 3.0, 3.0)) -> HandFeatures:
    # All segments are 0.25; wrist is zero and landmark 9 is (0,1,0).
    # Joint angles are controlled independently at this consumer boundary.
    points = np.zeros((21, 3), dtype=np.float32)
    points[1:5, 0] = (0.25, 0.5, 0.75, 1.0)
    for x, (_, _, chain) in zip((-1.0, 0.0, 1.0, 2.0), FINGER_MAP):
        points[list(chain), 0] = x
        points[list(chain), 1] = (1.0, 1.25, 1.5, 1.75)
    angles = np.array((0.0, 0.0) + tuple(
        angle for bend in bends for angle in (bend, bend)
    ), dtype=np.float32)
    return HandFeatures(
        timestamp_s=1.25,
        handedness="Left",
        normalized_landmarks=points,
        bone_vectors=np.zeros((21, 3), dtype=np.float32),
        joint_angles_rad=angles,
        finger_distances=np.ones(9, dtype=np.float32),
        palm_center=np.array((0.4, 0.8, 0.0), dtype=np.float32),
        palm_normal=np.array((0.0, 0.0, 1.0), dtype=np.float32),
        wrist_position=np.array((0.2, 0.4, -0.1), dtype=np.float32),
        wrist_velocity=np.array((0.1, 0.0, 0.2), dtype=np.float32),
        wrist_acceleration=np.array((0.3, 0.2, 0.1), dtype=np.float32),
    )


def with_segment(features: HandFeatures, start: int, end: int,
                 length: float) -> HandFeatures:
    points = features.normalized_landmarks.copy()
    # Isolate the length in x so subtracting a large offset cannot swallow it.
    # Middle MCP (landmark 9) keeps the valid 0->9 palm scale.
    height = 1.0 if start == 9 else 2.0
    points[start] = (0.0, height, 0.0)
    points[end] = (length, height, 0.0)
    return replace(features, normalized_landmarks=points)


@pytest.mark.parametrize("bends,label,states", [
    ((3.0, 3.0, 3.0, 3.0), GestureLabel.OPEN_PALM, (E, E, E, E)),
    ((1.0, 1.0, 1.0, 1.0), GestureLabel.FIST, (C, C, C, C)),
    ((3.0, 3.0, 1.0, 1.0), GestureLabel.VICTORY, (E, E, C, C)),
    ((3.0, 1.0, 1.0, 1.0), GestureLabel.INDEX_UP, (E, C, C, C)),
])
def test_exact_known_gesture_rules(bends, label, states) -> None:
    prediction = recognize_gesture(make_features(bends))
    assert isinstance(prediction, GesturePrediction)
    assert prediction.label == label
    assert prediction.fingers == FingerStates(*states)
    assert 0.5 <= prediction.score <= 1.0


@pytest.mark.parametrize("states", [
    (C, E, C, C),  # Middle only.
    (E, C, E, C),  # Index and ring.
    (E, E, E, C), (E, E, C, E), (E, C, E, E), (C, E, E, E),
    (C, C, C, E), (C, C, E, C), (C, C, E, E),
    (C, E, C, E), (C, E, E, C), (E, C, C, E),
])
def test_every_other_nonambiguous_tuple_is_unknown(states) -> None:
    bends = tuple(3.0 if state == E else 1.0 for state in states)
    prediction = recognize_gesture(make_features(bends))
    assert prediction.label == GestureLabel.UNKNOWN
    assert prediction.score == 0.0
    assert prediction.fingers == FingerStates(*states)


@pytest.mark.parametrize("finger_index", range(4))
def test_any_required_ambiguous_finger_prevents_known_match(finger_index) -> None:
    bends = [3.0] * 4
    bends[finger_index] = 2.4
    prediction = recognize_gesture(make_features(bends))
    states = [E] * 4
    states[finger_index] = A
    assert prediction.fingers == FingerStates(*states)
    assert prediction.label == GestureLabel.UNKNOWN
    assert prediction.score == 0.0


@pytest.mark.parametrize("finger_name,angle_indices,chain", FINGER_MAP)
@pytest.mark.parametrize("bend,expected", [
    (2.60, E),
    (2.20, C),
    (2.40, A),
    (np.nextafter(np.float32(2.60), np.float32(-np.inf)), A),
    (np.nextafter(np.float32(2.60), np.float32(np.inf)), E),
    (np.nextafter(np.float32(2.20), np.float32(-np.inf)), C),
    (np.nextafter(np.float32(2.20), np.float32(np.inf)), A),
])
def test_finger_angle_thresholds_include_equality_and_adjacent_float32_values(
    finger_name, angle_indices, chain, bend, expected,
) -> None:
    features = make_features()
    angles = features.joint_angles_rad.copy()
    angles[list(angle_indices)] = bend
    prediction = recognize_gesture(replace(features, joint_angles_rad=angles))
    assert getattr(prediction.fingers, finger_name) == expected


@pytest.mark.parametrize("finger_name,angle_index", [
    ("index", 2), ("index", 3), ("middle", 4), ("middle", 5),
    ("ring", 6), ("ring", 7), ("pinky", 8), ("pinky", 9),
])
def test_each_pip_and_dip_index_independently_controls_its_finger(
    finger_name: str, angle_index: int,
) -> None:
    features = make_features()
    angles = features.joint_angles_rad.copy()
    angles[angle_index] = 1.0
    prediction = recognize_gesture(replace(features, joint_angles_rad=angles))
    expected = {"index": E, "middle": E, "ring": E, "pinky": E}
    expected[finger_name] = C
    assert prediction.fingers == FingerStates(**expected)


@pytest.mark.parametrize("finger_name,start,end", SEGMENTS)
@pytest.mark.parametrize("length", [
    0.0, 5e-5, np.nextafter(np.float32(1e-4), np.float32(0.0)),
])
def test_every_short_segment_overrides_seemingly_curled_angles(
    finger_name: str, start: int, end: int, length: float,
) -> None:
    features = with_segment(make_features((0.0,) * 4), start, end, length)
    prediction = recognize_gesture(features)
    expected = {"index": C, "middle": C, "ring": C, "pinky": C}
    expected[finger_name] = A
    assert prediction.fingers == FingerStates(**expected)
    assert prediction.label == GestureLabel.UNKNOWN
    assert prediction.score == 0.0


@pytest.mark.parametrize("finger_name,start,end", SEGMENTS)
@pytest.mark.parametrize("bend,expected_label,expected_state", [
    (0.0, GestureLabel.FIST, C), (3.0, GestureLabel.OPEN_PALM, E),
])
def test_every_segment_exactly_at_cutoff_remains_eligible(
    finger_name, start, end, bend, expected_label, expected_state,
) -> None:
    features = with_segment(make_features((bend,) * 4), start, end, 1e-4)
    length = np.linalg.norm(features.normalized_landmarks[end]
                            - features.normalized_landmarks[start])
    assert length == np.float32(1e-4)
    prediction = recognize_gesture(features)
    assert getattr(prediction.fingers, finger_name) == expected_state
    assert prediction.label == expected_label


def test_segment_immediately_above_cutoff_is_eligible() -> None:
    length = np.nextafter(np.float32(1e-4), np.float32(np.inf))
    prediction = recognize_gesture(with_segment(make_features(), 5, 6, length))
    assert prediction.label == GestureLabel.OPEN_PALM


@pytest.mark.parametrize("bends,label", [
    ((2.60, 2.60, 2.60, 2.60), GestureLabel.OPEN_PALM),
    ((2.20, 2.20, 2.20, 2.20), GestureLabel.FIST),
    ((2.60, 2.60, 2.20, 2.20), GestureLabel.VICTORY),
    ((2.60, 2.20, 2.20, 2.20), GestureLabel.INDEX_UP),
])
def test_known_gesture_at_rule_threshold_has_score_half(bends, label) -> None:
    prediction = recognize_gesture(make_features(bends))
    assert prediction.label == label
    assert prediction.score == 0.5


def test_stronger_extended_geometry_has_expected_heuristic_score() -> None:
    config = GestureRecognizerConfig(extended_min_rad=2.0, curled_max_rad=1.0)
    threshold = recognize_gesture(make_features((2.0,) * 4), config)
    stronger = recognize_gesture(make_features(((2.0 + pi) / 2,) * 4), config)
    assert threshold.score == 0.5
    assert stronger.label == GestureLabel.OPEN_PALM
    assert stronger.score == pytest.approx(0.75, abs=1e-7)
    assert threshold.score <= stronger.score <= 1.0


def test_stronger_curled_geometry_has_expected_heuristic_score() -> None:
    config = GestureRecognizerConfig(extended_min_rad=2.0, curled_max_rad=1.0)
    threshold = recognize_gesture(make_features((1.0,) * 4), config)
    stronger = recognize_gesture(make_features((0.5,) * 4), config)
    assert threshold.score == 0.5
    assert stronger.label == GestureLabel.FIST
    assert stronger.score == 0.75
    assert threshold.score <= stronger.score <= 1.0


@pytest.mark.parametrize("bends,label", [
    ((pi, pi, pi, pi), GestureLabel.OPEN_PALM),
    ((0.0, 0.0, 0.0, 0.0), GestureLabel.FIST),
    ((pi, pi, 0.0, 0.0), GestureLabel.VICTORY),
    ((pi, 0.0, 0.0, 0.0), GestureLabel.INDEX_UP),
])
def test_all_known_scores_are_bounded_at_strongest_geometry(bends, label) -> None:
    prediction = recognize_gesture(make_features(bends))
    assert prediction.label == label
    assert prediction.score == 1.0


@pytest.mark.parametrize("finger_index", range(4))
def test_score_uses_weakest_required_finger_instead_of_average(finger_index) -> None:
    bends = [pi] * 4
    bends[finger_index] = 2.60
    prediction = recognize_gesture(make_features(bends))
    assert prediction.label == GestureLabel.OPEN_PALM
    assert prediction.score == 0.5


def test_custom_angle_thresholds_control_classification() -> None:
    features = make_features((2.4,) * 4)
    assert recognize_gesture(features).label == GestureLabel.UNKNOWN
    custom = GestureRecognizerConfig(extended_min_rad=2.3, curled_max_rad=1.9)
    assert recognize_gesture(features, custom).label == GestureLabel.OPEN_PALM


def test_custom_segment_threshold_controls_degeneracy() -> None:
    features = make_features()
    assert recognize_gesture(features).label == GestureLabel.OPEN_PALM
    custom = GestureRecognizerConfig(min_segment_length=0.3)
    prediction = recognize_gesture(features, custom)
    assert prediction.label == GestureLabel.UNKNOWN
    assert prediction.score == 0.0
    assert prediction.fingers == FingerStates(A, A, A, A)


def test_large_finite_segment_cutoff_does_not_overflow_float32_comparison() -> None:
    config = GestureRecognizerConfig(min_segment_length=1e100)
    with np.errstate(all="raise"):
        prediction = recognize_gesture(make_features(), config)
    assert prediction == unknown_prediction()


@pytest.mark.parametrize("thumb_angle", [0.0, 2.4, pi])
def test_thumb_angles_and_degenerate_thumb_do_not_discriminate(thumb_angle) -> None:
    features = make_features((3.0, 3.0, 1.0, 1.0))
    angles = features.joint_angles_rad.copy()
    angles[:2] = thumb_angle
    points = features.normalized_landmarks.copy()
    points[1:5] = 0.0
    prediction = recognize_gesture(replace(features, joint_angles_rad=angles,
                                            normalized_landmarks=points))
    assert prediction == recognize_gesture(features)


@pytest.mark.parametrize("handedness", ["Left", "Right", None])
def test_handedness_does_not_change_geometric_rule(handedness: str | None) -> None:
    features = replace(make_features(), handedness=handedness)
    assert recognize_gesture(features).label == GestureLabel.OPEN_PALM


def test_repeated_recognition_has_identical_logical_output() -> None:
    features = make_features((3.0, 1.0, 1.0, 1.0))
    config = GestureRecognizerConfig()
    first = recognize_gesture(features, config)
    assert all(recognize_gesture(features, config) == first for _ in range(10))


def test_recognizer_does_not_mutate_any_feature_array() -> None:
    features = make_features((3.0, 3.0, 1.0, 1.0))
    arrays = {field.name: getattr(features, field.name) for field in fields(features)
              if isinstance(getattr(features, field.name), np.ndarray)}
    before = {name: array.tobytes() for name, array in arrays.items()}
    for array in arrays.values():
        array.setflags(write=False)
    prediction = recognize_gesture(features)
    assert prediction.label == GestureLabel.VICTORY
    for name, array in arrays.items():
        assert getattr(features, name) is array
        assert array.tobytes() == before[name]


def test_unknown_helper_returns_all_ambiguous_zero_score_prediction() -> None:
    prediction = unknown_prediction()
    assert prediction == GesturePrediction(GestureLabel.UNKNOWN, 0.0,
                                            FingerStates(A, A, A, A))
