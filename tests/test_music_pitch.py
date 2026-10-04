"""Literal musical endpoints, rounding, and Schmitt boundaries."""

import pytest

from musicpower.music.pitch import (
    ANCHOR_NOTE, BEND_RANGE_SEMITONES, C_MAJOR_NOTES, HIGH_NOTE, LOW_NOTE,
    PITCH_BEND_CENTER, continuous_target_pitch, display_pitch, midi_note_name,
    pitch_bend_value, scale_note, scale_note_with_hysteresis,
)


def test_exact_c_major_and_continuous_constants():
    assert C_MAJOR_NOTES == (48, 50, 52, 53, 55, 57, 59, 60, 62, 64, 65,
                             67, 69, 71, 72, 74, 76, 77, 79, 81, 83, 84)
    assert (LOW_NOTE, HIGH_NOTE, ANCHOR_NOTE, BEND_RANGE_SEMITONES,
            PITCH_BEND_CENTER) == (48, 84, 66, 18, 8192)


@pytest.mark.parametrize("position, note", [
    (-2, 48), (0, 48), (0.5 / 21, 50), (2.5 / 21, 53),
    (0.5, 67), (1, 84), (2, 84),
])
def test_scale_endpoints_and_half_up_midpoints(position, note):
    assert scale_note(position) == note


def test_scale_hysteresis_holds_then_crosses_in_both_directions():
    # MIDI 60 is cell 7; half-cell boundary + 15% margin = 7.65 / 21.
    assert scale_note_with_hysteresis(7.55 / 21, 60) == 60
    assert scale_note_with_hysteresis(7.649 / 21, 60) == 60
    assert scale_note_with_hysteresis(7.651 / 21, 60) == 62
    # Moving down from cell 8 has threshold (7.5 - .15) / 21.
    assert scale_note_with_hysteresis(7.45 / 21, 62) == 62
    assert scale_note_with_hysteresis(7.351 / 21, 62) == 62
    assert scale_note_with_hysteresis(7.349 / 21, 62) == 60


def test_scale_hysteresis_requires_crossing_not_merely_reaching_margin():
    assert scale_note_with_hysteresis((7.5 + 0.15) / 21, 60) == 60
    assert scale_note_with_hysteresis((7.5 - 0.15) / 21, 62) == 62


def test_scale_hysteresis_large_jumps_and_endpoints():
    assert scale_note_with_hysteresis(1, 48) == 84
    assert scale_note_with_hysteresis(0, 84) == 48
    assert scale_note_with_hysteresis(-1, 48) == 48
    assert scale_note_with_hysteresis(2, 84) == 84
    assert scale_note_with_hysteresis(0.5, None) == 67
    assert scale_note_with_hysteresis(8 / 21, 60, 0) == 62


@pytest.mark.parametrize("position, current, expected", [(1, 83, 84), (0, 50, 48)])
def test_scale_endpoints_remain_reachable_with_largest_valid_hysteresis(position, current, expected):
    assert scale_note_with_hysteresis(position, current, 1) == expected


@pytest.mark.parametrize("note, name", [(0, "C-1"), (48, "C3"), (60, "C4"),
                                        (66, "F#4"), (84, "C6"), (127, "G9")])
def test_note_display_uses_standard_octaves(note, name):
    assert midi_note_name(note) == name


@pytest.mark.parametrize("position, pitch, bend", [
    (-1, 48, 0), (0, 48, 0), (0.25, 57, 4096),
    (0.5, 66, 8192), (0.75, 75, 12288), (1, 84, 16383), (2, 84, 16383),
])
def test_continuous_target_and_asymmetric_bend_endpoints(position, pitch, bend):
    assert continuous_target_pitch(position) == pitch
    assert pitch_bend_value(position) == bend


@pytest.mark.parametrize("position, name, cents", [
    (0, "C3", 0), (0.5, "F#4", 0), (1, "C6", 0),
    (18.25 / 36, "F#4", 25), (18.5 / 36, "G4", -50),
    (17.75 / 36, "F#4", -25),
])
def test_continuous_display_half_up_and_signed_cents(position, name, cents):
    actual_name, actual_cents = display_pitch(position)
    assert actual_name == name
    assert actual_cents == pytest.approx(cents, abs=1e-10)


@pytest.mark.parametrize("function", [scale_note, continuous_target_pitch,
                                      pitch_bend_value, display_pitch])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), "0.5"])
def test_pitch_helpers_reject_nonfinite_or_nonreal_positions(function, value):
    with pytest.raises(ValueError):
        function(value)


@pytest.mark.parametrize("current, fraction", [(49, 0.15), (True, 0.15),
                                               (60, -0.1), (60, 1.1),
                                               (60, float("nan"))])
def test_hysteresis_rejects_invalid_note_or_fraction(current, fraction):
    with pytest.raises(ValueError):
        scale_note_with_hysteresis(0.5, current, fraction)


@pytest.mark.parametrize("note", [-1, 128, True, 60.0, "60"])
def test_note_name_rejects_invalid_midi_note(note):
    with pytest.raises(ValueError):
        midi_note_name(note)
