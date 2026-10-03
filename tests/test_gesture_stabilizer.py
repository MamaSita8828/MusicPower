"""Temporal contracts driven only by synthetic predictions and timestamps."""

from dataclasses import FrozenInstanceError, fields
from math import inf, nan, nextafter

import pytest

from musicpower.gesture.stabilizer import GestureStabilizer
from musicpower.gesture import (
    FingerState,
    FingerStates,
    GestureEvent,
    GestureEventType,
    GestureLabel,
    GesturePrediction,
    GestureStabilizerConfig,
    GestureUpdate,
)


KNOWN_LABELS = (GestureLabel.OPEN_PALM, GestureLabel.FIST,
                GestureLabel.VICTORY, GestureLabel.INDEX_UP)
INVALID_REAL_VALUES = (nan, inf, -inf, None, "0.12", complex(0.12, 0.0), [])


def prediction(label=GestureLabel.FIST, score=1.0) -> GesturePrediction:
    # The stabilizer consumes label/score only, independent of finger geometry.
    fingers = FingerStates(*(FingerState.AMBIGUOUS,) * 4)
    return GesturePrediction(label=label, score=score, fingers=fingers)


def activate(stabilizer, label=GestureLabel.FIST) -> None:
    assert stabilizer.update(prediction(label), 0.0).event is None
    entered = stabilizer.update(prediction(label), 0.12)
    assert entered.stable_label == label
    assert entered.event.type == GestureEventType.ENTER


def test_config_has_exact_defaults() -> None:
    config = GestureStabilizerConfig()
    assert (config.activation_dwell_s, config.release_dwell_s,
            config.min_known_score) == (0.12, 0.18, 0.50)


def test_valid_custom_config_preserves_values() -> None:
    config = GestureStabilizerConfig(0.75, 0.25, 0.8)
    assert (config.activation_dwell_s, config.release_dwell_s,
            config.min_known_score) == (0.75, 0.25, 0.8)


def test_zero_dwells_are_valid() -> None:
    config = GestureStabilizerConfig(0.0, 0.0)
    assert config.activation_dwell_s == config.release_dwell_s == 0.0


@pytest.mark.parametrize("field", ["activation_dwell_s", "release_dwell_s"])
@pytest.mark.parametrize("value", [-1.0, -1e-12])
def test_config_rejects_negative_dwell(field, value) -> None:
    with pytest.raises(ValueError):
        GestureStabilizerConfig(**{field: value})


@pytest.mark.parametrize("field", ["activation_dwell_s", "release_dwell_s",
                                   "min_known_score"])
@pytest.mark.parametrize("value", INVALID_REAL_VALUES)
def test_config_rejects_nonfinite_and_nonreal_values(field, value) -> None:
    with pytest.raises(ValueError):
        GestureStabilizerConfig(**{field: value})


@pytest.mark.parametrize("score", [0.0, 1.0])
def test_config_accepts_score_endpoints(score) -> None:
    assert GestureStabilizerConfig(min_known_score=score).min_known_score == score


@pytest.mark.parametrize("score", [-1e-12, 1.0 + 1e-12])
def test_config_rejects_score_outside_closed_interval(score) -> None:
    with pytest.raises(ValueError):
        GestureStabilizerConfig(min_known_score=score)


def test_event_type_values_are_exact() -> None:
    assert issubclass(GestureEventType, str)
    assert [(event.name, event.value) for event in GestureEventType] == [
        ("ENTER", "ENTER"), ("CHANGE", "CHANGE"), ("EXIT", "EXIT"),
    ]


@pytest.mark.parametrize("model,layout", [
    (GestureStabilizerConfig, ("activation_dwell_s", "release_dwell_s", "min_known_score")),
    (GestureEvent, ("type", "timestamp_s", "previous", "current")),
    (GestureUpdate, ("timestamp_s", "raw", "stable_label", "event")),
])
def test_new_contract_layouts_are_frozen(model, layout) -> None:
    assert tuple(field.name for field in fields(model)) == layout
    assert model.__dataclass_params__.frozen


