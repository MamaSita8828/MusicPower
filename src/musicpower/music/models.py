"""Immutable music decisions; no backend, camera, or filesystem operations."""

from dataclasses import dataclass
from enum import Enum
import math
from numbers import Integral, Real

from musicpower.vision.models import HandFrame


class MusicMode(str, Enum):
    AIR_INSTRUMENT = "AIR_INSTRUMENT"
    DRUM_PAD = "DRUM_PAD"
    LOOPER = "LOOPER"


class HandMode(str, Enum):
    TWO_HAND = "TWO_HAND"
    ONE_HAND = "ONE_HAND"


class HandRoles(str, Enum):
    NORMAL = "NORMAL"
    SWAPPED = "SWAPPED"


class PitchMode(str, Enum):
    SCALE = "SCALE"
    CONTINUOUS = "CONTINUOUS"


class InstrumentId(str, Enum):
    PIANO = "PIANO"
    VIOLIN = "VIOLIN"
    ACOUSTIC_GUITAR = "ACOUSTIC_GUITAR"
    FLUTE = "FLUTE"
    CELLO = "CELLO"


@dataclass(frozen=True)
class InstrumentProfile:
    id: InstrumentId
    display_name_ru: str
    midi_program: int
    default_pitch_mode: PitchMode


INSTRUMENT_PROFILES = (
    InstrumentProfile(InstrumentId.PIANO, "ФОРТЕПИАНО", 0, PitchMode.SCALE),
    InstrumentProfile(InstrumentId.VIOLIN, "СКРИПКА", 40, PitchMode.CONTINUOUS),
    InstrumentProfile(InstrumentId.ACOUSTIC_GUITAR, "АКУСТИЧЕСКАЯ ГИТАРА", 25, PitchMode.SCALE),
    InstrumentProfile(InstrumentId.FLUTE, "ФЛЕЙТА", 73, PitchMode.CONTINUOUS),
    InstrumentProfile(InstrumentId.CELLO, "ВИОЛОНЧЕЛЬ", 42, PitchMode.CONTINUOUS),
)


@dataclass(frozen=True)
class RoutedHands:
    play: HandFrame | None
    expression: HandFrame | None


def _finite_real(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError(f"{name} must be finite and real")
    return float(value)


def _integer_in_range(value: int, minimum: int, maximum: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, Integral) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}]")


class MusicCommandType(str, Enum):
    PROGRAM_CHANGE = "PROGRAM_CHANGE"
    NOTE_ON = "NOTE_ON"
    NOTE_OFF = "NOTE_OFF"
    PITCH_BEND = "PITCH_BEND"
    EXPRESSION = "EXPRESSION"
    ALL_NOTES_OFF = "ALL_NOTES_OFF"


@dataclass(frozen=True)
class MusicCommand:
    type: MusicCommandType
    value: int | None = None
    velocity: int | None = None
    channel: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.type, MusicCommandType):
            raise ValueError("type must be MusicCommandType")
        _integer_in_range(self.channel, 0, 15, "channel")
        if self.type is MusicCommandType.ALL_NOTES_OFF:
            if self.value is not None or self.velocity is not None:
                raise ValueError("ALL_NOTES_OFF must have no payload")
            return
        maximum = 16383 if self.type is MusicCommandType.PITCH_BEND else 127
        _integer_in_range(self.value, 0, maximum, "value")
        if self.type is MusicCommandType.NOTE_ON:
            _integer_in_range(self.velocity, 1, 127, "velocity")
        elif self.velocity is not None:
            raise ValueError("velocity is only valid for NOTE_ON")


@dataclass(frozen=True)
class MusicControllerConfig:
    hand_mode: HandMode = HandMode.TWO_HAND
    hand_roles: HandRoles = HandRoles.NORMAL
    smoothing_tau_s: float = 0.12
    vertical_top: float = 0.15
    vertical_bottom: float = 0.85
    scale_hysteresis_fraction: float = 0.15
    expression_hold_s: float = 0.18
    expression_fade_s: float = 0.35
    one_hand_expression: int = 100
    note_velocity: int = 100
    initial_instrument: InstrumentId = InstrumentId.PIANO

    def __post_init__(self) -> None:
        if not isinstance(self.initial_instrument, InstrumentId):
            raise ValueError("initial_instrument must be InstrumentId")
        if not isinstance(self.hand_mode, HandMode) or not isinstance(self.hand_roles, HandRoles):
            raise ValueError("hand_mode and hand_roles must use the public enums")
        if _finite_real(self.smoothing_tau_s, "smoothing_tau_s") <= 0:
            raise ValueError("smoothing_tau_s must be positive")
        top = _finite_real(self.vertical_top, "vertical_top")
        bottom = _finite_real(self.vertical_bottom, "vertical_bottom")
        if not 0 <= top < bottom <= 1:
            raise ValueError("vertical zone must satisfy 0 <= top < bottom <= 1")
        fraction = _finite_real(self.scale_hysteresis_fraction, "scale_hysteresis_fraction")
        if not 0 <= fraction <= 1:
            raise ValueError("scale_hysteresis_fraction must be in [0, 1]")
        if _finite_real(self.expression_hold_s, "expression_hold_s") < 0:
            raise ValueError("expression_hold_s must be non-negative")
        if _finite_real(self.expression_fade_s, "expression_fade_s") <= 0:
            raise ValueError("expression_fade_s must be positive")
        _integer_in_range(self.one_hand_expression, 0, 127, "one_hand_expression")
        _integer_in_range(self.note_velocity, 1, 127, "note_velocity")


@dataclass(frozen=True)
class MusicState:
    hand_mode: HandMode
    hand_roles: HandRoles
    instrument: InstrumentId
    pitch_mode: PitchMode
    is_playing: bool
    active_note: int | None
    display_note: str | None
    cents_offset: float | None
    expression_value: int
    play_hand_detected: bool
    expression_hand_detected: bool


@dataclass(frozen=True)
class MusicControllerUpdate:
    state: MusicState
    commands: tuple[MusicCommand, ...]
