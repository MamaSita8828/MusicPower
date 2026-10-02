"""Real-file v0.1 storage, corruption, publication and round-trip tests."""

from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path
import re
from uuid import UUID

import numpy as np
import pytest

from musicpower.vision.capture import CapturedSample
from musicpower.vision.models import HandFeatures, InvalidLandmarksError
from musicpower.vision.stability import StabilityMetrics
from musicpower.vision import storage
from musicpower.vision.storage import SavedSample, load_sample, save_sample


ARRAY_KEYS = (
    "normalized_landmarks", "bone_vectors", "joint_angles_rad", "finger_distances",
    "palm_center", "palm_normal", "wrist_position", "wrist_velocity",
)
METADATA_KEYS = (
    "schema_version", "label", "capture_timestamp_s", "feature_timestamp_s",
    "handedness", "numeric_file", "wrist_acceleration_present", "frame_count",
    "valid_fraction", "duration_s", "wrist_radius", "pose_rms", "is_stable",
)
FIRST_HEX = "1" * 32
SECOND_HEX = "2" * 32


def make_sample(*, acceleration=True, handedness="Left", label="  Жест 🎵 / é  "):
    pose = np.arange(63, dtype=np.float32).reshape(21, 3) / 32
    pose[0] = 0
    pose[9] = [0, 1, 0]
    features = HandFeatures(
        timestamp_s=40.125,
        handedness=handedness,
        normalized_landmarks=pose,
        bone_vectors=np.linspace(-1, 1, 63, dtype=np.float32).reshape(21, 3),
        joint_angles_rad=np.linspace(0, 3, 10, dtype=np.float32),
        finger_distances=np.linspace(0.125, 2.125, 9, dtype=np.float32),
        palm_center=np.array([0.25, -0.0, 0.5], dtype=np.float32),
        # Preserve this accepted vector as-is, without normalization on load.
        palm_normal=np.array([0.125, -0.0, 0.875], dtype=np.float32),
        wrist_position=np.array([0.375, 0.625, -0.25], dtype=np.float32),
        wrist_velocity=np.array([-0.125, 0.0, 0.25], dtype=np.float32),
        wrist_acceleration=(np.array([0.125, -0.75, 1.5], dtype=np.float32)
                            if acceleration else None),
    )
    return CapturedSample(
        schema_version="0.1", label=label, capture_timestamp_s=40.5,
        handedness=handedness, features=features,
        stability=StabilityMetrics(
            frame_count=11, valid_fraction=11 / 12, duration_s=0.625,
            wrist_radius=0.0125, pose_rms=0.015625, is_stable=True,
        ),
    )


@pytest.fixture
def sample():
    return make_sample()


@pytest.fixture
def saved(tmp_path, sample):
    return save_sample(sample, tmp_path / "samples")


def metadata_of(saved):
    return json.loads(saved.metadata_path.read_text(encoding="utf-8"))


def write_metadata(saved, metadata):
    # NaN/Infinity are deliberately permitted here to create corrupt input.
    saved.metadata_path.write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")


def arrays_of(saved):
    with np.load(saved.numeric_path, allow_pickle=False) as archive:
        return {name: archive[name].copy() for name in archive.files}


def write_arrays(saved, arrays):
    with saved.numeric_path.open("wb") as stream:
        np.savez_compressed(stream, **arrays)


# A: scalar metadata and independent CR-001 timestamps.
def test_save_returns_frozen_saved_sample_with_two_direct_children(tmp_path, sample):
    root = tmp_path / "samples"
    result = save_sample(sample, root)
    assert isinstance(result, SavedSample)
    assert isinstance(result.metadata_path, Path)
    assert isinstance(result.numeric_path, Path)
    assert result.metadata_path.is_file()
    assert result.numeric_path.is_file()
    assert result.metadata_path.parent == root
    assert result.numeric_path.parent == root
    assert set(root.iterdir()) == {result.metadata_path, result.numeric_path}
    assert result.metadata_path.stem == result.numeric_path.stem
    assert re.fullmatch(r"sample-[0-9a-f]{32}\.json", result.metadata_path.name)
    assert re.fullmatch(r"sample-[0-9a-f]{32}\.npz", result.numeric_path.name)
    with pytest.raises(FrozenInstanceError):
        result.numeric_path = tmp_path / "changed.npz"


