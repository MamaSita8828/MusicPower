"""Pure geometry in the v0.1 normalized image-landmark feature space.

These features are not metric anatomical 3D measurements. Image aspect ratio,
world coordinates and handedness corrections are outside this contract.
"""

from __future__ import annotations

import numpy as np

from musicpower.vision.models import HandFeatures, HandFrame, MotionState
from musicpower.vision.topology import FINGER_TIPS, HAND_CONNECTIONS, PALM_POINTS


_JOINT_TRIPLETS = (
    (1, 2, 3), (2, 3, 4),
    (5, 6, 7), (6, 7, 8),
    (9, 10, 11), (10, 11, 12),
    (13, 14, 15), (14, 15, 16),
    (17, 18, 19), (18, 19, 20),
)

# A prototype near-zero cutoff in feature coordinates, with no metric meaning.
_GEOMETRY_EPS = 1e-12


def _bend_angle(points: np.ndarray, a: int, b: int, c: int) -> float:
    first = points[a] - points[b]
    second = points[c] - points[b]
    first_length = np.linalg.norm(first)
    second_length = np.linalg.norm(second)
    if first_length <= _GEOMETRY_EPS or second_length <= _GEOMETRY_EPS:
        return 0.0
    cosine = np.dot(first, second) / (first_length * second_length)
    return float(np.arccos(np.clip(cosine, -1.0, 1.0)))


def _palm_normal(points: np.ndarray) -> np.ndarray:
    normal = np.cross(points[5] - points[0], points[17] - points[0])
    length = np.linalg.norm(normal)
    if length <= _GEOMETRY_EPS:
        return np.zeros(3, dtype=np.float32)
    return normal / length


def extract_features(frame: HandFrame, motion: MotionState) -> HandFeatures:
    """Derive geometry and copy motion from accepted NumPy-backed contracts."""
    normalized = frame.normalized_landmarks.copy()
    # Wide arithmetic keeps norms, dot products and cross products safe for
    # finite float32 inputs. HandFeatures validates and copies float32 outputs.
    points = normalized.astype(np.float64)
    bones = np.array([points[b] - points[a] for a, b in HAND_CONNECTIONS])
    angles = np.array([_bend_angle(points, *joint) for joint in _JOINT_TRIPLETS],
                      dtype=np.float32)
    center = np.mean(points[list(PALM_POINTS)], axis=0)
    tips = points[list(FINGER_TIPS)]
    distances = np.concatenate((
        np.linalg.norm(tips - center, axis=1),
        np.linalg.norm(tips[1:] - tips[:-1], axis=1),
    ))
    acceleration = motion.wrist_acceleration
    return HandFeatures(
        timestamp_s=frame.timestamp_s,
        handedness=frame.handedness,
        normalized_landmarks=normalized,
        bone_vectors=bones,
        joint_angles_rad=angles,
        finger_distances=distances,
        palm_center=center,
        palm_normal=_palm_normal(points),
        wrist_position=frame.wrist_position.copy(),
        wrist_velocity=motion.wrist_velocity.copy(),
        wrist_acceleration=None if acceleration is None else acceleration.copy(),
    )
