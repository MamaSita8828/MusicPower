"""Frozen gesture contracts and strict validation, without tracking dependencies."""

from dataclasses import FrozenInstanceError, fields
from enum import Enum
from math import inf, nan, pi

import numpy as np
import pytest

from musicpower.gesture import (
    FingerState,
    FingerStates,
    GestureLabel,
    GesturePrediction,
    GestureRecognizerConfig,
)


def test_gesture_labels_are_the_exact_public_vocabulary() -> None:
    assert issubclass(GestureLabel, str)
    assert issubclass(GestureLabel, Enum)
    assert [(label.name, label.value) for label in GestureLabel] == [
        ("OPEN_PALM", "OPEN_PALM"),
        ("FIST", "FIST"),
        ("VICTORY", "VICTORY"),
        ("INDEX_UP", "INDEX_UP"),
        ("UNKNOWN", "UNKNOWN"),
    ]


def test_finger_states_are_the_exact_public_vocabulary() -> None:
    assert issubclass(FingerState, str)
    assert issubclass(FingerState, Enum)
    assert [(state.name, state.value) for state in FingerState] == [
        ("EXTENDED", "EXTENDED"),
        ("CURLED", "CURLED"),
        ("AMBIGUOUS", "AMBIGUOUS"),
    ]


def test_config_has_exact_frozen_defaults() -> None:
    config = GestureRecognizerConfig()
    assert config.extended_min_rad == 2.60
    assert config.curled_max_rad == 2.20
    assert config.min_segment_length == 1e-4


def test_valid_custom_config_preserves_supplied_values() -> None:
    config = GestureRecognizerConfig(extended_min_rad=2.8, curled_max_rad=1.9,
                                     min_segment_length=0.002)
    assert (config.extended_min_rad, config.curled_max_rad,
            config.min_segment_length) == (2.8, 1.9, 0.002)


@pytest.mark.parametrize("changes", [
    {"curled_max_rad": 0.0},
    {"curled_max_rad": -0.01},
    {"extended_min_rad": 0.0},
    {"extended_min_rad": -0.01},
    {"extended_min_rad": pi},
    {"extended_min_rad": pi + 0.01},
    {"curled_max_rad": 2.60},
    {"curled_max_rad": 2.61},
    {"curled_max_rad": 1.0, "extended_min_rad": 1.0},
    {"curled_max_rad": 1.1, "extended_min_rad": 1.0},
    {"min_segment_length": 0.0},
    {"min_segment_length": -1e-4},
])
def test_config_rejects_finite_values_outside_open_bounds(changes) -> None:
    with pytest.raises(ValueError):
        GestureRecognizerConfig(**changes)


@pytest.mark.parametrize("field", [
    "curled_max_rad", "extended_min_rad", "min_segment_length",
])
@pytest.mark.parametrize("value", [nan, inf, -inf])
def test_config_rejects_every_nonfinite_field(field: str, value: float) -> None:
    with pytest.raises(ValueError):
        GestureRecognizerConfig(**{field: value})


def ambiguous_fingers() -> FingerStates:
    return FingerStates(FingerState.AMBIGUOUS, FingerState.AMBIGUOUS,
                        FingerState.AMBIGUOUS, FingerState.AMBIGUOUS)


@pytest.mark.parametrize("score", [-1e-12, 1.0 + 1e-12, nan, inf, -inf])
def test_prediction_rejects_invalid_score(score: float) -> None:
    with pytest.raises(ValueError):
        GesturePrediction(GestureLabel.UNKNOWN, score, ambiguous_fingers())


@pytest.mark.parametrize("score", [None, "0.5", complex(0.5, 0.0)])
def test_prediction_requires_a_real_numeric_score(score) -> None:
    with pytest.raises(ValueError):
        GesturePrediction(GestureLabel.UNKNOWN, score, ambiguous_fingers())


@pytest.mark.parametrize("score", [0.0, 0.5, 1.0, np.float32(0.75)])
def test_prediction_accepts_finite_score_in_closed_interval(score: float) -> None:
    prediction = GesturePrediction(GestureLabel.OPEN_PALM, score,
                                   ambiguous_fingers())
    assert prediction.score == score


@pytest.mark.parametrize("model,expected_fields", [
    (FingerStates, ("index", "middle", "ring", "pinky")),
    (GestureRecognizerConfig,
     ("extended_min_rad", "curled_max_rad", "min_segment_length")),
    (GesturePrediction, ("label", "score", "fingers")),
])
def test_dataclass_layout_is_exact(model, expected_fields) -> None:
    assert tuple(field.name for field in fields(model)) == expected_fields
    assert model.__dataclass_params__.frozen


@pytest.mark.parametrize("instance,field,value", [
    (ambiguous_fingers, "index", FingerState.EXTENDED),
    (GestureRecognizerConfig, "curled_max_rad", 1.0),
    (lambda: GesturePrediction(GestureLabel.UNKNOWN, 0.0, ambiguous_fingers()),
     "score", 0.5),
])
def test_contract_fields_cannot_be_reassigned(instance, field, value) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(instance(), field, value)
