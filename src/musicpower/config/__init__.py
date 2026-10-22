"""MusicPower schema v1 contracts. No profile is installed into runtime here."""

from .models import (
    ActionType, AirInstrumentSettings, AudioConfig, ControlHand, Duration, DurationUnit,
    ExpressionSource, GestureAction, GestureBinding, GestureLabel, HandMode, HandRoles,
    HandPositionControl, HandSettings, InstrumentId, MidiCapability, NextInstrumentAction,
    NoneAction, PitchMode, PlayAirAction, PlayNoteAction, PositionAxis, ProfileConfig,
    ProfileMetadata, ProfileMode, RepeatConfig, SetExpressionAction, SetInstrumentAction,
    SetPanAction, SetReverbSendAction, SetTempoAction, StopAllAction, TempoConfig,
    TogglePitchModeAction, default_air_profile,
)
from .validation import (
    ProfileValidationError, load_profile_schema, normalize_profile, parse_profile_json,
    profile_to_dict, validate_profile, validate_runtime_profile, validate_schema_document,
)

__all__ = [
    "ActionType", "AirInstrumentSettings", "AudioConfig", "ControlHand", "Duration", "DurationUnit",
    "ExpressionSource", "GestureAction", "GestureBinding", "GestureLabel", "HandMode", "HandRoles",
    "HandPositionControl", "HandSettings", "InstrumentId", "MidiCapability", "NextInstrumentAction",
    "NoneAction", "PitchMode", "PlayAirAction", "PlayNoteAction", "PositionAxis", "ProfileConfig",
    "ProfileMetadata", "ProfileMode", "RepeatConfig", "SetExpressionAction", "SetInstrumentAction",
    "SetPanAction", "SetReverbSendAction", "SetTempoAction", "StopAllAction", "TempoConfig",
    "TogglePitchModeAction", "default_air_profile", "ProfileValidationError", "load_profile_schema",
    "normalize_profile", "parse_profile_json", "profile_to_dict", "validate_profile",
    "validate_runtime_profile", "validate_schema_document",
]
