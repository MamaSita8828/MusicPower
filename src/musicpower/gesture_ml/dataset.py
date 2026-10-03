"""Private JPG/NPZ/JSON records with JSON-last, single-writer publication."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, fields, replace
import json
from numbers import Integral, Real
import os
from pathlib import Path
import tempfile
import uuid

import cv2
import numpy as np

from musicpower.gesture.models import GestureLabel
from musicpower.vision.models import HandFeatures, HandFrame
from musicpower.vision.stability import StabilityMetrics
from .models import (
    DATASET_SCHEMA_VERSION, PARTICIPANT_IDS, SESSION_IDS,
    GestureMlMetadata, GestureMlSample,
)


_FEATURE_ARRAYS = (
    "normalized_landmarks", "bone_vectors", "joint_angles_rad", "finger_distances",
    "palm_center", "palm_normal", "wrist_position", "wrist_velocity",
)


def _write_image_temp(path: Path, bgr: np.ndarray) -> None:
    success, encoded = cv2.imencode(".jpg", bgr)
    if not success:
        raise OSError("Could not encode the supplied BGR frame as JPG")
    with path.open("wb") as stream:
        stream.write(encoded.tobytes())
        stream.flush()
        os.fsync(stream.fileno())


def _write_numeric_temp(path: Path, arrays: dict[str, np.ndarray]) -> None:
    with path.open("wb") as stream:
        np.savez_compressed(stream, **arrays)
        stream.flush()
        os.fsync(stream.fileno())


def _json_number(value: object) -> int | float:
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        return float(value)
    raise TypeError(f"Unsupported metadata value: {type(value).__name__}")


def _write_json_temp(path: Path, metadata: GestureMlMetadata) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(asdict(metadata), stream, ensure_ascii=False, sort_keys=True,
                  indent=2, allow_nan=False, default=_json_number)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def _publish_no_overwrite(source: Path, target: Path) -> None:
    # No multi-writer guarantee: the existence check and rename assume one writer.
    # lexists also protects a pre-existing directory or dangling symlink.
    if os.path.lexists(target):
        raise FileExistsError(f"Dataset final path already exists: {target}")
    os.rename(source, target)


def _cleanup(paths: Sequence[Path]) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # Best effort; retain the original write/publication exception.


def save_dataset_sample(
    *,
    root: Path,
    participant_id: str,
    session_id: str,
    label: GestureLabel,
    condition: str,
    capture_timestamp_s: float,
    hand_frame: HandFrame,
    features: HandFeatures,
    stability: StabilityMetrics,
    bgr: np.ndarray,
    consent_confirmed: bool = True,
) -> Path:
    """Save a coherent observation; return its JSON discoverability marker.

    Arrays are copied and revalidated through the accepted contracts. The shared
    timestamp, handedness, normalized pose and wrist must agree, since schema 1
    stores one value for each. Concurrent writers are outside this format's scope.
    """
    if (not isinstance(bgr, np.ndarray) or bgr.dtype != np.uint8 or bgr.ndim != 3
            or bgr.shape[2] != 3 or bgr.shape[0] == 0 or bgr.shape[1] == 0):
        raise ValueError("bgr must be a non-empty uint8 array with shape (H, W, 3)")
    image = bgr.copy()
    frame, snapshot = replace(hand_frame), replace(features)
    for handedness in (frame.handedness, snapshot.handedness):
        if handedness is not None and not isinstance(handedness, str):
            raise ValueError("handedness must be str or None")
    for name in ("timestamp_s", "handedness", "normalized_landmarks", "wrist_position"):
        left, right = getattr(frame, name), getattr(snapshot, name)
        equal = np.array_equal(left, right) if isinstance(left, np.ndarray) else left == right
        if not equal:
            raise ValueError(f"hand_frame and features must have matching {name}")
    # Validate metadata before creating directories or final files.
    placeholder = "sample-" + "0" * 32
    metadata = GestureMlMetadata(
        schema_version=DATASET_SCHEMA_VERSION, sample_id=placeholder,
        participant_id=participant_id, session_id=session_id,
        consent_confirmed=consent_confirmed, label=label, condition=condition,
        capture_timestamp_s=capture_timestamp_s, feature_timestamp_s=snapshot.timestamp_s,
        handedness=snapshot.handedness, image_file=placeholder + ".jpg",
        numeric_file=placeholder + ".npz",
        wrist_acceleration_present=snapshot.wrist_acceleration is not None,
        frame_count=stability.frame_count, valid_fraction=stability.valid_fraction,
        duration_s=stability.duration_s, wrist_radius=stability.wrist_radius,
        pose_rms=stability.pose_rms,
    )
    arrays = {name: getattr(snapshot, name) for name in _FEATURE_ARRAYS}
    arrays["raw_landmarks"] = frame.raw_landmarks
    if snapshot.wrist_acceleration is not None:
        arrays["wrist_acceleration"] = snapshot.wrist_acceleration
    folder = Path(root) / participant_id / session_id
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        identity = "sample-" + uuid.uuid4().hex
        record = replace(metadata, sample_id=identity, image_file=identity + ".jpg",
                         numeric_file=identity + ".npz")
        finals = tuple(folder / (identity + suffix) for suffix in (".jpg", ".npz", ".json"))
        if any(os.path.lexists(path) for path in finals):
            continue
        temporary: list[Path] = []
        published: list[Path] = []
        try:
            for writer, payload in ((_write_image_temp, image),
                                    (_write_numeric_temp, arrays), (_write_json_temp, record)):
                descriptor, name = tempfile.mkstemp(prefix=f".{identity}-", suffix=".tmp", dir=folder)
                temporary.append(Path(name))
                os.close(descriptor)
                writer(temporary[-1], payload)
            for source, target in zip(temporary, finals):
                _publish_no_overwrite(source, target)
                published.append(target)
            return finals[-1]
        except FileExistsError:
            _cleanup(published + temporary)
            # A late collision also selects another basename without touching its owner.
        except BaseException:
            _cleanup(published + temporary)
            raise


def _regular_file(path: Path) -> None:
    if path.is_symlink():
        raise ValueError(f"Dataset files must be direct regular files: {path}")
    if not path.exists():
        raise FileNotFoundError(f"Dataset file does not exist: {path}")
    if not path.is_file():
        raise ValueError(f"Dataset path must be a regular file: {path}")


def _sibling(parent: Path, name: str) -> Path:
    path = parent / name  # The metadata contract has already validated the basename.
    if path.resolve().parent != parent.resolve():
        raise ValueError(f"Dataset sibling resolves outside its parent: {path}")
    _regular_file(path)
    return path


def load_dataset_sample(metadata_path: Path) -> GestureMlSample:
    """Validate and reconstruct stored numeric contracts without decoding JPG."""
    metadata_path = Path(metadata_path)
    _regular_file(metadata_path)
    if metadata_path.suffix != ".json":
        raise ValueError(f"Dataset metadata must have extension .json: {metadata_path}")
    try:
        values = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeError) as cause:
        raise ValueError(f"Invalid dataset JSON: {metadata_path}") from cause
    expected_fields = {field.name for field in fields(GestureMlMetadata)}
    if not isinstance(values, dict):
        raise ValueError("Dataset JSON metadata must be an object")
    if set(values) != expected_fields:
        raise ValueError(f"Invalid metadata fields: missing {sorted(expected_fields - values.keys())}, "
                         f"extra {sorted(values.keys() - expected_fields)}")
    try:
        values["label"] = GestureLabel(values["label"])
    except (TypeError, ValueError) as cause:
        raise ValueError("Invalid metadata label") from cause
    metadata = GestureMlMetadata(**values)
    image_path = _sibling(metadata_path.parent, metadata.image_file)
    numeric_path = _sibling(metadata_path.parent, metadata.numeric_file)
    expected_arrays = {"raw_landmarks", *_FEATURE_ARRAYS}
    if metadata.wrist_acceleration_present:
        expected_arrays.add("wrist_acceleration")
    archive = np.load(numeric_path, allow_pickle=False)
    if not isinstance(archive, np.lib.npyio.NpzFile):
        raise ValueError(f"Numeric dataset file must be an NPZ archive: {numeric_path}")
    with archive:
        if (len(archive.files) != len(expected_arrays) or set(archive.files) != expected_arrays):
            raise ValueError(f"Invalid numeric arrays: missing {sorted(expected_arrays - set(archive.files))}, "
                             f"extra {sorted(set(archive.files) - expected_arrays)}")
        arrays = {name: archive[name] for name in expected_arrays}
        for name, array in arrays.items():
            if not np.issubdtype(array.dtype, np.number) or np.iscomplexobj(array):
                raise ValueError(f"{name} must contain real numeric values")
    frame = HandFrame(metadata.feature_timestamp_s, metadata.handedness,
                      arrays["raw_landmarks"], arrays["normalized_landmarks"], arrays["wrist_position"])
    features = HandFeatures(
        timestamp_s=metadata.feature_timestamp_s, handedness=metadata.handedness,
        **{name: arrays[name] for name in _FEATURE_ARRAYS},
        wrist_acceleration=arrays.get("wrist_acceleration"),
    )
    return GestureMlSample(metadata, frame, features, image_path)


def _filter_ids(requested: Sequence[str] | None, allowed: tuple[str, ...], name: str) -> tuple[str, ...]:
    if requested is None:
        return allowed
    if isinstance(requested, (str, bytes)) or not isinstance(requested, Sequence):
        raise ValueError(f"{name} must be a sequence of frozen IDs")
    if any(not isinstance(value, str) or value not in allowed for value in requested):
        raise ValueError(f"{name} must be a subset of {allowed}")
    return tuple(dict.fromkeys(requested))


def discover_dataset(
    root: Path,
    *,
    participants: Sequence[str] | None = None,
    sessions: Sequence[str] | None = None,
) -> tuple[Path, ...]:
    """List direct Pxx/Sxx JSON markers in relative-path lexical order."""
    root = Path(root)
    if not root.exists():
        raise FileNotFoundError(f"Dataset root does not exist: {root}")
    if not root.is_dir():
        raise ValueError(f"Dataset root must be a directory: {root}")
    selected_participants = _filter_ids(participants, PARTICIPANT_IDS, "participants")
    selected_sessions = _filter_ids(sessions, SESSION_IDS, "sessions")
    paths = []
    for participant in selected_participants:
        participant_path = root / participant
        if participant_path.is_symlink():
            continue
        for session in selected_sessions:
            folder = participant_path / session
            if folder.is_symlink() or not folder.is_dir():
                continue
            paths.extend(path for path in folder.glob("*.json")
                         if path.is_file() and not path.is_symlink())
    return tuple(sorted(paths, key=lambda path: path.relative_to(root).as_posix()))
