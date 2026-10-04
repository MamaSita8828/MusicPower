"""Lazy FluidSynth execution of accepted Music Core commands.

Importing this module needs no Python binding, native DLL, SoundFont, or device.
Native FluidSynth 2.x and a local GM SoundFont are external startup requirements.
"""

import importlib
from numbers import Integral, Real
from pathlib import Path
import sys
from typing import Protocol, Sequence

from musicpower.music.models import INSTRUMENT_PROFILES, MusicCommand, MusicCommandType
from musicpower.music.pitch import BEND_RANGE_SEMITONES, PITCH_BEND_CENTER


_CHANNEL = 0
_BANK = 0
_BASE_VOLUME = 100


class AudioBackendError(RuntimeError):
    """A native, SoundFont, audio initialization, or execution failure."""


class AudioEngine(Protocol):
    def start(self, soundfont_path: Path) -> None: ...
    def program_change(self, program: int) -> None: ...
    def note_on(self, note: int, velocity: int) -> None: ...
    def note_off(self, note: int) -> None: ...
    def pitch_bend(self, value: int) -> None: ...
    def set_pitch_bend_range(self, semitones: int) -> None: ...
    def expression(self, value: int) -> None: ...
    def all_notes_off(self) -> None: ...
    def close(self) -> None: ...


def _load_fluidsynth_module():
    return importlib.import_module("fluidsynth")


def _integer(value: int, minimum: int, maximum: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}]")
    return int(value)


def _call(synth, operation: str, *args):
    try:
        result = getattr(synth, operation)(*args)
    except Exception as cause:
        raise AudioBackendError(
            f"FluidSynth {operation}{args} failed: {cause}"
        ) from cause
    if isinstance(result, Real) and result < 0:
        raise AudioBackendError(
            f"FluidSynth {operation}{args} failed with result {result}"
        )
    return result


def _configure_pitch_range(synth, semitones: int) -> None:
    error = None
    try:
        for controller, value in ((101, 0), (100, 0), (6, semitones), (38, 0)):
            _call(synth, "cc", _CHANNEL, controller, value)
    except AudioBackendError as cause:
        error = cause
    finally:
        # Both RPN-null messages are attempted even if data entry/reset fails.
        for controller in (101, 100):
            try:
                _call(synth, "cc", _CHANNEL, controller, 127)
            except AudioBackendError as cause:
                if error is None:
                    error = cause
    if error is not None:
        raise error


