"""S01-only real-record training, leakage checks and hand-derived thresholds."""

from dataclasses import replace
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from musicpower.gesture.models import GestureLabel
from musicpower.gesture_ml import training
from musicpower.gesture_ml.artifact import validate_artifact
from musicpower.gesture_ml.dataset import (
    discover_dataset, load_dataset_sample, save_dataset_sample,
)
from musicpower.gesture_ml.features import extract_ml_vector
from musicpower.gesture_ml.training import (
    UNKNOWN_THRESHOLD_CANDIDATES, apply_unknown_threshold,
    load_development_samples, select_unknown_threshold, train_gesture_ml,
)
from musicpower.vision.models import HandFeatures, HandFrame
from musicpower.vision.stability import StabilityMetrics


LABELS = (GestureLabel.OPEN_PALM, GestureLabel.FIST,
          GestureLabel.VICTORY, GestureLabel.INDEX_UP)
EXPECTED_THRESHOLDS = (0.40, 0.45, 0.50, 0.55, 0.60, 0.65,
                       0.70, 0.75, 0.80, 0.85, 0.90)


def pose_features(class_id=0, index=0, *, offset=0.0):
    points = np.zeros((21, 3), np.float32)
    points[9] = (0, 1, 0)
    for start in (5, 9, 13, 17):
        points[start:start + 4, 1] = np.arange(4) * 0.2 + 1
    for row in range(1, 5):
        points[row, 2] = (1.0 if class_id == row - 1 else 0.0) + index * 0.003 + offset
    extended = ((True, True, True, True), (False, False, False, False),
                (True, True, False, False), (True, False, False, False),
                (False, True, True, False))[class_id]
    angles = np.array([2.8, 2.8] + [angle for flag in extended
                                   for angle in ([3.0, 3.0] if flag else [0.4, 0.4])])
    return HandFeatures(
        timestamp_s=1.0 + index, handedness=None, normalized_landmarks=points,
        bone_vectors=np.ones((21, 3)), joint_angles_rad=angles,
        finger_distances=np.full(9, 0.2 + class_id * 0.1 + index * 0.001 + offset),
        palm_center=np.zeros(3), palm_normal=np.array([0, 0, 1]),
        wrist_position=np.array([0.4, 0.5, 0]), wrist_velocity=np.zeros(3),
        wrist_acceleration=None,
    )


def save_record(root, label, class_id, index, *, session="S01", offset=0.0):
    features = pose_features(class_id, index, offset=offset)
    raw = features.normalized_landmarks * 0.1 + features.wrist_position
    frame = HandFrame(features.timestamp_s, None, raw, features.normalized_landmarks,
                      features.wrist_position)
    return save_dataset_sample(
        root=root, participant_id="P01", session_id=session, label=label,
        condition="OTHER_UNSUPPORTED" if label is GestureLabel.UNKNOWN else "MID_FRONT",
        capture_timestamp_s=features.timestamp_s, hand_frame=frame, features=features,
        stability=StabilityMetrics(10, 1.0, 0.5, 0, 0, True),
        bgr=np.zeros((6, 9, 3), np.uint8),
    )


def create_corpus(root, *, counts=(10, 10, 10, 10), unknown=5, session="S01"):
    root.mkdir(parents=True, exist_ok=True)
    paths = []
    for class_id, (label, count) in enumerate(zip(LABELS, counts)):
        paths.extend(save_record(root, label, class_id, index, session=session)
                     for index in range(count))
    paths.extend(save_record(root, GestureLabel.UNKNOWN, 4, index, session=session)
                 for index in range(unknown))
    return tuple(paths)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    root = tmp_path_factory.mktemp("development")
    create_corpus(root)
    return root


@pytest.fixture(scope="module")
def trained(corpus):
    return train_gesture_ml(corpus)


