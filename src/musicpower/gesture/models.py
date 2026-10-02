"""Immutable contracts for the deterministic static-gesture baseline."""

from dataclasses import dataclass
from enum import Enum
from math import isfinite, pi
from numbers import Real


class GestureLabel(str, Enum):
    OPEN_PALM = "OPEN_PALM"
    FIST = "FIST"
    VICTORY = "VICTORY"
    INDEX_UP = "INDEX_UP"
    UNKNOWN = "UNKNOWN"


class FingerState(str, Enum):
    EXTENDED = "EXTENDED"
    CURLED = "CURLED"
    AMBIGUOUS = "AMBIGUOUS"


@dataclass(frozen=True)
class FingerStates:
    index: FingerState
    middle: FingerState
    ring: FingerState
    pinky: FingerState


def _require_finite(value: float, name: str) -> None:
    if not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number")
    try:
        finite = isfinite(value)
    except (TypeError, ValueError, OverflowError) as cause:
        raise ValueError(f"{name} must be a finite real number") from cause
    if not finite:
        raise ValueError(f"{name} must be a finite real number")


@dataclass(frozen=True)
class GestureRecognizerConfig:
    extended_min_rad: float = 2.60
    curled_max_rad: float = 2.20
    min_segment_length: float = 1e-4

    def __post_init__(self) -> None:
        _require_finite(self.extended_min_rad, "extended_min_rad")
        _require_finite(self.curled_max_rad, "curled_max_rad")
        _require_finite(self.min_segment_length, "min_segment_length")
        if not 0 < self.curled_max_rad < self.extended_min_rad < pi:
            raise ValueError("require 0 < curled_max_rad < extended_min_rad < pi")
        if self.min_segment_length <= 0:
            raise ValueError("min_segment_length must be positive")


@dataclass(frozen=True)
class GesturePrediction:
    """A label, heuristic geometry score, and the four observed finger states."""

    label: GestureLabel
    score: float
    fingers: FingerStates

    def __post_init__(self) -> None:
        _require_finite(self.score, "score")
        if not 0.0 <= self.score <= 1.0:
            raise ValueError("score must be in [0, 1]")