def test_json_schema_and_unicode_are_human_inspectable(saved, sample):
    metadata = metadata_of(saved)
    assert set(metadata) == set(METADATA_KEYS)
    assert metadata == {
        "schema_version": "0.1", "label": sample.label,
        "capture_timestamp_s": 40.5, "feature_timestamp_s": 40.125,
        "handedness": "Left", "numeric_file": saved.numeric_path.name,
        "wrist_acceleration_present": True, "frame_count": 11,
        "valid_fraction": 11 / 12, "duration_s": 0.625,
        "wrist_radius": 0.0125, "pose_rms": 0.015625, "is_stable": True,
    }
    raw = saved.metadata_path.read_text(encoding="utf-8")
    assert sample.label in raw
    assert "\\u0416" not in raw
    assert "\n" in raw
    assert not any(isinstance(value, list) for value in metadata.values())


@pytest.mark.parametrize("handedness", [None, "Left", "Right", "Обе 🎵"])
def test_both_handedness_fields_round_trip(tmp_path, handedness):
    original = make_sample(handedness=handedness)
    loaded = load_sample(save_sample(original, tmp_path).metadata_path)
    assert loaded.handedness == handedness
    assert loaded.features.handedness == handedness


def test_capture_and_feature_timestamps_round_trip_independently(saved, sample):
    loaded = load_sample(saved.metadata_path)
    assert loaded.schema_version == sample.schema_version
    assert loaded.label == sample.label
    assert loaded.capture_timestamp_s == 40.5
    assert loaded.features.timestamp_s == 40.125
    assert loaded.capture_timestamp_s != loaded.features.timestamp_s


def test_stability_window_values_are_preserved_without_recomputation(saved, sample):
    assert load_sample(saved.metadata_path).stability == sample.stability


# B: byte-exact float32 arrays, including signed zero and independent ownership.
@pytest.mark.parametrize("name", ARRAY_KEYS + ("wrist_acceleration",))
def test_numeric_arrays_round_trip_exactly_without_aliases(saved, sample, name):
    loaded = load_sample(saved.metadata_path)
    original = getattr(sample.features, name)
    restored = getattr(loaded.features, name)
    np.testing.assert_array_equal(restored, original)
    assert restored.dtype == np.dtype(np.float32)
    assert restored.tobytes() == original.tobytes()
    assert not np.shares_memory(restored, original)
    restored.flat[0] += 1
    assert restored.flat[0] != original.flat[0]
    np.testing.assert_array_equal(getattr(load_sample(saved.metadata_path).features, name), original)


def test_npz_persists_existing_arrays_exactly(saved, sample):
    arrays = arrays_of(saved)
    for name in ARRAY_KEYS + ("wrist_acceleration",):
        original = getattr(sample.features, name)
        assert arrays[name].dtype == original.dtype
        assert arrays[name].tobytes() == original.tobytes()


# C: optional acceleration determines the exact archive schema.
@pytest.mark.parametrize("present", [False, True])
def test_optional_acceleration_metadata_and_exact_npz_keys(tmp_path, present):
    original = make_sample(acceleration=present)
    result = save_sample(original, tmp_path)
    assert metadata_of(result)["wrist_acceleration_present"] is present
    expected_keys = set(ARRAY_KEYS) | ({"wrist_acceleration"} if present else set())
    assert set(arrays_of(result)) == expected_keys
    restored = load_sample(result.metadata_path).features.wrist_acceleration
    if present:
        np.testing.assert_array_equal(restored, original.features.wrist_acceleration)
    else:
        assert restored is None


# D: labels never affect paths; untrusted numeric filenames are rejected.
@pytest.mark.parametrize("label", ["../../x", "..\\..\\x", "C:\\x", "/x", " Жест/🎵:*?<>| "])
def test_label_is_metadata_only(tmp_path, monkeypatch, label):
    monkeypatch.setattr(storage.uuid, "uuid4", lambda: UUID(hex=FIRST_HEX))
    root = tmp_path / "samples"
    result = save_sample(make_sample(label=label), root)
    assert result.metadata_path == root / f"sample-{FIRST_HEX}.json"
    assert result.numeric_path == root / f"sample-{FIRST_HEX}.npz"
    assert load_sample(result.metadata_path).label == label
    assert set(tmp_path.iterdir()) == {root}
    assert set(root.iterdir()) == {result.metadata_path, result.numeric_path}


