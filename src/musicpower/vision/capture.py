"""Explicit labeled capture windows; no storage, camera or application UI.

The CR-001 representative is a real pose medoid nearest to the median pose.
All numerical features and their timestamp belong to that observation.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum
import math

import numpy as np

from musicpower.vision.models import HandFeatures
from musicpower.vision.stability import StabilityConfig, StabilityMetrics, assess_stability


class CaptureState(Enum):
    READY = "READY"
    CAPTURING = "CAPTURING"
    ACCEPTED = "ACCEPTED"
    REJECTED_UNSTABLE = "REJECTED_UNSTABLE"
    REJECTED_NO_HAND = "REJECTED_NO_HAND"


@dataclass(frozen=True)
class CapturedSample:
    schema_version: str
    label: str
    capture_timestamp_s: float
    handedness: str | None
    features: HandFeatures
    stability: StabilityMetrics


def _representative(frames: Sequence[HandFeatures]) -> HandFeatures:
    # The synthetic median is only a selection reference; it need not meet
    # HandFeatures' normalization invariant. Wide arithmetic keeps scores safe.
    poses = np.stack([frame.normalized_landmarks for frame in frames]).astype(np.float64)
    median_pose = np.median(poses, axis=0)
    scores = np.sqrt(np.mean((poses - median_pose) ** 2, axis=(1, 2)))
    selected = frames[int(np.argmin(scores))]  # First occurrence resolves ties.
    # Counter retains encounter order: max selects the first tied label.
    counts = Counter(frame.handedness for frame in frames if frame.handedness is not None)
    handedness = max(counts, key=counts.__getitem__) if counts else None
    # The accepted dataclass constructor copies every array, including optional
    # acceleration. Preserve the selected source timestamp and numerical values.
    return replace(selected, handedness=handedness)


class CaptureController:
    """Collect one requested window and emit an accepted sample only once."""

    def __init__(self, config: StabilityConfig = StabilityConfig()):
        self._config = config
        self._state = CaptureState.READY
        self._label: str | None = None
        self._request_timestamp_s: float | None = None
        self._valid_frames: list[HandFeatures] = []
        self._total_observations = 0

    @property
    def state(self) -> CaptureState:
        return self._state

    def request(self, label: str, timestamp_s: float) -> None:
        """Start a clean window; a request during capture leaves it intact."""
        if not isinstance(label, str) or not label.strip():
            raise ValueError("label must be a non-empty string")
        if not math.isfinite(timestamp_s):
            raise ValueError("timestamp_s must be finite")
        if self._state is CaptureState.CAPTURING:
            return
        self._label = label.strip()
        self._request_timestamp_s = timestamp_s
        self._valid_frames = []
        self._total_observations = 0
        self._state = CaptureState.CAPTURING

    def update(
        self,
        features: HandFeatures | None,
        timestamp_s: float,
    ) -> CapturedSample | None:
        """Count valid/missing observations and finish using actual elapsed time."""
        if not math.isfinite(timestamp_s):
            raise ValueError("timestamp_s must be finite")
        if self._state is not CaptureState.CAPTURING:
            return None
        duration_s = timestamp_s - self._request_timestamp_s
        if not math.isfinite(duration_s) or duration_s < 0:
            raise ValueError("update must have finite elapsed time >= request timestamp")

        if features is not None:
            # Accepted contracts contain writable arrays; snapshot each observation
            # so later caller mutations cannot rewrite capture history.
            self._valid_frames.append(replace(features))
        self._total_observations += 1
        if duration_s < self._config.window_s:
            return None

        metrics = assess_stability(self._valid_frames, self._total_observations,
                                   duration_s, self._config)
        if (metrics.frame_count < self._config.min_valid_frames
                or metrics.valid_fraction < self._config.min_valid_fraction):
            self._state = CaptureState.REJECTED_NO_HAND
            return None
        if not metrics.is_stable:
            self._state = CaptureState.REJECTED_UNSTABLE
            return None

        representative = _representative(self._valid_frames)
        sample = CapturedSample(
            schema_version="0.1",
            label=self._label,
            capture_timestamp_s=timestamp_s,
            handedness=representative.handedness,
            features=representative,
            stability=metrics,
        )
        self._state = CaptureState.ACCEPTED
        return sample
