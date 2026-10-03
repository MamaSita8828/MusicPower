"""Static ML decisions with diagnostic fingers from the frozen rules."""

import numpy as np

from musicpower.gesture.models import GestureLabel, GesturePrediction
from musicpower.gesture.recognizer import recognize_gesture
from musicpower.vision.models import HandFeatures
from .artifact import GestureMlArtifact, validate_artifact
from .features import extract_ml_vector
from .models import KNOWN_LABELS
from .training import UNKNOWN_EVAL_ID, apply_unknown_threshold


def recognize_gesture_ml(
    features: HandFeatures, artifact: GestureMlArtifact,
) -> GesturePrediction:
    """Return the maximum MLP score; it is not a calibrated probability."""
    validate_artifact(artifact)
    vector = extract_ml_vector(features).reshape(1, -1)
    probabilities = np.asarray(artifact.classifier.predict_proba(artifact.scaler.transform(vector)))
    if probabilities.shape != (1, 4):
        raise ValueError("model probabilities must have shape (1, 4)")
    predicted = int(apply_unknown_threshold(
        probabilities, artifact.classifier.classes_, artifact.unknown_threshold,
    )[0])
    label = GestureLabel.UNKNOWN if predicted == UNKNOWN_EVAL_ID else KNOWN_LABELS[predicted]
    best_score = float(np.max(probabilities[0]))
    rules_prediction = recognize_gesture(features)
    return GesturePrediction(label=label, score=best_score, fingers=rules_prediction.fingers)