@pytest.mark.parametrize("filename", [
    "../x.npz", "..\\x.npz", "/path/x.npz", "C:\\x.npz",
    "sub/x.npz", "sub\\x.npz", "file:///x.npz", "x.npz",
    f"sample-{'A' * 32}.npz", f"sample-{'a' * 31}.npz",
    f"sample-{'a' * 32}.npz\n", f"sample-{'a' * 32}.npz:stream",
    "\\\\server\\share\\x.npz", "C:x.npz", None, 5,
])
def test_unsafe_or_wrong_pattern_numeric_filename_rejected(saved, filename):
    metadata = metadata_of(saved)
    metadata["numeric_file"] = filename
    write_metadata(saved, metadata)
    with pytest.raises(ValueError, match="numeric_file"):
        load_sample(saved.metadata_path)


# E: wrong versions, malformed records and corrupt arrays.
@pytest.mark.parametrize("version", ["0.2", "1", 0.1, None])
def test_unknown_schema_version_rejected(saved, version):
    metadata = metadata_of(saved)
    metadata["schema_version"] = version
    write_metadata(saved, metadata)
    with pytest.raises(ValueError, match="schema_version"):
        load_sample(saved.metadata_path)


@pytest.mark.parametrize("text", ["{broken", "", "[]", "null", "42"])
def test_malformed_or_nonobject_json_rejected(saved, text):
    saved.metadata_path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="JSON|metadata"):
        load_sample(saved.metadata_path)


def test_non_utf8_json_rejected(saved):
    saved.metadata_path.write_bytes(b"\xff\xfe")
    with pytest.raises(ValueError, match="UTF-8|JSON"):
        load_sample(saved.metadata_path)


@pytest.mark.parametrize("name", METADATA_KEYS)
def test_each_required_metadata_field_is_required(saved, name):
    metadata = metadata_of(saved)
    del metadata[name]
    write_metadata(saved, metadata)
    with pytest.raises(ValueError, match=name):
        load_sample(saved.metadata_path)


def test_missing_npz_rejected_without_searching_elsewhere(saved, tmp_path):
    alternate = tmp_path / saved.numeric_path.name
    saved.numeric_path.rename(alternate)
    with pytest.raises(FileNotFoundError, match="NPZ|numeric"):
        load_sample(saved.metadata_path)
    assert alternate.is_file()


@pytest.mark.parametrize("name", ARRAY_KEYS)
def test_each_required_numeric_array_is_required(saved, name):
    arrays = arrays_of(saved)
    del arrays[name]
    write_arrays(saved, arrays)
    with pytest.raises(ValueError, match=name):
        load_sample(saved.metadata_path)


def test_extra_npz_key_is_rejected(saved):
    arrays = arrays_of(saved)
    arrays["unexpected"] = np.zeros(3, dtype=np.float32)
    write_arrays(saved, arrays)
    with pytest.raises(ValueError, match="unexpected"):
        load_sample(saved.metadata_path)


@pytest.mark.parametrize("declared_present", [False, True])
def test_acceleration_metadata_npz_mismatch_rejected(saved, declared_present):
    metadata = metadata_of(saved)
    metadata["wrist_acceleration_present"] = declared_present
    write_metadata(saved, metadata)
    if declared_present:
        arrays = arrays_of(saved)
        del arrays["wrist_acceleration"]
        write_arrays(saved, arrays)
    with pytest.raises(ValueError, match="wrist_acceleration"):
        load_sample(saved.metadata_path)


@pytest.mark.parametrize("name", ARRAY_KEYS + ("wrist_acceleration",))
def test_invalid_array_shape_is_rejected_by_handfeatures(saved, name):
    arrays = arrays_of(saved)
    arrays[name] = np.zeros((2,), dtype=np.float32)
    write_arrays(saved, arrays)
    with pytest.raises(ValueError, match=f"{name}.*shape"):
        load_sample(saved.metadata_path)


@pytest.mark.parametrize("nonfinite", [np.nan, np.inf, -np.inf])
def test_nonfinite_array_rejected(saved, nonfinite):
    arrays = arrays_of(saved)
    arrays["wrist_velocity"][0] = nonfinite
    write_arrays(saved, arrays)
    with pytest.raises(ValueError, match="wrist_velocity.*finite"):
        load_sample(saved.metadata_path)


