"""ML decisions with real fitted estimators and frozen rules diagnostics."""

from dataclasses import fields, replace

import numpy as np
import pytest
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

from musicpower.gesture.models import GestureLabel
from musicpower.gesture.recognizer import recognize_gesture
from musicpower.gesture_ml import recognizer as recognizer_module
from musicpower.gesture_ml.artifact import GestureMlArtifact, validate_artifact
from musicpower.gesture_ml.recognizer import recognize_gesture_ml
from test_gesture_ml_training import pose_features


@pytest.fixture(scope="module")
def fitted_artifact():
    x = np.zeros((12, 82))
    y = np.tile(np.arange(4), 3)
    x[np.arange(12), y] = 3
    scaler = StandardScaler().fit(x)
    classifier = MLPClassifier(hidden_layer_sizes=(8,), solver="lbfgs",
                               max_iter=500, random_state=42).fit(scaler.transform(x), y)
    artifact = GestureMlArtifact(
        1, 1, 82, ("OPEN_PALM", "FIST", "VICTORY", "INDEX_UP"),
        0.60, scaler, classifier, {},
    )
    validate_artifact(artifact)
    return artifact


def set_scores(monkeypatch, artifact, scores):
    monkeypatch.setattr(artifact.classifier, "predict_proba",
                        lambda row: np.array([scores], dtype=np.float64))


@pytest.mark.parametrize("column,label", [
    (0, GestureLabel.OPEN_PALM), (1, GestureLabel.FIST),
    (2, GestureLabel.VICTORY), (3, GestureLabel.INDEX_UP),
])
def test_explicit_known_class_columns(fitted_artifact, monkeypatch, column, label):
    scores = [0.03] * 4
    scores[column] = 0.91
    set_scores(monkeypatch, fitted_artifact, scores)
    prediction = recognize_gesture_ml(pose_features(4), fitted_artifact)
    assert prediction.label is label
    assert prediction.score == 0.91


@pytest.mark.parametrize("score,label", [
    (0.59, GestureLabel.UNKNOWN), (0.60, GestureLabel.FIST),
    (0.61, GestureLabel.FIST),
])
def test_unknown_threshold_strict_boundary(fitted_artifact, monkeypatch, score, label):
    set_scores(monkeypatch, fitted_artifact, [(1 - score) / 3, score,
                                             (1 - score) / 3, (1 - score) / 3])
    prediction = recognize_gesture_ml(pose_features(0), fitted_artifact)
    assert prediction.label is label
    assert prediction.score == score


def test_exact_82d_input_and_one_scaler_and_classifier_call(fitted_artifact, monkeypatch):
    features = pose_features(2, 3)
    observed = {"transform": [], "predict": []}
    real_transform = fitted_artifact.scaler.transform

    def transform_spy(row):
        observed["transform"].append(row.copy())
        return real_transform(row)

    def predict_spy(row):
        observed["predict"].append(row.copy())
        return np.array([[0.05, 0.80, 0.10, 0.05]])

    monkeypatch.setattr(fitted_artifact.scaler, "transform", transform_spy)
    monkeypatch.setattr(fitted_artifact.classifier, "predict_proba", predict_spy)
    prediction = recognize_gesture_ml(features, fitted_artifact)
    assert prediction.label is GestureLabel.FIST and prediction.score == 0.80
    assert len(observed["transform"]) == len(observed["predict"]) == 1
    raw = observed["transform"][0]
    assert raw.shape == (1, 82) and raw.dtype == np.float32
    np.testing.assert_array_equal(raw[0, :63], features.normalized_landmarks.reshape(-1))
    np.testing.assert_array_equal(raw[0, 63:73], features.joint_angles_rad)
    np.testing.assert_array_equal(raw[0, 73:82], features.finger_distances)
    np.testing.assert_array_equal(observed["predict"][0], real_transform(raw))


