"""Configuration-only tests: no camera, synthesizer, scheduler or GUI startup."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import importlib
import json
import math

import pytest


def config():
    # Import inside tests so the initial TDD run reports missing-feature failures.
    return importlib.import_module("musicpower.config")


def air():
    c = config()
    return c.profile_to_dict(c.default_air_profile())


def pad(action=None):
    return {
        "schema_version": 1,
        "metadata": {"id": "pad-example", "name": "Pad example"},
        "mode": "GESTURE_PAD",
        "bindings": [{"id": "note", "gesture": "OPEN_PALM", "action": action or {
            "type": "PLAY_NOTE", "note": 60, "instrument": "PIANO",
            "velocity": 100, "expression": 100, "expression_source": "FIXED",
            "duration": {"unit": "MS", "value": 250},
        }}],
    }


def test_default_air_expresses_release_contract():
    c = config()
    from musicpower.music.models import MusicControllerConfig, INSTRUMENT_PROFILES
    from musicpower.gesture.models import GestureStabilizerConfig
    p = c.default_air_profile()
    assert p.schema_version == 1
    assert p.mode is c.ProfileMode.AIR_INSTRUMENT
    assert p.to_legacy_controller_config() == MusicControllerConfig()
    assert p.air_instrument.stabilization == GestureStabilizerConfig()
    assert p.air_instrument.pitch_min == 48
    assert p.air_instrument.pitch_max == 84
    assert p.air_instrument.scale_notes == (
        48, 50, 52, 53, 55, 57, 59, 60, 62, 64, 65, 67, 69, 71,
        72, 74, 76, 77, 79, 81, 83, 84,
    )
    assert p.air_instrument.continuous_anchor == 66
    assert [(i.id.value, i.midi_program) for i in INSTRUMENT_PROFILES] == [
        ("PIANO", 0), ("VIOLIN", 40), ("ACOUSTIC_GUITAR", 25),
        ("FLUTE", 73), ("CELLO", 42),
    ]
    assert [(b.gesture.value, b.action.type.value) for b in p.bindings] == [
        ("OPEN_PALM", "PLAY_AIR"), ("FIST", "STOP_ALL"),
        ("VICTORY", "NEXT_INSTRUMENT"), ("INDEX_UP", "TOGGLE_PITCH_MODE"),
    ]
    assert c.validate_runtime_profile(p) is p
    assert p.audio.soundfont_path == "soundfonts/default.sf2"
    assert (p.audio.channel, p.audio.bank, p.audio.base_volume) == (0, 0, 100)
    assert (p.audio.expression_cc, p.audio.pitch_bend_range) == (11, 18)
    assert p.tempo.enabled is False


@pytest.mark.parametrize("hand_mode", ["ONE_HAND", "TWO_HAND"])
@pytest.mark.parametrize("roles", ["NORMAL", "SWAPPED"])
@pytest.mark.parametrize("instrument,pitch", [
    ("PIANO", "SCALE"), ("VIOLIN", "CONTINUOUS"),
    ("ACOUSTIC_GUITAR", "SCALE"), ("FLUTE", "CONTINUOUS"),
    ("CELLO", "CONTINUOUS"),
])
def test_air_adapter_preserves_legacy_variations(hand_mode, roles, instrument, pitch):
    c = config()
    d = air()
    d["hands"] = {"mode": hand_mode, "roles": roles}
    d["air_instrument"].update(initial_instrument=instrument, pitch_mode=pitch)
    p = c.validate_profile(d)
    old = p.to_legacy_controller_config()
    assert (old.hand_mode.value, old.hand_roles.value, old.initial_instrument.value) == (
        hand_mode, roles, instrument,
    )
    assert c.validate_runtime_profile(p) is p


def test_pad_schema_valid_does_not_mean_runtime_supported():
    c = config()
    p = c.validate_profile(pad())
    assert isinstance(p.bindings[0].action, c.PlayNoteAction)
    assert p.bindings[0].action.repeat.enabled is False
    with pytest.raises(c.ProfileValidationError, match="mode.*unsupported"):
        c.validate_runtime_profile(p)
    with pytest.raises(c.ProfileValidationError, match="mode"):
        p.to_legacy_controller_config()


def test_normalization_is_explicit_detached_and_idempotent():
    c = config()
    d = pad()
    before = deepcopy(d)
    normalized = c.normalize_profile(d)
    assert d == before
    assert normalized["hands"] == {"mode": "TWO_HAND", "roles": "NORMAL"}
    assert normalized["bindings"][0]["action"]["repeat"] == {"enabled": False}
    assert normalized == c.normalize_profile(normalized)
    p = c.validate_profile(d)
    assert c.parse_profile_json(json.dumps(c.profile_to_dict(p))) == p


def test_models_are_deeply_immutable_and_validate_direct_construction():
    c = config()
    p = c.default_air_profile()
    with pytest.raises(FrozenInstanceError):
        p.schema_version = 2
    with pytest.raises(FrozenInstanceError):
        p.hands.mode = c.HandMode.ONE_HAND
    with pytest.raises(c.ProfileValidationError, match="bindings"):
        replace(p, bindings=list(p.bindings))
    with pytest.raises(c.ProfileValidationError, match="schema_version"):
        replace(p, schema_version=True)
    with pytest.raises(c.ProfileValidationError, match="action"):
        replace(p.bindings[0], action={"type": "PLAY_AIR"})
    with pytest.raises(c.ProfileValidationError, match="note"):
        c.PlayNoteAction(note=True, instrument=c.InstrumentId.PIANO,
                         duration=c.Duration(unit=c.DurationUnit.MS, value=100))


@pytest.mark.parametrize("text,field", [
    ('{"schema_version":1,"schema_version":1}', "schema_version"),
    ('{"metadata":{"id":"a","id":"b"}}', "metadata.id"),
    ('{"bindings":[{"action":{"type":"NONE","type":"NONE"}}]}',
     "bindings[0].action.type"),
    ('{"x":NaN}', "x"), ('{"x":Infinity}', "x"), ('{"x":-Infinity}', "x"),
    ('{"x":1e999}', "x"), ('[1,2]', "$"), ('{bad json}', "$"),
])
def test_strict_json_rejects_ambiguous_or_nonfinite_input(text, field):
    c = config()
    with pytest.raises(c.ProfileValidationError) as error:
        c.parse_profile_json(text)
    assert field in str(error.value)


@pytest.mark.parametrize("path,value", [
    (("schema_version",), 2), (("schema_version",), True),
    (("schema_version",), 1.0),
    (("mode",), "DRUM_PAD"), (("metadata", "id"), ""),
    (("metadata", "name"), "   "),
    (("tempo", "bpm"), 0), (("tempo", "bpm"), 301),
    (("tempo", "bpm"), True), (("tempo", "bpm"), math.nan),
    (("tempo", "bpm"), math.inf), (("tempo", "bpm"), "120"),
    (("audio", "channel"), 16), (("audio", "base_volume"), -1),
    (("air_instrument", "vertical_top"), 0.9),
    (("air_instrument", "smoothing_tau_s"), 0),
    (("air_instrument", "stabilization", "activation_dwell_s"), True),
    (("hands", "mode"), "LEFT"),
    (("bindings", 0, "gesture"), "UNKNOWN"),
    (("bindings", 0, "action", "type"), "EXEC"),
    (("unexpected",), 1), (("audio", "gain"), 0.5),
])
def test_invalid_profile_values_have_field_errors(path, value):
    c = config()
    d = air()
    target = d
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(c.ProfileValidationError) as error:
        c.validate_profile(d)
    assert str(path[-1]) in str(error.value)


@pytest.mark.parametrize("field", ["id", "gesture"])
def test_duplicate_binding_identity_or_gesture_rejected(field):
    c = config()
    d = air()
    d["bindings"][1][field] = d["bindings"][0][field]
    with pytest.raises(c.ProfileValidationError, match=f"bindings\\[1\\].{field}.*duplicate"):
        c.validate_profile(d)


@pytest.mark.parametrize("mode,action", [
    ("AIR_INSTRUMENT", {"type": "PLAY_NOTE", "note": 60, "instrument": "PIANO",
                        "duration": {"unit": "MS", "value": 100}}),
    ("AIR_INSTRUMENT", {"type": "SET_TEMPO", "bpm": 120}),
    ("GESTURE_PAD", {"type": "PLAY_AIR"}),
    ("GESTURE_PAD", {"type": "TOGGLE_PITCH_MODE"}),
])
def test_mode_action_semantic_constraints(mode, action):
    c = config()
    d = pad(action)
    d["mode"] = mode
    with pytest.raises(c.ProfileValidationError, match="bindings.*action.type.*mode"):
        c.validate_profile(d)


@pytest.mark.parametrize("field,value", [
    ("note", -1), ("note", 128), ("note", True), ("note", 60.5),
    ("velocity", 0), ("velocity", 128), ("velocity", False),
    ("expression", -1), ("expression", 128), ("expression", True),
    ("pan", -1), ("pan", 128), ("pan", True),
    ("reverb_send", -1), ("reverb_send", 128),
    ("instrument", "SYNTH"), ("expression_source", "CAMERA"),
])
def test_play_note_invalid_parameters(field, value):
    c = config()
    d = pad()
    d["bindings"][0]["action"][field] = value
    with pytest.raises(c.ProfileValidationError) as error:
        c.validate_profile(d)
    assert field in str(error.value)


@pytest.mark.parametrize("duration", [
    {"unit": "MS", "value": 1}, {"unit": "MS", "value": 60000},
    {"unit": "BEATS", "value": 0.125}, {"unit": "BEATS", "value": 64},
    {"unit": "GATE"},
])
def test_duration_positive_boundaries(duration):
    c = config()
    d = pad()
    d["bindings"][0]["action"]["duration"] = duration
    assert c.validate_profile(d).bindings[0].action.duration.unit.value == duration["unit"]


@pytest.mark.parametrize("duration", [
    {"unit": "MS", "value": 0}, {"unit": "MS", "value": -1},
    {"unit": "MS", "value": 60001}, {"unit": "MS", "value": 1.5},
    {"unit": "MS", "value": True}, {"unit": "MS"},
    {"unit": "BEATS", "value": 0}, {"unit": "BEATS", "value": 65},
    {"unit": "BEATS", "value": math.inf}, {"unit": "BEATS", "value": math.nan},
    {"unit": "GATE", "value": 100}, {"unit": "GATE", "value": None},
    {"unit": "SECONDS", "value": 1},
])
def test_duration_invalid_parameters(duration):
    c = config()
    d = pad()
    d["bindings"][0]["action"]["duration"] = duration
    with pytest.raises(c.ProfileValidationError, match="duration"):
        c.validate_profile(d)


def test_repeat_contract_and_gate_conflict():
    c = config()
    d = pad()
    a = d["bindings"][0]["action"]
    a["repeat"] = {"enabled": True, "interval": {"unit": "BEATS", "value": 0.5}}
    assert c.validate_profile(d).bindings[0].action.repeat.enabled
    a["duration"] = {"unit": "GATE"}
    with pytest.raises(c.ProfileValidationError, match="repeat.*GATE"):
        c.validate_profile(d)


@pytest.mark.parametrize("repeat", [
    {"enabled": True}, {"enabled": 1},
    {"enabled": False, "interval": {"unit": "MS", "value": 100}},
    {"enabled": True, "interval": {"unit": "GATE"}},
    {"enabled": True, "interval": {"unit": "MS", "value": 0}},
])
def test_invalid_repeat_contract(repeat):
    c = config()
    d = pad()
    d["bindings"][0]["action"]["repeat"] = repeat
    with pytest.raises(c.ProfileValidationError, match="repeat"):
        c.validate_profile(d)


@pytest.mark.parametrize("action", [
    {"type": "SET_EXPRESSION", "value": 90},
    {"type": "SET_PAN", "value": 64},
    {"type": "SET_REVERB_SEND", "value": 40},
    {"type": "SET_EXPRESSION", "source": "HAND", "control": {
        "hand": "EXPRESSION", "axis": "Y", "input_min": 0.15,
        "input_max": 0.85, "inverted": True}},
])
def test_future_controls_are_typed_but_unsupported(action):
    c = config()
    d = air()
    d["bindings"][0]["action"] = action
    p = c.validate_profile(d)
    assert p.bindings[0].action.type.value == action["type"]
    with pytest.raises(c.ProfileValidationError, match="unsupported"):
        c.validate_runtime_profile(p)


@pytest.mark.parametrize("action", [
    {"type": "SET_PAN", "source": "HAND"},
    {"type": "SET_EXPRESSION", "source": "FIXED", "control": {"hand": "PLAY", "axis": "Y"}},
    {"type": "SET_PAN", "value": True},
    {"type": "SET_REVERB_SEND", "value": 128},
    {"type": "SET_EXPRESSION", "source": "HAND", "control": {
        "hand": "PLAY", "axis": "Y", "input_min": 0.9, "input_max": 0.2}},
])
def test_invalid_future_controls(action):
    c = config()
    with pytest.raises(c.ProfileValidationError, match="action"):
        c.validate_profile(pad(action))


@pytest.mark.parametrize("change", ["bindings", "audio", "tempo", "midi", "pitch", "stabilization"])
def test_schema_valid_air_cannot_self_declare_runtime_support(change):
    c = config()
    d = air()
    if change == "bindings":
        d["bindings"][0]["action"] = {"type": "NONE"}
    elif change == "audio":
        d["audio"]["channel"] = 1
    elif change == "tempo":
        d["tempo"]["enabled"] = True
    elif change == "midi":
        d["midi_capabilities"].append("PAN_CC10")
    elif change == "pitch":
        d["air_instrument"]["pitch_mode"] = "CONTINUOUS"
    else:
        d["air_instrument"]["stabilization"]["activation_dwell_s"] = 0.25
    p = c.validate_profile(d)
    with pytest.raises(c.ProfileValidationError, match="unsupported"):
        c.validate_runtime_profile(p)


def test_schema_is_detached_closed_and_consistent_with_validated_profiles():
    c = config()
    schema = c.load_profile_schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["additionalProperties"] is False
    for d in (air(), pad()):
        c.validate_schema_document(d)
        c.validate_schema_document(c.profile_to_dict(c.validate_profile(d)))
    schema["properties"]["schema_version"] = {}
    bad = air()
    bad["schema_version"] = 2
    with pytest.raises(c.ProfileValidationError, match="schema_version"):
        c.validate_schema_document(bad)


def test_midi_capabilities_required_for_actions_and_no_duplicate_claims():
    c = config()
    d = air()
    d["midi_capabilities"] = []
    with pytest.raises(c.ProfileValidationError, match="midi_capabilities"):
        c.validate_runtime_profile(c.validate_profile(d))
    d["midi_capabilities"] = ["PAN_CC10", "PAN_CC10"]
    with pytest.raises(c.ProfileValidationError, match="midi_capabilities"):
        c.validate_profile(d)


def test_hand_expression_source_is_contract_only():
    c = config()
    d = pad()
    d["bindings"][0]["action"].update(expression_source="HAND", pan=64, reverb_send=30)
    p = c.validate_profile(d)
    assert p.bindings[0].action.expression_source is c.ExpressionSource.HAND
    with pytest.raises(c.ProfileValidationError, match="unsupported"):
        c.validate_runtime_profile(p)


@pytest.mark.parametrize("action", [
    {"type": "SET_INSTRUMENT", "instrument": "FLUTE"},
    {"type": "SET_TEMPO", "bpm": 120}, {"type": "STOP_ALL"},
    {"type": "NEXT_INSTRUMENT"}, {"type": "NONE"},
])
def test_remaining_action_union_variants(action):
    c = config()
    assert c.validate_profile(pad(action)).bindings[0].action.type.value == action["type"]


@pytest.mark.parametrize("instrument,pitch", [
    ("PIANO", "SCALE"), ("VIOLIN", "CONTINUOUS"),
    ("ACOUSTIC_GUITAR", "SCALE"), ("FLUTE", "CONTINUOUS"), ("CELLO", "CONTINUOUS"),
])
def test_omitted_initial_pitch_mode_follows_legacy_instrument(instrument, pitch):
    c = config()
    d = air()
    d["air_instrument"]["initial_instrument"] = instrument
    del d["air_instrument"]["pitch_mode"]
    p = c.validate_profile(d)
    assert p.air_instrument.pitch_mode.value == pitch
    assert c.validate_runtime_profile(p) is p


def test_legacy_controller_command_trace_is_identical_through_adapter():
    c = config()
    from musicpower.gesture.models import (
        FingerState, FingerStates, GesturePrediction, GestureLabel,
    )
    from musicpower.gesture.stabilizer import GestureStabilizer
    from musicpower.music.controller import AirInstrumentController
    from musicpower.music.models import RoutedHands
    from musicpower.vision.models import HandFrame, normalize_landmarks
    import numpy as np

    def hand(y, label):
        raw = np.zeros((21, 3), dtype=np.float32)
        raw[:, 0] = 0.25 if label == "Right" else 0.75
        raw[:, 1] = y
        raw[9, 0] += 0.1
        return HandFrame(0, label, raw, normalize_landmarks(raw), raw[0])

    profile = c.default_air_profile()
    legacy = AirInstrumentController()
    adapted = AirInstrumentController(profile.to_legacy_controller_config())
    stabilizers = (GestureStabilizer(), GestureStabilizer(profile.air_instrument.stabilization))
    assert legacy.bootstrap() == adapted.bootstrap()
    trace = []
    # Dwell activation, held palm, pitch motion, stop, instrument cycle, pitch
    # toggle, UNKNOWN release, CC11 position and expression-hand disappearance.
    observations = [
        (0.00, "OPEN_PALM", 0.85, 0.85), (0.12, "OPEN_PALM", 0.85, 0.85),
        (1.00, "OPEN_PALM", 0.15, 0.15), (1.10, "FIST", 0.5, None),
        (1.23, "FIST", 0.5, None), (2.00, "VICTORY", 0.5, 0.5),
        (2.13, "VICTORY", 0.5, 0.5), (3.00, "OPEN_PALM", 0.5, 0.5),
        (3.13, "OPEN_PALM", 0.5, 0.5), (4.00, "INDEX_UP", 0.5, None),
        (4.13, "INDEX_UP", 0.5, None), (5.00, "UNKNOWN", 0.5, None),
        (5.19, "UNKNOWN", 0.5, None),
    ]
    for timestamp, label, play_y, expression_y in observations:
        pred = GesturePrediction(GestureLabel(label), 1.0,
                                 FingerStates(*([FingerState.AMBIGUOUS] * 4)))
        hands = RoutedHands(hand(play_y, "Right"),
                            None if expression_y is None else hand(expression_y, "Left"))
        a = legacy.update(timestamp_s=timestamp, hands=hands,
                          gesture=stabilizers[0].update(pred, timestamp))
        b = adapted.update(timestamp_s=timestamp, hands=hands,
                           gesture=stabilizers[1].update(pred, timestamp))
        assert a == b
        trace.extend((cmd.type.value, cmd.value, cmd.velocity) for cmd in b.commands)
    assert ("NOTE_ON", 48, 100) in trace
    assert ("PROGRAM_CHANGE", 40, None) in trace
    assert any(t == "EXPRESSION" and value > 0 for t, value, _ in trace)
    assert legacy.shutdown() == adapted.shutdown()


@pytest.mark.parametrize("text", ['{"x":' + '9' * 4500 + '}', '[' * 1100 + ']' * 1100],
                         ids=["oversized-integer", "deep-nesting"])
def test_parser_limits_report_profile_errors(text):
    c = config()
    with pytest.raises(c.ProfileValidationError, match="invalid JSON"):
        c.parse_profile_json(text)


@pytest.mark.parametrize("action", [
    {"type": "SET_INSTRUMENT", "instrument": "FLUTE"},
    {"type": "SET_EXPRESSION", "value": 100},
    {"type": "SET_PAN", "value": 64},
    {"type": "SET_REVERB_SEND", "value": 0},
])
def test_all_reserved_air_actions_fail_the_current_runtime_gate(action):
    c = config()
    d = air()
    d["bindings"][0]["action"] = action
    with pytest.raises(c.ProfileValidationError, match="unsupported"):
        c.validate_runtime_profile(c.validate_profile(d))


@pytest.mark.parametrize("action", [
    {"type": "PLAY_AIR", "note": 60},
    {"type": "NONE", "command": "exec"},
    {"type": "SET_TEMPO", "bpm": True},
    {"type": "SET_INSTRUMENT", "instrument": 40},
])
def test_closed_action_variants_reject_extra_or_mistyped_payloads(action):
    c = config()
    d = pad(action)
    with pytest.raises(c.ProfileValidationError, match="action"):
        c.validate_profile(d)


def test_source_dict_mutation_cannot_change_validated_profile():
    c = config()
    d = pad()
    p = c.validate_profile(d)
    d["bindings"][0]["action"]["note"] = 127
    result = c.profile_to_dict(p)
    result["bindings"][0]["action"]["note"] = 0
    assert p.bindings[0].action.note == 60


def test_structural_schema_stays_separate_from_profile_semantics():
    c = config()
    d = air()
    d["bindings"][1]["id"] = d["bindings"][0]["id"]
    c.validate_schema_document(d)  # uniqueness by a property needs semantic validation
    with pytest.raises(c.ProfileValidationError, match="duplicate"):
        c.validate_profile(d)


def test_direct_models_cannot_bypass_range_and_semantic_validation():
    c = config()
    with pytest.raises(c.ProfileValidationError, match="input_min"):
        c.HandPositionControl(c.ControlHand.PLAY, c.PositionAxis.Y, 0.9, 0.2)
    with pytest.raises(c.ProfileValidationError, match="vertical_top"):
        c.AirInstrumentSettings(vertical_top=0.9)
    with pytest.raises(c.ProfileValidationError, match="gesture"):
        c.GestureBinding("unknown", c.GestureLabel.UNKNOWN, c.NoneAction())
    p = c.default_air_profile()
    with pytest.raises(c.ProfileValidationError, match="duplicate"):
        replace(p, bindings=(p.bindings[0], p.bindings[0]))
    with pytest.raises(c.ProfileValidationError, match="repeat.*GATE"):
        c.PlayNoteAction(note=60, instrument=c.InstrumentId.PIANO,
                         duration=c.Duration(c.DurationUnit.GATE),
                         repeat=c.RepeatConfig(True, c.Duration(c.DurationUnit.MS, 100)))