@pytest.mark.parametrize("factory,field,value", [
    (GestureStabilizerConfig, "activation_dwell_s", 0.0),
    (lambda: GestureEvent(GestureEventType.ENTER, 0.0, GestureLabel.UNKNOWN,
                          GestureLabel.FIST), "timestamp_s", 1.0),
    (lambda: GestureUpdate(0.0, prediction(), GestureLabel.UNKNOWN, None),
     "stable_label", GestureLabel.FIST),
])
def test_new_contract_fields_cannot_be_reassigned(factory, field, value) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(factory(), field, value)


@pytest.mark.parametrize("timestamp", [-123.0, 0.0, 12.5])
def test_event_and_update_accept_finite_timestamps(timestamp) -> None:
    raw = prediction()
    event = GestureEvent(GestureEventType.ENTER, timestamp, GestureLabel.UNKNOWN,
                         GestureLabel.FIST)
    update = GestureUpdate(timestamp, raw, GestureLabel.FIST, event)
    assert update.timestamp_s == event.timestamp_s == timestamp
    assert update.raw is raw
    assert update.event is event


@pytest.mark.parametrize("timestamp", INVALID_REAL_VALUES)
@pytest.mark.parametrize("kind", ["event", "update"])
def test_event_and_update_reject_invalid_timestamp(timestamp, kind) -> None:
    with pytest.raises(ValueError):
        if kind == "event":
            GestureEvent(GestureEventType.ENTER, timestamp, GestureLabel.UNKNOWN,
                         GestureLabel.FIST)
        else:
            GestureUpdate(timestamp, prediction(), GestureLabel.UNKNOWN, None)


@pytest.mark.parametrize("label", KNOWN_LABELS)
@pytest.mark.parametrize("transition_time", [0.12, 0.2])
def test_enter_occurs_only_at_or_after_activation_boundary(label, transition_time) -> None:
    stabilizer = GestureStabilizer()
    raw = prediction(label)
    first = stabilizer.update(raw, 0.0)
    assert first.stable_label == GestureLabel.UNKNOWN
    assert first.event is None
    before = stabilizer.update(raw, nextafter(0.12, -inf))
    assert before.stable_label == GestureLabel.UNKNOWN
    assert before.event is None
    entered = stabilizer.update(raw, transition_time)
    assert entered.stable_label == label
    assert entered.event == GestureEvent(GestureEventType.ENTER, transition_time,
                                         GestureLabel.UNKNOWN, label)
    assert entered.timestamp_s == transition_time
    assert entered.raw is raw
    maintained = stabilizer.update(raw, transition_time + 0.01)
    assert maintained.stable_label == label
    assert maintained.event is None


@pytest.mark.parametrize("timestamp", [-100.0, 1234.5, 1e20, 1e308])
def test_first_arbitrary_finite_timestamp_does_not_skip_positive_dwell(timestamp) -> None:
    first = GestureStabilizer().update(prediction(), timestamp)
    assert first.timestamp_s == timestamp
    assert first.stable_label == GestureLabel.UNKNOWN
    assert first.event is None


def test_dwell_uses_elapsed_time_not_observation_count() -> None:
    sparse = GestureStabilizer()
    assert sparse.update(prediction(), 0.0).event is None
    assert sparse.update(prediction(), 10.0).event.type == GestureEventType.ENTER
    dense = GestureStabilizer()
    for timestamp in (0.0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08, 0.09, 0.11):
        update = dense.update(prediction(), timestamp)
        assert update.stable_label == GestureLabel.UNKNOWN
        assert update.event is None


@pytest.mark.parametrize("old,new", [
    (GestureLabel.FIST, GestureLabel.VICTORY),
    (GestureLabel.VICTORY, GestureLabel.INDEX_UP),
    (GestureLabel.INDEX_UP, GestureLabel.OPEN_PALM),
    (GestureLabel.OPEN_PALM, GestureLabel.FIST),
])
def test_change_has_inclusive_boundary_and_exact_previous_current(old, new) -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer, old)
    first = stabilizer.update(prediction(new), 1.0)
    assert first.stable_label == old and first.event is None
    before = stabilizer.update(prediction(new), nextafter(1.12, -inf))
    assert before.stable_label == old and before.event is None
    changed = stabilizer.update(prediction(new), 1.12)
    assert changed.stable_label == new
    assert changed.event == GestureEvent(GestureEventType.CHANGE, 1.12, old, new)
    assert stabilizer.update(prediction(new), 2.0).event is None


