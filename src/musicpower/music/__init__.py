"""Pure Air Instrument decisions; audio execution belongs to a separate backend."""

from .controller import AirInstrumentController
from .hand_control import HandRoleRouter, TimeSmoother, global_palm_y, vertical_position
from .models import (
    HandMode, HandRoles, InstrumentId, InstrumentProfile, INSTRUMENT_PROFILES,
    MusicCommand, MusicCommandType, MusicControllerConfig, MusicControllerUpdate,
    MusicMode, MusicState, PitchMode, RoutedHands,
)
from .pitch import (
    ANCHOR_NOTE, BEND_RANGE_SEMITONES, C_MAJOR_NOTES, HIGH_NOTE, LOW_NOTE,
    PITCH_BEND_CENTER, continuous_target_pitch, display_pitch, midi_note_name,
    pitch_bend_value, scale_note, scale_note_with_hysteresis,
)

__all__ = (
    "AirInstrumentController",
    "HandRoleRouter", "TimeSmoother", "global_palm_y", "vertical_position",
    "HandMode", "HandRoles", "InstrumentId", "InstrumentProfile", "INSTRUMENT_PROFILES",
    "MusicCommand", "MusicCommandType", "MusicControllerConfig", "MusicControllerUpdate",
    "MusicMode", "MusicState", "PitchMode", "RoutedHands", "ANCHOR_NOTE",
    "BEND_RANGE_SEMITONES", "C_MAJOR_NOTES", "HIGH_NOTE", "LOW_NOTE", "PITCH_BEND_CENTER",
    "continuous_target_pitch", "display_pitch", "midi_note_name", "pitch_bend_value",
    "scale_note", "scale_note_with_hysteresis",
    "GesturePadController", "GesturePadState", "PadVoiceState", "NoteScheduler",
    "validate_pad_profile", "PAD_CHANNEL_POOL", "AIR_INSTRUMENT_CHANNEL",
)


def __getattr__(name: str):
    if name in (
        "GesturePadController", "GesturePadState", "PadVoiceState", "NoteScheduler",
        "validate_pad_profile", "PAD_CHANNEL_POOL", "AIR_INSTRUMENT_CHANNEL",
    ):
        from . import pad
        return getattr(pad, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