def test_training_summary_and_exact_fitted_model(trained):
    result = trained
    assert result.development_record_count == 45
    assert result.selected_unknown_threshold in EXPECTED_THRESHOLDS
    assert 0 <= result.validation_accuracy <= 1
    assert 0 <= result.validation_macro_f1 <= 1
    validate_artifact(result.artifact)
    np.testing.assert_array_equal(result.artifact.classifier.classes_, [0, 1, 2, 3])
    assert result.artifact.classifier.classes_.dtype.kind in "iu"
    assert result.artifact.known_labels == ("OPEN_PALM", "FIST", "VICTORY", "INDEX_UP")
    parameters = result.artifact.classifier.get_params()
    assert {key: parameters[key] for key in
            ("hidden_layer_sizes", "activation", "solver", "random_state", "max_iter")} == {
        "hidden_layer_sizes": (64, 32), "activation": "relu", "solver": "adam",
        "random_state": 42, "max_iter": 500,
    }
    assert parameters["early_stopping"] is False
    summary = result.artifact.training_summary
    assert summary["development_record_count"] == 45
    assert summary["known_record_count"] == 40
    assert summary["unknown_record_count"] == 5
    assert summary["train_known_count"] == 32
    assert summary["validation_known_count"] == 8
    assert summary["selected_unknown_threshold"] == result.selected_unknown_threshold
    assert summary["validation_accuracy"] == result.validation_accuracy
    assert summary["validation_macro_f1"] == result.validation_macro_f1
    assert summary["known_class_counts"] == {
        "OPEN_PALM": 10, "FIST": 10, "VICTORY": 10, "INDEX_UP": 10,
    }
    assert summary["random_state"] == 42

    def assert_summary_only(value):
        assert not isinstance(value, (np.ndarray, HandFeatures, HandFrame, Path))
        if isinstance(value, dict):
            for item in value.values():
                assert_summary_only(item)
        else:
            assert isinstance(value, (int, float, str))

    assert_summary_only(dict(summary))


def test_split_scaler_and_mlp_inputs_are_known_training_only(corpus, monkeypatch):
    observed = {}
    real_split = training.train_test_split
    real_scaler_fit = training.StandardScaler.fit
    real_mlp_fit = training.MLPClassifier.fit

    def split_spy(x, y, **kwargs):
        observed["x_known"] = x.copy()
        observed["y_known"] = y.copy()
        observed["split_arguments"] = kwargs
        parts = real_split(x, y, **kwargs)
        observed["split"] = tuple(part.copy() for part in parts)
        return parts

    def scaler_fit_spy(self, x, *args, **kwargs):
        observed.setdefault("scaler_fit", []).append(x.copy())
        return real_scaler_fit(self, x, *args, **kwargs)

    def mlp_fit_spy(self, x, y, *args, **kwargs):
        observed.setdefault("mlp_fit", []).append((x.copy(), y.copy()))
        return real_mlp_fit(self, x, y, *args, **kwargs)

    monkeypatch.setattr(training, "train_test_split", split_spy)
    monkeypatch.setattr(training.StandardScaler, "fit", scaler_fit_spy)
    monkeypatch.setattr(training.MLPClassifier, "fit", mlp_fit_spy)
    result = train_gesture_ml(corpus)
    arguments = observed["split_arguments"]
    assert arguments["test_size"] == 0.20
    assert arguments["random_state"] == 42
    np.testing.assert_array_equal(arguments["stratify"], observed["y_known"])
    assert observed["y_known"].dtype.kind in "iu"
    assert len(observed["x_known"]) == 40
    mapping = {"OPEN_PALM": 0, "FIST": 1, "VICTORY": 2, "INDEX_UP": 3}
    expected_x, expected_y = [], []
    for path in discover_dataset(corpus, sessions=("S01",)):
        sample = load_dataset_sample(path)
        if sample.metadata.label is not GestureLabel.UNKNOWN:
            expected_x.append(extract_ml_vector(sample.features))
            expected_y.append(mapping[sample.metadata.label.value])
    np.testing.assert_array_equal(observed["x_known"], expected_x)
    np.testing.assert_array_equal(observed["y_known"], expected_y)
    x_train, x_validation, y_train, y_validation = observed["split"]
    assert len(x_train) == 32 and len(x_validation) == 8
    assert set(y_train) == set(y_validation) == {0, 1, 2, 3}
    assert len(observed["scaler_fit"]) == len(observed["mlp_fit"]) == 1
    np.testing.assert_array_equal(observed["scaler_fit"][0], x_train)
    np.testing.assert_allclose(result.artifact.scaler.mean_,
                               np.mean(x_train, axis=0, dtype=np.float64), atol=1e-7)
    mlp_x, mlp_y = observed["mlp_fit"][0]
    np.testing.assert_array_equal(mlp_y, y_train)
    assert 4 not in mlp_y
    np.testing.assert_array_equal(mlp_x, result.artifact.scaler.transform(x_train))


