"""B2 mapping behavior against accepted B1 types, without recognition or audio IO."""

from dataclasses import FrozenInstanceError, replace
import importlib
import pickle

import pytest

from musicpower.config import (
    ActionType, ProfileValidationError, default_air_profile, profile_to_dict,
    validate_profile, validate_runtime_profile,
)
from musicpower.gesture.models import (
    FingerState, FingerStates, GestureEvent, GestureEventType, GestureLabel,
    GesturePrediction, GestureUpdate,
)


def actions_module():
    return importlib.import_module("musicpower.music.actions")


def air_profile(*bindings):
    d = profile_to_dict(default_air_profile())
    d["bindings"] = [
        {"id": f"binding-{label}", "gesture": label, "action": action}
        for label, action in bindings
    ]
    return validate_profile(d)


def observation(timestamp, label, event_type=None, previous="UNKNOWN", raw=None):
    label = GestureLabel(label)
    prediction = GesturePrediction(GestureLabel(raw) if raw else label, 1.0,
                                   FingerStates(*([FingerState.AMBIGUOUS] * 4)))
    event = None if event_type is None else GestureEvent(
        GestureEventType(event_type), timestamp, GestureLabel(previous), label,
    )
    return GestureUpdate(timestamp, prediction, label, event)


@pytest.mark.parametrize("gesture,action", [
    ("OPEN_PALM", "PLAY_AIR"), ("FIST", "STOP_ALL"),
    ("VICTORY", "NEXT_INSTRUMENT"), ("INDEX_UP", "TOGGLE_PITCH_MODE"),
])
def test_default_mapping_exactly_once_per_stabilized_event(gesture, action):
    mapper = actions_module().GestureActionMapper(default_air_profile())
    update = mapper.update(observation(0, gesture, "ENTER"))
    assert tuple(a.type.value for a in update.actions) == (action,)
    assert update.playing_gate is (action == "PLAY_AIR")
    assert update.gate_opened is (action == "PLAY_AIR")
    assert update.transition.type is GestureEventType.ENTER
    held = mapper.update(observation(1, gesture))
    assert held.actions == () and held.transition is None
    assert held.playing_gate == update.playing_gate
    assert not held.gate_opened and not held.gate_released


@pytest.mark.parametrize("gesture", ["OPEN_PALM", "FIST", "VICTORY", "INDEX_UP"])
@pytest.mark.parametrize("kind", [
    "PLAY_AIR", "STOP_ALL", "NEXT_INSTRUMENT", "TOGGLE_PITCH_MODE", "SET_INSTRUMENT", "NONE",
])
def test_all_known_gestures_can_bind_each_supported_air_action(gesture, kind):
    action = {"type": kind}
    if kind == "SET_INSTRUMENT":
        action["instrument"] = "FLUTE"
    mapper = actions_module().GestureActionMapper(air_profile((gesture, action)))
    result = mapper.update(observation(0, gesture, "ENTER"))
    assert len(result.actions) == 1 and result.actions[0].type.value == kind
    assert result.playing_gate is (kind == "PLAY_AIR")
    if kind == "SET_INSTRUMENT":
        assert result.actions[0].instrument.value == "FLUTE"


def test_enter_change_hold_exit_report_gate_edges():
    mapper = actions_module().GestureActionMapper(air_profile(
        ("FIST", {"type": "PLAY_AIR"}), ("VICTORY", {"type": "NONE"}),
    ))
    assert not mapper.update(observation(-1, "FIST")).playing_gate
    started = mapper.update(observation(0, "FIST", "ENTER"))
    assert started.gate_opened and not started.gate_released
    changed = mapper.update(observation(0.1, "VICTORY", "CHANGE", "FIST"))
    assert changed.gate_released and not changed.playing_gate
    assert changed.actions[0].type is ActionType.NONE
    again = mapper.update(observation(0.2, "FIST", "CHANGE", "VICTORY"))
    assert again.gate_opened
    exited = mapper.update(observation(0.3, "UNKNOWN", "EXIT", "FIST"))
    assert exited.actions == () and exited.gate_released and exited.safety_stop
    assert not mapper.update(observation(0.4, "UNKNOWN")).safety_stop


def test_play_to_another_play_binding_keeps_gate_open():
    mapper = actions_module().GestureActionMapper(air_profile(
        ("FIST", {"type": "PLAY_AIR"}), ("VICTORY", {"type": "PLAY_AIR"}),
    ))
    mapper.update(observation(0, "FIST", "ENTER"))
    result = mapper.update(observation(0.1, "VICTORY", "CHANGE", "FIST"))
    assert result.playing_gate and not result.gate_opened and not result.gate_released
    assert result.actions[0].type is ActionType.PLAY_AIR


def test_unassigned_gesture_closes_gate_without_inventing_an_action():
    mapper = actions_module().GestureActionMapper(air_profile(("FIST", {"type": "PLAY_AIR"})))
    mapper.update(observation(0, "FIST", "ENTER"))
    result = mapper.update(observation(0.1, "OPEN_PALM", "CHANGE", "FIST"))
    assert result.actions == () and not result.playing_gate and result.gate_released


def test_raw_unknown_does_not_bypass_stabilization_but_stable_unknown_is_safe():
    mapper = actions_module().GestureActionMapper(default_air_profile())
    mapper.update(observation(0, "OPEN_PALM", "ENTER"))
    jitter = mapper.update(observation(0.1, "OPEN_PALM", raw="UNKNOWN"))
    assert jitter.playing_gate and not jitter.safety_stop
    unknown = mapper.update(observation(0.3, "UNKNOWN"))
    assert not unknown.playing_gate and unknown.gate_released and unknown.safety_stop
    assert unknown.actions == ()