def test_degenerate_normalized_landmarks_rejected(saved):
    arrays = arrays_of(saved)
    arrays["normalized_landmarks"] = np.zeros((21, 3), dtype=np.float32)
    write_arrays(saved, arrays)
    with pytest.raises(InvalidLandmarksError, match="unsafe 0->9 scale"):
        load_sample(saved.metadata_path)


def test_object_arrays_are_rejected_with_no_pickle_loading(saved):
    arrays = arrays_of(saved)
    arrays["wrist_velocity"] = np.array([{"object": True}, None, None], dtype=object)
    write_arrays(saved, arrays)
    with pytest.raises(ValueError, match="Object arrays|object|pickle"):
        load_sample(saved.metadata_path)


def test_non_npz_numeric_file_rejected(saved):
    with saved.numeric_path.open("wb") as stream:
        np.save(stream, np.zeros(3, dtype=np.float32))
    with pytest.raises(ValueError, match="NPZ|archive"):
        load_sample(saved.metadata_path)


# F: validate JSON types before constructing the otherwise permissive metrics.
@pytest.mark.parametrize("name,value", [
    ("label", None), ("label", 42),
    ("capture_timestamp_s", "0.5"), ("capture_timestamp_s", float("nan")),
    ("capture_timestamp_s", float("inf")), ("capture_timestamp_s", True),
    ("feature_timestamp_s", "0.5"), ("feature_timestamp_s", float("nan")),
    ("feature_timestamp_s", float("inf")), ("feature_timestamp_s", False),
    ("frame_count", True), ("frame_count", -1), ("frame_count", 1.0),
    ("frame_count", "11"), ("valid_fraction", -0.001), ("valid_fraction", 1.001),
    ("valid_fraction", float("nan")), ("valid_fraction", "0.9"),
    ("duration_s", -0.001), ("duration_s", float("inf")), ("duration_s", True),
    ("wrist_radius", -0.001), ("wrist_radius", "0.01"),
    ("pose_rms", -0.001), ("pose_rms", float("nan")),
    ("is_stable", 1), ("is_stable", "true"),
    ("handedness", 1), ("handedness", ["Left"]),
    ("wrist_acceleration_present", 1), ("wrist_acceleration_present", "false"),
])
def test_invalid_metadata_type_or_range_rejected(saved, name, value):
    metadata = metadata_of(saved)
    metadata[name] = value
    write_metadata(saved, metadata)
    with pytest.raises(ValueError, match=name):
        load_sample(saved.metadata_path)


def test_zero_metrics_and_false_stability_round_trip(tmp_path, sample):
    metrics = StabilityMetrics(0, 0.0, 0.0, 0.0, 0.0, False)
    original = replace(sample, stability=metrics)
    assert load_sample(save_sample(original, tmp_path).metadata_path).stability == metrics


def test_numpy_metadata_scalars_are_saved_as_ordinary_json_numbers(tmp_path, sample):
    original = replace(
        sample, capture_timestamp_s=np.float64(40.5),
        features=replace(sample.features, timestamp_s=np.float32(40.125)),
        stability=StabilityMetrics(np.int64(11), np.float64(11 / 12),
                                   np.float32(0.625), np.float64(0.0125),
                                   np.float32(0.015625), np.bool_(True)),
    )
    metadata = metadata_of(save_sample(original, tmp_path))
    assert type(metadata["frame_count"]) is int
    assert type(metadata["is_stable"]) is bool
    assert type(metadata["capture_timestamp_s"]) is float
    assert metadata["feature_timestamp_s"] == 40.125


@pytest.mark.parametrize("nonfinite", [float("nan"), float("inf"), -float("inf")])
def test_save_rejects_nonfinite_capture_metadata_before_writing(tmp_path, sample, nonfinite):
    # Use the accepted dataclass constructor, whose scalar metadata is unvalidated.
    original = replace(sample, capture_timestamp_s=nonfinite)
    with pytest.raises(ValueError, match="capture_timestamp_s"):
        save_sample(original, tmp_path)
    assert list(tmp_path.iterdir()) == []


