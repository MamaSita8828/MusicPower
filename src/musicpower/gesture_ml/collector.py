"""Guided collection protocol, using the frozen dataset and stability contracts."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum
import math
from numbers import Integral, Real

import numpy as np

from musicpower.gesture.models import GestureLabel
from musicpower.gesture_ml.models import (
    KNOWN_CONDITIONS, KNOWN_LABELS, UNKNOWN_CONDITIONS,
)
from musicpower.vision.models import CameraFrame, HandFeatures, HandFrame
from musicpower.vision.stability import StabilityConfig, StabilityMetrics, assess_stability


def _finite_real(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number")
    try:
        result = float(value)
    except OverflowError as cause:
        raise ValueError(f"{name} must be finite") from cause
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


@dataclass(frozen=True)
class CollectionBlock:
    label: GestureLabel
    condition: str
    target_count: int

    def __post_init__(self) -> None:
        if (isinstance(self.target_count, bool)
                or not isinstance(self.target_count, Integral)
                or self.target_count < 1):
            raise ValueError("target_count must be an integer >= 1")
        if not isinstance(self.label, GestureLabel):
            raise ValueError("label must be a GestureLabel")
        conditions = (KNOWN_CONDITIONS if self.label in KNOWN_LABELS
                      else UNKNOWN_CONDITIONS)
        if not isinstance(self.condition, str) or self.condition not in conditions:
            raise ValueError("condition must match the frozen label protocol")


@dataclass(frozen=True)
class CollectorConfig:
    stability: StabilityConfig = StabilityConfig()
    min_accept_interval_s: float = 0.8

    def __post_init__(self) -> None:
        if not isinstance(self.stability, StabilityConfig):
            raise ValueError("stability must be a StabilityConfig")
        if _finite_real(self.min_accept_interval_s, "min_accept_interval_s") < 0:
            raise ValueError("min_accept_interval_s must be >= 0")


def default_collection_plan() -> tuple[CollectionBlock, ...]:
    """Return 23 ordered blocks totaling 150 accepted samples per session."""
    known = tuple(CollectionBlock(label, condition, 6)
                  for label in KNOWN_LABELS for condition in KNOWN_CONDITIONS)
    unknown = tuple(CollectionBlock(GestureLabel.UNKNOWN, condition, 10)
                    for condition in UNKNOWN_CONDITIONS)
    return known + unknown


class CollectorState(str, Enum):
    IDLE_BLOCK = "IDLE_BLOCK"
    COLLECTING_WINDOW = "COLLECTING_WINDOW"
    COOLDOWN = "COOLDOWN"
    REJECTED_NO_HAND = "REJECTED_NO_HAND"
    REJECTED_UNSTABLE = "REJECTED_UNSTABLE"
    SESSION_COMPLETE = "SESSION_COMPLETE"


@dataclass(frozen=True)
class _CollectorObservation:
    sequence: int
    timestamp_s: float
    bgr: np.ndarray
    hand_frame: HandFrame | None
    features: HandFeatures | None


@dataclass(frozen=True)
class CollectionCapture:
    """One accepted window; image and numeric contracts share its medoid."""

    block: CollectionBlock
    capture_timestamp_s: float
    observation: _CollectorObservation
    stability: StabilityMetrics


def _snapshot(
    camera: CameraFrame, hand: HandFrame | None, features: HandFeatures | None,
) -> _CollectorObservation:
    if ((hand is None) != (features is None)):
        raise ValueError("hand_frame and features must both be present or both None")
    image = camera.bgr
    if (image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3
            or image.shape[0] == 0 or image.shape[1] == 0):
        raise ValueError("bgr must be a non-empty uint8 (H,W,3) array")
    if hand is not None:
        # Accepted constructors also revalidate writable arrays while copying.
        hand, features = replace(hand), replace(features)
        if hand.timestamp_s != camera.timestamp_s or features.timestamp_s != camera.timestamp_s:
            raise ValueError("observation timestamps must match the camera frame")
        if hand.handedness != features.handedness:
            raise ValueError("observation handedness must match")
        for name in ("normalized_landmarks", "wrist_position"):
            if not np.array_equal(getattr(hand, name), getattr(features, name)):
                raise ValueError(f"observation {name} must match")
    return _CollectorObservation(camera.sequence, camera.timestamp_s, image.copy(), hand, features)


def _select_medoid(observations: Sequence[_CollectorObservation]) -> _CollectorObservation:
    valid = [item for item in observations if item.features is not None]
    poses = np.stack([item.features.normalized_landmarks for item in valid]).astype(np.float64)
    median = np.median(poses, axis=0)
    distances = np.sqrt(np.mean((poses - median) ** 2, axis=(1, 2)))
    # argmin keeps the earliest VALID observation on ties. No feature synthesis
    # or window-majority handedness override belongs in a coherent dataset row.
    return valid[int(np.argmin(distances))]


class CollectorController:
    """Observation-driven windows; no camera, clock, filesystem or frame timer.

    ENTER calls start_block(). The next new observation begins its window,
    including a no-hand observation. Rejected windows retry on the next new
    observation; accepted windows wait for cooldown. Each process starts at zero
    and never infers counts from existing dataset files.
    """

    def __init__(
        self,
        plan: Sequence[CollectionBlock] | None = None,
        config: CollectorConfig = CollectorConfig(),
    ):
        self._plan = default_collection_plan() if plan is None else tuple(plan)
        if not self._plan or any(not isinstance(block, CollectionBlock) for block in self._plan):
            raise ValueError("plan must contain at least one CollectionBlock")
        if not isinstance(config, CollectorConfig):
            raise ValueError("config must be a CollectorConfig")
        self._config = config
        self._counts = [0] * len(self._plan)
        self._block_index = 0
        self._active = False
        self._last_sequence: int | None = None
        self._last_timestamp_s: float | None = None
        self._last_accept_s: float | None = None
        self._window_start_s: float | None = None
        self._observations: list[_CollectorObservation] = []
        self._state = CollectorState.IDLE_BLOCK
        self._last_stability: StabilityMetrics | None = None

    @property
    def state(self) -> CollectorState:
        return self._state

    @property
    def current_block(self) -> CollectionBlock | None:
        return self._plan[self._block_index] if self._block_index < len(self._plan) else None

    @property
    def accepted_count(self) -> int:
        return self._counts[self._block_index] if self.current_block is not None else 0

    @property
    def block_counts(self) -> tuple[int, ...]:
        return tuple(self._counts)

    @property
    def total_accepted(self) -> int:
        return sum(self._counts)

    @property
    def total_target(self) -> int:
        return sum(block.target_count for block in self._plan)

    @property
    def last_stability(self) -> StabilityMetrics | None:
        return self._last_stability

    def start_block(self) -> None:
        """Start a paused block; repeated ENTER and completed sessions are inert."""
        if self._active or self.current_block is None:
            return
        self._active = True
        self._last_stability = None
        self._state = CollectorState.COLLECTING_WINDOW

    def _cooling_down(self, timestamp_s: float) -> bool:
        if self._last_accept_s is None:
            return False
        interval = self._config.min_accept_interval_s
        # A positive interval cannot expire at the same timestamp, even when
        # addition rounds the deadline back to a very large timestamp.
        return (timestamp_s < self._last_accept_s + interval
                or (interval > 0 and timestamp_s == self._last_accept_s))

    def update(
        self, camera: CameraFrame, hand_frame: HandFrame | None, features: HandFeatures | None,
    ) -> CollectionCapture | None:
        if self._last_sequence is not None and camera.sequence <= self._last_sequence:
            return None
        timestamp_s = _finite_real(camera.timestamp_s, "timestamp_s")
        if self._last_timestamp_s is not None and timestamp_s < self._last_timestamp_s:
            raise ValueError("timestamp_s must be non-decreasing")
        observation = _snapshot(camera, hand_frame, features)
        # All validation precedes state mutation. A failed new observation can
        # be retried at the same sequence without altering its pending window.
        self._last_sequence = camera.sequence
        self._last_timestamp_s = timestamp_s
        if not self._active:
            return None
        if self._cooling_down(timestamp_s):
            self._state = CollectorState.COOLDOWN
            return None
        if self._window_start_s is None:
            self._window_start_s = timestamp_s
        self._state = CollectorState.COLLECTING_WINDOW
        self._observations.append(observation)
        duration_s = timestamp_s - self._window_start_s
        if duration_s < self._config.stability.window_s:
            return None

        valid = [item.features for item in self._observations if item.features is not None]
        metrics = assess_stability(valid, len(self._observations), duration_s, self._config.stability)
        self._last_stability = metrics
        observations, self._observations = self._observations, []
        self._window_start_s = None
        if not metrics.is_stable:
            insufficient = (metrics.frame_count < self._config.stability.min_valid_frames
                            or metrics.valid_fraction < self._config.stability.min_valid_fraction)
            self._state = (CollectorState.REJECTED_NO_HAND if insufficient
                           else CollectorState.REJECTED_UNSTABLE)
            return None

        sample = CollectionCapture(self.current_block, timestamp_s, _select_medoid(observations), metrics)
        self._counts[self._block_index] += 1
        self._last_accept_s = timestamp_s
        if self.accepted_count == self.current_block.target_count:
            self._block_index += 1
            self._active = False
            self._state = (CollectorState.IDLE_BLOCK if self.current_block is not None
                           else CollectorState.SESSION_COMPLETE)
        else:
            self._state = CollectorState.COOLDOWN
        return sample