def test_s02_is_not_discovered_loaded_or_fitted(tmp_path, monkeypatch):
    create_corpus(tmp_path)
    s02 = save_record(tmp_path, GestureLabel.OPEN_PALM, 0, 0, session="S02", offset=50)
    # Even corrupt S02 data is irrelevant to development training.
    s02.write_text("not valid JSON", encoding="utf-8")
    observed = {"sessions": [], "loaded": []}
    real_discover, real_load = training.discover_dataset, training.load_dataset_sample

    def discover_spy(root, **kwargs):
        observed["sessions"].append(kwargs.get("sessions"))
        return real_discover(root, **kwargs)

    def load_spy(path):
        observed["loaded"].append(Path(path))
        assert Path(path).parent.name == "S01"
        return real_load(path)

    monkeypatch.setattr(training, "discover_dataset", discover_spy)
    monkeypatch.setattr(training, "load_dataset_sample", load_spy)
    result = train_gesture_ml(tmp_path)
    assert observed["sessions"] == [("S01",)]
    assert len(observed["loaded"]) == result.development_record_count == 45
    assert result.artifact.training_summary["known_record_count"] == 40


def test_explicit_s02_path_rejected_before_load(tmp_path, monkeypatch):
    path = save_record(tmp_path, GestureLabel.FIST, 1, 0, session="S02")

    def forbidden_load(path):
        pytest.fail("S02 record must never be loaded into development")

    monkeypatch.setattr(training, "load_dataset_sample", forbidden_load)
    with pytest.raises(ValueError, match="S01") as error:
        load_development_samples([path])
    assert str(path) in str(error.value)


def test_s02_metadata_misplaced_in_s01_is_rejected(tmp_path):
    path = save_record(tmp_path, GestureLabel.FIST, 1, 0)
    values = json.loads(path.read_text(encoding="utf-8"))
    values["session_id"] = "S02"
    path.write_text(json.dumps(values), encoding="utf-8")
    with pytest.raises(ValueError, match="S01") as error:
        load_development_samples([path])
    assert str(path) in str(error.value)


def test_no_s01_records_rejected_without_s02_fallback(tmp_path):
    create_corpus(tmp_path, session="S02")
    with pytest.raises(ValueError, match="S01"):
        train_gesture_ml(tmp_path)


@pytest.mark.parametrize("missing", [0, 1, 2, 3])
def test_missing_known_class_has_actionable_error(tmp_path, missing):
    counts = [10, 10, 10, 10]
    counts[missing] = 0
    create_corpus(tmp_path, counts=counts)
    with pytest.raises(ValueError) as error:
        train_gesture_ml(tmp_path)
    assert LABELS[missing].value in str(error.value)


@pytest.mark.parametrize("counts", [
    (1, 1, 1, 1), (2, 2, 2, 2), (3, 3, 3, 3), (50, 2, 2, 2),
])
def test_insufficient_stratified_split_is_rejected(tmp_path, counts):
    create_corpus(tmp_path, counts=counts)
    with pytest.raises(ValueError, match="stratified"):
        train_gesture_ml(tmp_path)