# G: inject faults at the I/O boundary; all actual validation and files stay real.
def test_complete_fsynced_npz_published_before_json_commit_marker(tmp_path, sample, monkeypatch):
    real_link = storage.os.link
    real_fsync = storage.os.fsync
    publications = []
    sync_count = 0

    def fsync(descriptor):
        nonlocal sync_count
        real_fsync(descriptor)
        sync_count += 1

    def link(source, destination, *args, **kwargs):
        source, destination = Path(source), Path(destination)
        assert source.parent == tmp_path
        assert destination.parent == tmp_path
        assert not destination.exists()
        assert sync_count == len(publications) + 1
        if destination.suffix == ".npz":
            assert not list(tmp_path.glob("*.json"))
            # This open succeeds on Windows only after the writer closes the temp.
            with np.load(source, allow_pickle=False) as archive:
                assert set(archive.files) == set(ARRAY_KEYS) | {"wrist_acceleration"}
        else:
            metadata = json.loads(source.read_text(encoding="utf-8"))
            with np.load(tmp_path / metadata["numeric_file"], allow_pickle=False) as archive:
                np.testing.assert_array_equal(archive["normalized_landmarks"],
                                              sample.features.normalized_landmarks)
        real_link(source, destination, *args, **kwargs)
        publications.append(destination.suffix)

    monkeypatch.setattr(storage.os, "fsync", fsync)
    monkeypatch.setattr(storage.os, "link", link)
    result = save_sample(sample, tmp_path)
    assert publications == [".npz", ".json"]
    assert set(tmp_path.iterdir()) == {result.numeric_path, result.metadata_path}
    assert load_sample(result.metadata_path).label == sample.label


def test_failure_during_numeric_write_removes_partial_temporary_files(tmp_path, sample, monkeypatch):
    unrelated = tmp_path / "unrelated.txt"
    unrelated.write_bytes(b"keep me")
    failure = OSError("numeric write failed")

    def fail(stream, **arrays):
        stream.write(b"partial NPZ")
        raise failure

    monkeypatch.setattr(storage.np, "savez_compressed", fail)
    with pytest.raises(OSError) as caught:
        save_sample(sample, tmp_path)
    assert caught.value is failure
    assert list(tmp_path.iterdir()) == [unrelated]
    assert unrelated.read_bytes() == b"keep me"


@pytest.mark.parametrize("stage", ["numeric_publish", "json_write", "json_publish"])
def test_handled_failure_cleans_owned_files_and_preserves_unrelated(tmp_path, sample, monkeypatch, stage):
    unrelated = tmp_path / "existing.npz"
    unrelated.write_bytes(b"unrelated existing file")
    real_link = storage.os.link
    real_dump = storage.json.dump
    failure = OSError(f"{stage} failed")

    def link(source, destination, *args, **kwargs):
        suffix = Path(destination).suffix
        if (stage == "numeric_publish" and suffix == ".npz"
                or stage == "json_publish" and suffix == ".json"):
            if suffix == ".json":
                assert len(list(tmp_path.glob("sample-*.npz"))) == 1
            raise failure
        return real_link(source, destination, *args, **kwargs)

    def dump(value, stream, *args, **kwargs):
        if stage == "json_write":
            assert len(list(tmp_path.glob("sample-*.npz"))) == 1
            stream.write('{"partial":')
            raise failure
        return real_dump(value, stream, *args, **kwargs)

    monkeypatch.setattr(storage.os, "link", link)
    monkeypatch.setattr(storage.json, "dump", dump)
    with pytest.raises(OSError) as caught:
        save_sample(sample, tmp_path)
    assert caught.value is failure
    assert list(tmp_path.iterdir()) == [unrelated]
    assert unrelated.read_bytes() == b"unrelated existing file"


def test_cleanup_failure_does_not_hide_original_exception(tmp_path, sample, monkeypatch):
    failure = OSError("original write failure")
    real_unlink = Path.unlink

    def fail_write(stream, **arrays):
        raise failure

    def fail_cleanup(path, *args, **kwargs):
        raise OSError("cleanup denied")

    monkeypatch.setattr(storage.np, "savez_compressed", fail_write)
    monkeypatch.setattr(Path, "unlink", fail_cleanup)
    with pytest.raises(OSError) as caught:
        save_sample(sample, tmp_path)
    assert caught.value is failure
    # Own pytest files only; restore unlink so pytest can remove the directory.
    monkeypatch.setattr(Path, "unlink", real_unlink)


