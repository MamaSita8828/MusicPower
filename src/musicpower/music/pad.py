"""Gesture Pad controller, frame-independent note scheduler, and channel isolation.

Audio execution occurs on independent MIDI channels without cross-voice side effects.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import heapq
import threading
import time
from typing import Callable, Sequence

from musicpower.config import (
    ActionType, DurationUnit, GestureLabel, ProfileConfig, ProfileMode,
    ProfileValidationError, profile_to_dict, validate_profile,
)
from musicpower.gesture.models import GestureUpdate
from musicpower.music.actions import GestureActionMapper
from musicpower.music.models import (
    HandMode, HandRoles, INSTRUMENT_PROFILES, InstrumentId, MusicCommand,
    MusicCommandType, MusicControllerUpdate, RoutedHands, _finite_real,
)
from musicpower.music.pitch import midi_note_name


PAD_CHANNEL_POOL = (1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15)
AIR_INSTRUMENT_CHANNEL = 0


def validate_pad_profile(profile: ProfileConfig) -> ProfileConfig:
    """B3 Gesture Pad capability authority check.

    Verifies B1 structural and semantic validity and restricts bindings to
    actions implemented by the B3 Pad runtime (PLAY_NOTE, STOP_ALL, NONE).
    """
    if type(profile) is not ProfileConfig:
        raise ProfileValidationError("$", "expected validated ProfileConfig")
    validate_profile(profile_to_dict(profile))
    if profile.mode is not ProfileMode.GESTURE_PAD:
        raise ProfileValidationError("$.mode", "expected GESTURE_PAD")

    for i, binding in enumerate(profile.bindings):
        action_type = binding.action.type
        if action_type not in (ActionType.PLAY_NOTE, ActionType.STOP_ALL, ActionType.NONE):
            raise ProfileValidationError(
                f"$.bindings[{i}].action.type",
                f"unsupported by B3 Gesture Pad runtime: {action_type.value}",
            )
        if action_type is ActionType.PLAY_NOTE:
            action = binding.action
            if action.duration.unit is DurationUnit.BEATS and (
                not profile.tempo.enabled or profile.tempo.bpm <= 0
            ):
                raise ProfileValidationError(
                    f"$.bindings[{i}].action.duration",
                    "BEATS duration requires enabled tempo with bpm > 0",
                )
            if action.repeat.enabled:
                if action.repeat.interval is None:
                    raise ProfileValidationError(
                        f"$.bindings[{i}].action.repeat",
                        "enabled repeat requires repeat.interval",
                    )
                if action.repeat.interval.unit is DurationUnit.BEATS and (
                    not profile.tempo.enabled or profile.tempo.bpm <= 0
                ):
                    raise ProfileValidationError(
                        f"$.bindings[{i}].action.repeat.interval",
                        "BEATS repeat interval requires enabled tempo with bpm > 0",
                    )
    return profile


@dataclass(frozen=True, slots=True)
class PadVoiceState:
    voice_id: str
    gesture: GestureLabel
    instrument: InstrumentId
    note: int
    display_note: str
    channel: int
    is_playing: bool
    velocity: int = 100
    expression_value: int = 100


@dataclass(frozen=True, slots=True)
class GesturePadState:
    mode: ProfileMode = ProfileMode.GESTURE_PAD
    hand_mode: HandMode = HandMode.TWO_HAND
    hand_roles: HandRoles = HandRoles.NORMAL
    is_playing: bool = False
    active_voices: tuple[PadVoiceState, ...] = ()
    play_hand_detected: bool = False
    expression_hand_detected: bool = False
    active_note: int | None = None
    display_note: str | None = None
    instrument: InstrumentId | None = None
    expression_value: int = 100
    bpm: float = 120.0


@dataclass(order=True)
class _ScheduledEvent:
    deadline_s: float
    event_id: int
    event_type: str = field(compare=False)  # "NOTE_OFF" or "REPEAT"
    channel: int = field(compare=False)
    note: int = field(compare=False)
    voice_id: str = field(compare=False)
    generation: int = field(compare=False)
    cancelled: bool = field(compare=False, default=False)
    velocity: int = field(compare=False, default=100)
    duration_s: float | None = field(compare=False, default=None)
    interval_s: float = field(compare=False, default=0.0)
    gesture: GestureLabel | None = field(compare=False, default=None)


class NoteScheduler:
    """Frame-independent timer and monotonic queue for Note Off and repeats.

    Executes Note Off at deadline_s without requiring camera frames.
    Prohibits delayed Note On execution after stop and eliminates catch-up bursts.
    """

    def __init__(
        self,
        *,
        on_commands: Callable[[Sequence[MusicCommand]], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
        auto_start: bool = True,
        on_note_off: Callable[[str, int], None] | None = None,
        repeat_predicate: Callable[[str, GestureLabel], bool] | None = None,
    ) -> None:
        self._on_commands = on_commands
        self._clock = clock
        self._on_note_off = on_note_off
        self._repeat_predicate = repeat_predicate
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._heap: list[_ScheduledEvent] = []
        self._event_counter = 0
        self._stopped = False
        self._thread: threading.Thread | None = None

        if auto_start:
            self._start()

    def _start(self) -> None:
        with self._lock:
            if self._thread is None and not self._stopped:
                self._thread = threading.Thread(target=self._run, name="NoteSchedulerWorker", daemon=True)
                self._thread.start()

    def schedule_note_off(
        self,
        *,
        channel: int,
        note: int,
        deadline_s: float,
        voice_id: str,
        generation: int,
    ) -> int:
        with self._condition:
            if self._stopped:
                return -1
            self._event_counter += 1
            event = _ScheduledEvent(
                deadline_s=deadline_s,
                event_id=self._event_counter,
                event_type="NOTE_OFF",
                channel=channel,
                note=note,
                voice_id=voice_id,
                generation=generation,
            )
            heapq.heappush(self._heap, event)
            self._condition.notify_all()
            return event.event_id

    def schedule_repeat(
        self,
        *,
        channel: int,
        note: int,
        velocity: int,
        duration_s: float | None,
        interval_s: float,
        deadline_s: float,
        voice_id: str,
        gesture: GestureLabel,
        generation: int,
    ) -> int:
        with self._condition:
            if self._stopped:
                return -1
            self._event_counter += 1
            event = _ScheduledEvent(
                deadline_s=deadline_s,
                event_id=self._event_counter,
                event_type="REPEAT",
                channel=channel,
                note=note,
                voice_id=voice_id,
                generation=generation,
                velocity=velocity,
                duration_s=duration_s,
                interval_s=interval_s,
                gesture=gesture,
            )
            heapq.heappush(self._heap, event)
            self._condition.notify_all()
            return event.event_id

    def cancel_voice(self, voice_id: str) -> None:
        with self._condition:
            for event in self._heap:
                if event.voice_id == voice_id:
                    event.cancelled = True
            self._condition.notify_all()

    def cancel_all(self) -> None:
        with self._condition:
            for event in self._heap:
                event.cancelled = True
            self._heap.clear()
            self._condition.notify_all()

    def stop(self) -> None:
        with self._condition:
            self._stopped = True
            for event in self._heap:
                event.cancelled = True
            self._heap.clear()
            self._condition.notify_all()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.0)
            self._thread = None

    def service_pending(self, now_s: float | None = None) -> list[MusicCommand]:
        with self._condition:
            now = self._clock() if now_s is None else now_s
            commands = self._drain_expired(now)
            if commands and self._on_commands:
                self._on_commands(commands)
            return commands

    def _drain_expired(self, now: float) -> list[MusicCommand]:
        commands: list[MusicCommand] = []
        while self._heap and self._heap[0].deadline_s <= now:
            event = heapq.heappop(self._heap)
            if event.cancelled or self._stopped:
                continue

            if event.event_type == "NOTE_OFF":
                commands.append(MusicCommand(MusicCommandType.NOTE_OFF, event.note, channel=event.channel))
                if self._on_note_off is not None:
                    self._on_note_off(event.voice_id, event.generation)

            elif event.event_type == "REPEAT":
                if self._stopped:
                    continue
                # Verify repeat is still allowed (gesture still held)
                still_active = True
                if self._repeat_predicate is not None and event.gesture is not None:
                    still_active = self._repeat_predicate(event.voice_id, event.gesture)
                if still_active:
                    # Retrigger note: turn off previous if needed, then Note On
                    commands.append(MusicCommand(MusicCommandType.NOTE_OFF, event.note, channel=event.channel))
                    commands.append(MusicCommand(MusicCommandType.NOTE_ON, event.note, event.velocity, channel=event.channel))
                    if event.duration_s is not None:
                        # Schedule next Note Off
                        self._event_counter += 1
                        heapq.heappush(self._heap, _ScheduledEvent(
                            deadline_s=now + event.duration_s,
                            event_id=self._event_counter,
                            event_type="NOTE_OFF",
                            channel=event.channel,
                            note=event.note,
                            voice_id=event.voice_id,
                            generation=event.generation,
                        ))
                    # Schedule next repeat (no catch-up bursts: interval measured from now)
                    self._event_counter += 1
                    heapq.heappush(self._heap, _ScheduledEvent(
                        deadline_s=now + event.interval_s,
                        event_id=self._event_counter,
                        event_type="REPEAT",
                        channel=event.channel,
                        note=event.note,
                        voice_id=event.voice_id,
                        generation=event.generation,
                        velocity=event.velocity,
                        duration_s=event.duration_s,
                        interval_s=event.interval_s,
                        gesture=event.gesture,
                    ))
        return commands

    def _run(self) -> None:
        while True:
            with self._condition:
                if self._stopped:
                    break
                now = self._clock()
                commands = self._drain_expired(now)
                if commands and self._on_commands:
                    try:
                        self._on_commands(commands)
                    except Exception:
                        pass
                if self._stopped:
                    break
                timeout = None
                if self._heap:
                    timeout = max(0.001, self._heap[0].deadline_s - self._clock())
                self._condition.wait(timeout=timeout)


@dataclass(slots=True)
class _ActiveVoice:
    voice_id: str
    gesture: GestureLabel
    instrument: InstrumentId
    note: int
    channel: int
    velocity: int
    expression: int
    is_gate: bool
    repeat_enabled: bool
    generation: int
    is_sounding: bool = True


class GesturePadController:
    """Polyphonic Gesture Pad controller with channel isolation and safety."""

    def __init__(
        self,
        profile: ProfileConfig,
        *,
        scheduler: NoteScheduler | None = None,
        clock: Callable[[], float] = time.monotonic,
        on_commands: Callable[[Sequence[MusicCommand]], None] | None = None,
    ) -> None:
        self._profile = validate_pad_profile(profile)
        self._clock = clock
        self._lock = threading.RLock()
        self._closed = False
        self._generation = 0
        self._current_gesture = GestureLabel.UNKNOWN
        self._play_hand_detected = False
        self._expression_hand_detected = False

        # Channel mapping: each PLAY_NOTE binding gets an isolated channel from PAD_CHANNEL_POOL
        self._channel_map: dict[GestureLabel, int] = {}
        for binding in self._profile.bindings:
            if binding.action.type is ActionType.PLAY_NOTE:
                pool_idx = len(self._channel_map) % len(PAD_CHANNEL_POOL)
                self._channel_map[binding.gesture] = PAD_CHANNEL_POOL[pool_idx]

        self._binding_map = {b.gesture: b for b in self._profile.bindings}
        self._mapper = GestureActionMapper(self._profile, capability_validator=validate_pad_profile)

        self._active_voices: dict[str, _ActiveVoice] = {}

        if scheduler is not None:
            self._scheduler = scheduler
            self._owns_scheduler = False
            if self._scheduler._on_note_off is None:
                self._scheduler._on_note_off = self._on_scheduler_note_off
            if self._scheduler._repeat_predicate is None:
                self._scheduler._repeat_predicate = self._scheduler_repeat_predicate
        else:
            self._scheduler = NoteScheduler(
                on_commands=on_commands,
                clock=clock,
                auto_start=True,
                on_note_off=self._on_scheduler_note_off,
                repeat_predicate=self._scheduler_repeat_predicate,
            )
            self._owns_scheduler = True

        self._state = self._build_state()

    @property
    def profile(self) -> ProfileConfig:
        return self._profile

    @property
    def state(self) -> GesturePadState:
        with self._lock:
            return self._state

    @property
    def active_voices(self) -> tuple[PadVoiceState, ...]:
        with self._lock:
            return self._state.active_voices

    @property
    def closed(self) -> bool:
        return self._closed

    def _on_scheduler_note_off(self, voice_id: str, generation: int) -> None:
        with self._lock:
            voice = self._active_voices.get(voice_id)
            if voice and voice.generation == generation:
                if voice.repeat_enabled and self._current_gesture == voice.gesture and self._play_hand_detected:
                    voice.is_sounding = False
                else:
                    self._active_voices.pop(voice_id, None)
                self._state = self._build_state()

    def _scheduler_repeat_predicate(self, voice_id: str, gesture: GestureLabel) -> bool:
        with self._lock:
            voice = self._active_voices.get(voice_id)
            if not self._closed and self._play_hand_detected and self._current_gesture == gesture and voice is not None:
                voice.is_sounding = True
                return True
            return False

    def _build_state(self, **overrides) -> GesturePadState:
        with self._lock:
            active_list = []
            for v in self._active_voices.values():
                active_list.append(PadVoiceState(
                    voice_id=v.voice_id,
                    gesture=v.gesture,
                    instrument=v.instrument,
                    note=v.note,
                    display_note=midi_note_name(v.note),
                    channel=v.channel,
                    is_playing=v.is_sounding,
                    velocity=v.velocity,
                    expression_value=v.expression,
                ))
            voices_tuple = tuple(active_list)
            is_playing = any(v.is_playing for v in voices_tuple)
            last_voice = voices_tuple[-1] if voices_tuple else None

            data = {
                "mode": ProfileMode.GESTURE_PAD,
                "hand_mode": self._profile.hands.mode,
                "hand_roles": self._profile.hands.roles,
                "is_playing": is_playing,
                "active_voices": voices_tuple,
                "play_hand_detected": self._play_hand_detected,
                "expression_hand_detected": self._expression_hand_detected,
                "active_note": last_voice.note if last_voice else None,
                "display_note": last_voice.display_note if last_voice else None,
                "instrument": last_voice.instrument if last_voice else None,
                "expression_value": last_voice.expression_value if last_voice else 100,
                "bpm": self._profile.tempo.bpm if self._profile.tempo.enabled else 120.0,
            }
            data.update(overrides)
            return GesturePadState(**data)

    def bootstrap(self) -> MusicControllerUpdate:
        with self._lock:
            if self._closed:
                raise RuntimeError("controller has been shut down")
            commands: list[MusicCommand] = []
            for binding in self._profile.bindings:
                if binding.action.type is ActionType.PLAY_NOTE:
                    action = binding.action
                    ch = self._channel_map[binding.gesture]
                    instrument_profile = next(
                        p for p in INSTRUMENT_PROFILES if p.id is action.instrument
                    )
                    commands.append(MusicCommand(MusicCommandType.PROGRAM_CHANGE, instrument_profile.midi_program, channel=ch))
                    commands.append(MusicCommand(MusicCommandType.EXPRESSION, action.expression, channel=ch))
                    commands.append(MusicCommand(MusicCommandType.PITCH_BEND, 8192, channel=ch))
            self._state = self._build_state()
            return MusicControllerUpdate(state=self._state, commands=tuple(commands))

    def update(
        self,
        *,
        timestamp_s: float,
        hands: RoutedHands,
        gesture: GestureUpdate,
    ) -> MusicControllerUpdate:
        with self._lock:
            if self._closed:
                raise RuntimeError("controller has been shut down")

            timestamp_s = _finite_real(timestamp_s, "timestamp_s")
            mapped = self._mapper.update(gesture, timestamp_s=timestamp_s)
            commands: list[MusicCommand] = []

            self._play_hand_detected = hands.play is not None
            self._expression_hand_detected = hands.play is not None and hands.expression is not None

            prev_gesture = self._current_gesture
            curr_gesture = gesture.stable_label
            self._current_gesture = curr_gesture

            # Handle transition away from previous gesture
            if prev_gesture != curr_gesture:
                for voice_id, voice in list(self._active_voices.items()):
                    if voice.gesture == prev_gesture:
                        if voice.is_gate:
                            commands.append(MusicCommand(MusicCommandType.NOTE_OFF, voice.note, channel=voice.channel))
                            self._scheduler.cancel_voice(voice_id)
                            del self._active_voices[voice_id]
                        if voice.repeat_enabled:
                            self._scheduler.cancel_voice(voice_id)

            # Safety stop on unknown gesture or loss of playing hand
            if mapped.safety_stop or not self._play_hand_detected:
                for voice_id, voice in list(self._active_voices.items()):
                    if voice.is_gate:
                        commands.append(MusicCommand(MusicCommandType.NOTE_OFF, voice.note, channel=voice.channel))
                        self._scheduler.cancel_voice(voice_id)
                        del self._active_voices[voice_id]
                    if voice.repeat_enabled:
                        self._scheduler.cancel_voice(voice_id)

            # Execute mapped actions
            for action in mapped.actions:
                if action.type is ActionType.STOP_ALL:
                    self._stop_all(commands)
                elif action.type is ActionType.PLAY_NOTE:
                    self._trigger_note(action, gesture.stable_label, timestamp_s, commands)

            # Service any scheduler commands ready at this timestamp
            pending = self._scheduler.service_pending(now_s=timestamp_s)
            if pending:
                commands.extend(pending)

            self._state = self._build_state()
            return MusicControllerUpdate(state=self._state, commands=tuple(commands))

    def _trigger_note(
        self,
        action,
        gesture_label: GestureLabel,
        timestamp_s: float,
        commands: list[MusicCommand],
    ) -> None:
        binding = self._binding_map[gesture_label]
        ch = self._channel_map[gesture_label]
        instrument_profile = next(
            p for p in INSTRUMENT_PROFILES if p.id is action.instrument
        )

        # Stop previous sounding note on this voice if any
        if binding.id in self._active_voices:
            old = self._active_voices[binding.id]
            commands.append(MusicCommand(MusicCommandType.NOTE_OFF, old.note, channel=old.channel))
            self._scheduler.cancel_voice(binding.id)
            del self._active_voices[binding.id]

        commands.append(MusicCommand(MusicCommandType.PROGRAM_CHANGE, instrument_profile.midi_program, channel=ch))
        commands.append(MusicCommand(MusicCommandType.EXPRESSION, action.expression, channel=ch))
        commands.append(MusicCommand(MusicCommandType.NOTE_ON, action.note, action.velocity, channel=ch))

        self._generation += 1
        is_gate = action.duration.unit is DurationUnit.GATE
        duration_s: float | None = None

        if action.duration.unit is DurationUnit.MS:
            duration_s = action.duration.value / 1000.0
        elif action.duration.unit is DurationUnit.BEATS:
            duration_s = (action.duration.value * 60.0) / self._profile.tempo.bpm

        repeat_enabled = action.repeat.enabled
        repeat_interval_s = 0.0
        if repeat_enabled:
            interval = action.repeat.interval
            if interval.unit is DurationUnit.MS:
                repeat_interval_s = interval.value / 1000.0
            elif interval.unit is DurationUnit.BEATS:
                repeat_interval_s = (interval.value * 60.0) / self._profile.tempo.bpm

        voice = _ActiveVoice(
            voice_id=binding.id,
            gesture=gesture_label,
            instrument=action.instrument,
            note=action.note,
            channel=ch,
            velocity=action.velocity,
            expression=action.expression,
            is_gate=is_gate,
            repeat_enabled=repeat_enabled,
            generation=self._generation,
        )
        self._active_voices[binding.id] = voice

        if duration_s is not None:
            self._scheduler.schedule_note_off(
                channel=ch,
                note=action.note,
                deadline_s=timestamp_s + duration_s,
                voice_id=binding.id,
                generation=self._generation,
            )

        if repeat_enabled and repeat_interval_s > 0:
            self._scheduler.schedule_repeat(
                channel=ch,
                note=action.note,
                velocity=action.velocity,
                duration_s=duration_s,
                interval_s=repeat_interval_s,
                deadline_s=timestamp_s + repeat_interval_s,
                voice_id=binding.id,
                gesture=gesture_label,
                generation=self._generation,
            )

    def _stop_all(self, commands: list[MusicCommand]) -> None:
        self._scheduler.cancel_all()
        for voice in self._active_voices.values():
            commands.append(MusicCommand(MusicCommandType.NOTE_OFF, voice.note, channel=voice.channel))
        self._active_voices.clear()
        for ch in set(self._channel_map.values()):
            commands.append(MusicCommand(MusicCommandType.ALL_NOTES_OFF, channel=ch))
            commands.append(MusicCommand(MusicCommandType.PITCH_BEND, 8192, channel=ch))
            commands.append(MusicCommand(MusicCommandType.EXPRESSION, 100, channel=ch))

    def stop_all(self, commands: list[MusicCommand] | None = None) -> tuple[MusicCommand, ...]:
        with self._lock:
            cmds = [] if commands is None else commands
            self._stop_all(cmds)
            self._state = self._build_state()
            return tuple(cmds)

    def service_pending(self, now_s: float | None = None) -> list[MusicCommand]:
        with self._lock:
            if self._closed:
                return []
            cmds = self._scheduler.service_pending(now_s=now_s)
            self._state = self._build_state()
            return cmds

    def shutdown(self) -> MusicControllerUpdate:
        with self._lock:
            if self._closed:
                return MusicControllerUpdate(state=self._state, commands=())
            commands: list[MusicCommand] = []
            self._stop_all(commands)
            if self._owns_scheduler:
                self._scheduler.stop()
            self._closed = True
            self._state = self._build_state(is_playing=False)
            return MusicControllerUpdate(state=self._state, commands=tuple(commands))