@pytest.mark.parametrize("transition_time", [1.18, 1.3])
def test_exit_has_inclusive_boundary_and_exact_previous_current(transition_time) -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    unknown = prediction(GestureLabel.UNKNOWN, 0.0)
    first = stabilizer.update(unknown, 1.0)
    assert first.stable_label == GestureLabel.FIST and first.event is None
    before = stabilizer.update(unknown, nextafter(1.18, -inf))
    assert before.stable_label == GestureLabel.FIST and before.event is None
    exited = stabilizer.update(unknown, transition_time)
    assert exited.stable_label == GestureLabel.UNKNOWN
    assert exited.event == GestureEvent(GestureEventType.EXIT, transition_time,
                                        GestureLabel.FIST, GestureLabel.UNKNOWN)
    assert stabilizer.update(unknown, 2.0).event is None


def test_transient_unknown_is_cancelled_when_stable_gesture_returns() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    unknown = prediction(GestureLabel.UNKNOWN, 0.0)
    for raw, timestamp in ((unknown, 1.0), (prediction(), 1.17), (unknown, 2.0),
                           (unknown, nextafter(2.18, -inf))):
        update = stabilizer.update(raw, timestamp)
        assert update.stable_label == GestureLabel.FIST
        assert update.event is None
    assert stabilizer.update(unknown, 2.18).event.type == GestureEventType.EXIT


def test_returning_stable_gesture_also_cancels_pending_known_change() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    for raw, timestamp in ((prediction(GestureLabel.VICTORY), 1.0),
                           (prediction(), 1.1),
                           (prediction(GestureLabel.VICTORY), 2.0),
                           (prediction(GestureLabel.VICTORY), 2.11)):
        update = stabilizer.update(raw, timestamp)
        assert update.stable_label == GestureLabel.FIST and update.event is None
    assert stabilizer.update(prediction(GestureLabel.VICTORY), 2.12).event.type == GestureEventType.CHANGE


def test_competing_enter_candidate_starts_its_own_dwell() -> None:
    stabilizer = GestureStabilizer()
    observations = ((GestureLabel.OPEN_PALM, 0.0), (GestureLabel.OPEN_PALM, 0.08),
                    (GestureLabel.VICTORY, 0.10), (GestureLabel.VICTORY, 0.21))
    for label, timestamp in observations:
        update = stabilizer.update(prediction(label), timestamp)
        assert update.stable_label == GestureLabel.UNKNOWN and update.event is None
    entered = stabilizer.update(prediction(GestureLabel.VICTORY), 0.22)
    assert entered.event == GestureEvent(GestureEventType.ENTER, 0.22,
                                         GestureLabel.UNKNOWN, GestureLabel.VICTORY)


def test_competing_change_candidate_cannot_inherit_dwell() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    for label, timestamp in ((GestureLabel.OPEN_PALM, 1.0), (GestureLabel.OPEN_PALM, 1.08),
                             (GestureLabel.VICTORY, 1.10), (GestureLabel.VICTORY, 1.21)):
        update = stabilizer.update(prediction(label), timestamp)
        assert update.stable_label == GestureLabel.FIST and update.event is None
    changed = stabilizer.update(prediction(GestureLabel.VICTORY), 1.10 + 0.12)
    assert changed.event.type == GestureEventType.CHANGE
    assert changed.event.previous == GestureLabel.FIST


def test_known_candidate_interrupted_by_unknown_starts_new_release_dwell() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    assert stabilizer.update(prediction(GestureLabel.VICTORY), 1.0).event is None
    unknown = prediction(GestureLabel.UNKNOWN, 0.0)
    assert stabilizer.update(unknown, 1.1).event is None
    assert stabilizer.update(unknown, nextafter(1.28, -inf)).event is None
    assert stabilizer.update(unknown, 1.28).event.type == GestureEventType.EXIT


