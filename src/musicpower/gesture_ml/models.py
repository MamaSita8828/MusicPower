"""Frozen private-dataset schema and accepted Vision Core sample contracts."""

from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Integral, Real
from pathlib import Path
import re

from musicpower.gesture.models import GestureLabel
from musicpower.vision.models import HandFeatures, HandFrame


DATASET_SCHEMA_VERSION = 1
FEATURE_SCHEMA_VERSION = 1
FEATURE_DIM = 82

PARTICIPANT_IDS = ("P01", "P02", "P03")
SESSION_IDS = ("S01", "S02")
KNOWN_LABELS = (
    GestureLabel.OPEN_PALM, GestureLabel.FIST,
    GestureLabel.VICTORY, GestureLabel.INDEX_UP,
)
DATASET_LABELS = KNOWN_LABELS + (GestureLabel.UNKNOWN,)
KNOWN_CONDITIONS = ("NEAR_FRONT", "MID_FRONT", "FAR_FRONT", "MID_LEFT", "MID_RIGHT")
UNKNOWN_CONDITIONS = ("THREE_FINGERS", "MIDDLE_ONLY", "OTHER_UNSUPPORTED")


def _finite_number(value: Real, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError(f"{name} must be a finite real number")


def _sibling_basename(value: str, suffix: str, name: str) -> None:
    if (not isinstance(value, str) or not value.endswith(suffix)
            or any(part in value for part in ("/", "\\", "..", ":"))
            or any(ord(char) < 32 for char in value)):
        raise ValueError(f"{name} must be a plain direct sibling basename ending {suffix}")


@dataclass(frozen=True)
class GestureMlMetadata:
    schema_version: int
    sample_id: str
    participant_id: str
    session_id: str
    consent_confirmed: bool
    label: GestureLabel
    condition: str
    capture_timestamp_s: float
    feature_timestamp_s: float
    handedness: str | None
    image_file: str
    numeric_file: str
    wrist_acceleration_present: bool
    frame_count: int
    valid_fraction: float
    duration_s: float
    wrist_radius: float
    pose_rms: float

    def __post_init__(self) -> None:
        if type(self.schema_version) is not int or self.schema_version != DATASET_SCHEMA_VERSION:
            raise ValueError("schema_version must be 1")
        if (not isinstance(self.sample_id, str)
                or re.fullmatch(r"sample-[0-9a-f]{32}", self.sample_id) is None):
            raise ValueError("sample_id must be a generated sample-<uuidhex> identity")
        for name, allowed in (("participant_id", PARTICIPANT_IDS), ("session_id", SESSION_IDS)):
            value = getattr(self, name)
            if not isinstance(value, str) or value not in allowed:
                raise ValueError(f"{name} must be one of {allowed}")
        if self.consent_confirmed is not True:
            raise ValueError("consent_confirmed must be the boolean True")
        if not isinstance(self.label, GestureLabel) or self.label not in DATASET_LABELS:
            raise ValueError("label must be an exact DATASET_LABELS enum member")
        conditions = UNKNOWN_CONDITIONS if self.label is GestureLabel.UNKNOWN else KNOWN_CONDITIONS
        if not isinstance(self.condition, str) or self.condition not in conditions:
            raise ValueError("condition must match the known/UNKNOWN label block")
        for name in ("capture_timestamp_s", "feature_timestamp_s", "valid_fraction",
                     "duration_s", "wrist_radius", "pose_rms"):
            _finite_number(getattr(self, name), name)
        if not 0 <= self.valid_fraction <= 1:
            raise ValueError("valid_fraction must be in [0, 1]")
        for name in ("duration_s", "wrist_radius", "pose_rms"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative")
        if (isinstance(self.frame_count, bool) or not isinstance(self.frame_count, Integral)
                or self.frame_count < 1):
            raise ValueError("frame_count must be an integer >= 1")
        if type(self.wrist_acceleration_present) is not bool:
            raise ValueError("wrist_acceleration_present must be a boolean")
        if self.handedness is not None and not isinstance(self.handedness, str):
            raise ValueError("handedness must be str or None")
        _sibling_basename(self.image_file, ".jpg", "image_file")
        _sibling_basename(self.numeric_file, ".npz", "numeric_file")


@dataclass(frozen=True)
class GestureMlSample:
    metadata: GestureMlMetadata
    hand_frame: HandFrame
    features: HandFeatures
    image_path: Path
