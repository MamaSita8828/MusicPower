"""Final S02 comparison on synthetic records and trusted temporary models."""

from dataclasses import FrozenInstanceError, fields, replace
from hashlib import sha256
from itertools import count
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from uuid import UUID
from zipfile import ZipFile

import cv2
import joblib
import numpy as np
import pytest
from sklearn.metrics import f1_score
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

from musicpower import compare_gesture_recognizers as cli
from musicpower.gesture import GestureLabel, GesturePrediction, unknown_prediction
from musicpower.gesture_ml import comparison, dataset
from musicpower.gesture_ml.artifact import load_artifact, save_artifact
from musicpower.gesture_ml.comparison import (
    LABELS, GestureRecognizerComparison, RecognizerMetrics, compare_s02, compare_samples,
)
from musicpower.gesture_ml.dataset import load_dataset_sample, save_dataset_sample
from test_gesture_ml_artifact import valid_artifact
from test_gesture_ml_dataset import inputs


EXPECTED_LABELS = (
    GestureLabel.OPEN_PALM, GestureLabel.FIST, GestureLabel.VICTORY,
    GestureLabel.INDEX_UP, GestureLabel.UNKNOWN,
)


@pytest.fixture(autouse=True)
def deterministic_ids(monkeypatch):
    generated = count(1)
    monkeypatch.setattr(dataset.uuid, "uuid4", lambda: UUID(int=next(generated)))


def save_record(root, *, label=GestureLabel.OPEN_PALM, session="S02", participant="P01"):
    record = inputs(root)
    record.update(label=label, session_id=session, participant_id=participant,
                  condition="THREE_FINGERS" if label is GestureLabel.UNKNOWN else "MID_FRONT")
    return save_dataset_sample(**record)


def prediction(label_id):
    label = EXPECTED_LABELS[label_id]
    return GesturePrediction(label, 0.0 if label is GestureLabel.UNKNOWN else 0.8,
                             unknown_prediction().fingers)


def corrupt_compressed_npz(numeric_path):
    with ZipFile(numeric_path) as archive:
        entry = archive.getinfo("normalized_landmarks.npy")
    data = bytearray(numeric_path.read_bytes())
    name_length, extra_length = struct.unpack_from("<HH", data, entry.header_offset + 26)
    payload_offset = entry.header_offset + 30 + name_length + extra_length
    data[payload_offset] = 0x07  # Invalid DEFLATE block type, without corrupting ZIP headers.
    numeric_path.write_bytes(data)


def fixed_predictions(monkeypatch, rules_ids, ml_ids):
    rules, ml = iter(rules_ids), iter(ml_ids)
    observed = {"rules": [], "ml": [], "artifacts": []}

    def rules_predict(features):
        observed["rules"].append(features)
        return prediction(next(rules))

    def ml_predict(features, artifact):
        observed["ml"].append(features)
        observed["artifacts"].append(artifact)
        return prediction(next(ml))

    monkeypatch.setattr(comparison, "recognize_gesture", rules_predict)
    monkeypatch.setattr(comparison, "recognize_gesture_ml", ml_predict)
    return observed


def test_label_order_is_exact_and_reports_have_only_metric_fields():
    assert LABELS == EXPECTED_LABELS
    assert tuple(field.name for field in fields(GestureRecognizerComparison)) == ("rules", "ml")
    assert tuple(field.name for field in fields(RecognizerMetrics)) == (
        "total", "correct", "accuracy", "macro_f1", "per_class_total", "per_class_correct",
        "per_class_accuracy", "unknown_accuracy", "confusion_matrix",
    )


def test_discovery_selects_only_s02_for_all_three_participants(tmp_path, monkeypatch, valid_artifact):
    root = tmp_path / "data"
    expected = []
    for participant in ("P03", "P01", "P02"):
        save_record(root, session="S01", participant=participant)
        expected.append(save_record(root, participant=participant))
    calls, loaded = [], []
    real_discover, real_load = comparison.discover_dataset, comparison.load_dataset_sample

    def discover(data_dir, **kwargs):
        calls.append((data_dir, kwargs))
        return real_discover(data_dir, **kwargs)

    def load(path):
        loaded.append(path)
        return real_load(path)

    monkeypatch.setattr(comparison, "discover_dataset", discover)
    monkeypatch.setattr(comparison, "load_dataset_sample", load)
    fixed_predictions(monkeypatch, [0] * 3, [0] * 3)
    result = compare_s02(root, valid_artifact)
    assert calls == [(root, {"sessions": ("S02",)})]
    assert loaded == sorted(expected, key=lambda path: path.relative_to(root).as_posix())
    assert result.rules.total == result.ml.total == 3