def test_unknown_candidate_interrupted_by_known_starts_new_activation_dwell() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    assert stabilizer.update(prediction(GestureLabel.UNKNOWN, 0.0), 1.0).event is None
    victory = prediction(GestureLabel.VICTORY)
    assert stabilizer.update(victory, 1.17).event is None
    assert stabilizer.update(victory, nextafter(1.29, -inf)).event is None
    changed = stabilizer.update(victory, 1.29)
    assert changed.event == GestureEvent(GestureEventType.CHANGE, 1.29,
                                         GestureLabel.FIST, GestureLabel.VICTORY)


def test_unknown_interrupts_enter_candidate_even_without_stable_gesture() -> None:
    stabilizer = GestureStabilizer()
    assert stabilizer.update(prediction(), 0.0).event is None
    assert stabilizer.update(prediction(GestureLabel.UNKNOWN, 0.0), 0.1).event is None
    assert stabilizer.update(prediction(), 0.2).event is None
    assert stabilizer.update(prediction(), 0.31).event is None
    assert stabilizer.update(prediction(), 0.32).event.type == GestureEventType.ENTER


@pytest.mark.parametrize("low_label", [GestureLabel.FIST, GestureLabel.OPEN_PALM])
def test_low_score_known_is_effective_unknown_but_raw_is_preserved(low_label) -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    raw = prediction(low_label, nextafter(0.5, -inf))
    first = stabilizer.update(raw, 1.0)
    assert first.raw is raw
    assert first.raw.label == low_label and first.raw.score == raw.score
    assert first.stable_label == GestureLabel.FIST and first.event is None
    exited = stabilizer.update(raw, 1.18)
    assert exited.raw is raw
    assert exited.event.type == GestureEventType.EXIT
    assert exited.stable_label == GestureLabel.UNKNOWN


def test_different_low_score_raw_labels_share_one_effective_unknown_candidate() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    assert stabilizer.update(prediction(GestureLabel.OPEN_PALM, 0.4), 1.0).event is None
    exited = stabilizer.update(prediction(GestureLabel.VICTORY, 0.3), 1.18)
    assert exited.event.type == GestureEventType.EXIT


@pytest.mark.parametrize("threshold,score,eligible", [
    (0.0, 0.0, True), (1.0, 1.0, True), (1.0, nextafter(1.0, -inf), False),
    (0.5, 0.5, True), (0.5, nextafter(0.5, -inf), False),
    (0.75, 0.75, True), (0.75, 0.74, False),
])
def test_score_threshold_equality_is_inclusive(threshold, score, eligible) -> None:
    stabilizer = GestureStabilizer(GestureStabilizerConfig(0.0, 0.0, threshold))
    raw = prediction(GestureLabel.INDEX_UP, score)
    update = stabilizer.update(raw, 0.0)
    assert update.raw is raw
    assert update.stable_label == (GestureLabel.INDEX_UP if eligible else GestureLabel.UNKNOWN)
    assert (update.event is not None) == eligible


def test_unknown_label_remains_unknown_even_with_high_score_and_zero_threshold() -> None:
    stabilizer = GestureStabilizer(GestureStabilizerConfig(0.0, 0.0, 0.0))
    unknown = prediction(GestureLabel.UNKNOWN, 1.0)
    assert stabilizer.update(unknown, 0.0).event is None
    assert stabilizer.update(prediction(), 1.0).event.type == GestureEventType.ENTER
    exited = stabilizer.update(unknown, 2.0)
    assert exited.raw is unknown
    assert exited.event.type == GestureEventType.EXIT


def test_zero_dwells_allow_exactly_one_immediate_event_per_update() -> None:
    stabilizer = GestureStabilizer(GestureStabilizerConfig(0.0, 0.0))
    expected = (
        (GestureLabel.FIST, GestureEventType.ENTER, GestureLabel.UNKNOWN),
        (GestureLabel.VICTORY, GestureEventType.CHANGE, GestureLabel.FIST),
        (GestureLabel.UNKNOWN, GestureEventType.EXIT, GestureLabel.VICTORY),
    )
    for timestamp, (label, event_type, previous) in enumerate(expected):
        update = stabilizer.update(prediction(label), float(timestamp))
        assert isinstance(update.event, GestureEvent)
        assert update.event == GestureEvent(event_type, float(timestamp), previous, label)
        assert update.stable_label == label