class FluidSynthAudioEngine:
    """Channel-0 adapter with transactional startup and best-effort close.

    Command methods require a successful start and otherwise raise
    RuntimeError("audio engine is not started"). close() attempts all safety
    operations, clears ownership, then reports any cleanup failures together.
    During exception unwinding it attaches cleanup diagnostics to the original
    exception instead of replacing that exception.
    """

    def __init__(self) -> None:
        self._synth = None
        self._sfid = None
        self._started = False

    def _clear(self) -> None:
        self._synth = None
        self._sfid = None
        self._started = False

    def _require_started(self):
        if not self._started:
            raise RuntimeError("audio engine is not started")
        return self._synth

    def start(self, soundfont_path: Path) -> None:
        if self._started:
            raise RuntimeError("audio engine is already started")
        try:
            path = Path(soundfont_path)
            if not path.exists():
                raise AudioBackendError(f"SoundFont does not exist: {path}")
            if not path.is_file():
                raise AudioBackendError(f"SoundFont must be a regular file: {path}")
            if path.suffix.lower() != ".sf2":
                raise AudioBackendError(f"SoundFont must have a .sf2 suffix: {path}")
        except (OSError, TypeError, ValueError) as cause:
            raise AudioBackendError(f"Invalid SoundFont path {soundfont_path}: {cause}") from cause

        synth = None
        try:
            try:
                module = _load_fluidsynth_module()
            except Exception as cause:
                raise AudioBackendError(
                    "pyFluidSynth/native FluidSynth is unavailable. Install the "
                    "pyFluidSynth Python binding and make native FluidSynth 2.x "
                    f"available to the process: {cause}"
                ) from cause
            try:
                synth = module.Synth()
            except Exception as cause:
                raise AudioBackendError(f"FluidSynth Synth construction failed: {cause}") from cause
            # The binding exposes null allocation/driver pointers without raising.
            if synth is None or any(not getattr(synth, field, True) for field in ("settings", "synth")):
                raise AudioBackendError("FluidSynth Synth construction returned a null native handle")
            _call(synth, "start")
            if not getattr(synth, "audio_driver", True):
                raise AudioBackendError(
                    "FluidSynth start could not create an audio driver. Check "
                    "the native FluidSynth audio configuration and output device."
                )
            sfid = _call(synth, "sfload", str(path))
            if isinstance(sfid, bool) or not isinstance(sfid, Integral) or sfid < 0:
                raise AudioBackendError(f"FluidSynth sfload returned invalid SoundFont id {sfid!r}: {path}")
            sfid = int(sfid)
            _call(synth, "program_select", _CHANNEL, sfid, _BANK, INSTRUMENT_PROFILES[0].midi_program)
            _call(synth, "cc", _CHANNEL, 7, _BASE_VOLUME)
            _configure_pitch_range(synth, BEND_RANGE_SEMITONES)
            _call(synth, "pitch_bend", _CHANNEL, 0)
        except BaseException:
            try:
                if synth is not None:
                    _call(synth, "delete")
            except Exception:
                # Preserve the startup failure; native deletion was still attempted.
                pass
            finally:
                self._clear()
            raise
        self._synth = synth
        self._sfid = sfid
        self._started = True

    def program_change(self, program: int) -> None:
        synth = self._require_started()
        program = _integer(program, 0, 127, "program")
        _call(synth, "program_select", _CHANNEL, self._sfid, _BANK, program)

    def note_on(self, note: int, velocity: int) -> None:
        synth = self._require_started()
        note = _integer(note, 0, 127, "note")
        velocity = _integer(velocity, 1, 127, "velocity")
        _call(synth, "noteon", _CHANNEL, note, velocity)

    def note_off(self, note: int) -> None:
        synth = self._require_started()
        note = _integer(note, 0, 127, "note")
        _call(synth, "noteoff", _CHANNEL, note)

    def pitch_bend(self, value: int) -> None:
        synth = self._require_started()
        value = _integer(value, 0, 16383, "pitch bend")
        _call(synth, "pitch_bend", _CHANNEL, value - PITCH_BEND_CENTER)

    def set_pitch_bend_range(self, semitones: int) -> None:
        synth = self._require_started()
        semitones = _integer(semitones, 0, 72, "pitch bend range")
        _configure_pitch_range(synth, semitones)

    def expression(self, value: int) -> None:
        synth = self._require_started()
        value = _integer(value, 0, 127, "expression")
        _call(synth, "cc", _CHANNEL, 11, value)

    def all_notes_off(self) -> None:
        synth = self._require_started()
        _call(synth, "cc", _CHANNEL, 123, 0)

    def close(self) -> None:
        if not self._started:
            return
        primary = sys.exception()
        errors = []
        try:
            for operation, args in (
                ("cc", (_CHANNEL, 123, 0)),
                ("pitch_bend", (_CHANNEL, 0)),
                ("delete", ()),
            ):
                try:
                    _call(self._synth, operation, *args)
                except AudioBackendError as cause:
                    errors.append(cause)
        finally:
            self._clear()
        if errors:
            message = "FluidSynth close cleanup failed: " + "; ".join(str(error) for error in errors)
            if primary is not None:
                primary.add_note(message)
            else:
                raise AudioBackendError(message) from errors[0]


def execute_music_commands(engine: AudioEngine, commands: Sequence[MusicCommand]) -> None:
    """Execute in input order; propagate the first failure without later calls."""
    for command in commands:
        if not isinstance(command, MusicCommand):
            raise ValueError("commands must contain accepted MusicCommand values")
        if command.type is MusicCommandType.PROGRAM_CHANGE:
            engine.program_change(command.value)
        elif command.type is MusicCommandType.NOTE_ON:
            engine.note_on(command.value, command.velocity)
        elif command.type is MusicCommandType.NOTE_OFF:
            engine.note_off(command.value)
        elif command.type is MusicCommandType.PITCH_BEND:
            engine.pitch_bend(command.value)
        elif command.type is MusicCommandType.EXPRESSION:
            engine.expression(command.value)
        elif command.type is MusicCommandType.ALL_NOTES_OFF:
            engine.all_notes_off()
        else:
            raise ValueError(f"unsupported MusicCommand type: {command.type!r}")
