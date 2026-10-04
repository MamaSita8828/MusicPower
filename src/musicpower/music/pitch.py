"""Pure C-major and continuous MIDI mappings with deterministic half-up rounding."""

import math

from .models import _finite_real, _integer_in_range


C_MAJOR_NOTES = (
    48, 50, 52, 53, 55, 57, 59,
    60, 62, 64, 65, 67, 69, 71,
    72, 74, 76, 77, 79, 81, 83,
    84,
)
LOW_NOTE = 48
HIGH_NOTE = 84
ANCHOR_NOTE = 66
BEND_RANGE_SEMITONES = 18
PITCH_BEND_CENTER = 8192
_NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def _position(value: float) -> float:
    return min(1.0, max(0.0, _finite_real(value, "position")))


def scale_note(position: float) -> int:
    index = math.floor(_position(position) * (len(C_MAJOR_NOTES) - 1) + 0.5)
    return C_MAJOR_NOTES[index]


def scale_note_with_hysteresis(position: float, current_note: int | None,
                               fraction: float = 0.15) -> int:
    value = _position(position)
    margin = _finite_real(fraction, "fraction")
    if not 0 <= margin <= 1:
        raise ValueError("fraction must be in [0, 1]")
    if current_note is None:
        return scale_note(value)
    _integer_in_range(current_note, 0, 127, "current_note")
    if current_note not in C_MAJOR_NOTES:
        raise ValueError("current_note must belong to C_MAJOR_NOTES")
    if value == 0 or value == 1:
        return scale_note(value)
    index = C_MAJOR_NOTES.index(current_note)
    cells = len(C_MAJOR_NOTES) - 1
    if value > (index + 0.5 + margin) / cells or value < (index - 0.5 - margin) / cells:
        return scale_note(value)
    return current_note


def midi_note_name(midi_note: int) -> str:
    _integer_in_range(midi_note, 0, 127, "midi_note")
    return f"{_NOTE_NAMES[midi_note % 12]}{midi_note // 12 - 1}"


def continuous_target_pitch(position: float) -> float:
    return LOW_NOTE + (HIGH_NOTE - LOW_NOTE) * _position(position)


def pitch_bend_value(position: float) -> int:
    offset = 2 * _position(position) - 1
    span = PITCH_BEND_CENTER if offset < 0 else 16383 - PITCH_BEND_CENTER
    return min(16383, max(0, math.floor(PITCH_BEND_CENTER + offset * span + 0.5)))


def display_pitch(position: float) -> tuple[str, float]:
    target = continuous_target_pitch(position)
    nearest = math.floor(target + 0.5)
    return midi_note_name(nearest), (target - nearest) * 100