def test_custom_dwells_are_used_for_activation_and_release() -> None:
    stabilizer = GestureStabilizer(GestureStabilizerConfig(0.75, 0.25))
    assert stabilizer.update(prediction(), 0.0).event is None
    assert stabilizer.update(prediction(), 0.74).event is None
    assert stabilizer.update(prediction(), 0.75).event.type == GestureEventType.ENTER
    unknown = prediction(GestureLabel.UNKNOWN, 0.0)
    assert stabilizer.update(unknown, 1.0).event is None
    assert stabilizer.update(unknown, 1.24).event is None
    assert stabilizer.update(unknown, 1.25).event.type == GestureEventType.EXIT


@pytest.mark.parametrize("timestamp", (-0.1, *INVALID_REAL_VALUES))
def test_invalid_update_cannot_advance_or_interrupt_pending_enter(timestamp) -> None:
    stabilizer = GestureStabilizer()
    assert stabilizer.update(prediction(), 0.0).event is None
    with pytest.raises(ValueError):
        stabilizer.update(prediction(GestureLabel.VICTORY), timestamp)
    entered = stabilizer.update(prediction(), 0.12)
    assert entered.event == GestureEvent(GestureEventType.ENTER, 0.12,
                                         GestureLabel.UNKNOWN, GestureLabel.FIST)


@pytest.mark.parametrize("timestamp", (0.99, *INVALID_REAL_VALUES))
def test_invalid_update_cannot_clear_pending_exit(timestamp) -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    unknown = prediction(GestureLabel.UNKNOWN, 0.0)
    assert stabilizer.update(unknown, 1.0).event is None
    with pytest.raises(ValueError):
        stabilizer.update(prediction(), timestamp)
    exited = stabilizer.update(unknown, 1.18)
    assert exited.event == GestureEvent(GestureEventType.EXIT, 1.18,
                                        GestureLabel.FIST, GestureLabel.UNKNOWN)


@pytest.mark.parametrize("timestamp", INVALID_REAL_VALUES)
def test_invalid_first_timestamp_does_not_establish_history(timestamp) -> None:
    stabilizer = GestureStabilizer(GestureStabilizerConfig(0.0, 0.0))
    with pytest.raises(ValueError):
        stabilizer.update(prediction(), timestamp)
    assert stabilizer.update(prediction(), -100.0).event.type == GestureEventType.ENTER


@pytest.mark.parametrize("timestamp", [10.0, 1e20, 1e308])
def test_equal_timestamp_is_accepted_without_skipping_positive_dwell(timestamp) -> None:
    stabilizer = GestureStabilizer()
    raw = prediction()
    for _ in range(2):
        update = stabilizer.update(raw, timestamp)
        assert update.timestamp_s == timestamp
        assert update.raw is raw
        assert update.stable_label == GestureLabel.UNKNOWN
        assert update.event is None


def test_duplicate_timestamp_does_not_advance_activation_dwell() -> None:
    stabilizer = GestureStabilizer()
    raw = prediction(GestureLabel.OPEN_PALM)
    for timestamp in (1.0, 1.0, 1.05, 1.119):
        update = stabilizer.update(raw, timestamp)
        assert update.timestamp_s == timestamp
        assert update.stable_label == GestureLabel.UNKNOWN
        assert update.event is None
    entered = stabilizer.update(raw, 1.12)
    assert entered.event == GestureEvent(
        GestureEventType.ENTER, 1.12, GestureLabel.UNKNOWN, GestureLabel.OPEN_PALM,
    )
    assert entered.stable_label == GestureLabel.OPEN_PALM
    assert stabilizer.update(raw, 1.12).event is None