def test_corrupt_s01_is_never_loaded_for_final_comparison(tmp_path, valid_artifact):
    root = tmp_path / "data"
    save_record(root)
    corrupt = root / "P01/S01/corrupt.json"
    corrupt.parent.mkdir(parents=True)
    corrupt.write_text("{broken S01", encoding="utf-8")
    assert compare_s02(root, valid_artifact).rules.total == 1


def test_explicit_s01_sample_rejected_before_either_prediction(tmp_path, monkeypatch, valid_artifact):
    good = load_dataset_sample(save_record(tmp_path / "data"))
    development = load_dataset_sample(save_record(tmp_path / "data", session="S01"))
    calls = fixed_predictions(monkeypatch, [0, 0], [0, 0])
    with pytest.raises(ValueError, match="S02.*S01|S01.*S02"):
        compare_samples([good, development], valid_artifact)
    assert calls["rules"] == calls["ml"] == []


def test_s01_metadata_in_s02_folder_is_rejected_with_path(tmp_path, valid_artifact):
    path = save_record(tmp_path / "data")
    values = json.loads(path.read_text(encoding="utf-8"))
    values["session_id"] = "S01"
    path.write_text(json.dumps(values), encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        compare_s02(tmp_path / "data", valid_artifact)
    assert "S02" in str(caught.value) and "S01" in str(caught.value)
    assert str(path) in str(caught.value)


@pytest.mark.parametrize("corruption", ["json", "label", "missing_npz", "npz", "truncated_zip",
                                       "compressed_payload"])
def test_corrupt_s02_has_path_and_cause(tmp_path, valid_artifact, corruption):
    path = save_record(tmp_path / "data")
    if corruption == "json":
        path.write_text("{broken", encoding="utf-8")
    elif corruption == "label":
        values = json.loads(path.read_text(encoding="utf-8"))
        values["label"] = "open_palm"
        path.write_text(json.dumps(values), encoding="utf-8")
    elif corruption == "missing_npz":
        path.with_suffix(".npz").unlink()
    elif corruption == "compressed_payload":
        corrupt_compressed_npz(path.with_suffix(".npz"))
    else:
        path.with_suffix(".npz").write_bytes(
            b"PK\x03\x04truncated" if corruption == "truncated_zip" else b"invalid array file",
        )
    with pytest.raises(ValueError) as caught:
        compare_s02(tmp_path / "data", valid_artifact)
    assert str(path) in str(caught.value)
    assert caught.value.__cause__ is not None


@pytest.mark.parametrize("kind", ["empty", "s01_only"])
def test_no_final_records_is_an_actionable_error(tmp_path, valid_artifact, kind):
    root = tmp_path / "data"
    root.mkdir()
    if kind == "s01_only":
        save_record(root, session="S01")
    with pytest.raises(ValueError) as caught:
        compare_s02(root, valid_artifact)
    assert str(root) in str(caught.value)
    assert "S02" in str(caught.value) and "collect" in str(caught.value).lower()


def test_empty_explicit_samples_rejected(valid_artifact):
    with pytest.raises(ValueError, match="S02"):
        compare_samples([], valid_artifact)


@pytest.mark.parametrize("kind", ["missing", "file"])
def test_invalid_dataset_root_is_explicit(tmp_path, valid_artifact, kind):
    root = tmp_path / "bad-root"
    if kind == "file":
        root.write_text("keep", encoding="utf-8")
    with pytest.raises((OSError, ValueError), match="bad-root"):
        compare_s02(root, valid_artifact)


def test_both_backends_receive_each_loaded_features_object_once(tmp_path, monkeypatch, valid_artifact):
    root = tmp_path / "data"
    for label in EXPECTED_LABELS:
        save_record(root, label=label)
    loaded, calls = [], fixed_predictions(monkeypatch, range(5), range(5))
    real_load = comparison.load_dataset_sample

    def load(path):
        sample = real_load(path)
        loaded.append(sample)
        return sample

    monkeypatch.setattr(comparison, "load_dataset_sample", load)
    result = compare_s02(root, valid_artifact)
    assert len(loaded) == len(calls["rules"]) == len(calls["ml"]) == 5
    for sample, rules_features, ml_features in zip(loaded, calls["rules"], calls["ml"]):
        assert sample.features is rules_features is ml_features
    assert all(artifact is valid_artifact for artifact in calls["artifacts"])
    assert result.rules.correct == result.ml.correct == 5


def test_exact_five_class_metrics_and_matrices(tmp_path, monkeypatch, valid_artifact):
    truths, rules_ids, ml_ids = [0, 0, 1, 2, 3, 4, 4], [0, 1, 1, 4, 3, 4, 0], [0, 0, 2, 2, 3, 4, 4]
    samples = [load_dataset_sample(save_record(tmp_path / "data", label=EXPECTED_LABELS[index]))
               for index in truths]
    fixed_predictions(monkeypatch, rules_ids, ml_ids)
    result = compare_samples(samples, valid_artifact)
    matrices = (
        [[1, 1, 0, 0, 0], [0, 1, 0, 0, 0], [0, 0, 0, 0, 1],
         [0, 0, 0, 1, 0], [1, 0, 0, 0, 1]],
        [[2, 0, 0, 0, 0], [0, 0, 1, 0, 0], [0, 0, 1, 0, 0],
         [0, 0, 0, 1, 0], [0, 0, 0, 0, 2]],
    )
    for metrics, matrix, predicted_ids, correct, macro, class_correct in zip(
        (result.rules, result.ml), matrices, (rules_ids, ml_ids), (4, 6),
        (8 / 15, 11 / 15), ([1, 1, 0, 1, 1], [2, 0, 1, 1, 2]),
    ):
        assert metrics.total == 7 and metrics.correct == correct
        assert metrics.accuracy == correct / 7
        assert metrics.macro_f1 == pytest.approx(macro)
        assert metrics.macro_f1 == f1_score(truths, predicted_ids, labels=[0, 1, 2, 3, 4],
                                          average="macro", zero_division=0)
        assert tuple(metrics.per_class_total) == EXPECTED_LABELS
        assert list(metrics.per_class_total.values()) == [2, 1, 1, 1, 2]
        assert list(metrics.per_class_correct.values()) == class_correct
        assert list(metrics.per_class_accuracy.values()) == [
            correct_count / total for correct_count, total in zip(class_correct, (2, 1, 1, 1, 2))
        ]
        assert metrics.unknown_accuracy == class_correct[4] / 2
        np.testing.assert_array_equal(metrics.confusion_matrix, matrix)
        assert metrics.confusion_matrix.shape == (5, 5)
        assert metrics.confusion_matrix.sum() == metrics.total


@pytest.mark.parametrize("truth,predicted", [(0, 0), (0, 4), (4, 4), (4, 0)])
def test_absent_classes_stay_zero_and_macro_f1_includes_all_five(
    tmp_path, monkeypatch, valid_artifact, truth, predicted,
):
    sample = load_dataset_sample(save_record(tmp_path / "data", label=EXPECTED_LABELS[truth]))
    fixed_predictions(monkeypatch, [predicted], [predicted])
    result = compare_samples([sample], valid_artifact)
    for metrics in (result.rules, result.ml):
        assert metrics.macro_f1 == pytest.approx(0.2 if truth == predicted else 0.0)
        for index, label in enumerate(EXPECTED_LABELS):
            assert metrics.per_class_total[label] == int(index == truth)
            assert metrics.per_class_accuracy[label] == float(index == truth == predicted)
        assert metrics.unknown_accuracy == float(truth == predicted == 4)
        assert metrics.confusion_matrix[truth, predicted] == 1
        assert metrics.confusion_matrix.sum() == 1


def test_artifact_validation_precedes_both_backends(tmp_path, monkeypatch, valid_artifact):
    sample = load_dataset_sample(save_record(tmp_path / "data"))
    calls = fixed_predictions(monkeypatch, [0], [0])
    with pytest.raises(ValueError, match="feature_dim"):
        compare_samples([sample], replace(valid_artifact, feature_dim=81))
    assert calls["rules"] == calls["ml"] == []


def test_returned_reports_are_frozen_and_collections_read_only(tmp_path, monkeypatch, valid_artifact):
    save_record(tmp_path / "data")
    fixed_predictions(monkeypatch, [0], [0])
    result = compare_s02(tmp_path / "data", valid_artifact)
    with pytest.raises(FrozenInstanceError):
        result.rules = result.ml
    with pytest.raises(FrozenInstanceError):
        result.rules.accuracy = 0.0
    for metrics in (result.rules, result.ml):
        with pytest.raises(TypeError):
            metrics.per_class_total[GestureLabel.FIST] = 10
        with pytest.raises(TypeError):
            metrics.per_class_correct[GestureLabel.FIST] = 10
        with pytest.raises(TypeError):
            metrics.per_class_accuracy[GestureLabel.FIST] = 1.0
        with pytest.raises(ValueError):
            metrics.confusion_matrix[0, 0] = 10
    assert not np.shares_memory(result.rules.confusion_matrix, result.ml.confusion_matrix)


def test_real_backends_do_not_fit_decode_extract_or_rewrite(tmp_path, monkeypatch, valid_artifact):
    root, model = tmp_path / "data", tmp_path / "local.joblib"
    path = save_record(root)
    save_artifact(valid_artifact, model)
    artifact = load_artifact(model)
    sample = load_dataset_sample(path)
    feature_arrays = {field.name: getattr(sample.features, field.name).copy()
                      for field in fields(sample.features)
                      if isinstance(getattr(sample.features, field.name), np.ndarray)}
    model_arrays = [artifact.scaler.mean_.copy(), artifact.scaler.scale_.copy(),
                    *[array.copy() for array in artifact.classifier.coefs_]]
    before = {file: sha256(file.read_bytes()).hexdigest()
              for file in [model, *path.parent.iterdir()]}

    def forbidden(*args, **kwargs):
        pytest.fail("comparison performed fitting, decoding, extraction or persistence")

    monkeypatch.setattr(StandardScaler, "fit", forbidden)
    monkeypatch.setattr(MLPClassifier, "fit", forbidden)
    monkeypatch.setattr(joblib, "dump", forbidden)
    monkeypatch.setattr(cv2, "imread", forbidden)
    monkeypatch.setattr(cv2, "imdecode", forbidden)
    monkeypatch.setattr(cv2, "VideoCapture", forbidden)
    import musicpower.vision.features as geometry
    monkeypatch.setattr(geometry, "extract_features", forbidden)
    real_rules, real_ml = comparison.recognize_gesture, comparison.recognize_gesture_ml
    result = compare_samples([sample], artifact)
    for metrics, label in ((result.rules, real_rules(sample.features).label),
                           (result.ml, real_ml(sample.features, artifact).label)):
        assert metrics.total == 1
        assert metrics.confusion_matrix[0, EXPECTED_LABELS.index(label)] == 1
    for name, original in feature_arrays.items():
        np.testing.assert_array_equal(getattr(sample.features, name), original)
    for actual, original in zip([artifact.scaler.mean_, artifact.scaler.scale_,
                                 *artifact.classifier.coefs_], model_arrays):
        np.testing.assert_array_equal(actual, original)
    assert artifact.unknown_threshold == valid_artifact.unknown_threshold
    assert before == {file: sha256(file.read_bytes()).hexdigest() for file in before}


def test_cli_defaults_and_trusted_local_help():
    parser = cli.build_parser()
    args = parser.parse_args([])
    assert args.data_dir == Path("data/gesture_ml")
    assert args.session == "S02" and args.gesture_model == Path("models/gesture_mlp.joblib")
    help_text = " ".join(parser.format_help().lower().split())
    assert "trusted local" in help_text and ".joblib" in help_text
    assert "pickle" in help_text and "untrusted" in help_text


@pytest.mark.parametrize("session", ["S01", "S03", "anything"])
def test_cli_rejects_nonfinal_session_before_loading(monkeypatch, capsys, session):
    monkeypatch.setattr(cli, "load_artifact", lambda *args: pytest.fail("invalid session loaded model"))
    assert cli.main(["--session", session]) != 0
    output = capsys.readouterr()
    assert session in output.err and "S02" in output.err
    assert "Traceback" not in output.err and output.out == ""


def test_cli_success_table_matrices_and_label_order(tmp_path, valid_artifact, capsys):
    root, model = tmp_path / "data", tmp_path / "local.joblib"
    for label in EXPECTED_LABELS:
        save_record(root, label=label)
    save_artifact(valid_artifact, model)
    expected = compare_s02(root, load_artifact(model))
    assert cli.main(["--data-dir", str(root), "--session", "S02", "--gesture-model", str(model)]) == 0
    output = capsys.readouterr()
    assert output.err == ""
    lines = output.out.splitlines()
    assert "Method" in lines[0] and "Accuracy" in lines[0] and "Macro-F1" in lines[0]
    assert "UNKNOWN accuracy" in lines[0]
    for title, metrics in (("Rules", expected.rules), ("ML", expected.ml)):
        row = next(line for line in lines if line.split()[:1] == [title])
        assert row.split()[1:] == [f"{metrics.accuracy:.4f}", f"{metrics.macro_f1:.4f}",
                                  f"{metrics.unknown_accuracy:.4f}"]
        offset = lines.index(title + " confusion matrix:") + 1
        matrix = [[int(value) for value in line.split()] for line in lines[offset:offset + 5]]
        np.testing.assert_array_equal(matrix, metrics.confusion_matrix)
    label_offset = lines.index("Labels:") + 1
    assert lines[label_offset].split() == [label.value for label in EXPECTED_LABELS]


@pytest.mark.parametrize("rules_id,ml_id", [(0, 1), (1, 0)])
def test_output_and_report_never_select_a_method(tmp_path, monkeypatch, valid_artifact, capsys,
                                               rules_id, ml_id):
    root, model = tmp_path / "data", tmp_path / "local.joblib"
    save_record(root)
    save_artifact(valid_artifact, model)
    fixed_predictions(monkeypatch, [rules_id], [ml_id])
    result = compare_s02(root, valid_artifact)
    assert result.rules.accuracy == float(rules_id == 0)
    assert result.ml.accuracy == float(ml_id == 0)
    monkeypatch.setattr(cli, "compare_s02", lambda *args: result)
    assert cli.main(["--data-dir", str(root), "--gesture-model", str(model)]) == 0
    text = (capsys.readouterr().out + " ".join(field.name for field in fields(result))).lower()
    assert all(word not in text for word in ("winner", "wins", "better", "best", "recommend"))


@pytest.mark.parametrize("failure", ["missing_root", "file_root", "empty", "s01_only", "corrupt_s02",
                                     "corrupt_npz_payload", "missing_model", "invalid_model",
                                     "corrupt_model"])
def test_cli_expected_failures_keep_context_without_traceback(tmp_path, valid_artifact, capsys, failure):
    root, model = tmp_path / "data", tmp_path / "local.joblib"
    root.mkdir()
    save_artifact(valid_artifact, model)
    responsible = root
    if failure == "missing_root":
        root = tmp_path / "missing-data"
        responsible = root
    elif failure == "file_root":
        root = tmp_path / "file-data"
        root.write_text("keep", encoding="utf-8")
        responsible = root
    elif failure == "s01_only":
        save_record(root, session="S01")
    elif failure == "corrupt_s02":
        responsible = save_record(root)
        responsible.write_text("{corrupt", encoding="utf-8")
    elif failure == "corrupt_npz_payload":
        responsible = save_record(root)
        corrupt_compressed_npz(responsible.with_suffix(".npz"))
    elif failure == "missing_model":
        model = tmp_path / "missing.joblib"
        responsible = model
    elif failure in ("invalid_model", "corrupt_model"):
        model = tmp_path / "invalid.joblib"
        if failure == "invalid_model":
            joblib.dump(replace(valid_artifact, feature_dim=81), model)
        else:
            model.write_bytes(b"corrupt trusted test model")
        responsible = model
    assert cli.main(["--data-dir", str(root), "--gesture-model", str(model)]) != 0
    output = capsys.readouterr()
    assert str(responsible) in output.err
    assert "Traceback" not in output.err and output.out == ""
    if failure in ("empty", "s01_only"):
        assert "S02" in output.err
    if failure == "invalid_model":
        assert "feature_dim" in output.err


def test_cli_import_has_no_data_model_camera_or_fit_side_effects():
    script = """
import cv2
import joblib
import mediapipe as mp
from sklearn.preprocessing import StandardScaler
from sklearn.neural_network import MLPClassifier
def forbidden(*args, **kwargs):
    raise AssertionError('comparison import performed an operation')
cv2.VideoCapture = forbidden
cv2.imread = forbidden
cv2.imdecode = forbidden
joblib.load = forbidden
joblib.dump = forbidden
StandardScaler.fit = forbidden
MLPClassifier.fit = forbidden
mp.tasks.vision.HandLandmarker.create_from_options = forbidden
import musicpower.gesture_ml.dataset as dataset
dataset.discover_dataset = forbidden
dataset.load_dataset_sample = forbidden
import musicpower.compare_gesture_recognizers
print('comparison import is inert')
"""
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, "-c", script], cwd=root,
                            env={**os.environ, "PYTHONPATH": str(root / "src")},
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "comparison import is inert"


def test_cli_module_help_executes_without_dataset_or_model():
    result = subprocess.run([sys.executable, "-m", "musicpower.compare_gesture_recognizers", "--help"],
                            cwd=Path(__file__).resolve().parents[1],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert "--session {S02}" in result.stdout
    assert "trusted local" in " ".join(result.stdout.lower().split())