def test_no_unknown_records_rejected(tmp_path):
    create_corpus(tmp_path, unknown=0)
    with pytest.raises(ValueError, match="UNKNOWN"):
        train_gesture_ml(tmp_path)


def test_missing_root_error_names_path(tmp_path):
    missing = tmp_path / "absent"
    with pytest.raises(FileNotFoundError) as error:
        train_gesture_ml(missing)
    assert str(missing) in str(error.value)


def test_non_directory_root_rejected(tmp_path):
    path = tmp_path / "file"
    path.write_text("file", encoding="utf-8")
    with pytest.raises(ValueError) as error:
        train_gesture_ml(path)
    assert str(path) in str(error.value)


def test_nonfinite_record_rejected_with_path(tmp_path):
    path = save_record(tmp_path, GestureLabel.OPEN_PALM, 0, 0)
    numeric = path.with_suffix(".npz")
    with np.load(numeric, allow_pickle=False) as source:
        arrays = {name: source[name].copy() for name in source.files}
    arrays["finger_distances"][0] = np.nan
    np.savez_compressed(numeric, **arrays)
    with pytest.raises(ValueError) as error:
        load_development_samples([path])
    assert str(path) in str(error.value)
    assert error.value.__cause__ is not None


def test_repeated_training_is_deterministic_and_does_not_save(corpus, trained):
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in corpus.rglob("*") if p.is_file()}
    repeated = train_gesture_ml(corpus)
    assert repeated.selected_unknown_threshold == trained.selected_unknown_threshold
    assert repeated.validation_accuracy == trained.validation_accuracy
    assert repeated.validation_macro_f1 == trained.validation_macro_f1
    assert repeated.artifact.training_summary == trained.artifact.training_summary
    np.testing.assert_array_equal(repeated.artifact.scaler.mean_, trained.artifact.scaler.mean_)
    np.testing.assert_array_equal(repeated.artifact.scaler.scale_, trained.artifact.scaler.scale_)
    for actual, expected in zip(repeated.artifact.classifier.coefs_, trained.artifact.classifier.coefs_):
        np.testing.assert_array_equal(actual, expected)
    for actual, expected in zip(repeated.artifact.classifier.intercepts_, trained.artifact.classifier.intercepts_):
        np.testing.assert_array_equal(actual, expected)
    after = {p: hashlib.sha256(p.read_bytes()).hexdigest()
             for p in corpus.rglob("*") if p.is_file()}
    assert after == before
    assert not list(corpus.rglob("*.joblib"))


def test_threshold_candidates_are_frozen():
    assert UNKNOWN_THRESHOLD_CANDIDATES == EXPECTED_THRESHOLDS


@pytest.mark.parametrize("score,threshold,expected", [
    (0.59, 0.60, 4), (0.60, 0.60, 2), (0.61, 0.60, 2),
])
def test_threshold_strict_boundary_and_class_column_mapping(score, threshold, expected):
    probabilities = np.array([[score, (1 - score) / 3, (1 - score) / 3, (1 - score) / 3]])
    predicted = apply_unknown_threshold(probabilities, np.array([2, 0, 3, 1]), threshold)
    np.testing.assert_array_equal(predicted, [expected])
    assert predicted.dtype.kind in "iu"


def test_threshold_selection_highest_five_label_macro_f1(monkeypatch):
    truth = np.array([0, 1, 2, 3, 4])
    probabilities = np.vstack((np.eye(4) * 0.6 + 0.1, [0.6, 0.2, 0.1, 0.1]))
    original_f1 = training.f1_score
    arguments = []

    def f1_spy(y_true, y_pred, **kwargs):
        arguments.append(kwargs)
        return original_f1(y_true, y_pred, **kwargs)

    monkeypatch.setattr(training, "f1_score", f1_spy)
    threshold, accuracy, macro_f1 = select_unknown_threshold(truth, probabilities, np.arange(4))
    assert threshold == 0.65
    assert accuracy == 1.0 and macro_f1 == 1.0
    assert arguments == [{"labels": [0, 1, 2, 3, 4], "average": "macro", "zero_division": 0}] * 11