def test_duplicate_timestamp_does_not_advance_release_dwell() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    raw = prediction(GestureLabel.UNKNOWN, 0.0)
    for timestamp in (2.0, 2.0, 2.1, 2.179):
        update = stabilizer.update(raw, timestamp)
        assert update.timestamp_s == timestamp
        assert update.stable_label == GestureLabel.FIST
        assert update.event is None
    exited = stabilizer.update(raw, 2.18)
    assert exited.event == GestureEvent(
        GestureEventType.EXIT, 2.18, GestureLabel.FIST, GestureLabel.UNKNOWN,
    )
    assert exited.stable_label == GestureLabel.UNKNOWN
    assert stabilizer.update(raw, 2.18).event is None


def test_duplicate_timestamp_does_not_advance_change_dwell() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    raw = prediction(GestureLabel.VICTORY)
    for timestamp in (3.0, 3.0, 3.119):
        update = stabilizer.update(raw, timestamp)
        assert update.timestamp_s == timestamp
        assert update.stable_label == GestureLabel.FIST
        assert update.event is None
    changed = stabilizer.update(raw, 3.12)
    assert changed.event == GestureEvent(
        GestureEventType.CHANGE, 3.12, GestureLabel.FIST, GestureLabel.VICTORY,
    )
    assert changed.stable_label == GestureLabel.VICTORY
    assert stabilizer.update(raw, 3.12).event is None


@pytest.mark.parametrize("timestamp", [1e20, 1e308])
@pytest.mark.parametrize("label", [GestureLabel.VICTORY, GestureLabel.UNKNOWN])
def test_equal_large_timestamp_does_not_skip_pending_change_or_exit(timestamp, label) -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    raw = prediction(label)
    for _ in range(2):
        update = stabilizer.update(raw, timestamp)
        assert update.timestamp_s == timestamp
        assert update.stable_label == GestureLabel.FIST
        assert update.event is None


@pytest.mark.parametrize("stable,candidate,event_type,before,boundary", [
    (GestureLabel.UNKNOWN, GestureLabel.FIST, GestureEventType.ENTER, 1.119, 1.12),
    (GestureLabel.FIST, GestureLabel.VICTORY, GestureEventType.CHANGE, 1.119, 1.12),
    (GestureLabel.FIST, GestureLabel.UNKNOWN, GestureEventType.EXIT, 1.179, 1.18),
])
def test_decreasing_timestamp_preserves_history_stable_candidate_and_start(
    stable, candidate, event_type, before, boundary,
) -> None:
    stabilizer = GestureStabilizer()
    if stable != GestureLabel.UNKNOWN:
        activate(stabilizer, stable)
    raw = prediction(candidate)
    assert stabilizer.update(raw, 1.0).event is None
    assert stabilizer.update(raw, 1.05).event is None
    with pytest.raises(ValueError, match="timestamp_s"):
        stabilizer.update(prediction(GestureLabel.OPEN_PALM), 1.04)
    # A failed call cannot move history backward and make 1.049 valid.
    with pytest.raises(ValueError, match="timestamp_s"):
        stabilizer.update(prediction(GestureLabel.OPEN_PALM), 1.049)
    for timestamp in (1.05, before):
        update = stabilizer.update(raw, timestamp)
        assert update.stable_label == stable and update.event is None
    transitioned = stabilizer.update(raw, boundary)
    assert transitioned.event == GestureEvent(event_type, boundary, stable, candidate)
    assert transitioned.stable_label == candidate


def test_equal_timestamp_candidate_switch_starts_its_own_dwell() -> None:
    stabilizer = GestureStabilizer()
    assert stabilizer.update(prediction(GestureLabel.OPEN_PALM), 0.95).event is None
    assert stabilizer.update(prediction(GestureLabel.OPEN_PALM), 1.0).event is None
    raw = prediction(GestureLabel.VICTORY)
    for timestamp in (1.0, 1.07, 1.119):
        update = stabilizer.update(raw, timestamp)
        assert update.raw is raw
        assert update.stable_label == GestureLabel.UNKNOWN and update.event is None
    entered = stabilizer.update(raw, 1.12)
    assert entered.event == GestureEvent(
        GestureEventType.ENTER, 1.12, GestureLabel.UNKNOWN, GestureLabel.VICTORY,
    )


