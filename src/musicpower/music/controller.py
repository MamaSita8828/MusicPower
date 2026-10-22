"""Observation-driven monophonic decisions, independent of audio execution."""

from __future__ import annotations

from dataclasses import replace
import math
from typing import TYPE_CHECKING

from musicpower.gesture.models import GestureUpdate

if TYPE_CHECKING:
    from musicpower.config import ProfileConfig

from .hand_control import TimeSmoother, global_palm_y, vertical_position
from .models import (
    HandMode, INSTRUMENT_PROFILES, MusicCommand, MusicCommandType,
    MusicControllerConfig, MusicControllerUpdate, MusicState, PitchMode,
    RoutedHands, _finite_real,
)
from .pitch import (
    ANCHOR_NOTE, PITCH_BEND_CENTER, display_pitch, midi_note_name,
    pitch_bend_value, scale_note_with_hysteresis,
)


class AirInstrumentController:
    def __init__(self, config: MusicControllerConfig | None = None, *,
                 profile: ProfileConfig | None = None) -> None:
        # Lazy imports keep config -> music.models -> music.__init__ acyclic.
        from musicpower.config import ActionType, default_air_profile
        from .actions import GestureActionMapper, air_controller_config

        if profile is not None and config is not None:
            raise ValueError("choose config or profile, not both")
        mapper = GestureActionMapper(default_air_profile() if profile is None else profile)
        config = air_controller_config(profile) if profile is not None else (
            MusicControllerConfig() if config is None else config)
        self._mapper = mapper
        self._action_type = ActionType
        self._config = config
        self._profile_index = next(
            index for index, profile in enumerate(INSTRUMENT_PROFILES)
            if profile.id is config.initial_instrument
        )
        initial = INSTRUMENT_PROFILES[self._profile_index]
        expression = config.one_hand_expression if config.hand_mode is HandMode.ONE_HAND else 0
        self._state = MusicState(
            config.hand_mode, config.hand_roles, initial.id, initial.default_pitch_mode,
            False, None, None, None, expression, False, False,
        )
        self._play_smoother = TimeSmoother(config.smoothing_tau_s)
        self._expression_smoother = TimeSmoother(config.smoothing_tau_s)
        self._last_timestamp_s: float | None = None
        self._last_expression_timestamp_s: float | None = None
        self._held_expression = expression
        self._last_bend = PITCH_BEND_CENTER
        self._closed = False

    def bootstrap(self) -> MusicControllerUpdate:
        """Initialize a backend before observations; repeatable before the first update."""
        if self._closed or self._last_timestamp_s is not None:
            raise RuntimeError("bootstrap must precede updates and shutdown")
        return self._result([
            MusicCommand(MusicCommandType.PROGRAM_CHANGE,
                         INSTRUMENT_PROFILES[self._profile_index].midi_program),
            MusicCommand(MusicCommandType.PITCH_BEND, PITCH_BEND_CENTER),
            MusicCommand(MusicCommandType.EXPRESSION, self._state.expression_value),
        ])

    def update(self, *, timestamp_s: float, hands: RoutedHands,
               gesture: GestureUpdate) -> MusicControllerUpdate:
        # Global validation precedes all role flags, clocks, smoothers, and event effects.
        timestamp = _finite_real(timestamp_s, "timestamp_s")
        if self._last_timestamp_s is not None and timestamp < self._last_timestamp_s:
            raise ValueError("timestamp_s must be non-decreasing")
        if self._closed:
            raise RuntimeError("controller has been shut down")

        mapped = self._mapper.update(gesture, timestamp_s=timestamp)
        commands: list[MusicCommand] = []
        self._state = replace(
            self._state, play_hand_detected=hands.play is not None,
            expression_hand_detected=(self._config.hand_mode is HandMode.TWO_HAND
                                      and hands.expression is not None),
        )
        start = False
        action_type = self._action_type
        action_stops = any(action.type not in (action_type.PLAY_AIR, action_type.NONE)
                           for action in mapped.actions)
        if mapped.safety_stop or (mapped.gate_released and not action_stops):
            self._stop(commands)
        for action in mapped.actions:
            if action.type is action_type.PLAY_AIR:
                start = not self._state.is_playing
            elif action.type is action_type.STOP_ALL:
                self._stop(commands)
            elif action.type in (action_type.NEXT_INSTRUMENT, action_type.SET_INSTRUMENT):
                self._stop(commands)
                if action.type is action_type.NEXT_INSTRUMENT:
                    self._profile_index = (self._profile_index + 1) % len(INSTRUMENT_PROFILES)
                else:
                    self._profile_index = next(i for i, instrument in enumerate(INSTRUMENT_PROFILES)
                                               if instrument.id is action.instrument)
                instrument = INSTRUMENT_PROFILES[self._profile_index]
                self._state = replace(self._state, instrument=instrument.id,
                                      pitch_mode=instrument.default_pitch_mode)
                commands.append(MusicCommand(MusicCommandType.PROGRAM_CHANGE, instrument.midi_program))
            elif action.type is action_type.TOGGLE_PITCH_MODE:
                self._stop(commands)
                mode = (PitchMode.CONTINUOUS if self._state.pitch_mode is PitchMode.SCALE
                        else PitchMode.SCALE)
                self._state = replace(self._state, pitch_mode=mode)

        if (hands.play is not None and mapped.playing_gate
                and (start or self._state.is_playing)):
            position = vertical_position(global_palm_y(hands.play),
                                         self._config.vertical_top, self._config.vertical_bottom)
            smoothed = self._play_smoother.update(position, timestamp)
            self._play(smoothed, start, commands)
        self._expression(hands, timestamp, commands)
        self._last_timestamp_s = timestamp
        return self._result(commands)

    def _play(self, position: float, start: bool, commands: list[MusicCommand]) -> None:
        if self._state.pitch_mode is PitchMode.SCALE:
            note = scale_note_with_hysteresis(position, self._state.active_note,
                                              self._config.scale_hysteresis_fraction)
            if note != self._state.active_note:
                if self._state.active_note is not None:
                    commands.append(MusicCommand(MusicCommandType.NOTE_OFF, self._state.active_note))
                commands.append(MusicCommand(MusicCommandType.NOTE_ON, note, self._config.note_velocity))
            display, cents = midi_note_name(note), 0.0
        else:
            note = ANCHOR_NOTE
            bend = pitch_bend_value(position)
            if start or bend != self._last_bend:
                commands.append(MusicCommand(MusicCommandType.PITCH_BEND, bend))
                self._last_bend = bend
            if start:
                commands.append(MusicCommand(MusicCommandType.NOTE_ON, note, self._config.note_velocity))
            display, cents = display_pitch(position)
        self._state = replace(self._state, is_playing=True, active_note=note,
                              display_note=display, cents_offset=cents)

    def _stop(self, commands: list[MusicCommand]) -> None:
        if self._state.active_note is not None:
            commands.append(MusicCommand(MusicCommandType.NOTE_OFF, self._state.active_note))
        commands.append(MusicCommand(MusicCommandType.PITCH_BEND, PITCH_BEND_CENTER))
        self._clear_pitch()

    def _clear_pitch(self) -> None:
        self._state = replace(self._state, is_playing=False, active_note=None,
                              display_note=None, cents_offset=None)
        self._last_bend = PITCH_BEND_CENTER
        self._play_smoother.reset()

    def _expression(self, hands: RoutedHands, timestamp: float,
                    commands: list[MusicCommand]) -> None:
        if self._config.hand_mode is HandMode.ONE_HAND:
            return
        value = self._state.expression_value
        if hands.expression is not None:
            target = vertical_position(global_palm_y(hands.expression),
                                       self._config.vertical_top, self._config.vertical_bottom)
            smoothed = self._expression_smoother.update(target, timestamp)
            value = math.floor(smoothed * 127 + 0.5)
            self._held_expression = value
            self._last_expression_timestamp_s = timestamp
        elif self._last_expression_timestamp_s is not None:
            missing = timestamp - self._last_expression_timestamp_s
            fade_elapsed = max(0.0, missing - self._config.expression_hold_s)
            remaining = max(0.0, 1 - fade_elapsed / self._config.expression_fade_s)
            faded = self._held_expression * remaining
            value = math.floor(faded + 0.5)
            # Synchronize to the actual fade position/time, so return resumes smoothly.
            # Last valid observation time stays unchanged: fade is absolute, not accumulated.
            self._expression_smoother.reset()
            self._expression_smoother.update(faded / 127, timestamp)
        if value != self._state.expression_value:
            commands.append(MusicCommand(MusicCommandType.EXPRESSION, value))
            self._state = replace(self._state, expression_value=value)

    def shutdown(self) -> MusicControllerUpdate:
        if self._closed:
            return self._result([])
        commands = []
        if self._state.active_note is not None:
            commands.append(MusicCommand(MusicCommandType.NOTE_OFF, self._state.active_note))
        commands.extend((MusicCommand(MusicCommandType.ALL_NOTES_OFF),
                         MusicCommand(MusicCommandType.PITCH_BEND, PITCH_BEND_CENTER)))
        self._clear_pitch()
        self._mapper.reset()
        self._closed = True
        return self._result(commands)

    def _result(self, commands: list[MusicCommand]) -> MusicControllerUpdate:
        return MusicControllerUpdate(self._state, tuple(commands))