def test_threshold_tie_picks_lowest_candidate():
    truth = np.array([0, 1, 2, 3, 4])
    probabilities = np.vstack((np.eye(4) * 0.92 + 0.02, [0.25, 0.25, 0.25, 0.25]))
    threshold, accuracy, macro_f1 = select_unknown_threshold(truth, probabilities, np.arange(4))
    assert threshold == 0.40
    assert accuracy == 1.0 and macro_f1 == 1.0


def test_macro_f1_includes_absent_classes_with_zero_division():
    threshold, accuracy, macro_f1 = select_unknown_threshold(
        np.array([0]), np.array([[0.97, 0.01, 0.01, 0.01]]), np.arange(4))
    assert threshold == 0.40 and accuracy == 1.0
    assert macro_f1 == pytest.approx(0.2)


@pytest.mark.parametrize("probabilities", [
    np.array([[np.nan, 0.1, 0.2, 0.3]]),
    np.array([[1.1, 0, 0, 0]]), np.array([[-0.1, 0.4, 0.4, 0.3]]),
    np.zeros((2, 5)), np.zeros(4),
])
def test_bad_probability_matrix_rejected(probabilities):
    with pytest.raises(ValueError, match="probabilit"):
        apply_unknown_threshold(probabilities, np.arange(4), 0.5)


def test_empty_threshold_validation_rejected():
    with pytest.raises(ValueError, match="validation"):
        select_unknown_threshold(np.array([], dtype=int), np.zeros((0, 4)), np.arange(4))


def test_cli_parser_defaults_and_explicit_paths():
    from musicpower.train_gesture_ml import build_parser

    defaults = build_parser().parse_args([])
    assert defaults.data_dir == Path("data/gesture_ml")
    assert defaults.output == Path("models/gesture_mlp.joblib")
    explicit = build_parser().parse_args(["--data-dir", "input", "--output", "trained.joblib"])
    assert explicit.data_dir == Path("input")
    assert explicit.output == Path("trained.joblib")


def test_cli_help_warns_trusted_local_pickle_artifacts():
    from musicpower.train_gesture_ml import build_parser

    help_text = build_parser().format_help().lower()
    assert "trusted local" in help_text
    assert "joblib" in help_text and "pickle" in help_text and "untrusted" in help_text
    assert "calibrated" in help_text


def test_cli_real_training_saves_artifact_and_prints_development_metrics(corpus, tmp_path, capsys):
    from musicpower.gesture_ml.artifact import load_artifact
    from musicpower.train_gesture_ml import main

    output = tmp_path / "models" / "model.joblib"
    assert main(["--data-dir", str(corpus), "--output", str(output)]) == 0
    artifact = load_artifact(output)
    summary = artifact.training_summary
    captured = capsys.readouterr()
    assert captured.err == ""
    for expected in ("S01 known count: 40", "S01 UNKNOWN count: 5",
                     "Train known count: 32", "Validation known count: 8",
                     "Selected threshold:", "Validation accuracy:",
                     "Validation macro-F1:", str(output)):
        assert expected in captured.out
    assert f'{summary["selected_unknown_threshold"]:.2f}' in captured.out
    assert f'{summary["validation_accuracy"]:.4f}' in captured.out
    assert f'{summary["validation_macro_f1"]:.4f}' in captured.out
    assert "S02" not in captured.out and "final" not in captured.out.lower()


