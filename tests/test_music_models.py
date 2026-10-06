"""Frozen public contracts consumed by the future audio backend."""

from dataclasses import FrozenInstanceError

import pytest

from musicpower.music.models import (
    HandMode, HandRoles, InstrumentId, InstrumentProfile, INSTRUMENT_PROFILES,
    MusicCommand, MusicCommandType, MusicControllerConfig, MusicControllerUpdate,
    MusicMode, MusicState, PitchMode, RoutedHands,
)


@pytest.mark.parametrize("enum, values", [
    (MusicMode, ("AIR_INSTRUMENT", "DRUM_PAD", "LOOPER")),
    (HandMode, ("TWO_HAND", "ONE_HAND")),
    (HandRoles, ("NORMAL", "SWAPPED")),
    (PitchMode, ("SCALE", "CONTINUOUS")),
    (InstrumentId, ("PIANO", "VIOLIN", "ACOUSTIC_GUITAR", "FLUTE", "CELLO")),
    (MusicCommandType, ("PROGRAM_CHANGE", "NOTE_ON", "NOTE_OFF", "PITCH_BEND",
                        "EXPRESSION", "ALL_NOTES_OFF")),
])
def test_public_enum_values_and_order(enum, values):
    assert tuple(item.value for item in enum) == values
    assert all(isinstance(item, str) for item in enum)


def test_instrument_profiles_are_ordered_immutable_contract():
    assert isinstance(INSTRUMENT_PROFILES, tuple)
    assert tuple((p.id.value, p.display_name_ru, p.midi_program,
                  p.default_pitch_mode.value) for p in INSTRUMENT_PROFILES) == (
        ("PIANO", "ФОРТЕПИАНО", 0, "SCALE"),
        ("VIOLIN", "СКРИПКА", 40, "CONTINUOUS"),
        ("ACOUSTIC_GUITAR", "АКУСТИЧЕСКАЯ ГИТАРА", 25, "SCALE"),
        ("FLUTE", "ФЛЕЙТА", 73, "CONTINUOUS"),
        ("CELLO", "ВИОЛОНЧЕЛЬ", 42, "CONTINUOUS"),
    )
    with pytest.raises(FrozenInstanceError):
        INSTRUMENT_PROFILES[0].midi_program = 1


def test_config_exact_defaults_and_valid_custom_settings():
    assert MusicControllerConfig() == MusicControllerConfig(
        hand_mode=HandMode.TWO_HAND, hand_roles=HandRoles.NORMAL,
        smoothing_tau_s=0.12, vertical_top=0.15, vertical_bottom=0.85,
        scale_hysteresis_fraction=0.15, expression_hold_s=0.18,
        expression_fade_s=0.35, one_hand_expression=100, note_velocity=100,
    )
    custom = MusicControllerConfig(
        hand_mode=HandMode.ONE_HAND, hand_roles=HandRoles.SWAPPED,
        smoothing_tau_s=0.2, vertical_top=0.0, vertical_bottom=1.0,
        scale_hysteresis_fraction=0.0, expression_hold_s=0.0,
        expression_fade_s=0.1, one_hand_expression=127, note_velocity=1,
    )
    assert custom.one_hand_expression == 127
    with pytest.raises(FrozenInstanceError):
        custom.note_velocity = 0


@pytest.mark.parametrize("field, value", [
    ("hand_mode", "TWO_HAND"), ("hand_roles", "NORMAL"),
    ("smoothing_tau_s", 0), ("smoothing_tau_s", -0.1),
    ("smoothing_tau_s", float("nan")), ("smoothing_tau_s", float("inf")),
    ("smoothing_tau_s", "0.12"), ("smoothing_tau_s", True),
    ("vertical_top", -0.01), ("vertical_top", 0.85),
    ("vertical_top", float("nan")), ("vertical_bottom", 1.01),
    ("vertical_bottom", 0.15), ("vertical_bottom", float("-inf")),
    ("scale_hysteresis_fraction", -0.01),
    ("scale_hysteresis_fraction", 1.01),
    ("scale_hysteresis_fraction", float("inf")),
    ("expression_hold_s", -0.01), ("expression_hold_s", float("nan")),
    ("expression_fade_s", 0), ("expression_fade_s", -0.01),
    ("expression_fade_s", float("inf")),
    ("one_hand_expression", -1), ("one_hand_expression", 128),
    ("one_hand_expression", 1.0), ("one_hand_expression", True),
    ("note_velocity", 0), ("note_velocity", 128),
    ("note_velocity", 1.0), ("note_velocity", True),
])
def test_config_rejects_invalid_values(field, value):
    with pytest.raises(ValueError):
        MusicControllerConfig(**{field: value})