# H: deterministic collisions at selection and at the atomic publication boundary.
@pytest.mark.parametrize("existing_suffixes", [(".json",), (".npz",), (".json", ".npz")])
def test_generated_basename_collision_never_overwrites(tmp_path, sample, monkeypatch, existing_suffixes):
    old_files = {tmp_path / f"sample-{FIRST_HEX}{suffix}": b"preexisting " + suffix.encode()
                 for suffix in existing_suffixes}
    for path, content in old_files.items():
        path.write_bytes(content)
    generated = iter([UUID(hex=FIRST_HEX), UUID(hex=SECOND_HEX)])
    monkeypatch.setattr(storage.uuid, "uuid4", lambda: next(generated))
    result = save_sample(sample, tmp_path)
    assert result.metadata_path.name == f"sample-{SECOND_HEX}.json"
    assert result.numeric_path.name == f"sample-{SECOND_HEX}.npz"
    for path, content in old_files.items():
        assert path.read_bytes() == content
    assert set(tmp_path.iterdir()) == set(old_files) | {result.metadata_path, result.numeric_path}


@pytest.mark.parametrize("collision_suffix", [".npz", ".json"])
def test_collision_during_publication_retries_without_overwrite(tmp_path, sample, monkeypatch, collision_suffix):
    real_link = storage.os.link
    generated = iter([UUID(hex=FIRST_HEX), UUID(hex=SECOND_HEX)])
    collided = tmp_path / f"sample-{FIRST_HEX}{collision_suffix}"

    def link(source, destination, *args, **kwargs):
        if Path(destination) == collided:
            collided.write_bytes(b"arrived between check and publication")
        return real_link(source, destination, *args, **kwargs)

    monkeypatch.setattr(storage.uuid, "uuid4", lambda: next(generated))
    monkeypatch.setattr(storage.os, "link", link)
    result = save_sample(sample, tmp_path)
    assert collided.read_bytes() == b"arrived between check and publication"
    assert result.metadata_path.name == f"sample-{SECOND_HEX}.json"
    assert set(tmp_path.iterdir()) == {collided, result.metadata_path, result.numeric_path}
    assert load_sample(result.metadata_path).label == sample.label


# I: roots and metadata paths use real temporary directories.
@pytest.mark.parametrize("relative", ["samples", "one/two/samples"])
def test_missing_root_and_parents_are_created(tmp_path, sample, relative):
    root = tmp_path / relative
    result = save_sample(sample, root)
    assert root.is_dir()
    assert result.metadata_path.parent == root
    assert result.numeric_path.parent == root


def test_path_compatible_root_accepted(tmp_path, sample):
    root = tmp_path / "samples"
    result = save_sample(sample, str(root))
    assert result.metadata_path.parent == root


def test_root_existing_as_regular_file_is_rejected_without_removal(tmp_path, sample):
    root = tmp_path / "samples"
    root.write_bytes(b"original")
    with pytest.raises(OSError, match="directory|File exists"):
        save_sample(sample, root)
    assert root.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [root]


def test_missing_metadata_file_rejected(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_sample(tmp_path / "missing.json")


def test_metadata_directory_rejected(tmp_path):
    directory = tmp_path / "directory.json"
    directory.mkdir()
    with pytest.raises((ValueError, OSError), match="regular|file|directory"):
        load_sample(directory)


def test_metadata_requires_json_file_extension(saved):
    other = saved.metadata_path.with_suffix(".txt")
    saved.metadata_path.rename(other)
    with pytest.raises(ValueError, match="JSON|json"):
        load_sample(other)


# J: spy on the actual NumPy call; never substitute a loaded fake archive.
def test_load_actually_uses_allow_pickle_false(saved, sample, monkeypatch):
    real_load = storage.np.load
    calls = []

    def load(*args, **kwargs):
        calls.append(kwargs.copy())
        return real_load(*args, **kwargs)

    monkeypatch.setattr(storage.np, "load", load)
    loaded = load_sample(saved.metadata_path)
    assert loaded.label == sample.label
    assert len(calls) == 1
    assert calls[0].get("allow_pickle") is False