@pytest.mark.parametrize("case", [
    "missing", "non_directory", "no_unknown", "missing_class", "too_small",
    "existing_output", "bad_suffix",
])
def test_cli_expected_failures_nonzero_no_traceback(tmp_path, corpus, capsys, case):
    from musicpower.train_gesture_ml import main

    data = tmp_path / "data"
    output = tmp_path / "model.joblib"
    expected_path = None
    if case == "missing":
        expected_path = data
    elif case == "non_directory":
        data.write_text("not a directory", encoding="utf-8")
        expected_path = data
    elif case == "no_unknown":
        create_corpus(data, unknown=0)
    elif case == "missing_class":
        create_corpus(data, counts=(10, 0, 10, 10))
    elif case == "too_small":
        create_corpus(data, counts=(2, 2, 2, 2))
    elif case == "existing_output":
        data = corpus
        output.write_bytes(b"original owner")
        expected_path = output
    elif case == "bad_suffix":
        data = corpus
        output = tmp_path / "model.bin"
        expected_path = output
    assert main(["--data-dir", str(data), "--output", str(output)]) != 0
    captured = capsys.readouterr()
    assert "Error:" in captured.err and "Traceback" not in captured.err
    assert captured.out == ""
    if expected_path is not None:
        assert str(expected_path) in captured.err
    if case == "existing_output":
        assert output.read_bytes() == b"original owner"
    else:
        assert not output.exists()


def test_cli_artifact_validation_failure_is_clear(corpus, tmp_path, trained, capsys, monkeypatch):
    from musicpower import train_gesture_ml as cli

    invalid = replace(trained, artifact=replace(trained.artifact, feature_dim=81))
    monkeypatch.setattr(cli, "train_gesture_ml", lambda root: invalid)
    output = tmp_path / "invalid.joblib"
    assert cli.main(["--data-dir", str(corpus), "--output", str(output)]) != 0
    captured = capsys.readouterr()
    assert "feature_dim" in captured.err and "Traceback" not in captured.err
    assert not output.exists()


def test_cli_main_none_uses_argv(corpus, tmp_path, monkeypatch, capsys):
    import sys
    from musicpower.train_gesture_ml import main

    output = tmp_path / "argv.joblib"
    monkeypatch.setattr(sys, "argv", ["train_gesture_ml", "--data-dir", str(corpus),
                                    "--output", str(output)])
    assert main() == 0
    assert output.is_file()
    assert str(output) in capsys.readouterr().out


def test_imports_have_no_training_loading_or_file_side_effects(tmp_path):
    import os
    import subprocess
    import sys

    script = """
import joblib
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
def forbidden(*args, **kwargs):
    raise AssertionError("import side effect")
MLPClassifier.fit = forbidden
StandardScaler.fit = forbidden
joblib.load = forbidden
joblib.dump = forbidden
import musicpower.train_gesture_ml
import musicpower.gesture_ml
print("IMPORT_OK")
"""
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    result = subprocess.run([sys.executable, "-c", script], cwd=tmp_path,
                            env=environment, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "IMPORT_OK"
    assert result.stderr == ""
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("alias", [False, True])
def test_duplicate_development_records_are_rejected(tmp_path, alias):
    path = save_record(tmp_path, GestureLabel.OPEN_PALM, 0, 0)
    duplicate = path
    if alias:
        duplicate = path.with_name("duplicate.json")
        duplicate.write_bytes(path.read_bytes())
    with pytest.raises(ValueError, match="duplicate") as error:
        load_development_samples([path, duplicate])
    assert str(duplicate) in str(error.value)


def test_float32_score_is_compared_without_rounding_threshold():
    probabilities = np.array([[0.65, 0.15, 0.10, 0.10]], dtype=np.float32)
    assert float(probabilities.max()) < 0.65
    np.testing.assert_array_equal(
        apply_unknown_threshold(probabilities, np.arange(4), 0.65), [4])


def test_float32_exact_representable_threshold_equality_is_known():
    probabilities = np.array([[0.65, 0.15, 0.10, 0.10]], dtype=np.float32)
    threshold = float(probabilities.max())
    np.testing.assert_array_equal(
        apply_unknown_threshold(probabilities, np.arange(4), threshold), [0])


def test_huge_integer_threshold_rejected_as_value_error():
    with pytest.raises(ValueError, match="threshold"):
        apply_unknown_threshold(np.array([[0.7, 0.1, 0.1, 0.1]]), np.arange(4), 10 ** 1000)
