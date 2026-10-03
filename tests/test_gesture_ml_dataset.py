"""Real temporary JPG/NPZ/JSON records; no camera, collector or training."""

from dataclasses import fields, replace
import hashlib
from itertools import count
import json
from pathlib import Path
import re
from uuid import UUID

import cv2
import numpy as np
import pytest

from musicpower.gesture import GestureLabel
from musicpower.gesture_ml import dataset
from musicpower.gesture_ml.dataset import (
    discover_dataset, load_dataset_sample, save_dataset_sample,
)
from musicpower.gesture_ml.models import GestureMlMetadata
from musicpower.vision.features import extract_features
from musicpower.vision.models import HandFeatures, HandFrame, MotionState, normalize_landmarks
from musicpower.vision.stability import StabilityMetrics


ARRAY_KEYS = (
    "raw_landmarks", "normalized_landmarks", "bone_vectors", "joint_angles_rad",
    "finger_distances", "palm_center", "palm_normal", "wrist_position", "wrist_velocity",
)


@pytest.fixture(autouse=True)
def deterministic_ids(monkeypatch):
    generated = count(1)
    monkeypatch.setattr(dataset.uuid, "uuid4", lambda: UUID(int=next(generated)))


def inputs(root, *, handedness=None, acceleration=False):
    pose = np.arange(63, dtype=np.float32).reshape(21, 3) / 100
    pose[0], pose[9] = (0, 0, 0), (0, 1, 0)
    raw = pose * 0.1 + np.array([0.4, 0.5, -0.1], np.float32)
    frame = HandFrame(4.25, handedness, raw, normalize_landmarks(raw), raw[0])
    motion = MotionState(4.25, np.array([1, 2, 3]),
                         np.array([4, 5, 6]) if acceleration else None)
    features = extract_features(frame, motion)
    # Distinct valid contract values prove load preserves rather than recomputes.
    features = replace(features, bone_vectors=np.arange(63).reshape(21, 3) / 7,
                       joint_angles_rad=np.linspace(0.1, 3, 10),
                       finger_distances=np.arange(9) + 2)
    bgr = np.empty((12, 17, 3), np.uint8)
    bgr[:] = (12, 75, 192)
    return dict(root=root, participant_id="P01", session_id="S01",
                label=GestureLabel.OPEN_PALM, condition="MID_FRONT",
                capture_timestamp_s=4.5, hand_frame=frame, features=features,
                stability=StabilityMetrics(12, 0.9, 0.5, 0.01, 0.02, True), bgr=bgr)


@pytest.fixture
def saved(tmp_path):
    original = inputs(tmp_path / "data", acceleration=True)
    return save_dataset_sample(**original), original


def metadata(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_metadata(path, values):
    path.write_text(json.dumps(values), encoding="utf-8")


def arrays(path):
    with np.load(path.with_suffix(".npz"), allow_pickle=False) as archive:
        return {key: archive[key].copy() for key in archive.files}


def write_arrays(path, values):
    np.savez_compressed(path.with_suffix(".npz"), **values)


def hashes(root):
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file()}


def assert_contract_equal(actual, original):
    for field in fields(original):
        left, right = getattr(actual, field.name), getattr(original, field.name)
        if isinstance(right, np.ndarray):
            np.testing.assert_array_equal(left, right)
            assert left.dtype == np.float32 and left.tobytes() == right.tobytes()
            assert not np.shares_memory(left, right)
        else:
            assert left == right


