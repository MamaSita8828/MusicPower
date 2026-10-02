"""Public contracts for MusicPower Gesture Engine."""

from musicpower.gesture.models import (
    FingerState,
    FingerStates,
    GestureLabel,
    GesturePrediction,
    GestureRecognizerConfig,
)
from musicpower.gesture.recognizer import recognize_gesture, unknown_prediction
from musicpower.gesture.evaluation import (
    EvaluationError,
    EvaluationReport,
    evaluate_directory,
    evaluate_samples,
)

__all__ = (
    "GestureLabel",
    "FingerState",
    "FingerStates",
    "GestureRecognizerConfig",
    "GesturePrediction",
    "recognize_gesture",
    "unknown_prediction",
    "EvaluationError",
    "EvaluationReport",
    "evaluate_samples",
    "evaluate_directory",
)
