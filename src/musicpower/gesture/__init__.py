"""Public contracts for MusicPower Gesture Engine."""

from musicpower.gesture.models import (
    FingerState,
    FingerStates,
    GestureEvent,
    GestureEventType,
    GestureLabel,
    GesturePrediction,
    GestureRecognizerConfig,
    GestureStabilizerConfig,
    GestureUpdate,
)
from musicpower.gesture.recognizer import recognize_gesture, unknown_prediction
from musicpower.gesture.stabilizer import GestureStabilizer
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
    "GestureStabilizerConfig",
    "GestureEventType",
    "GestureEvent",
    "GestureUpdate",
    "GestureStabilizer",
    "EvaluationError",
    "EvaluationReport",
    "evaluate_samples",
    "evaluate_directory",
)
