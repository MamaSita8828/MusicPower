"""Offline evaluation over real v0.1 sample pairs, without camera or mocks."""

from dataclasses import FrozenInstanceError, replace
import errno
import os
from pathlib import Path
import struct
import subprocess
import sys
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
import zlib

import numpy as np
import pytest

from musicpower.gesture.evaluation import (
    EvaluationError,
    EvaluationReport,
    evaluate_directory,
    evaluate_samples,
)
from musicpower.gesture.models import GestureLabel, GestureRecognizerConfig
from musicpower.vision.capture import CapturedSample
from musicpower.vision.models import HandFeatures
from musicpower.vision.stability import StabilityMetrics
from musicpower.vision.storage import SavedSample, save_sample


ROWS = (
    GestureLabel.OPEN_PALM,
    GestureLabel.FIST,
    GestureLabel.VICTORY,
    GestureLabel.INDEX_UP,
)
POSES = {
    "OPEN_PALM": (3.0, 3.0, 3.0, 3.0),
    "FIST": (1.0, 1.0, 1.0, 1.0),
    "VICTORY": (3.0, 3.0, 1.0, 1.0),
    "INDEX_UP": (3.0, 1.0, 1.0, 1.0),
    "UNKNOWN": (2.4, 3.0, 1.0, 1.0),
}


def make_features(bends: tuple[float, ...]) -> HandFeatures:
    # Nondegenerate 0.25-long segments; wrist zero and 0->9 scale one.
    # Angles are independently controlled at the accepted consumer boundary.
    points = np.zeros((21, 3), dtype=np.float32)
    points[1:5, 0] = (0.25, 0.5, 0.75, 1.0)
    for x, start in zip((-1.0, 0.0, 1.0, 2.0), (5, 9, 13, 17)):
        points[start:start + 4, 0] = x
        points[start:start + 4, 1] = (1.0, 1.25, 1.5, 1.75)
    return HandFeatures(
        timestamp_s=1.25,
        handedness="Left",
        normalized_landmarks=points,
        bone_vectors=np.zeros((21, 3), dtype=np.float32),
        joint_angles_rad=np.array(
            (0.0, 0.0) + tuple(angle for bend in bends for angle in (bend, bend)),
            dtype=np.float32,
        ),
        finger_distances=np.ones(9, dtype=np.float32),
        palm_center=np.array((0.0, 1.0, 0.0), dtype=np.float32),
        palm_normal=np.array((0.0, 0.0, 1.0), dtype=np.float32),
        wrist_position=np.array((0.2, 0.4, -0.1), dtype=np.float32),
        wrist_velocity=np.zeros(3, dtype=np.float32),
        wrist_acceleration=None,
    )


def write_sample(
    root: Path,
    label: str,
    pose: str = "OPEN_PALM",
    *,
    filename: str | None = None,
    bends: tuple[float, ...] | None = None,
) -> SavedSample:
    sample = CapturedSample(
        schema_version="0.1",
        label=label,
        capture_timestamp_s=2.0,
        handedness="Left",
        features=make_features(POSES[pose] if bends is None else bends),
        stability=StabilityMetrics(10, 1.0, 0.5, 0.0, 0.0, True),
    )
    saved = save_sample(sample, root)
    if filename is not None:
        saved = replace(saved, metadata_path=saved.metadata_path.rename(root / filename))
    return saved


@pytest.fixture
def mixed_paths(tmp_path: Path) -> list[Path]:
    # Six observations: three correct, two wrong known, one UNKNOWN.
    pairs = (
        ("OPEN_PALM", "OPEN_PALM"),
        ("OPEN_PALM", "FIST"),
        ("FIST", "FIST"),
        ("VICTORY", "UNKNOWN"),
        ("INDEX_UP", "VICTORY"),
        ("INDEX_UP", "INDEX_UP"),
    )
    return [
        write_sample(tmp_path, label, pose, filename=f"{index}.json").metadata_path
        for index, (label, pose) in enumerate(pairs)
    ]