def test_equal_timestamp_return_to_stable_gesture_clears_pending_exit() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    unknown = prediction(GestureLabel.UNKNOWN, 0.0)
    assert stabilizer.update(unknown, 1.0).event is None
    returned = stabilizer.update(prediction(), 1.0)
    assert returned.stable_label == GestureLabel.FIST and returned.event is None
    for timestamp in (1.1, 1.18):
        update = stabilizer.update(unknown, timestamp)
        assert update.stable_label == GestureLabel.FIST and update.event is None
    assert stabilizer.update(unknown, 1.28).event.type == GestureEventType.EXIT


def test_zero_dwells_allow_one_immediate_event_per_equal_timestamp_update() -> None:
    stabilizer = GestureStabilizer(GestureStabilizerConfig(0.0, 0.0))
    expected = (
        (GestureLabel.FIST, GestureEventType.ENTER, GestureLabel.UNKNOWN),
        (GestureLabel.VICTORY, GestureEventType.CHANGE, GestureLabel.FIST),
        (GestureLabel.UNKNOWN, GestureEventType.EXIT, GestureLabel.VICTORY),
    )
    for label, event_type, previous in expected:
        update = stabilizer.update(prediction(label), 10.0)
        assert update.timestamp_s == 10.0
        assert update.event == GestureEvent(event_type, 10.0, previous, label)
        assert update.stable_label == label


def test_reset_after_duplicates_clears_history_stable_and_candidate() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    for _ in range(2):
        assert stabilizer.update(prediction(GestureLabel.VICTORY), 5.0).event is None
    assert stabilizer.reset() is None
    for _ in range(2):
        update = stabilizer.update(prediction(), 4.0)
        assert update.stable_label == GestureLabel.UNKNOWN and update.event is None
    entered = stabilizer.update(prediction(), 4.12)
    assert entered.event == GestureEvent(
        GestureEventType.ENTER, 4.12, GestureLabel.UNKNOWN, GestureLabel.FIST,
    )


def test_reset_clears_stable_and_timestamp_history_without_an_event() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    assert stabilizer.reset() is None
    first = stabilizer.update(prediction(), -10.0)
    assert first.stable_label == GestureLabel.UNKNOWN and first.event is None
    entered = stabilizer.update(prediction(), -9.88)
    assert entered.event.type == GestureEventType.ENTER
    assert entered.event.previous == GestureLabel.UNKNOWN


def test_reset_clears_pending_candidate_and_its_start_timestamp() -> None:
    stabilizer = GestureStabilizer()
    assert stabilizer.update(prediction(), 5.0).event is None
    assert stabilizer.reset() is None
    assert stabilizer.update(prediction(), 4.0).event is None
    assert stabilizer.update(prediction(), nextafter(4.12, -inf)).event is None
    assert stabilizer.update(prediction(), 4.12).event.type == GestureEventType.ENTER


def test_reset_with_pending_exit_is_idempotent_and_emits_nothing() -> None:
    stabilizer = GestureStabilizer()
    activate(stabilizer)
    assert stabilizer.update(prediction(GestureLabel.UNKNOWN, 0.0), 1.0).event is None
    assert stabilizer.reset() is None
    assert stabilizer.reset() is None
    update = stabilizer.update(prediction(GestureLabel.UNKNOWN, 0.0), 0.0)
    assert update.stable_label == GestureLabel.UNKNOWN and update.event is None


def test_identical_prediction_sequences_produce_identical_updates() -> None:
    observations = ((prediction(), 0.0), (prediction(), 0.12),
                    (prediction(GestureLabel.VICTORY), 1.0),
                    (prediction(GestureLabel.VICTORY), 1.12),
                    (prediction(GestureLabel.UNKNOWN, 0.0), 2.0),
                    (prediction(GestureLabel.UNKNOWN, 0.0), 2.18))
    first, second = GestureStabilizer(), GestureStabilizer()
    assert [first.update(raw, timestamp) for raw, timestamp in observations] == [
        second.update(raw, timestamp) for raw, timestamp in observations
    ]
