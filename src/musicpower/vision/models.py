"""Validated NumPy contracts; no camera or MediaPipe dependencies.

Array inputs are copied into each contract. Frozen dataclasses protect their
fields, but the contained NumPy arrays remain writable in v0.1.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


class InvalidLandmarksError(ValueError):
    """Landmarks have an invalid shape, non-finite values, or unsafe scale."""


def _float32_array(
    value: np.ndarray,
    shape: tuple[int, ...],
    name: str,
    error: type[ValueError] = ValueError,
) -> np.ndarray:
    if np.iscomplexobj(value):
        raise error(f"{name} must contain real values")
    try:
        with np.errstate(over="ignore", invalid="ignore"):
            array = np.array(value, dtype=np.float32, copy=True)
    except (TypeError, ValueError, OverflowError) as cause:
        raise error(f"{name} must contain float32-compatible real values") from cause
    if array.shape != shape:
        raise error(f"{name} must have shape {shape}, got {array.shape}")
    if not np.isfinite(array).all():
        raise error(f"{name} must contain only finite float32 values")
    return array


def _palm_scale(points: np.ndarray, eps: float, name: str) -> float:
    # Wide arithmetic prevents overflow in the norm of finite float32 input.
    difference = points[9].astype(np.float64) - points[0].astype(np.float64)
    scale = float(np.linalg.norm(difference))
    if not math.isfinite(scale) or scale <= eps:
        raise InvalidLandmarksError(f"{name} has unsafe 0->9 scale (must exceed {eps})")
    return scale


def normalize_landmarks(raw: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    """Copy 21 landmarks, center at the wrist, and divide by 0->9 length.

    Raises InvalidLandmarksError rather than producing non-finite output.
    The raw image-relative coordinates are never modified.
    """
    if not math.isfinite(eps) or eps <= 0:
        raise InvalidLandmarksError("eps must be finite and positive")
    points = _float32_array(raw, (21, 3), "raw", InvalidLandmarksError)
    scale = _palm_scale(points, eps, "raw")
    wide = points.astype(np.float64)
    with np.errstate(over="ignore", invalid="ignore"):
        normalized = ((wide - wide[0]) / scale).astype(np.float32)
    if not np.isfinite(normalized).all():
        raise InvalidLandmarksError("normalization produced non-finite float32 values")
    return normalized


def _validate_timestamp(timestamp_s: float) -> None:
    if not math.isfinite(timestamp_s):
        raise ValueError("timestamp_s must be finite")


def _set_arrays(instance: object, layout: tuple[tuple[str, tuple[int, ...]], ...]) -> None:
    for name, shape in layout:
        value = getattr(instance, name)
        if name == "wrist_acceleration" and value is None:
            continue
        if name in ("raw_landmarks", "normalized_landmarks"):
            array = _float32_array(value, shape, name, InvalidLandmarksError)
            _palm_scale(array, 1e-6, name)
        else:
            array = _float32_array(value, shape, name)
        object.__setattr__(instance, name, array)


@dataclass(frozen=True)
class HandFrame:
    """One hand with both global raw and wrist-relative local coordinates."""

    timestamp_s: float
    handedness: str | None
    raw_landmarks: np.ndarray
    normalized_landmarks: np.ndarray
    wrist_position: np.ndarray

    def __post_init__(self) -> None:
        _validate_timestamp(self.timestamp_s)
        _set_arrays(self, (
            ("raw_landmarks", (21, 3)),
            ("normalized_landmarks", (21, 3)),
            ("wrist_position", (3,)),
        ))


@dataclass(frozen=True)
class MotionState:
    """Motion contract only; the motion estimator belongs to a later task."""

    timestamp_s: float
    wrist_velocity: np.ndarray
    wrist_acceleration: np.ndarray | None

    def __post_init__(self) -> None:
        _validate_timestamp(self.timestamp_s)
        _set_arrays(self, (
            ("wrist_velocity", (3,)),
            ("wrist_acceleration", (3,)),
        ))


@dataclass(frozen=True)
class HandFeatures:
    """Frozen feature layout only; no feature extraction is performed here."""

    timestamp_s: float
    handedness: str | None
    normalized_landmarks: np.ndarray
    bone_vectors: np.ndarray
    joint_angles_rad: np.ndarray
    finger_distances: np.ndarray
    palm_center: np.ndarray
    palm_normal: np.ndarray
    wrist_position: np.ndarray
    wrist_velocity: np.ndarray
    wrist_acceleration: np.ndarray | None

    def __post_init__(self) -> None:
        _validate_timestamp(self.timestamp_s)
        _set_arrays(self, (
            ("normalized_landmarks", (21, 3)),
            ("bone_vectors", (21, 3)),
            ("joint_angles_rad", (10,)),
            ("finger_distances", (9,)),
            ("palm_center", (3,)),
            ("palm_normal", (3,)),
            ("wrist_position", (3,)),
            ("wrist_velocity", (3,)),
            ("wrist_acceleration", (3,)),
        ))


@dataclass(frozen=True)
class CameraFrame:
    """A sequenced monotonic-time BGR frame, independent of MediaPipe."""

    sequence: int
    timestamp_s: float
    bgr: np.ndarray

    def __post_init__(self) -> None:
        _validate_timestamp(self.timestamp_s)
        if not isinstance(self.bgr, np.ndarray):
            raise ValueError("bgr must be a NumPy array")
        object.__setattr__(self, "bgr", self.bgr.copy())