def test_all_four_exact_ground_truth_classes_can_be_correct(tmp_path: Path) -> None:
    paths = [write_sample(tmp_path, label.value, label.value).metadata_path for label in ROWS]
    report = evaluate_samples(paths)
    assert isinstance(report, EvaluationReport)
    assert report.total == report.correct == 4
    assert report.accuracy == 1.0
    assert report.unknown_predictions == 0
    assert report.unknown_rate == 0.0
    assert tuple(report.per_class_total) == ROWS
    assert dict(report.per_class_total) == {label: 1 for label in ROWS}
    assert dict(report.per_class_correct) == {label: 1 for label in ROWS}
    assert dict(report.per_class_accuracy) == {label: 1.0 for label in ROWS}
    np.testing.assert_array_equal(report.confusion_matrix, [
        [1, 0, 0, 0, 0],
        [0, 1, 0, 0, 0],
        [0, 0, 1, 0, 0],
        [0, 0, 0, 1, 0],
    ])


def test_deliberately_wrong_known_prediction_is_not_correct(tmp_path: Path) -> None:
    path = write_sample(tmp_path, "FIST", "OPEN_PALM").metadata_path
    report = evaluate_samples([path])
    assert (report.total, report.correct, report.accuracy) == (1, 0, 0.0)
    assert (report.unknown_predictions, report.unknown_rate) == (0, 0.0)
    np.testing.assert_array_equal(report.confusion_matrix, [
        [0, 0, 0, 0, 0],
        [1, 0, 0, 0, 0],
        [0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0],
    ])


@pytest.mark.parametrize("label,row", [
    ("OPEN_PALM", 0), ("FIST", 1), ("VICTORY", 2), ("INDEX_UP", 3),
])
def test_unknown_predictions_use_fifth_column_and_never_count_as_correct(
    tmp_path: Path, label: str, row: int,
) -> None:
    path = write_sample(tmp_path, label, "UNKNOWN").metadata_path
    report = evaluate_samples([path])
    assert (report.total, report.correct, report.accuracy) == (1, 0, 0.0)
    assert (report.unknown_predictions, report.unknown_rate) == (1, 1.0)
    expected = np.zeros((4, 5), dtype=np.int64)
    expected[row, 4] = 1
    np.testing.assert_array_equal(report.confusion_matrix, expected)


def test_mixed_metrics_have_exact_counts_and_rates(mixed_paths: list[Path]) -> None:
    report = evaluate_samples(mixed_paths)
    assert (report.total, report.correct, report.accuracy) == (6, 3, 0.5)
    assert report.unknown_predictions == 1
    assert report.unknown_rate == pytest.approx(1 / 6)


@pytest.mark.parametrize("label,total,correct,accuracy", [
    (GestureLabel.OPEN_PALM, 2, 1, 0.5),
    (GestureLabel.FIST, 1, 1, 1.0),
    (GestureLabel.VICTORY, 1, 0, 0.0),
    (GestureLabel.INDEX_UP, 2, 1, 0.5),
])
def test_per_class_totals_correct_counts_and_accuracy(
    mixed_paths: list[Path], label: GestureLabel, total: int, correct: int, accuracy: float,
) -> None:
    report = evaluate_samples(mixed_paths)
    assert report.per_class_total[label] == total
    assert report.per_class_correct[label] == correct
    assert report.per_class_accuracy[label] == accuracy


def test_confusion_matrix_has_fixed_integer_4_by_5_order(mixed_paths: list[Path]) -> None:
    report = evaluate_samples(mixed_paths)
    assert report.confusion_matrix.shape == (4, 5)
    assert np.issubdtype(report.confusion_matrix.dtype, np.integer)
    np.testing.assert_array_equal(report.confusion_matrix, [
        [1, 1, 0, 0, 0],
        [0, 1, 0, 0, 0],
        [0, 0, 0, 0, 1],
        [0, 0, 1, 1, 0],
    ])
    assert int(report.confusion_matrix.sum()) == 6


@pytest.mark.parametrize("label", [GestureLabel.FIST, GestureLabel.VICTORY, GestureLabel.INDEX_UP])
def test_absent_class_has_zero_total_correct_and_accuracy(tmp_path: Path, label: GestureLabel) -> None:
    path = write_sample(tmp_path, "OPEN_PALM").metadata_path
    report = evaluate_samples([path])
    assert report.per_class_total[label] == report.per_class_correct[label] == 0
    assert report.per_class_accuracy[label] == 0.0


