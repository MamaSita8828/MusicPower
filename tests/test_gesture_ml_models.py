"""Frozen dataset contracts, including CR-A01's verbatim handedness."""

from dataclasses import FrozenInstanceError, fields
from itertools import product

import numpy as np
import pytest

from musicpower.gesture import GestureLabel
from musicpower.gesture_ml.models import (
    DATASET_LABELS, DATASET_SCHEMA_VERSION, FEATURE_DIM, FEATURE_SCHEMA_VERSION,
    KNOWN_CONDITIONS, KNOWN_LABELS, PARTICIPANT_IDS, SESSION_IDS,
    UNKNOWN_CONDITIONS, GestureMlMetadata, GestureMlSample,
)


SAMPLE_ID = "sample-" + "1" * 32
METADATA_FIELDS = (
    "schema_version", "sample_id", "participant_id", "session_id",
    "consent_confirmed", "label", "condition", "capture_timestamp_s",
    "feature_timestamp_s", "handedness", "image_file", "numeric_file",
    "wrist_acceleration_present", "frame_count", "valid_fraction", "duration_s",
    "wrist_radius", "pose_rms",
)


def metadata(**changes):
    values = dict(
        schema_version=1, sample_id=SAMPLE_ID, participant_id="P01",
        session_id="S01", consent_confirmed=True, label=GestureLabel.OPEN_PALM,
        condition="MID_FRONT", capture_timestamp_s=4.5, feature_timestamp_s=4.25,
        handedness=None, image_file=SAMPLE_ID + ".jpg",
        numeric_file=SAMPLE_ID + ".npz", wrist_acceleration_present=False,
        frame_count=12, valid_fraction=0.9, duration_s=0.5, wrist_radius=0.01,
        pose_rms=0.02,
    )
    values.update(changes)
    return GestureMlMetadata(**values)


def test_exact_constants_and_label_order():
    assert DATASET_SCHEMA_VERSION == FEATURE_SCHEMA_VERSION == 1
    assert type(DATASET_SCHEMA_VERSION) is type(FEATURE_SCHEMA_VERSION) is int
    assert FEATURE_DIM == 82
    assert PARTICIPANT_IDS == ("P01", "P02", "P03")
    assert SESSION_IDS == ("S01", "S02")
    assert KNOWN_LABELS == (
        GestureLabel.OPEN_PALM, GestureLabel.FIST,
        GestureLabel.VICTORY, GestureLabel.INDEX_UP,
    )
    assert DATASET_LABELS == KNOWN_LABELS + (GestureLabel.UNKNOWN,)
    assert GestureLabel.UNKNOWN not in KNOWN_LABELS
    assert KNOWN_CONDITIONS == (
        "NEAR_FRONT", "MID_FRONT", "FAR_FRONT", "MID_LEFT", "MID_RIGHT",
    )
    assert UNKNOWN_CONDITIONS == ("THREE_FINGERS", "MIDDLE_ONLY", "OTHER_UNSUPPORTED")


def test_exact_dataclass_fields_and_frozen_metadata():
    assert tuple(field.name for field in fields(GestureMlMetadata)) == METADATA_FIELDS
    assert tuple(field.name for field in fields(GestureMlSample)) == (
        "metadata", "hand_frame", "features", "image_path",
    )
    record = metadata()
    with pytest.raises(FrozenInstanceError):
        record.label = GestureLabel.FIST
    assert GestureMlSample.__dataclass_params__.frozen
    assert set(METADATA_FIELDS).isdisjoint({"name", "real_name", "email", "phone"})


@pytest.mark.parametrize("participant,session", tuple(product(PARTICIPANT_IDS, SESSION_IDS)))
def test_planned_participants_and_sessions_are_valid(participant, session):
    assert metadata(participant_id=participant, session_id=session).participant_id == participant


@pytest.mark.parametrize("label,condition", tuple(product(KNOWN_LABELS, KNOWN_CONDITIONS)))
def test_all_known_conditions_are_valid(label, condition):
    assert metadata(label=label, condition=condition).label is label


@pytest.mark.parametrize("condition", UNKNOWN_CONDITIONS)
def test_unknown_conditions_are_valid(condition):
    assert metadata(label=GestureLabel.UNKNOWN, condition=condition).condition == condition