@pytest.mark.parametrize("handedness", [None, "Left", "Right", "", " right ", "Левая"])
@pytest.mark.parametrize("acceleration", [False, True])
def test_triplet_round_trip_and_cr_a01_handedness(tmp_path, handedness, acceleration):
    original = inputs(tmp_path / "data", handedness=handedness, acceleration=acceleration)
    image_before = original["bgr"].copy()
    path = save_dataset_sample(**original)
    assert path.parent == original["root"] / "P01" / "S01"
    assert re.fullmatch(r"sample-[0-9a-f]{32}\.json", path.name)
    assert original["label"].value not in str(path)
    assert set(path.parent.iterdir()) == {path, path.with_suffix(".jpg"), path.with_suffix(".npz")}
    values = metadata(path)
    assert set(values) == {field.name for field in fields(GestureMlMetadata)}
    assert values["sample_id"] == path.stem
    assert values["image_file"] == path.with_suffix(".jpg").name
    assert values["numeric_file"] == path.with_suffix(".npz").name
    assert values["consent_confirmed"] is True
    assert values["wrist_acceleration_present"] is acceleration
    assert values["handedness"] == handedness
    restored = load_dataset_sample(path)
    assert restored.metadata == GestureMlMetadata(**{**values, "label": original["label"]})
    assert_contract_equal(restored.hand_frame, original["hand_frame"])
    assert_contract_equal(restored.features, original["features"])
    assert restored.metadata.handedness == restored.hand_frame.handedness == restored.features.handedness
    if handedness is None:
        assert restored.metadata.handedness is restored.hand_frame.handedness is restored.features.handedness is None
    assert restored.image_path == path.with_suffix(".jpg")
    decoded = cv2.imread(str(restored.image_path))
    assert decoded.shape == original["bgr"].shape and decoded.dtype == np.uint8
    assert np.max(np.abs(decoded.astype(int) - image_before.astype(int))) <= 3
    np.testing.assert_array_equal(original["bgr"], image_before)
    expected_keys = set(ARRAY_KEYS) | ({"wrist_acceleration"} if acceleration else set())
    assert set(arrays(path)) == expected_keys


@pytest.mark.parametrize("frame_value,feature_value", [(None, "Right"), ("Left", "Right"), ("", None)])
def test_save_rejects_handedness_mismatch_before_writing(tmp_path, frame_value, feature_value):
    original = inputs(tmp_path / "data", handedness=frame_value)
    original["features"] = replace(original["features"], handedness=feature_value)
    with pytest.raises(ValueError, match="handedness"):
        save_dataset_sample(**original)
    assert not original["root"].exists()


@pytest.mark.parametrize("field", ["timestamp_s", "normalized_landmarks", "wrist_position"])
def test_shared_handframe_feature_values_must_agree_to_round_trip(tmp_path, field):
    original = inputs(tmp_path / "data")
    value = getattr(original["features"], field)
    if isinstance(value, np.ndarray):
        value = value.copy()
        value.flat[-1] += 0.01
    else:
        value += 0.01
    original["features"] = replace(original["features"], **{field: value})
    with pytest.raises(ValueError, match=field):
        save_dataset_sample(**original)
    assert not original["root"].exists()


@pytest.mark.parametrize("bgr", [
    None, [], np.zeros((2, 3)), np.zeros((2, 3, 4), np.uint8),
    np.zeros((2, 3, 3), np.float32), np.zeros((2, 3, 3), np.uint16),
    np.zeros((0, 3, 3), np.uint8), np.zeros((2, 0, 3), np.uint8),
])
def test_invalid_bgr_rejected_before_filesystem_mutation(tmp_path, bgr):
    original = inputs(tmp_path / "data")
    original["bgr"] = bgr
    with pytest.raises(ValueError, match="bgr"):
        save_dataset_sample(**original)
    assert not original["root"].exists()


@pytest.mark.parametrize("key,value", [
    ("participant_id", "Real Name"), ("session_id", "S03"),
    ("consent_confirmed", False), ("consent_confirmed", "agreed"),
    ("label", "OPEN_PALM"), ("condition", "THREE_FINGERS"),
    ("capture_timestamp_s", float("nan")),
])
def test_invalid_save_metadata_rejected_before_writing(tmp_path, key, value):
    original = inputs(tmp_path / "data")
    original[key] = value
    with pytest.raises(ValueError):
        save_dataset_sample(**original)
    assert not original["root"].exists()


