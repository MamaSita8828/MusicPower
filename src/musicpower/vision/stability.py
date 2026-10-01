"""Deterministic window stability in the accepted v0.1 feature space."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import math
from numbers import Integral

import numpy as np

from musicpower.vision.models import HandFeatures


@dataclass(frozen=True)
class StabilityConfig:
    """Prototype capture thresholds; maxima and minima include equality."""

    window_s: float = 0.5
    min_valid_frames: int = 10
    min_valid_fraction: float = 0.80
    max_wrist_radius: float = 0.035
    max_pose_rms: float = 0.060

    def __post_init__(self) -> None:
        if not math.isfinite(self.window_s) or self.window_s <= 0:
            raise ValueError("window_s must be finite and positive")
        if not isinstance(self.min_valid_frames, Integral) or self.min_valid_frames < 1:
            raise ValueError("min_valid_frames must be an integer of at least one")
        if (not math.isfinite(self.min_valid_fraction)
                or not 0 < self.min_valid_fraction <= 1):
            raise ValueError("min_valid_fraction must be finite and in (0, 1]")
        for name in ("max_wrist_radius", "max_pose_rms"):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative")


@dataclass(frozen=True)
class StabilityMetrics:
    frame_count: int
    valid_fraction: float
    duration_s: float
    wrist_radius: float
    pose_rms: float
    is_stable: bool


def assess_stability(
    valid_frames: Sequence[HandFeatures],
    total_observations: int,
    duration_s: float,
    config: StabilityConfig,
) -> StabilityMetrics:
    """Assess valid frames with missing observations in the denominator.

    Wrist radius uses global image XY only. Pose RMS uses all 63 normalized
    XYZ coordinates and NumPy's deterministic linear percentile method.
    """
    frame_count = len(valid_frames)
    if (not isinstance(total_observations, Integral)
            or total_observations < 0 or total_observations < frame_count):
        raise ValueError("total_observations must be an integer >= valid frame count")
    if not math.isfinite(duration_s) or duration_s < 0:
        raise ValueError("duration_s must be finite and non-negative")

    valid_fraction = frame_count / total_observations if total_observations > 0 else 0.0
    wrist_radius = pose_rms = 0.0
    if frame_count:
        # Wide arithmetic prevents overflow in squared finite float32 values.
        wrists = np.stack([frame.wrist_position[:2] for frame in valid_frames]).astype(
            np.float64)
        median_wrist = np.median(wrists, axis=0)
        wrist_radius = float(np.max(np.linalg.norm(wrists - median_wrist, axis=1)))

        poses = np.stack([frame.normalized_landmarks for frame in valid_frames]).astype(
            np.float64)
        median_pose = np.median(poses, axis=0)
        per_frame_rms = np.sqrt(np.mean((poses - median_pose) ** 2, axis=(1, 2)))
        pose_rms = float(np.percentile(per_frame_rms, 95, method="linear"))

    return StabilityMetrics(
        frame_count=frame_count,
        valid_fraction=valid_fraction,
        duration_s=duration_s,
        wrist_radius=wrist_radius,
        pose_rms=pose_rms,
        is_stable=bool(
            duration_s >= config.window_s
            and frame_count >= config.min_valid_frames
            and valid_fraction >= config.min_valid_fraction
            and wrist_radius <= config.max_wrist_radius
            and pose_rms <= config.max_pose_rms
        ),
    )