@pytest.mark.parametrize("kind, value, velocity", [
    (MusicCommandType.PROGRAM_CHANGE, 0, None),
    (MusicCommandType.PROGRAM_CHANGE, 127, None),
    (MusicCommandType.NOTE_ON, 0, 1),
    (MusicCommandType.NOTE_ON, 127, 127),
    (MusicCommandType.NOTE_OFF, 0, None),
    (MusicCommandType.NOTE_OFF, 127, None),
    (MusicCommandType.PITCH_BEND, 0, None),
    (MusicCommandType.PITCH_BEND, 16383, None),
    (MusicCommandType.EXPRESSION, 0, None),
    (MusicCommandType.EXPRESSION, 127, None),
    (MusicCommandType.ALL_NOTES_OFF, None, None),
])
def test_command_valid_payload_boundaries(kind, value, velocity):
    command = MusicCommand(kind, value, velocity)
    assert (command.type, command.value, command.velocity) == (kind, value, velocity)
    with pytest.raises(FrozenInstanceError):
        command.value = 10


@pytest.mark.parametrize("kind, value, velocity", [
    (MusicCommandType.PROGRAM_CHANGE, -1, None),
    (MusicCommandType.PROGRAM_CHANGE, 128, None),
    (MusicCommandType.PROGRAM_CHANGE, 0, 1),
    (MusicCommandType.NOTE_ON, -1, 100),
    (MusicCommandType.NOTE_ON, 128, 100),
    (MusicCommandType.NOTE_ON, 60, None),
    (MusicCommandType.NOTE_ON, 60, 0),
    (MusicCommandType.NOTE_ON, 60, 128),
    (MusicCommandType.NOTE_ON, 60, True),
    (MusicCommandType.NOTE_OFF, 128, None),
    (MusicCommandType.NOTE_OFF, 60, 100),
    (MusicCommandType.PITCH_BEND, -1, None),
    (MusicCommandType.PITCH_BEND, 16384, None),
    (MusicCommandType.PITCH_BEND, 8192, 1),
    (MusicCommandType.EXPRESSION, 128, None),
    (MusicCommandType.EXPRESSION, 50, 1),
    (MusicCommandType.ALL_NOTES_OFF, 0, None),
    (MusicCommandType.ALL_NOTES_OFF, None, 1),
    (MusicCommandType.NOTE_OFF, None, None),
    (MusicCommandType.NOTE_OFF, True, None),
    (MusicCommandType.NOTE_OFF, 60.0, None),
    (MusicCommandType.NOTE_OFF, "60", None),
    ("NOTE_OFF", 60, None),
])
def test_command_rejects_invalid_payload_combinations(kind, value, velocity):
    with pytest.raises(ValueError):
        MusicCommand(kind, value, velocity)


def test_public_state_update_and_routed_hands_are_frozen():
    state = MusicState(
        HandMode.TWO_HAND, HandRoles.NORMAL, InstrumentId.PIANO, PitchMode.SCALE,
        False, None, None, None, 0, False, False,
    )
    update = MusicControllerUpdate(state, ())
    hands = RoutedHands(None, None)
    profile = InstrumentProfile(InstrumentId.PIANO, "ФОРТЕПИАНО", 0, PitchMode.SCALE)
    for obj, field, value in [(state, "is_playing", True),
                              (update, "commands", ()),
                              (hands, "play", None),
                              (profile, "midi_program", 1)]:
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, value)


def test_initial_instrument_defaults_to_piano():
    assert MusicControllerConfig().initial_instrument is InstrumentId.PIANO


@pytest.mark.parametrize("instrument", tuple(InstrumentId))
def test_initial_instrument_preserves_public_enum(instrument):
    config = MusicControllerConfig(initial_instrument=instrument)
    assert config.initial_instrument is instrument


@pytest.mark.parametrize("invalid", [
    "VIOLIN", "PIANO", "", None, True, False, 0, 1.0,
    PitchMode.SCALE, HandMode.TWO_HAND, [], {},
])
def test_initial_instrument_rejects_non_instrument_id(invalid):
    with pytest.raises(ValueError):
        MusicControllerConfig(initial_instrument=invalid)


def test_initial_instrument_keeps_legacy_positional_construction():
    config = MusicControllerConfig(
        HandMode.ONE_HAND, HandRoles.SWAPPED, 0.2, 0.0, 1.0,
        0.0, 0.0, 0.1, 127, 1,
    )
    assert config.initial_instrument is InstrumentId.PIANO
    assert config.hand_mode is HandMode.ONE_HAND
    assert config.hand_roles is HandRoles.SWAPPED
    assert config.smoothing_tau_s == 0.2
    assert (config.vertical_top, config.vertical_bottom) == (0.0, 1.0)
    assert config.scale_hysteresis_fraction == 0.0
    assert (config.expression_hold_s, config.expression_fade_s) == (0.0, 0.1)
    assert (config.one_hand_expression, config.note_velocity) == (127, 1)


def test_initial_instrument_is_frozen():
    config = MusicControllerConfig(initial_instrument=InstrumentId.VIOLIN)
    with pytest.raises(FrozenInstanceError):
        config.initial_instrument = InstrumentId.CELLO