@pytest.mark.parametrize("handedness", [None, "Left", "Right", "", " left ", "Левая"])
def test_cr_a01_handedness_is_preserved_verbatim(handedness):
    assert metadata(handedness=handedness).handedness is handedness


@pytest.mark.parametrize("handedness", [123, True, False, [], {}, 1.5, np.array(["Right"])])
def test_cr_a01_nonstring_non_none_handedness_rejected(handedness):
    with pytest.raises(ValueError, match="handedness"):
        metadata(handedness=handedness)


@pytest.mark.parametrize("name,value", [
    ("schema_version", 0), ("schema_version", 2), ("schema_version", "1"),
    ("schema_version", True), ("schema_version", 1.0),
    ("participant_id", "P04"), ("participant_id", "P01 "), ("participant_id", None),
    ("session_id", "S03"), ("session_id", "s01"), ("session_id", None),
    ("consent_confirmed", False), ("consent_confirmed", 1),
    ("consent_confirmed", "true"), ("consent_confirmed", np.bool_(True)),
    ("label", "OPEN_PALM"), ("label", "UNKNOWN"), ("label", None), ("label", 1),
    ("condition", "THREE_FINGERS"), ("condition", "UNKNOWN"),
    ("condition", ""), ("condition", None),
    ("frame_count", 0), ("frame_count", -1), ("frame_count", True),
    ("frame_count", 1.0), ("frame_count", "12"),
    ("valid_fraction", -0.01), ("valid_fraction", 1.01),
    ("duration_s", -0.01), ("wrist_radius", -0.01), ("pose_rms", -0.01),
    ("wrist_acceleration_present", 1), ("wrist_acceleration_present", "false"),
    ("wrist_acceleration_present", None),
])
def test_invalid_metadata_type_or_range_rejected(name, value):
    with pytest.raises(ValueError, match=name):
        metadata(**{name: value})


def test_unknown_rejects_known_condition():
    with pytest.raises(ValueError, match="condition"):
        metadata(label=GestureLabel.UNKNOWN, condition="MID_FRONT")


@pytest.mark.parametrize("name", [
    "capture_timestamp_s", "feature_timestamp_s", "valid_fraction",
    "duration_s", "wrist_radius", "pose_rms",
])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), "0.5", True, None])
def test_numeric_metadata_requires_finite_real_numbers(name, value):
    with pytest.raises(ValueError, match=name):
        metadata(**{name: value})


@pytest.mark.parametrize("fraction", [0.0, 1.0])
def test_metric_boundaries_are_inclusive(fraction):
    record = metadata(frame_count=1, valid_fraction=fraction, duration_s=0,
                      wrist_radius=0, pose_rms=0, capture_timestamp_s=-1.0)
    assert record.valid_fraction == fraction


@pytest.mark.parametrize("sample_id", [
    "", "P01-real-name", "OPEN_PALM", "../id", "sub\\id", "C:id",
    "sample-" + "1" * 31, SAMPLE_ID + "\n", None, 123,
])
def test_only_generated_sample_identity_is_valid(sample_id):
    with pytest.raises(ValueError, match="sample_id"):
        metadata(sample_id=sample_id)


@pytest.mark.parametrize("name,suffix", [("image_file", ".jpg"), ("numeric_file", ".npz")])
@pytest.mark.parametrize("stem", [
    "../outside", "..\\outside", "/outside", "C:\\outside", "C:outside",
    "sub/outside", "sub\\outside", "\\\\server\\outside", "two..dots",
    "outside:stream", "\x00outside",
])
def test_sibling_basename_rejects_traversal_and_drive_paths(name, suffix, stem):
    with pytest.raises(ValueError, match=name):
        metadata(**{name: stem + suffix})


@pytest.mark.parametrize("name,value", [
    ("image_file", "sample.png"), ("image_file", "sample.JPG"),
    ("image_file", "sample.jpg\n"), ("image_file", ""), ("image_file", None),
    ("numeric_file", "sample.npy"), ("numeric_file", "sample.NPZ"),
    ("numeric_file", ""), ("numeric_file", 123),
])
def test_sibling_extension_and_type_rejected(name, value):
    with pytest.raises(ValueError, match=name):
        metadata(**{name: value})