def test_unknown_block_is_saved_as_unknown(tmp_path):
    original = inputs(tmp_path / "data")
    original.update(label=GestureLabel.UNKNOWN, condition="MIDDLE_ONLY")
    loaded = load_dataset_sample(save_dataset_sample(**original))
    assert loaded.metadata.label is GestureLabel.UNKNOWN
    assert loaded.metadata.condition == "MIDDLE_ONLY"


@pytest.mark.parametrize("suffixes", [(".jpg",), (".npz",), (".json",), (".jpg", ".npz", ".json")])
def test_forced_uuid_collision_preserves_every_existing_final_path(tmp_path, monkeypatch, suffixes):
    original = inputs(tmp_path / "data")
    folder = original["root"] / "P01" / "S01"
    folder.mkdir(parents=True)
    old = {folder / ("sample-" + "1" * 32 + suffix): b"keep " + suffix.encode() for suffix in suffixes}
    for path, content in old.items():
        path.write_bytes(content)
    before = hashes(original["root"])
    generated = iter([UUID(hex="1" * 32), UUID(hex="2" * 32)])
    monkeypatch.setattr(dataset.uuid, "uuid4", lambda: next(generated))
    path = save_dataset_sample(**original)
    assert path.stem == "sample-" + "2" * 32
    for name, digest in before.items():
        assert hashes(original["root"])[name] == digest
    assert set(folder.iterdir()) == set(old) | {path, path.with_suffix(".npz"), path.with_suffix(".jpg")}


def test_full_closed_temps_then_jpg_npz_json_publication_without_hardlinks(tmp_path, monkeypatch):
    original = inputs(tmp_path / "data")
    events = []

    def watch(helper, event):
        real = getattr(dataset, helper)

        def write(*args):
            result = real(*args)
            events.append(event)
            return result
        monkeypatch.setattr(dataset, helper, write)

    watch("_write_image_temp", "write_jpg")
    watch("_write_numeric_temp", "write_npz")
    watch("_write_json_temp", "write_json")
    real_publish = dataset._publish_no_overwrite

    def publish(source, target):
        assert source.parent == target.parent == original["root"] / "P01" / "S01"
        assert events[:3] == ["write_jpg", "write_npz", "write_json"]
        assert discover_dataset(original["root"]) == ()
        if target.suffix == ".json":
            values = json.loads(source.read_text(encoding="utf-8"))
            assert (target.parent / values["image_file"]).is_file()
            with np.load(target.parent / values["numeric_file"], allow_pickle=False) as archive:
                assert set(archive.files) == set(ARRAY_KEYS)
        real_publish(source, target)
        events.append("publish" + target.suffix)

    monkeypatch.setattr(dataset, "_publish_no_overwrite", publish)
    monkeypatch.setattr(dataset.os, "link", lambda *args: pytest.fail("dataset requires a hard link"))
    path = save_dataset_sample(**original)
    assert events == ["write_jpg", "write_npz", "write_json", "publish.jpg", "publish.npz", "publish.json"]
    assert discover_dataset(original["root"]) == (path,)


@pytest.mark.parametrize("stage", ["image", "numeric", "json_write", "image_publish", "numeric_publish", "json_publish"])
def test_injected_failure_leaves_no_new_discoverable_sample_and_preserves_existing(
    tmp_path, monkeypatch, stage,
):
    original = inputs(tmp_path / "data")
    existing = save_dataset_sample(**original)
    before = hashes(original["root"])
    failure = OSError(stage + " failed")

    def fail(*args):
        raise failure

    if stage in ("image", "numeric", "json_write"):
        helper = {"image": "_write_image_temp", "numeric": "_write_numeric_temp",
                  "json_write": "_write_json_temp"}[stage]
        monkeypatch.setattr(dataset, helper, fail)
    else:
        suffix = {"image_publish": ".jpg", "numeric_publish": ".npz", "json_publish": ".json"}[stage]
        real = dataset._publish_no_overwrite

        def publish(source, target):
            if target.suffix == suffix:
                raise failure
            real(source, target)
        monkeypatch.setattr(dataset, "_publish_no_overwrite", publish)
    with pytest.raises(OSError) as caught:
        save_dataset_sample(**original)
    assert caught.value is failure
    assert hashes(original["root"]) == before
    assert discover_dataset(original["root"]) == (existing,)