@pytest.mark.parametrize("event", ["ENTER", "CHANGE", "EXIT"])
def test_unknown_event_never_maps_a_normal_action(event):
    mapper = actions_module().GestureActionMapper(default_air_profile())
    result = mapper.update(observation(0, "UNKNOWN", event))
    assert not result.playing_gate and result.actions == () and result.safety_stop


def test_duplicate_event_delivery_does_not_retrigger_instrument_action():
    mapper = actions_module().GestureActionMapper(default_air_profile())
    obs = observation(1, "VICTORY", "ENTER")
    assert len(mapper.update(obs).actions) == 1
    assert mapper.update(obs).actions == ()
    assert mapper.update(obs, timestamp_s=2).actions == ()
    assert len(mapper.update(observation(3, "VICTORY", "CHANGE")).actions) == 1


def test_stale_event_cannot_reopen_gate_after_stop():
    mapper = actions_module().GestureActionMapper(default_air_profile())
    started = observation(0, "OPEN_PALM", "ENTER")
    mapper.update(started)
    mapper.update(observation(1, "FIST", "CHANGE", "OPEN_PALM"))
    before = pickle.dumps(mapper)
    with pytest.raises(ValueError, match="event.*timestamp"):
        mapper.update(started, timestamp_s=2)
    assert pickle.dumps(mapper) == before


@pytest.mark.parametrize("bad", [True, -1, float("nan"), float("inf"), "1"])
def test_mapper_clock_validation_is_transactional(bad):
    mapper = actions_module().GestureActionMapper(default_air_profile())
    mapper.update(observation(0, "OPEN_PALM", "ENTER"))
    before = pickle.dumps(mapper)
    with pytest.raises(ValueError):
        mapper.update(observation(1, "FIST", "CHANGE", "OPEN_PALM"), timestamp_s=bad)
    assert pickle.dumps(mapper) == before


def test_mapper_invalid_transition_payload_rejected_before_mutation():
    mapper = actions_module().GestureActionMapper(default_air_profile())
    obs = observation(0, "OPEN_PALM", "ENTER")
    mapper.update(obs)
    before = pickle.dumps(mapper)
    bad = replace(observation(1, "FIST", "CHANGE"), stable_label="FIST")
    with pytest.raises(ValueError, match="stable_label"):
        mapper.update(bad)
    assert pickle.dumps(mapper) == before


def test_mapper_reset_starts_an_independent_stream_and_output_is_immutable():
    mapper = actions_module().GestureActionMapper(default_air_profile())
    result = mapper.update(observation(10, "OPEN_PALM", "ENTER"))
    with pytest.raises(FrozenInstanceError):
        result.playing_gate = False
    mapper.reset()
    result = mapper.update(observation(-10, "FIST", "ENTER"))
    assert not result.playing_gate and result.actions[0].type is ActionType.STOP_ALL


@pytest.mark.parametrize("action", [
    {"type": "SET_EXPRESSION", "value": 100}, {"type": "SET_PAN", "value": 64},
    {"type": "SET_REVERB_SEND", "value": 0},
])
def test_b2_air_gate_rejects_contract_only_controls(action):
    module = actions_module()
    p = air_profile(("OPEN_PALM", action))
    with pytest.raises(ProfileValidationError, match="bindings.*unsupported"):
        module.GestureActionMapper(p)


@pytest.mark.parametrize("field,value", [
    ("tempo", {"enabled": True}), ("audio", {"channel": 1}),
    ("midi_capabilities", ["PAN_CC10"]),
    ("air_instrument", {"stabilization": {"activation_dwell_s": 0.25}}),
    ("air_instrument", {"pitch_mode": "CONTINUOUS"}),
])
def test_b2_gate_does_not_activate_unapplied_settings(field, value):
    module = actions_module()
    d = profile_to_dict(default_air_profile())
    if isinstance(value, dict):
        d[field].update(value)
    else:
        d[field] = value
    p = validate_profile(d)
    with pytest.raises(ProfileValidationError, match="unsupported"):
        module.validate_air_profile(p)


def test_new_capability_gate_preserves_frozen_b1_runtime_rejection():
    module = actions_module()
    p = air_profile(("FIST", {"type": "PLAY_AIR"}))
    assert module.validate_air_profile(p) is p
    with pytest.raises(ProfileValidationError, match="unsupported"):
        validate_runtime_profile(p)
    with pytest.raises(ProfileValidationError):
        module.GestureActionMapper(profile_to_dict(p))
    d = profile_to_dict(p)
    d["mode"] = "GESTURE_PAD"
    d["bindings"][0]["action"] = {"type": "NONE"}
    with pytest.raises(ProfileValidationError, match="mode"):
        module.GestureActionMapper(validate_profile(d))


def test_air_settings_adapter_has_no_profile_or_binding_side_effects():
    module = actions_module()
    d = profile_to_dict(air_profile(("FIST", {"type": "PLAY_AIR"})))
    d["hands"] = {"mode": "ONE_HAND", "roles": "SWAPPED"}
    d["air_instrument"].update(note_velocity=65, one_hand_expression=90)
    p = validate_profile(d)
    before = profile_to_dict(p)
    c = module.air_controller_config(p)
    assert (c.hand_mode.value, c.hand_roles.value, c.note_velocity, c.one_hand_expression) == (
        "ONE_HAND", "SWAPPED", 65, 90,
    )
    assert profile_to_dict(p) == before
