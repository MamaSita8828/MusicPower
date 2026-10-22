"""Immutable profile contracts. No recognition, scheduling or audio execution.

Constructors validate structure and types, including nested immutability. They do
not certify runtime support; use validate_runtime_profile at an execution boundary.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from types import UnionType
from typing import ClassVar, Literal, Union, get_args, get_origin, get_type_hints

from musicpower.gesture.models import GestureLabel, GestureStabilizerConfig
from musicpower.music.models import (
    HandMode, HandRoles, InstrumentId, MusicControllerConfig, PitchMode,
)
from musicpower.music.pitch import (
    ANCHOR_NOTE, BEND_RANGE_SEMITONES, C_MAJOR_NOTES, HIGH_NOTE, LOW_NOTE,
)


class ProfileMode(str, Enum):
    """Adapter enum: existing MusicMode has DRUM_PAD, not the proposed GESTURE_PAD."""
    AIR_INSTRUMENT = "AIR_INSTRUMENT"
    GESTURE_PAD = "GESTURE_PAD"


class ActionType(str, Enum):
    PLAY_AIR = "PLAY_AIR"
    PLAY_NOTE = "PLAY_NOTE"
    STOP_ALL = "STOP_ALL"
    NEXT_INSTRUMENT = "NEXT_INSTRUMENT"
    TOGGLE_PITCH_MODE = "TOGGLE_PITCH_MODE"
    SET_INSTRUMENT = "SET_INSTRUMENT"
    SET_TEMPO = "SET_TEMPO"
    NONE = "NONE"
    SET_EXPRESSION = "SET_EXPRESSION"
    SET_PAN = "SET_PAN"
    SET_REVERB_SEND = "SET_REVERB_SEND"


class DurationUnit(str, Enum):
    MS = "MS"
    BEATS = "BEATS"
    GATE = "GATE"


class ExpressionSource(str, Enum):
    FIXED = "FIXED"
    HAND = "HAND"


class ControlHand(str, Enum):
    PLAY = "PLAY"
    EXPRESSION = "EXPRESSION"


class PositionAxis(str, Enum):
    X = "X"
    Y = "Y"


class MidiCapability(str, Enum):
    NOTE_ON = "NOTE_ON"
    NOTE_OFF = "NOTE_OFF"
    PROGRAM_CHANGE = "PROGRAM_CHANGE"
    PITCH_BEND = "PITCH_BEND"
    EXPRESSION_CC11 = "EXPRESSION_CC11"
    ALL_NOTES_OFF = "ALL_NOTES_OFF"
    PAN_CC10 = "PAN_CC10"
    REVERB_CC91 = "REVERB_CC91"


LEGACY_MIDI_CAPABILITIES = (
    MidiCapability.NOTE_ON, MidiCapability.NOTE_OFF, MidiCapability.PROGRAM_CHANGE,
    MidiCapability.PITCH_BEND, MidiCapability.EXPRESSION_CC11, MidiCapability.ALL_NOTES_OFF,
)
_LEGACY = MusicControllerConfig()


def _typed(value, expected) -> bool:
    origin, args = get_origin(expected), get_args(expected)
    if origin in (Union, UnionType):
        return any(_typed(value, t) for t in args)
    if origin is Literal:
        return any(type(value) is type(v) and value == v for v in args)
    if origin is tuple:
        return (type(value) is tuple and len(args) == 2 and args[1] is Ellipsis
                and all(_typed(v, args[0]) for v in value))
    if expected is float:
        return type(value) in (int, float)
    return type(value) is expected


def _plain(value):
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {f.name: _plain(getattr(value, f.name)) for f in fields(value)
                if getattr(value, f.name) is not None}
    if isinstance(value, tuple):
        return [_plain(v) for v in value]
    return value


class _Validated:
    __slots__ = ()
    _schema_key: ClassVar[str]

    def __post_init__(self):
        from .validation import ProfileValidationError, _validate_fragment
        hints = get_type_hints(type(self))
        for f in fields(self):
            if not _typed(getattr(self, f.name), hints[f.name]):
                raise ProfileValidationError(f"$.{f.name}", "invalid typed or mutable model value")
        _validate_fragment(_plain(self), self._schema_key)


@dataclass(frozen=True, slots=True)
class ProfileMetadata(_Validated):
    _schema_key = "metadata"
    id: str
    name: str
    description: str = ""


@dataclass(frozen=True, slots=True)
class HandSettings(_Validated):
    _schema_key = "hands"
    mode: HandMode = _LEGACY.hand_mode
    roles: HandRoles = _LEGACY.hand_roles


@dataclass(frozen=True, slots=True)
class AirInstrumentSettings(_Validated):
    """Configuration adapter to MusicControllerConfig; mapping algorithms stay v1.0."""
    _schema_key = "air"
    initial_instrument: InstrumentId = _LEGACY.initial_instrument
    pitch_mode: PitchMode = PitchMode.SCALE
    mapping: Literal["LEGACY_C_MAJOR_48_84"] = "LEGACY_C_MAJOR_48_84"
    smoothing_tau_s: float = _LEGACY.smoothing_tau_s
    vertical_top: float = _LEGACY.vertical_top
    vertical_bottom: float = _LEGACY.vertical_bottom
    scale_hysteresis_fraction: float = _LEGACY.scale_hysteresis_fraction
    expression_hold_s: float = _LEGACY.expression_hold_s
    expression_fade_s: float = _LEGACY.expression_fade_s
    one_hand_expression: int = _LEGACY.one_hand_expression
    note_velocity: int = _LEGACY.note_velocity
    stabilization: GestureStabilizerConfig = field(default_factory=GestureStabilizerConfig)

    @property
    def pitch_min(self) -> int:
        return LOW_NOTE

    @property
    def pitch_max(self) -> int:
        return HIGH_NOTE

    @property
    def scale_notes(self) -> tuple[int, ...]:
        return C_MAJOR_NOTES

    @property
    def continuous_anchor(self) -> int:
        return ANCHOR_NOTE


@dataclass(frozen=True, slots=True)
class TempoConfig(_Validated):
    _schema_key = "tempo"
    enabled: bool = False
    bpm: float = 120.0


@dataclass(frozen=True, slots=True)
class AudioConfig(_Validated):
    """Native driver/sample rate/gain remain binding defaults, not invented settings."""
    _schema_key = "audio"
    soundfont_path: str = "soundfonts/default.sf2"
    channel: int = 0
    bank: int = 0
    base_volume: int = 100
    expression_cc: int = 11
    pitch_bend_range: int = BEND_RANGE_SEMITONES


@dataclass(frozen=True, slots=True)
class Duration(_Validated):
    _schema_key = "duration"
    unit: DurationUnit
    value: int | float | None = None


@dataclass(frozen=True, slots=True)
class RepeatConfig(_Validated):
    _schema_key = "repeat"
    enabled: bool = False
    interval: Duration | None = None


@dataclass(frozen=True, slots=True)
class HandPositionControl(_Validated):
    _schema_key = "control"
    hand: ControlHand
    axis: PositionAxis
    input_min: float = 0.0
    input_max: float = 1.0
    inverted: bool = False


@dataclass(frozen=True, slots=True)
class PlayAirAction(_Validated):
    _schema_key = "action"
    type: Literal[ActionType.PLAY_AIR] = field(default=ActionType.PLAY_AIR, init=False)


@dataclass(frozen=True, slots=True)
class StopAllAction(_Validated):
    _schema_key = "action"
    type: Literal[ActionType.STOP_ALL] = field(default=ActionType.STOP_ALL, init=False)


@dataclass(frozen=True, slots=True)
class NextInstrumentAction(_Validated):
    _schema_key = "action"
    type: Literal[ActionType.NEXT_INSTRUMENT] = field(default=ActionType.NEXT_INSTRUMENT, init=False)


@dataclass(frozen=True, slots=True)
class TogglePitchModeAction(_Validated):
    _schema_key = "action"
    type: Literal[ActionType.TOGGLE_PITCH_MODE] = field(default=ActionType.TOGGLE_PITCH_MODE, init=False)


@dataclass(frozen=True, slots=True)
class NoneAction(_Validated):
    _schema_key = "action"
    type: Literal[ActionType.NONE] = field(default=ActionType.NONE, init=False)


@dataclass(frozen=True, slots=True)
class SetInstrumentAction(_Validated):
    _schema_key = "action"
    instrument: InstrumentId
    type: Literal[ActionType.SET_INSTRUMENT] = field(default=ActionType.SET_INSTRUMENT, init=False)


@dataclass(frozen=True, slots=True)
class SetTempoAction(_Validated):
    _schema_key = "action"
    bpm: float
    type: Literal[ActionType.SET_TEMPO] = field(default=ActionType.SET_TEMPO, init=False)


@dataclass(frozen=True, slots=True)
class PlayNoteAction(_Validated):
    _schema_key = "action"
    note: int
    instrument: InstrumentId
    duration: Duration
    velocity: int = 100
    expression: int = 100
    expression_source: ExpressionSource = ExpressionSource.FIXED
    pan: int | None = None
    reverb_send: int | None = None
    repeat: RepeatConfig = field(default_factory=RepeatConfig)
    type: Literal[ActionType.PLAY_NOTE] = field(default=ActionType.PLAY_NOTE, init=False)


@dataclass(frozen=True, slots=True)
class SetExpressionAction(_Validated):
    _schema_key = "action"
    value: int | None = None
    source: ExpressionSource = ExpressionSource.FIXED
    control: HandPositionControl | None = None
    type: Literal[ActionType.SET_EXPRESSION] = field(default=ActionType.SET_EXPRESSION, init=False)


@dataclass(frozen=True, slots=True)
class SetPanAction(_Validated):
    _schema_key = "action"
    value: int | None = None
    source: ExpressionSource = ExpressionSource.FIXED
    control: HandPositionControl | None = None
    type: Literal[ActionType.SET_PAN] = field(default=ActionType.SET_PAN, init=False)


@dataclass(frozen=True, slots=True)
class SetReverbSendAction(_Validated):
    _schema_key = "action"
    value: int | None = None
    source: ExpressionSource = ExpressionSource.FIXED
    control: HandPositionControl | None = None
    type: Literal[ActionType.SET_REVERB_SEND] = field(default=ActionType.SET_REVERB_SEND, init=False)


GestureAction = (
    PlayAirAction | PlayNoteAction | StopAllAction | NextInstrumentAction
    | TogglePitchModeAction | SetInstrumentAction | SetTempoAction | NoneAction
    | SetExpressionAction | SetPanAction | SetReverbSendAction
)


@dataclass(frozen=True, slots=True)
class GestureBinding(_Validated):
    _schema_key = "binding"
    id: str
    gesture: GestureLabel
    action: GestureAction


@dataclass(frozen=True, slots=True)
class ProfileConfig(_Validated):
    _schema_key = "profile"
    metadata: ProfileMetadata
    mode: ProfileMode
    bindings: tuple[GestureBinding, ...]
    schema_version: int = 1
    hands: HandSettings = field(default_factory=HandSettings)
    air_instrument: AirInstrumentSettings = field(default_factory=AirInstrumentSettings)
    tempo: TempoConfig = field(default_factory=TempoConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    midi_capabilities: tuple[MidiCapability, ...] = LEGACY_MIDI_CAPABILITIES

    def to_legacy_controller_config(self) -> MusicControllerConfig:
        """Pure adapter, gated for v1.0 compatibility; does not install a profile."""
        from .validation import validate_runtime_profile
        validate_runtime_profile(self)
        a = self.air_instrument
        names = (f.name for f in fields(MusicControllerConfig)
                 if f.name not in ("hand_mode", "hand_roles"))
        return MusicControllerConfig(hand_mode=self.hands.mode, hand_roles=self.hands.roles,
                                     **{name: getattr(a, name) for name in names})


def default_air_profile() -> ProfileConfig:
    return ProfileConfig(
        metadata=ProfileMetadata(id="legacy-air-v1", name="MusicPower v1.0 Air Instrument"),
        mode=ProfileMode.AIR_INSTRUMENT,
        bindings=(
            GestureBinding("play", GestureLabel.OPEN_PALM, PlayAirAction()),
            GestureBinding("stop", GestureLabel.FIST, StopAllAction()),
            GestureBinding("next", GestureLabel.VICTORY, NextInstrumentAction()),
            GestureBinding("pitch", GestureLabel.INDEX_UP, TogglePitchModeAction()),
        ),
    )