@pytest.mark.parametrize("directory", [False, True])
def test_empty_dataset_succeeds_with_exact_zero_report(tmp_path: Path, directory: bool) -> None:
    report = evaluate_directory(tmp_path) if directory else evaluate_samples([])
    assert (report.total, report.correct, report.accuracy) == (0, 0, 0.0)
    assert (report.unknown_predictions, report.unknown_rate) == (0, 0.0)
    assert tuple(report.per_class_total) == tuple(report.per_class_correct) == ROWS
    assert tuple(report.per_class_accuracy) == ROWS
    assert dict(report.per_class_total) == dict(report.per_class_correct) == {label: 0 for label in ROWS}
    assert dict(report.per_class_accuracy) == {label: 0.0 for label in ROWS}
    assert report.confusion_matrix.shape == (4, 5)
    assert np.issubdtype(report.confusion_matrix.dtype, np.integer)
    np.testing.assert_array_equal(report.confusion_matrix, np.zeros((4, 5), dtype=np.int64))


def test_report_fields_are_frozen(tmp_path: Path) -> None:
    report = evaluate_directory(tmp_path)
    with pytest.raises(FrozenInstanceError):
        report.total = 12


def test_directory_discovers_direct_json_using_storage_numeric_file(tmp_path: Path) -> None:
    saved = write_sample(tmp_path, "FIST", "FIST", filename="arbitrary-name.json")
    assert saved.metadata_path.stem != saved.numeric_path.stem
    report = evaluate_directory(tmp_path)
    assert (report.total, report.correct) == (1, 1)
    assert report.per_class_total[GestureLabel.FIST] == 1


def test_directory_uses_sorted_filename_order_for_first_failure(tmp_path: Path) -> None:
    later = write_sample(tmp_path, "CUSTOM_Z", filename="z.json").metadata_path
    first = write_sample(tmp_path, "CUSTOM_A", filename="a.json").metadata_path
    with pytest.raises(EvaluationError) as error:
        evaluate_directory(tmp_path)
    assert str(first) in str(error.value)
    assert str(later) not in str(error.value)


def test_samples_preserve_supplied_order_for_first_failure(tmp_path: Path) -> None:
    first = write_sample(tmp_path, "CUSTOM_Z", filename="z.json").metadata_path
    later = write_sample(tmp_path, "CUSTOM_A", filename="a.json").metadata_path
    with pytest.raises(EvaluationError) as error:
        evaluate_samples([first, later])
    assert str(first) in str(error.value)
    assert str(later) not in str(error.value)


def test_nested_json_and_direct_json_named_directory_are_ignored(tmp_path: Path) -> None:
    write_sample(tmp_path, "OPEN_PALM")
    write_sample(tmp_path / "nested.json", "UNSUPPORTED")
    write_sample(tmp_path / "nested", "UNSUPPORTED")
    report = evaluate_directory(tmp_path)
    assert (report.total, report.correct) == (1, 1)


def test_npz_without_metadata_is_not_enumerated(tmp_path: Path) -> None:
    (tmp_path / "orphan.npz").write_bytes(b"not an archive")
    report = evaluate_directory(tmp_path)
    assert (report.total, report.correct, report.unknown_predictions) == (0, 0, 0)
    assert int(report.confusion_matrix.sum()) == 0


@pytest.mark.parametrize("label", [
    "UNKNOWN", "open_palm", "Open_Palm", " OPEN_PALM ", "CUSTOM", "", "FIST\n",
])
def test_unsupported_labels_are_rejected_exactly_with_metadata_path(tmp_path: Path, label: str) -> None:
    path = write_sample(tmp_path, label).metadata_path
    with pytest.raises(EvaluationError) as error:
        evaluate_samples([path])
    assert str(path) in str(error.value)
    assert repr(label) in str(error.value)


def test_missing_root_raises_file_not_found_with_path(tmp_path: Path) -> None:
    root = tmp_path / "missing"
    with pytest.raises(FileNotFoundError) as error:
        evaluate_directory(root)
    assert str(root) in str(error.value)


def test_file_root_raises_value_error_with_path(tmp_path: Path) -> None:
    root = tmp_path / "not-a-directory"
    root.write_text("a file", encoding="utf-8")
    with pytest.raises(ValueError) as error:
        evaluate_directory(root)
    assert str(root) in str(error.value)


