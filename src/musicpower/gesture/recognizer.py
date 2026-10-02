"""Pure static recognition in the accepted normalized image-landmark space."""

from math import pi

import numpy as np

from musicpower.gesture.models import (
    FingerState,
    FingerStates,
    GestureLabel,
    GesturePrediction,
    GestureRecognizerConfig,
)
from musicpower.vision.models import HandFeatures


_FINGERS = (
    ((2, 3), (5, 6, 7, 8)),
    ((4, 5), (9, 10, 11, 12)),
    ((6, 7), (13, 14, 15, 16)),
    ((8, 9), (17, 18, 19, 20)),
)

_RULES = (
    (GestureLabel.OPEN_PALM, (FingerState.EXTENDED,) * 4),
    (GestureLabel.FIST, (FingerState.CURLED,) * 4),
    (GestureLabel.VICTORY,
     (FingerState.EXTENDED, FingerState.EXTENDED,
      FingerState.CURLED, FingerState.CURLED)),
    (GestureLabel.INDEX_UP,
     (FingerState.EXTENDED, FingerState.CURLED,
      FingerState.CURLED, FingerState.CURLED)),
)


def _feature_threshold(value: float) -> float:
    # HandFeatures stores float32. Preserve equality for thresholds represented
    # in that same precision, without rounding a positive cutoff down to zero.
    limits = np.finfo(np.float32)
    if float(limits.smallest_subnormal) <= value <= float(limits.max):
        return float(np.float32(value))
    return value


def _finger_state_and_score(
    points: np.ndarray,
    angles: np.ndarray,
    angle_indices: tuple[int, int],
    chain: tuple[int, int, int, int],
    config: GestureRecognizerConfig,
) -> tuple[FingerState, float]:
    lengths = np.linalg.norm(np.diff(points[list(chain)], axis=0), axis=1)
    if np.any(lengths < _feature_threshold(config.min_segment_length)):
        return FingerState.AMBIGUOUS, 0.0

    bend_angle = float(min(angles[angle_indices[0]], angles[angle_indices[1]]))
    if bend_angle >= _feature_threshold(config.extended_min_rad):
        state = FingerState.EXTENDED
        margin = ((bend_angle - config.extended_min_rad)
                  / (pi - config.extended_min_rad))
    elif bend_angle <= _feature_threshold(config.curled_max_rad):
        state = FingerState.CURLED
        margin = (config.curled_max_rad - bend_angle) / config.curled_max_rad
    else:
        return FingerState.AMBIGUOUS, 0.0

    score = 0.5 + 0.5 * min(1.0, max(0.0, margin))
    return state, score


def recognize_gesture(
    features: HandFeatures,
    config: GestureRecognizerConfig = GestureRecognizerConfig(),
) -> GesturePrediction:
    """Apply four exact rules; score is the weakest required geometry score."""
    # Wide subtraction/norms remain safe for finite float32 coordinates.
    points = features.normalized_landmarks.astype(np.float64)
    observations = tuple(
        _finger_state_and_score(points, features.joint_angles_rad,
                                angle_indices, chain, config)
        for angle_indices, chain in _FINGERS
    )
    states = tuple(state for state, _ in observations)
    fingers = FingerStates(*states)
    for label, rule in _RULES:
        if states == rule:
            return GesturePrediction(label, min(score for _, score in observations),
                                     fingers)
    return GesturePrediction(GestureLabel.UNKNOWN, 0.0, fingers)


def unknown_prediction() -> GesturePrediction:
    """Represent a no-hand observation with zero score and ambiguous fingers."""
    return GesturePrediction(
        GestureLabel.UNKNOWN,
        0.0,
        FingerStates(FingerState.AMBIGUOUS, FingerState.AMBIGUOUS,
                     FingerState.AMBIGUOUS, FingerState.AMBIGUOUS),
    )
