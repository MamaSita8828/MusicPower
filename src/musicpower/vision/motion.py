"""Wrist motion in image XY / relative MediaPipe depth coordinates.

Velocity is coordinate units per second, not a metric physical velocity.
Acceleration uses the same feature coordinates per second squared.
"""

from __future__ import annotations

import math

import numpy as np

from musicpower.vision.models import HandFrame, MotionState


class MotionEstimator:
    """Estimate motion only across increasing, sufficiently close frames."""

    def __init__(self, max_gap_s: float = 0.25):
        if not math.isfinite(max_gap_s) or max_gap_s <= 0:
            raise ValueError("max_gap_s must be finite and positive")
        self._max_gap_s = max_gap_s
        self.reset()

    def reset(self) -> None:
        """Clear all position and measured-velocity history; idempotent."""
        self._previous_timestamp: float | None = None
        self._previous_position: np.ndarray | None = None
        self._previous_velocity: np.ndarray | None = None

    def update(self, frame: HandFrame) -> MotionState:
        """Return float32 motion and keep independent accepted history."""
        dt = (None if self._previous_timestamp is None
              else frame.timestamp_s - self._previous_timestamp)
        valid_interval = dt is not None and 0 < dt <= self._max_gap_s
        acceleration = None
        if valid_interval:
            # Wide arithmetic avoids overflowing subtraction of float32 inputs.
            # MotionState rejects results that cannot be represented finitely.
            with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
                velocity = (frame.wrist_position.astype(np.float64)
                            - self._previous_position.astype(np.float64)) / dt
                if self._previous_velocity is not None:
                    acceleration = (velocity
                                    - self._previous_velocity.astype(np.float64)) / dt
        else:
            velocity = np.zeros(3, dtype=np.float32)

        result = MotionState(
            timestamp_s=frame.timestamp_s,
            wrist_velocity=velocity,
            wrist_acceleration=acceleration,
        )
        self._previous_timestamp = frame.timestamp_s
        self._previous_position = frame.wrist_position.copy()
        # A first/reset frame's artificial zero is not a measured interval.
        self._previous_velocity = result.wrist_velocity.copy() if valid_interval else None
        return result