@pytest.mark.parametrize("corruption", ["json", "npz", "truncated-npz", "missing-npz"])
def test_corrupt_storage_is_explicit_with_path_and_original_cause(tmp_path: Path, corruption: str) -> None:
    saved = write_sample(tmp_path, "OPEN_PALM")
    if corruption == "json":
        saved.metadata_path.write_text("{malformed JSON", encoding="utf-8")
    elif corruption == "npz":
        saved.numeric_path.write_bytes(b"not an NPZ")
    elif corruption == "truncated-npz":
        saved.numeric_path.write_bytes(saved.numeric_path.read_bytes()[:20])
    else:
        saved.numeric_path.unlink()
    with pytest.raises(EvaluationError) as error:
        evaluate_samples([saved.metadata_path])
    assert str(saved.metadata_path) in str(error.value)
    assert isinstance(error.value.__cause__, (ValueError, OSError, EOFError, BadZipFile))
    assert str(error.value.__cause__)


@pytest.mark.parametrize("directory", [False, True])
def test_supplied_config_changes_real_recognizer_behavior(tmp_path: Path, directory: bool) -> None:
    path = write_sample(tmp_path, "OPEN_PALM", bends=(2.4,) * 4).metadata_path
    evaluate = (lambda config: evaluate_directory(tmp_path, config)) if directory else (
        lambda config: evaluate_samples([path], config)
    )
    default = evaluate(GestureRecognizerConfig())
    configured = evaluate(GestureRecognizerConfig(extended_min_rad=2.35, curled_max_rad=1.9))
    assert (default.correct, default.unknown_predictions) == (0, 1)
    assert (configured.correct, configured.unknown_predictions) == (1, 0)


def test_repeated_evaluation_is_identical_and_leaves_sample_bytes_unchanged(mixed_paths: list[Path]) -> None:
    root = mixed_paths[0].parent
    before = {path.name: path.read_bytes() for path in root.iterdir()}
    first = evaluate_samples(mixed_paths)
    second = evaluate_samples(mixed_paths)
    assert (first.total, first.correct, first.accuracy, first.unknown_predictions, first.unknown_rate) == (
        second.total, second.correct, second.accuracy, second.unknown_predictions, second.unknown_rate,
    )
    assert first.per_class_total == second.per_class_total
    assert first.per_class_correct == second.per_class_correct
    assert first.per_class_accuracy == second.per_class_accuracy
    np.testing.assert_array_equal(first.confusion_matrix, second.confusion_matrix)
    assert {path.name: path.read_bytes() for path in root.iterdir()} == before


def test_library_api_is_exported_by_gesture_package() -> None:
    from musicpower.gesture import evaluate_samples as public_evaluate

    report = public_evaluate([])
    assert isinstance(report, EvaluationReport)
    assert report.total == 0


def test_cli_parser_defaults_to_data_samples() -> None:
    from musicpower.gesture_eval import build_parser

    assert build_parser().parse_args([]).data_dir == Path("data/samples")


def test_cli_parser_accepts_explicit_directory(tmp_path: Path) -> None:
    from musicpower.gesture_eval import build_parser

    assert build_parser().parse_args(["--data-dir", str(tmp_path)]).data_dir == tmp_path


def test_cli_empty_report_prints_all_zero_metrics_and_matrix(tmp_path: Path, capsys) -> None:
    from musicpower.gesture_eval import main

    assert main(["--data-dir", str(tmp_path)]) == 0
    output = capsys.readouterr()
    assert output.err == ""
    for line in (
        "Total: 0", "Correct: 0", "Accuracy: 0.0000",
        "Unknown predictions: 0", "Unknown rate: 0.0000",
    ):
        assert line in output.out
    for label in ROWS:
        assert f"{label.value}: 0.0000 (0/0)" in output.out
        assert f"{label.value}: 0 0 0 0 0" in output.out
    assert "Prediction columns: OPEN_PALM FIST VICTORY INDEX_UP UNKNOWN" in output.out
    assert "Confusion matrix" in output.out