@pytest.mark.parametrize("feature_class", [0, 1, 2, 3, 4])
def test_fingers_from_rules_and_rules_label_cannot_override_ml(
    fitted_artifact, monkeypatch, feature_class,
):
    features = pose_features(feature_class)
    rules = recognize_gesture(features)
    # Select a different known label whenever the rules are known.
    column = 1 if rules.label is GestureLabel.OPEN_PALM else 0
    scores = [0.05] * 4
    scores[column] = 0.85
    set_scores(monkeypatch, fitted_artifact, scores)
    observed = []
    original_rules = recognizer_module.recognize_gesture

    def rules_spy(actual):
        observed.append(actual)
        return original_rules(actual)

    monkeypatch.setattr(recognizer_module, "recognize_gesture", rules_spy)
    prediction = recognize_gesture_ml(features, fitted_artifact)
    assert prediction.label is (GestureLabel.FIST if column == 1 else GestureLabel.OPEN_PALM)
    assert prediction.label is not rules.label
    assert prediction.score == 0.85
    assert prediction.fingers == rules.fingers
    assert len(observed) == 1 and observed[0] is features


def test_input_features_unchanged(fitted_artifact, monkeypatch):
    features = pose_features(3)
    snapshot = {field.name: getattr(features, field.name).copy()
                for field in fields(features) if isinstance(getattr(features, field.name), np.ndarray)}
    set_scores(monkeypatch, fitted_artifact, [0.7, 0.1, 0.1, 0.1])
    recognize_gesture_ml(features, fitted_artifact)
    for name, expected in snapshot.items():
        np.testing.assert_array_equal(getattr(features, name), expected)


def test_invalid_artifact_rejected_before_extraction(fitted_artifact, monkeypatch):
    def forbidden_extract(features):
        pytest.fail("invalid artifact must fail before feature extraction")

    monkeypatch.setattr(recognizer_module, "extract_ml_vector", forbidden_extract)
    with pytest.raises(ValueError, match="feature_dim"):
        recognize_gesture_ml(pose_features(), replace(fitted_artifact, feature_dim=81))


@pytest.mark.parametrize("scores", [
    [np.nan, 0.1, 0.2, 0.3], [1.1, 0, 0, 0], [-0.1, 0.4, 0.4, 0.3],
])
def test_invalid_model_probability_output_rejected(fitted_artifact, monkeypatch, scores):
    set_scores(monkeypatch, fitted_artifact, scores)
    with pytest.raises(ValueError, match="probabilit"):
        recognize_gesture_ml(pose_features(), fitted_artifact)


def test_repeated_real_prediction_is_deterministic(fitted_artifact):
    features = pose_features(0)
    first = recognize_gesture_ml(features, fitted_artifact)
    second = recognize_gesture_ml(features, fitted_artifact)
    assert first == second
    assert 0 <= first.score <= 1
    assert first.fingers == recognize_gesture(features).fingers


def test_package_preserves_a_and_exposes_c_public_api():
    import musicpower.gesture_ml as package

    expected = (
        "DATASET_SCHEMA_VERSION", "FEATURE_SCHEMA_VERSION", "FEATURE_DIM",
        "KNOWN_LABELS", "extract_ml_vector", "save_dataset_sample", "load_dataset_sample",
        "discover_dataset", "ARTIFACT_SCHEMA_VERSION", "UNKNOWN_THRESHOLD_CANDIDATES",
        "GestureMlArtifact", "GestureMlTrainingResult", "validate_artifact",
        "save_artifact", "load_artifact", "train_gesture_ml", "recognize_gesture_ml",
    )
    for name in expected:
        assert name in package.__all__
        assert getattr(package, name) is not None


def test_float32_score_below_float_threshold_is_unknown(fitted_artifact, monkeypatch):
    artifact = replace(fitted_artifact, unknown_threshold=0.65)
    probabilities = np.array([[0.65, 0.15, 0.10, 0.10]], dtype=np.float32)
    monkeypatch.setattr(artifact.classifier, "predict_proba", lambda row: probabilities.copy())
    result = recognize_gesture_ml(pose_features(), artifact)
    assert result.score == float(probabilities.max())
    assert result.score < artifact.unknown_threshold
    assert result.label is GestureLabel.UNKNOWN