def test_cleanup_failure_does_not_mask_original_write_error(tmp_path, monkeypatch):
    original = inputs(tmp_path / "data")
    failure = OSError("original write failed")
    monkeypatch.setattr(dataset, "_write_numeric_temp", lambda *args: (_ for _ in ()).throw(failure))
    monkeypatch.setattr(Path, "unlink", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("cleanup failed")))
    with pytest.raises(OSError) as caught:
        save_dataset_sample(**original)
    assert caught.value is failure
    assert discover_dataset(original["root"]) == ()


@pytest.mark.parametrize("key,value", [("schema_version", 2), ("label", "open_palm"),
    ("image_file", "../outside.jpg"), ("numeric_file", "..\\outside.npz"),
    ("image_file", "C:outside.jpg"), ("numeric_file", "bad.npy"),
    ("handedness", True), ("consent_confirmed", False), ("real_name", "Person")])
def test_load_rejects_invalid_metadata(saved, key, value):
    path, _ = saved
    values = metadata(path)
    values[key] = value
    write_metadata(path, values)
    with pytest.raises(ValueError):
        load_dataset_sample(path)


@pytest.mark.parametrize("key", tuple(field.name for field in fields(GestureMlMetadata)))
def test_all_metadata_fields_are_required(saved, key):
    path, _ = saved
    values = metadata(path)
    del values[key]
    write_metadata(path, values)
    with pytest.raises(ValueError, match=key):
        load_dataset_sample(path)


@pytest.mark.parametrize("text", ["{broken", "", "[]", "null", "42"])
def test_malformed_or_nonobject_json_rejected(saved, text):
    path, _ = saved
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="JSON|metadata"):
        load_dataset_sample(path)


@pytest.mark.parametrize("suffix", [".jpg", ".npz"])
def test_missing_required_sibling_rejected(saved, suffix):
    path, _ = saved
    path.with_suffix(suffix).unlink()
    with pytest.raises(FileNotFoundError):
        load_dataset_sample(path)


@pytest.mark.parametrize("key", ARRAY_KEYS)
def test_missing_numeric_array_rejected(saved, key):
    path, _ = saved
    values = arrays(path)
    del values[key]
    write_arrays(path, values)
    with pytest.raises(ValueError, match=key):
        load_dataset_sample(path)


@pytest.mark.parametrize("declared", [False, True])
def test_acceleration_presence_mismatch_rejected(saved, declared):
    path, _ = saved
    values = metadata(path)
    values["wrist_acceleration_present"] = declared
    write_metadata(path, values)
    if declared:
        numeric = arrays(path)
        del numeric["wrist_acceleration"]
        write_arrays(path, numeric)
    with pytest.raises(ValueError, match="wrist_acceleration"):
        load_dataset_sample(path)


@pytest.mark.parametrize("corruption", ["object", "string", "complex", "shape", "nan", "unsafe_scale", "extra"])
def test_numeric_corruption_cannot_bypass_accepted_contracts(saved, corruption):
    path, _ = saved
    values = arrays(path)
    if corruption == "object":
        values["wrist_velocity"] = np.array([{}, None, None], object)
    elif corruption == "string":
        values["wrist_velocity"] = np.array(["1", "2", "3"])
    elif corruption == "complex":
        values["wrist_velocity"] = np.ones(3, np.complex64) * 1j
    elif corruption == "shape":
        values["raw_landmarks"] = np.zeros(2)
    elif corruption == "nan":
        values["joint_angles_rad"][0] = np.nan
    elif corruption == "unsafe_scale":
        values["normalized_landmarks"][:] = 0
    else:
        values["unexpected"] = np.zeros(3)
    write_arrays(path, values)
    with pytest.raises(ValueError):
        load_dataset_sample(path)