def test_cli_populated_report_prints_counts_rates_order_and_matrix(mixed_paths: list[Path], capsys) -> None:
    from musicpower.gesture_eval import main

    assert main(["--data-dir", str(mixed_paths[0].parent)]) == 0
    output = capsys.readouterr()
    assert output.err == ""
    for line in (
        "Total: 6", "Correct: 3", "Accuracy: 0.5000",
        "Unknown predictions: 1", "Unknown rate: 0.1667",
        "OPEN_PALM: 0.5000 (1/2)", "FIST: 1.0000 (1/1)",
        "VICTORY: 0.0000 (0/1)", "INDEX_UP: 0.5000 (1/2)",
        "Prediction columns: OPEN_PALM FIST VICTORY INDEX_UP UNKNOWN",
        "Confusion matrix (rows: OPEN_PALM FIST VICTORY INDEX_UP)",
        "OPEN_PALM: 1 1 0 0 0", "FIST: 0 1 0 0 0",
        "VICTORY: 0 0 0 0 1", "INDEX_UP: 0 0 1 1 0",
    ):
        assert line in output.out
    assert "probability" not in output.out.lower()


def test_cli_default_directory_is_relative_to_caller(tmp_path: Path, monkeypatch, capsys) -> None:
    from musicpower.gesture_eval import main

    (tmp_path / "data" / "samples").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    assert main([]) == 0
    output = capsys.readouterr()
    assert "Total: 0" in output.out
    assert output.err == ""


def test_cli_main_none_reads_process_arguments(tmp_path: Path, monkeypatch, capsys) -> None:
    from musicpower.gesture_eval import main

    monkeypatch.setattr(sys, "argv", ["gesture_eval", "--data-dir", str(tmp_path)])
    assert main() == 0
    output = capsys.readouterr()
    assert "Total: 0" in output.out
    assert output.err == ""


@pytest.mark.parametrize("failure", [
    "missing-directory", "file-directory", "invalid-label", "corrupt-json",
    "corrupt-npz", "truncated-npz", "missing-npz",
])
def test_cli_user_data_failure_identifies_path_without_traceback(
    tmp_path: Path, capsys, failure: str,
) -> None:
    from musicpower.gesture_eval import main

    root = tmp_path / "data"
    responsible_path = root
    if failure == "file-directory":
        root.write_text("a file", encoding="utf-8")
    elif failure not in ("missing-directory", "file-directory"):
        saved = write_sample(root, "UNKNOWN" if failure == "invalid-label" else "OPEN_PALM")
        responsible_path = saved.metadata_path
        if failure == "corrupt-json":
            saved.metadata_path.write_text("{malformed JSON", encoding="utf-8")
        elif failure == "corrupt-npz":
            saved.numeric_path.write_bytes(b"not an archive")
        elif failure == "truncated-npz":
            saved.numeric_path.write_bytes(saved.numeric_path.read_bytes()[:20])
        elif failure == "missing-npz":
            saved.numeric_path.unlink()
    assert main(["--data-dir", str(root)]) != 0
    output = capsys.readouterr()
    assert output.out == ""
    assert "Error:" in output.err
    assert str(responsible_path) in output.err
    assert "Traceback" not in output.err


def cli_environment() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    return env


