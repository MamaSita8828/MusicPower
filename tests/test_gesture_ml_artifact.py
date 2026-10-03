"""Trusted-local artifact validation and real joblib publication contracts."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

from musicpower.gesture_ml import artifact as artifact_module
from musicpower.gesture_ml.artifact import (
    ARTIFACT_SCHEMA_VERSION, GestureMlArtifact, load_artifact,
    save_artifact, validate_artifact,
)


LABELS = ("OPEN_PALM", "FIST", "VICTORY", "INDEX_UP")


@pytest.fixture(scope="module")
def valid_artifact():
    x = np.zeros((12, 82), dtype=np.float64)
    y = np.tile(np.arange(4), 3)
    x[np.arange(12), y] = 3
    scaler = StandardScaler().fit(x)
    classifier = MLPClassifier(hidden_layer_sizes=(8,), solver="lbfgs",
                               random_state=42, max_iter=500).fit(scaler.transform(x), y)
    return GestureMlArtifact(
        artifact_schema_version=1, feature_schema_version=1, feature_dim=82,
        known_labels=LABELS, unknown_threshold=0.60, scaler=scaler,
        classifier=classifier, training_summary={"random_state": 42},
    )


def test_valid_fitted_artifact_and_frozen_wrapper(valid_artifact):
    assert ARTIFACT_SCHEMA_VERSION == 1
    assert validate_artifact(valid_artifact) is None
    with pytest.raises(FrozenInstanceError):
        valid_artifact.feature_dim = 81


@pytest.mark.parametrize("value", [None, {}, 1, "artifact"])
def test_wrong_wrapper_rejected(value):
    with pytest.raises(ValueError, match="artifact"):
        validate_artifact(value)


@pytest.mark.parametrize("field,value", [
    ("artifact_schema_version", 0), ("artifact_schema_version", 2),
    ("artifact_schema_version", True), ("artifact_schema_version", "1"),
    ("feature_schema_version", 0), ("feature_schema_version", 2),
    ("feature_schema_version", True), ("feature_schema_version", "1"),
    ("feature_dim", 81), ("feature_dim", 83), ("feature_dim", True),
    ("known_labels", ("FIST", "OPEN_PALM", "VICTORY", "INDEX_UP")),
    ("known_labels", LABELS + ("UNKNOWN",)), ("known_labels", list(LABELS)),
    ("known_labels", ()),
])
def test_incompatible_schema_or_label_order_rejected(valid_artifact, field, value):
    with pytest.raises(ValueError, match=field):
        validate_artifact(replace(valid_artifact, **{field: value}))


@pytest.mark.parametrize("threshold", [
    -0.01, 1.01, np.nan, np.inf, -np.inf, None, "0.6", True,
    pytest.param(10 ** 1000, id="huge_integer"),
])
def test_bad_threshold_rejected(valid_artifact, threshold):
    with pytest.raises(ValueError, match="threshold"):
        validate_artifact(replace(valid_artifact, unknown_threshold=threshold))


@pytest.mark.parametrize("threshold", [0.0, 1.0])
def test_threshold_endpoints_are_valid(valid_artifact, threshold):
    validate_artifact(replace(valid_artifact, unknown_threshold=threshold))


@pytest.mark.parametrize("field,value", [
    ("scaler", None), ("scaler", MLPClassifier()),
    ("classifier", None), ("classifier", StandardScaler()),
])
def test_wrong_estimator_type_rejected(valid_artifact, field, value):
    with pytest.raises(ValueError, match=field):
        validate_artifact(replace(valid_artifact, **{field: value}))


@pytest.mark.parametrize("field,value", [
    ("scaler", StandardScaler()), ("classifier", MLPClassifier()),
])
def test_unfitted_estimators_rejected(valid_artifact, field, value):
    with pytest.raises(ValueError, match="fitted"):
        validate_artifact(replace(valid_artifact, **{field: value}))


@pytest.mark.parametrize("classes", [
    [0, 1, 2], [0, 1, 2, 4], [1, 0, 2, 3], [0, 1, 2, 3, 4],
    ["FIST", "INDEX_UP", "OPEN_PALM", "VICTORY"], [0.0, 1.0, 2.0, 3.0],
])
def test_wrong_classifier_class_ids_rejected(valid_artifact, classes):
    classifier = deepcopy(valid_artifact.classifier)
    classifier.classes_ = np.array(classes)
    with pytest.raises(ValueError, match="classes"):
        validate_artifact(replace(valid_artifact, classifier=classifier))


@pytest.mark.parametrize("field", ["scaler", "classifier"])
def test_wrong_estimator_feature_dimension_rejected(valid_artifact, field):
    estimator = deepcopy(getattr(valid_artifact, field))
    estimator.n_features_in_ = 81
    with pytest.raises(ValueError, match="dimension"):
        validate_artifact(replace(valid_artifact, **{field: estimator}))


def test_wrong_weight_input_dimension_is_detected(valid_artifact):
    classifier = deepcopy(valid_artifact.classifier)
    classifier.coefs_[0] = classifier.coefs_[0][:-1]
    with pytest.raises(ValueError, match="dimension"):
        validate_artifact(replace(valid_artifact, classifier=classifier))


def test_save_returns_none_and_round_trip_validates(tmp_path, valid_artifact):
    path = tmp_path / "new" / "nested" / "model.joblib"
    scores = valid_artifact.classifier.predict_proba(
        valid_artifact.scaler.transform(np.zeros((1, 82))))
    assert save_artifact(valid_artifact, path) is None
    assert path.is_file()
    assert set(path.parent.iterdir()) == {path}
    loaded = load_artifact(path)
    assert loaded.artifact_schema_version == 1
    assert loaded.feature_schema_version == 1
    assert loaded.feature_dim == 82
    assert loaded.known_labels == LABELS
    assert loaded.unknown_threshold == 0.60
    assert loaded.training_summary == {"random_state": 42}
    assert validate_artifact(loaded) is None
    np.testing.assert_array_equal(
        loaded.classifier.predict_proba(loaded.scaler.transform(np.zeros((1, 82)))),
        scores,
    )


def test_invalid_artifact_rejected_before_directory_creation(tmp_path, valid_artifact):
    path = tmp_path / "new" / "model.joblib"
    with pytest.raises(ValueError):
        save_artifact(replace(valid_artifact, feature_dim=80), path)
    assert not path.parent.exists()


@pytest.mark.parametrize("name", ["model.pkl", "model", "model.JOBLIB"])
def test_invalid_save_suffix_before_writing(tmp_path, valid_artifact, name):
    path = tmp_path / "new" / name
    with pytest.raises(ValueError, match="joblib"):
        save_artifact(valid_artifact, path)
    assert not path.parent.exists()


def test_save_refuses_existing_file_without_overwrite(tmp_path, valid_artifact):
    path = tmp_path / "model.joblib"
    path.write_bytes(b"existing owner")
    with pytest.raises(FileExistsError, match="model.joblib"):
        save_artifact(valid_artifact, path)
    assert path.read_bytes() == b"existing owner"
    assert set(tmp_path.iterdir()) == {path}


def test_save_refuses_existing_directory(tmp_path, valid_artifact):
    path = tmp_path / "model.joblib"
    path.mkdir()
    with pytest.raises(FileExistsError):
        save_artifact(valid_artifact, path)
    assert path.is_dir() and not list(path.iterdir())


def test_serialization_failure_cleans_temp_and_leaves_no_final(tmp_path, valid_artifact, monkeypatch):
    path = tmp_path / "model.joblib"

    def fail_dump(value, stream):
        stream.write(b"partial serialization")
        raise RuntimeError("serialization injected")

    monkeypatch.setattr(artifact_module.joblib, "dump", fail_dump)
    with pytest.raises(ValueError, match="serialize") as error:
        save_artifact(valid_artifact, path)
    assert isinstance(error.value.__cause__, RuntimeError)
    assert not path.exists() and not list(tmp_path.iterdir())


def test_publication_failure_cleans_temp_and_leaves_no_final(tmp_path, valid_artifact, monkeypatch):
    path = tmp_path / "model.joblib"

    def fail_link(source, target):
        assert Path(source).parent == path.parent
        assert load_artifact_from_temp(source).known_labels == LABELS
        raise OSError("publication injected")

    def load_artifact_from_temp(source):
        loaded = joblib.load(source)
        validate_artifact(loaded)
        return loaded

    monkeypatch.setattr(artifact_module.os, "link", fail_link)
    with pytest.raises(OSError, match="publication injected"):
        save_artifact(valid_artifact, path)
    assert not path.exists() and not list(tmp_path.iterdir())


def test_late_publication_collision_preserves_new_owner(tmp_path, valid_artifact, monkeypatch):
    path = tmp_path / "model.joblib"
    real_link = artifact_module.os.link

    def raced_link(source, target):
        Path(target).write_bytes(b"concurrent owner")
        real_link(source, target)

    monkeypatch.setattr(artifact_module.os, "link", raced_link)
    with pytest.raises(FileExistsError):
        save_artifact(valid_artifact, path)
    assert path.read_bytes() == b"concurrent owner"
    assert set(tmp_path.iterdir()) == {path}


def test_cleanup_failure_does_not_mask_serialization_failure(tmp_path, valid_artifact, monkeypatch):
    path = tmp_path / "model.joblib"
    real_unlink = Path.unlink

    def fail_dump(value, stream):
        stream.write(b"partial")
        raise RuntimeError("original serialization error")

    def fail_temp_unlink(self, *args, **kwargs):
        if self.suffix == ".tmp":
            raise OSError("cleanup error")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(artifact_module.joblib, "dump", fail_dump)
    monkeypatch.setattr(Path, "unlink", fail_temp_unlink)
    with pytest.raises(ValueError) as error:
        save_artifact(valid_artifact, path)
    assert isinstance(error.value.__cause__, RuntimeError)
    assert "original serialization error" in str(error.value.__cause__)
    assert not path.exists()
    assert len(list(tmp_path.iterdir())) == 1


def test_missing_load_path_identified(tmp_path):
    path = tmp_path / "missing.joblib"
    with pytest.raises(FileNotFoundError) as error:
        load_artifact(path)
    assert str(path) in str(error.value)


def test_load_directory_rejected(tmp_path):
    path = tmp_path / "directory.joblib"
    path.mkdir()
    with pytest.raises(ValueError, match="regular"):
        load_artifact(path)


def test_load_suffix_rejected(tmp_path, valid_artifact):
    path = tmp_path / "model.pkl"
    joblib.dump(valid_artifact, path)
    with pytest.raises(ValueError, match="joblib"):
        load_artifact(path)


@pytest.mark.parametrize("value", [{"not": "an artifact"}, None, 42])
def test_wrong_loaded_object_rejected(tmp_path, value):
    path = tmp_path / "bad.joblib"
    joblib.dump(value, path)
    with pytest.raises(ValueError, match="artifact"):
        load_artifact(path)


def test_incompatible_loaded_model_rejected(tmp_path, valid_artifact):
    path = tmp_path / "wrong-schema.joblib"
    joblib.dump(replace(valid_artifact, feature_schema_version=2), path)
    with pytest.raises(ValueError, match="feature_schema"):
        load_artifact(path)


def test_corrupt_local_artifact_preserves_path_and_cause(tmp_path):
    path = tmp_path / "corrupt.joblib"
    path.write_bytes(b"not a serialized artifact")
    with pytest.raises(ValueError) as error:
        load_artifact(path)
    assert str(path) in str(error.value)
    assert error.value.__cause__ is not None