@pytest.mark.parametrize("contents", ["npy", "text"])
def test_numeric_sibling_must_be_an_npz_archive(saved, contents):
    path, _ = saved
    numeric = path.with_suffix(".npz")
    if contents == "npy":
        with numeric.open("wb") as stream:
            np.save(stream, np.zeros(3))
    else:
        numeric.write_bytes(b"not a numeric archive")
    with pytest.raises(ValueError):
        load_dataset_sample(path)


def test_load_uses_allow_pickle_false_and_never_decodes_jpg(saved, monkeypatch):
    path, original = saved
    real, calls = dataset.np.load, []

    def load(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)
    monkeypatch.setattr(dataset.np, "load", load)
    monkeypatch.setattr(cv2, "imread", lambda *args: pytest.fail("ordinary load decoded JPG"))
    monkeypatch.setattr(cv2, "imdecode", lambda *args: pytest.fail("ordinary load decoded JPG"))
    restored = load_dataset_sample(path)
    assert calls == [{"allow_pickle": False}]
    assert_contract_equal(restored.features, original["features"])


def test_metadata_path_must_exist_be_regular_and_json(tmp_path):
    with pytest.raises(FileNotFoundError, match="missing.json"):
        load_dataset_sample(tmp_path / "missing.json")
    directory = tmp_path / "directory.json"
    directory.mkdir()
    with pytest.raises(ValueError):
        load_dataset_sample(directory)
    other = tmp_path / "sample.txt"
    other.write_text("{}")
    with pytest.raises(ValueError):
        load_dataset_sample(other)


def test_discovery_planned_layout_filters_lexical_order_and_ignored_orphans(tmp_path):
    paths = []
    for participant, session, name in [("P03", "S02", "b.json"), ("P01", "S02", "a.json"),
                                      ("P01", "S01", "z.json"), ("P01", "S01", "a.json")]:
        path = tmp_path / participant / session / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}")
        paths.append(path)
    for name in ("P01/S01/orphan.jpg", "P01/S01/orphan.npz", "P01/S01/nested/x.json",
                 "P04/S01/x.json", "P01/S03/x.json", "unrelated.json", "P01/S01/notes.txt"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"unrelated")
    (tmp_path / "P01" / "S01" / "directory.json").mkdir()
    expected = tuple(sorted(paths, key=lambda path: path.relative_to(tmp_path).as_posix()))
    assert discover_dataset(tmp_path) == discover_dataset(tmp_path) == expected
    assert discover_dataset(tmp_path, participants=["P01"]) == tuple(p for p in expected if p.parent.parent.name == "P01")
    assert discover_dataset(tmp_path, sessions=["S02"]) == tuple(p for p in expected if p.parent.name == "S02")
    assert discover_dataset(tmp_path, participants=[]) == ()
    assert discover_dataset(tmp_path, sessions=[]) == ()
    assert discover_dataset(tmp_path, participants=["P01", "P01"]) == discover_dataset(tmp_path, participants=["P01"])


@pytest.mark.parametrize("filters", [{"participants": ["P04"]}, {"sessions": ["S03"]},
    {"participants": ["../P01"]}, {"sessions": [None]}, {"participants": "P01"}])
def test_unknown_or_invalid_discovery_filters_rejected(tmp_path, filters):
    with pytest.raises(ValueError):
        discover_dataset(tmp_path, **filters)


def test_discovery_missing_root_and_non_directory_are_explicit(tmp_path):
    with pytest.raises(FileNotFoundError, match="missing"):
        discover_dataset(tmp_path / "missing")
    root = tmp_path / "file"
    root.write_text("keep")
    with pytest.raises(ValueError, match="file"):
        discover_dataset(root)
    assert root.read_text() == "keep"


def test_privacy_gitignore_patterns():
    lines = (Path(__file__).resolve().parents[1] / ".gitignore").read_text().splitlines()
    assert "data/gesture_ml/" in lines
    assert "models/*.joblib" in lines