def test_cli_module_import_has_no_output_or_evaluation_side_effect(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-c", "import musicpower.gesture_eval"],
        cwd=tmp_path, env=cli_environment(), capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == result.stderr == ""
    assert list(tmp_path.iterdir()) == []


def test_cli_python_module_runs_against_real_sample_pairs(tmp_path: Path) -> None:
    root = tmp_path / "data"
    write_sample(root, "FIST", "FIST")
    write_sample(root, "OPEN_PALM", "UNKNOWN")
    result = subprocess.run(
        [sys.executable, "-m", "musicpower.gesture_eval", "--data-dir", str(root)],
        cwd=tmp_path, env=cli_environment(), capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    for line in ("Total: 2", "Correct: 1", "Unknown predictions: 1", "Unknown rate: 0.5000"):
        assert line in result.stdout
    assert "Prediction columns: OPEN_PALM FIST VICTORY INDEX_UP UNKNOWN" in result.stdout
    assert "Confusion matrix" in result.stdout


def damage_numeric_archive(path: Path, corruption: str) -> None:
    # Fault injection only: start from save_sample's actual archive and preserve
    # its member names. No JSON/NPZ schema or evaluator parser is duplicated.
    if corruption == "non-npy-payload":
        with ZipFile(path) as archive:
            members = [(entry.filename, archive.read(entry.filename)) for entry in archive.infolist()]
        with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
            for index, (name, content) in enumerate(members):
                archive.writestr(name, b"not an NPY array" if index == 0 else content)
        return
    with ZipFile(path) as archive:
        entry = archive.infolist()[0]
        central = archive.start_dir
    data = bytearray(path.read_bytes())
    if corruption == "unsupported-compression":
        struct.pack_into("<H", data, entry.header_offset + 8, 99)
        struct.pack_into("<H", data, central + 10, 99)
    elif corruption == "encrypted-entry":
        struct.pack_into("<H", data, entry.header_offset + 6, entry.flag_bits | 1)
        struct.pack_into("<H", data, central + 8, entry.flag_bits | 1)
    elif corruption == "invalid-deflate":
        filename_length, extra_length = struct.unpack_from("<HH", data, entry.header_offset + 26)
        data[entry.header_offset + 30 + filename_length + extra_length] = 7  # Invalid block type.
    else:
        raise AssertionError(f"unknown test corruption: {corruption}")
    path.write_bytes(data)


@pytest.mark.parametrize("corruption,cause_type", [
    ("unsupported-compression", NotImplementedError),
    ("encrypted-entry", RuntimeError),
    ("invalid-deflate", zlib.error),
    ("non-npy-payload", AttributeError),
])
def test_decoder_failures_retain_metadata_path_and_original_cause(
    tmp_path: Path, corruption: str, cause_type: type[Exception],
) -> None:
    saved = write_sample(tmp_path, "OPEN_PALM")
    damage_numeric_archive(saved.numeric_path, corruption)
    with pytest.raises(EvaluationError) as error:
        evaluate_directory(tmp_path)
    assert str(saved.metadata_path) in str(error.value)
    assert isinstance(error.value.__cause__, cause_type)
    assert str(error.value.__cause__)


@pytest.mark.parametrize("corruption", [
    "unsupported-compression", "encrypted-entry", "invalid-deflate", "non-npy-payload",
])
def test_cli_decoder_failures_have_path_and_no_traceback(tmp_path: Path, corruption: str) -> None:
    saved = write_sample(tmp_path, "OPEN_PALM")
    damage_numeric_archive(saved.numeric_path, corruption)
    result = subprocess.run(
        [sys.executable, "-m", "musicpower.gesture_eval", "--data-dir", str(tmp_path)],
        cwd=tmp_path, env=cli_environment(), capture_output=True, text=True, timeout=15,
    )
    assert result.returncode != 0
    assert result.stdout == ""
    assert str(saved.metadata_path) in result.stderr
    assert "Traceback" not in result.stderr


def deny_directory_listing(root: Path, monkeypatch) -> None:
    # Exercise genuine PermissionError at the OS boundary regardless of which
    # direct-child listing API is used; no ACLs or external data are changed.
    for name in ("scandir", "listdir"):
        original = getattr(os, name)

        def guarded(path=".", *, _original=original):
            if isinstance(path, (str, os.PathLike)) and Path(path) == root:
                raise PermissionError(errno.EACCES, "directory listing denied", str(root))
            return _original(path)

        monkeypatch.setattr(os, name, guarded)


def test_unreadable_directory_raises_instead_of_reporting_empty(tmp_path: Path, monkeypatch) -> None:
    write_sample(tmp_path, "OPEN_PALM")
    deny_directory_listing(tmp_path, monkeypatch)
    with pytest.raises(PermissionError) as error:
        evaluate_directory(tmp_path)
    assert error.value.filename == str(tmp_path)
    assert repr(str(tmp_path)) in str(error.value)


def test_cli_unreadable_directory_fails_without_zero_report(tmp_path: Path, monkeypatch, capsys) -> None:
    from musicpower.gesture_eval import main

    write_sample(tmp_path, "OPEN_PALM")
    deny_directory_listing(tmp_path, monkeypatch)
    assert main(["--data-dir", str(tmp_path)]) != 0
    output = capsys.readouterr()
    assert output.out == ""
    assert repr(str(tmp_path)) in output.err
    assert "Traceback" not in output.err
