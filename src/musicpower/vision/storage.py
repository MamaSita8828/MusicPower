"""Safe local v0.1 JSON metadata and byte-preserving NPZ sample storage.

Fsynced, closed temporary files are published with same-directory hard links.
Unlike replacement, this atomic publication refuses an existing destination,
including a file that arrives after the collision check. JSON is published last
as the commit marker. The local filesystem must support hard links.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
import math
import os
from pathlib import Path
import re
import tempfile
import uuid

import numpy as np

from musicpower.vision.capture import CapturedSample
from musicpower.vision.models import HandFeatures
from musicpower.vision.stability import StabilityMetrics


_ARRAY_KEYS = (
    "normalized_landmarks", "bone_vectors", "joint_angles_rad", "finger_distances",
    "palm_center", "palm_normal", "wrist_position", "wrist_velocity",
)
_METADATA_KEYS = (
    "schema_version", "label", "capture_timestamp_s", "feature_timestamp_s",
    "handedness", "numeric_file", "wrist_acceleration_present", "frame_count",
    "valid_fraction", "duration_s", "wrist_radius", "pose_rms", "is_stable",
)
_NUMERIC_FILENAME = re.compile(r"sample-[0-9a-f]{32}\.npz")


@dataclass(frozen=True)
class SavedSample:
    metadata_path: Path
    numeric_path: Path


def _json_scalar(value):
    """Convert supported NumPy scalars, without coercing strings or objects."""
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    return value


def _finite_number(metadata: dict, name: str) -> int | float:
    value = metadata[name]
    if type(value) not in (int, float):
        raise ValueError(f"{name} must be a finite number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError(f"{name} must be a finite number")
    return value


def _validate_metadata(metadata: dict) -> None:
    if not isinstance(metadata, dict):
        raise ValueError("metadata JSON must be an object")
    missing = set(_METADATA_KEYS) - metadata.keys()
    if missing:
        raise ValueError(f"metadata is missing required fields: {', '.join(sorted(missing))}")
    if metadata["schema_version"] != "0.1":
        raise ValueError("unsupported schema_version; expected '0.1'")
    if not isinstance(metadata["label"], str):
        raise ValueError("label must be a string")
    handedness = metadata["handedness"]
    if handedness is not None and not isinstance(handedness, str):
        raise ValueError("handedness must be a string or null")
    for name in ("wrist_acceleration_present", "is_stable"):
        if type(metadata[name]) is not bool:
            raise ValueError(f"{name} must be a boolean")
    frame_count = metadata["frame_count"]
    if type(frame_count) is not int or frame_count < 0:
        raise ValueError("frame_count must be an integer >= 0 (not a boolean)")
    for name in ("capture_timestamp_s", "feature_timestamp_s"):
        _finite_number(metadata, name)
    fraction = _finite_number(metadata, "valid_fraction")
    if not 0 <= fraction <= 1:
        raise ValueError("valid_fraction must be in [0, 1]")
    for name in ("duration_s", "wrist_radius", "pose_rms"):
        if _finite_number(metadata, name) < 0:
            raise ValueError(f"{name} must be >= 0")
    filename = metadata["numeric_file"]
    if not isinstance(filename, str) or _NUMERIC_FILENAME.fullmatch(filename) is None:
        raise ValueError("numeric_file must match sample-<32 lowercase hex chars>.npz")


def _remove_temporary(path: Path | None) -> None:
    if path is not None:
        try:
            path.unlink()
        except OSError:
            # Cleanup is best effort and must never mask the original failure.
            pass


def _remove_orphan(numeric_path: Path, numeric_temp: Path) -> None:
    try:
        # A hard link shares identity with our still-owned temporary file. Do
        # not remove another writer's replacement of the final pathname.
        if numeric_path.samefile(numeric_temp):
            numeric_path.unlink()
    except OSError:
        pass


def save_sample(sample: CapturedSample, root: Path) -> SavedSample:
    """Persist one accepted sample; publish JSON only after the complete NPZ.

    Labels are metadata only. UUID collisions retry without overwriting either
    final file. On a handled failure, remove owned temps and any newly published
    orphan NPZ where possible. A process/OS crash can still leave an orphan NPZ.
    """
    metadata = {
        "schema_version": sample.schema_version,
        "label": sample.label,
        "capture_timestamp_s": sample.capture_timestamp_s,
        "feature_timestamp_s": sample.features.timestamp_s,
        "handedness": sample.handedness,
        # A placeholder validates all metadata before any filesystem mutation.
        "numeric_file": f"sample-{'0' * 32}.npz",
        "wrist_acceleration_present": sample.features.wrist_acceleration is not None,
        "frame_count": sample.stability.frame_count,
        "valid_fraction": sample.stability.valid_fraction,
        "duration_s": sample.stability.duration_s,
        "wrist_radius": sample.stability.wrist_radius,
        "pose_rms": sample.stability.pose_rms,
        "is_stable": sample.stability.is_stable,
    }
    metadata = {name: _json_scalar(value) for name, value in metadata.items()}
    _validate_metadata(metadata)
    if sample.features.handedness != sample.handedness:
        raise ValueError("sample and feature handedness must agree")
    # Contracts contain writable arrays: snapshot and revalidate them without
    # recomputing any representative feature, timestamp, or stability metric.
    features = replace(sample.features)
    arrays = {name: getattr(features, name) for name in _ARRAY_KEYS}
    if features.wrist_acceleration is not None:
        arrays["wrist_acceleration"] = features.wrist_acceleration

    root = Path(root)
    if root.exists() and not root.is_dir():
        raise NotADirectoryError(f"sample root must be a directory: {root}")
    root.mkdir(parents=True, exist_ok=True)

    while True:
        basename = f"sample-{uuid.uuid4().hex}"
        numeric_path = root / f"{basename}.npz"
        metadata_path = root / f"{basename}.json"
        if os.path.lexists(numeric_path) or os.path.lexists(metadata_path):
            continue
        metadata["numeric_file"] = numeric_path.name
        numeric_temp = metadata_temp = None
        numeric_published = metadata_published = False
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=root, prefix=f".{basename}-", suffix=".tmp", delete=False,
            ) as stream:
                numeric_temp = Path(stream.name)
                np.savez_compressed(stream, **arrays)
                stream.flush()
                os.fsync(stream.fileno())
            # Recheck both destinations immediately before publication. The
            # hard-link operation also guards a race after this check.
            if os.path.lexists(numeric_path) or os.path.lexists(metadata_path):
                continue
            try:
                os.link(numeric_temp, numeric_path)
            except FileExistsError:
                continue
            numeric_published = True

            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=root, prefix=f".{basename}-",
                suffix=".tmp", delete=False,
            ) as stream:
                metadata_temp = Path(stream.name)
                json.dump(metadata, stream, ensure_ascii=False, allow_nan=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(metadata_temp, metadata_path)
            except FileExistsError:
                continue
            metadata_published = True
            return SavedSample(metadata_path=metadata_path, numeric_path=numeric_path)
        finally:
            if numeric_published and not metadata_published:
                _remove_orphan(numeric_path, numeric_temp)
            _remove_temporary(numeric_temp)
            _remove_temporary(metadata_temp)


def load_sample(metadata_path: Path) -> CapturedSample:
    """Load validated UTF-8 metadata and its exact direct-sibling NPZ schema."""
    metadata_path = Path(metadata_path)
    if metadata_path.suffix != ".json":
        raise ValueError("metadata_path must name a JSON (.json) file")
    if not metadata_path.exists():
        raise FileNotFoundError(f"metadata JSON file is missing: {metadata_path}")
    if not metadata_path.is_file():
        raise ValueError(f"metadata_path must be a regular JSON file: {metadata_path}")
    metadata_path = metadata_path.resolve(strict=True)
    try:
        with metadata_path.open("r", encoding="utf-8") as stream:
            metadata = json.load(stream)
    except (json.JSONDecodeError, UnicodeError) as cause:
        raise ValueError("metadata must contain valid UTF-8 JSON") from cause
    _validate_metadata(metadata)

    numeric_path = metadata_path.parent / metadata["numeric_file"]
    if numeric_path.is_symlink():
        raise ValueError("numeric_file must be a regular direct sibling, not a symlink")
    if not numeric_path.exists():
        raise FileNotFoundError(f"numeric NPZ file is missing: {numeric_path}")
    if not numeric_path.is_file():
        raise ValueError("numeric_file must be a regular NPZ file")
    numeric_path = numeric_path.resolve(strict=True)
    if numeric_path.parent != metadata_path.parent:
        raise ValueError("numeric_file must resolve to a direct sibling of metadata JSON")

    archive = np.load(numeric_path, allow_pickle=False)
    if not isinstance(archive, np.lib.npyio.NpzFile):
        raise ValueError("numeric_file must contain an NPZ archive")
    with archive:
        expected_keys = set(_ARRAY_KEYS)
        if metadata["wrist_acceleration_present"]:
            expected_keys.add("wrist_acceleration")
        actual_keys = set(archive.files)
        if actual_keys != expected_keys or len(archive.files) != len(expected_keys):
            missing = sorted(expected_keys - actual_keys)
            unexpected = sorted(actual_keys - expected_keys)
            raise ValueError(
                f"NPZ keys do not match schema 0.1: missing={missing}, "
                f"unexpected={unexpected}; duplicate keys are forbidden"
            )
        arrays = {name: archive[name] for name in expected_keys}
        if any(array.dtype.hasobject for array in arrays.values()):
            raise ValueError("NPZ object arrays are forbidden")
        features = HandFeatures(
            timestamp_s=metadata["feature_timestamp_s"],
            handedness=metadata["handedness"],
            **{name: arrays[name] for name in _ARRAY_KEYS},
            wrist_acceleration=arrays.get("wrist_acceleration"),
        )

    stability = StabilityMetrics(**{
        name: metadata[name] for name in (
            "frame_count", "valid_fraction", "duration_s", "wrist_radius", "pose_rms", "is_stable",
        )
    })
    return CapturedSample(
        schema_version=metadata["schema_version"], label=metadata["label"],
        capture_timestamp_s=metadata["capture_timestamp_s"],
        handedness=metadata["handedness"], features=features, stability=stability,
    )
