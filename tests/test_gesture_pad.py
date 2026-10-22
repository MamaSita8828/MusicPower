"""Pad and explicitly approved mapper amendment; external IO stays mocked."""

from copy import deepcopy
from dataclasses import replace

import pytest

from musicpower.config import (
    ProfileMode, ProfileValidationError, default_air_profile, profile_to_dict, validate_profile,
)
from musicpower.music.actions import GestureActionMapper
from test_action_mapping import observation


def pad_profile(actions=None, **updates):
    actions = actions or [
        {"type": "PLAY_NOTE", "note": 60 + i * 2, "instrument": instrument,
         "duration": {"unit": "MS", "value": 250 + i * 50}}
        for i, instrument in enumerate(("PIANO", "ACOUSTIC_GUITAR", "VIOLIN", "FLUTE"))
    ]
    d = {"schema_version": 1, "metadata": {"id": "test-pad", "name": "Test Pad"},
         "mode": "GESTURE_PAD", "bindings": [
             {"id": f"b{i}", "gesture": gesture, "action": action}
             for i, (gesture, action) in enumerate(zip(
                 ("OPEN_PALM", "FIST", "VICTORY", "INDEX_UP"), actions))]}
    d.update(updates)
    return validate_profile(d)


def amendment_pad_validator(profile):
    # Gate-only fixture. Actual runtime validator is implemented in pad.py after
    # the independently recorded amendment regression gate passes.
    validate_profile(profile_to_dict(profile))
    if profile.mode is not ProfileMode.GESTURE_PAD:
        raise ProfileValidationError("$.mode", "expected GESTURE_PAD")
    for b in profile.bindings:
        if b.action.type.value not in ("PLAY_NOTE", "STOP_ALL", "NONE"):
            raise ProfileValidationError("$.bindings", "unsupported Pad action")
    return profile


def test_amendment_pad_uses_explicit_validator_and_actual_b1_action():
    p = pad_profile()
    mapper = GestureActionMapper(p, capability_validator=amendment_pad_validator)
    mapped = mapper.update(observation(0, "OPEN_PALM", "ENTER"))
    assert mapped.actions == (p.bindings[0].action,)
    assert mapped.actions[0].note == 60


def test_amendment_default_calls_still_use_air_validator():
    assert GestureActionMapper(default_air_profile()).profile == default_air_profile()
    with pytest.raises(ProfileValidationError, match="unsupported"):
        GestureActionMapper(pad_profile())


@pytest.mark.parametrize("kind", ["SET_PAN", "SET_REVERB_SEND", "SET_EXPRESSION"])
def test_amendment_unsupported_actions_rejected(kind):
    p = pad_profile([{"type": kind, "value": 64}])
    with pytest.raises(ProfileValidationError, match="unsupported"):
        GestureActionMapper(p, capability_validator=amendment_pad_validator)


def test_amendment_lax_callback_cannot_bypass_structural_semantic_validation():
    p = deepcopy(pad_profile())
    object.__setattr__(p, "schema_version", True)
    with pytest.raises(ProfileValidationError, match="schema_version"):
        GestureActionMapper(p, capability_validator=lambda p: p)
    with pytest.raises(ProfileValidationError):
        GestureActionMapper({}, capability_validator=lambda p: p)


def test_amendment_callback_cannot_replace_profile_or_be_positional():
    p = pad_profile()
    with pytest.raises(ProfileValidationError, match="validator"):
        GestureActionMapper(p, capability_validator=lambda p: default_air_profile())
    with pytest.raises(TypeError):
        GestureActionMapper(p, amendment_pad_validator)

# ==============================================================================
# B3 Pad Controller, NoteScheduler, Channel Isolation, and Safety Tests
# ==============================================================================

import numpy as np
import time
from unittest.mock import MagicMock
from types import SimpleNamespace

from musicpower.config import (
    ActionType, DurationUnit, GestureLabel, ProfileConfig, ProfileMode,
    ProfileValidationError, default_air_profile, validate_profile,
)
from musicpower.gesture.models import (
    FingerState, FingerStates, GestureEvent, GestureEventType, GestureLabel,
    GesturePrediction, GestureUpdate,
)
from musicpower.music.audio import FluidSynthAudioEngine, execute_music_commands
from musicpower.music.models import (
    HandMode, HandRoles, INSTRUMENT_PROFILES, InstrumentId, MusicCommand,
    MusicCommandType, MusicControllerUpdate, RoutedHands,
)
from musicpower.music.pad import (
    AIR_INSTRUMENT_CHANNEL, GesturePadController, GesturePadState, NoteScheduler,
    PAD_CHANNEL_POOL, PadVoiceState, validate_pad_profile,
)
from musicpower.music.session import (
    MusicSession, MusicSessionConfig, MusicSessionError, MusicSessionUpdate,
    SessionLifecycle,
)
from test_music_controller import hand


def pad_hands(y=0.5):
    return RoutedHands(hand(y), None)


class MockClock:
    def __init__(self, start=100.0):
        self.current = start

    def __call__(self):
        return self.current

    def advance(self, delta):
        self.current += delta
        return self.current


def test_validate_pad_profile_accepts_valid_and_rejects_unsupported():
    p = pad_profile()
    validated = validate_pad_profile(p)
    assert validated.mode is ProfileMode.GESTURE_PAD

    # Non-ProfileConfig rejected
    with pytest.raises(ProfileValidationError):
        validate_pad_profile({"mode": "GESTURE_PAD"})

    # AIR_INSTRUMENT mode rejected by Pad validator
    with pytest.raises(ProfileValidationError, match="expected GESTURE_PAD"):
        validate_pad_profile(default_air_profile())

    # Unsupported actions rejected
    for unsupported in (
        {"type": "SET_PAN", "value": 64},
        {"type": "SET_REVERB_SEND", "value": 64},
        {"type": "SET_EXPRESSION", "value": 64},
        {"type": "SET_TEMPO", "bpm": 120},
    ):
        bad = pad_profile([unsupported])
        with pytest.raises(ProfileValidationError, match="unsupported by B3 Gesture Pad runtime"):
            validate_pad_profile(bad)

    # BEATS duration requires enabled tempo
    bad_beats = pad_profile([{"type": "PLAY_NOTE", "note": 60, "instrument": "PIANO", "duration": {"unit": "BEATS", "value": 1.0}}], tempo={"enabled": False, "bpm": 120})
    with pytest.raises(ProfileValidationError, match="BEATS duration requires enabled tempo"):
        validate_pad_profile(bad_beats)

    # Repeat without interval rejected
    with pytest.raises(ProfileValidationError, match="interval"):
        pad_profile([{"type": "PLAY_NOTE", "note": 60, "instrument": "PIANO", "duration": {"unit": "MS", "value": 100}, "repeat": {"enabled": True}}])


def test_pad_channel_allocation_and_isolation():
    # Channel 0 is reserved for Air Instrument
    assert AIR_INSTRUMENT_CHANNEL == 0
    assert 0 not in PAD_CHANNEL_POOL
    assert len(PAD_CHANNEL_POOL) >= 4

    p = pad_profile()
    clock = MockClock(0.0)
    controller = GesturePadController(p, clock=clock)

    # Channels allocated to bindings
    assert controller._channel_map[GestureLabel.OPEN_PALM] == PAD_CHANNEL_POOL[0]
    assert controller._channel_map[GestureLabel.FIST] == PAD_CHANNEL_POOL[1]
    assert controller._channel_map[GestureLabel.VICTORY] == PAD_CHANNEL_POOL[2]
    assert controller._channel_map[GestureLabel.INDEX_UP] == PAD_CHANNEL_POOL[3]

    # Bootstrap sends config on channels without touching channel 0
    boot = controller.bootstrap()
    assert all(cmd.channel in PAD_CHANNEL_POOL for cmd in boot.commands)
    assert not any(cmd.channel == AIR_INSTRUMENT_CHANNEL for cmd in boot.commands)
    controller.shutdown()


def test_fluidsynth_channel_isolation():
    calls = []

    class FakeSynth:
        def program_select(self, chan, sfid, bank, prog):
            calls.append(("program_select", chan, prog))
            return 0
        def noteon(self, chan, key, vel):
            calls.append(("noteon", chan, key, vel))
            return 0
        def noteoff(self, chan, key):
            calls.append(("noteoff", chan, key))
            return 0
        def cc(self, chan, ctrl, val):
            calls.append(("cc", chan, ctrl, val))
            return 0
        def pitch_bend(self, chan, val):
            calls.append(("pitch_bend", chan, val))
            return 0

    engine = FluidSynthAudioEngine()
    engine._synth = FakeSynth()
    engine._started = True
    engine._sfid = 1

    # Operations on channel 1
    engine.program_change(40, channel=1)
    engine.note_on(60, 100, channel=1)
    engine.expression(80, channel=1)
    engine.note_off(60, channel=1)
    engine.all_notes_off(channel=1)

    # Operations on channel 2
    engine.program_change(73, channel=2)
    engine.note_on(64, 110, channel=2)
    engine.note_off(64, channel=2)

    assert ("program_select", 1, 40) in calls
    assert ("noteon", 1, 60, 100) in calls
    assert ("cc", 1, 11, 80) in calls
    assert ("noteoff", 1, 60) in calls
    assert ("cc", 1, 123, 0) in calls

    assert ("program_select", 2, 73) in calls
    assert ("noteon", 2, 64, 110) in calls
    assert ("noteoff", 2, 64) in calls
    # Channel 0 is completely untouched
    assert not any(c[1] == 0 for c in calls)


def test_note_scheduler_monotonic_timeout_without_camera_frames():
    clock = MockClock(10.0)
    scheduler = NoteScheduler(clock=clock, auto_start=False)

    # Schedule note off 100ms in future
    scheduler.schedule_note_off(channel=1, note=60, deadline_s=10.1, voice_id="v1", generation=1)

    # Before deadline: no commands
    assert scheduler.service_pending(now_s=10.05) == []

    # Exactly at/past deadline: Note Off emitted
    cmds = scheduler.service_pending(now_s=10.1)
    assert len(cmds) == 1
    assert cmds[0].type is MusicCommandType.NOTE_OFF
    assert cmds[0].value == 60
    assert cmds[0].channel == 1

    # Later: no further commands
    assert scheduler.service_pending(now_s=10.2) == []
    scheduler.stop()


def test_note_scheduler_real_timer_thread_no_camera_frame():
    received = []
    scheduler = NoteScheduler(
        on_commands=lambda cmds: received.extend(cmds),
        clock=time.monotonic,
        auto_start=True,
    )

    t0 = time.monotonic()
    scheduler.schedule_note_off(channel=2, note=64, deadline_s=t0 + 0.04, voice_id="v2", generation=1)

    # Immediately: nothing received
    assert len(received) == 0

    # Wait for the background timer thread without generating any camera frames
    time.sleep(0.08)

    # Scheduler thread must have delivered the Note Off
    assert len(received) == 1
    assert received[0].type is MusicCommandType.NOTE_OFF
    assert received[0].value == 64
    assert received[0].channel == 2

    scheduler.stop()


def test_note_scheduler_no_catch_up_bursts_and_prohibit_after_stop():
    clock = MockClock(0.0)
    scheduler = NoteScheduler(clock=clock, auto_start=False, repeat_predicate=lambda vid, g: True)

    # Repeat interval = 0.1s, duration = 0.05s
    scheduler.schedule_repeat(
        channel=1, note=60, velocity=100, duration_s=0.05,
        interval_s=0.1, deadline_s=0.1, voice_id="v1",
        gesture=GestureLabel.VICTORY, generation=1,
    )

    # Advance clock far in future (0.5s) simulating a huge delay/lag
    clock.advance(0.5)
    cmds = scheduler.service_pending(now_s=clock())

    # No burst: at most ONE Note On is emitted
    note_ons = [c for c in cmds if c.type is MusicCommandType.NOTE_ON]
    assert len(note_ons) <= 1

    # Stop scheduler
    scheduler.stop()

    # Advance further: no commands emitted after stop
    clock.advance(1.0)
    assert scheduler.service_pending(now_s=clock()) == []


def test_pad_controller_gate_duration():
    p = pad_profile([{"type": "PLAY_NOTE", "note": 67, "instrument": "CELLO", "duration": {"unit": "GATE"}}])
    clock = MockClock(0.0)
    scheduler = NoteScheduler(clock=clock, auto_start=False)
    controller = GesturePadController(p, scheduler=scheduler, clock=clock)
    controller.bootstrap()

    # ENTER OPEN_PALM: Note On
    obs1 = observation(0.0, "OPEN_PALM", "ENTER")
    u1 = controller.update(timestamp_s=0.0, hands=pad_hands(), gesture=obs1)
    note_ons = [c for c in u1.commands if c.type is MusicCommandType.NOTE_ON]
    assert len(note_ons) == 1
    assert note_ons[0].value == 67
    assert u1.state.is_playing is True

    # HOLD OPEN_PALM: No note off, no retrigger
    clock.advance(0.1)
    obs2 = observation(0.1, "OPEN_PALM", None)
    u2 = controller.update(timestamp_s=0.1, hands=pad_hands(), gesture=obs2)
    assert not any(c.type is MusicCommandType.NOTE_ON for c in u2.commands)
    assert not any(c.type is MusicCommandType.NOTE_OFF for c in u2.commands)
    assert u2.state.is_playing is True

    # EXIT OPEN_PALM: GATE Note Off emitted immediately
    clock.advance(0.1)
    obs3 = observation(0.2, "UNKNOWN", "EXIT", "OPEN_PALM")
    u3 = controller.update(timestamp_s=0.2, hands=pad_hands(), gesture=obs3)
    note_offs = [c for c in u3.commands if c.type is MusicCommandType.NOTE_OFF]
    assert len(note_offs) == 1
    assert note_offs[0].value == 67
    assert u3.state.is_playing is False
    controller.shutdown()


def test_pad_controller_ms_duration_and_retrigger_prevention():
    p = pad_profile([{"type": "PLAY_NOTE", "note": 60, "instrument": "PIANO", "duration": {"unit": "MS", "value": 200}}])
    clock = MockClock(0.0)
    scheduler = NoteScheduler(clock=clock, auto_start=False)
    controller = GesturePadController(p, scheduler=scheduler, clock=clock)
    controller.bootstrap()

    # ENTER OPEN_PALM at t = 0.0: Note On starts
    obs1 = observation(0.0, "OPEN_PALM", "ENTER")
    u1 = controller.update(timestamp_s=0.0, hands=pad_hands(), gesture=obs1)
    assert any(c.type is MusicCommandType.NOTE_ON and c.value == 60 for c in u1.commands)
    assert u1.state.is_playing is True

    # At t = 0.1: Still held, no retrigger
    clock.advance(0.1)
    obs2 = observation(0.1, "OPEN_PALM", None)
    u2 = controller.update(timestamp_s=0.1, hands=pad_hands(), gesture=obs2)
    assert not any(c.type is MusicCommandType.NOTE_ON for c in u2.commands)
    assert not any(c.type is MusicCommandType.NOTE_OFF for c in u2.commands)

    # At t = 0.2: Duration expires -> Note Off emitted
    clock.advance(0.1)
    obs3 = observation(0.2, "OPEN_PALM", None)
    u3 = controller.update(timestamp_s=0.2, hands=pad_hands(), gesture=obs3)
    assert any(c.type is MusicCommandType.NOTE_OFF and c.value == 60 for c in u3.commands)
    assert u3.state.is_playing is False

    # Holding further does NOT retrigger
    clock.advance(0.1)
    obs4 = observation(0.3, "OPEN_PALM", None)
    u4 = controller.update(timestamp_s=0.3, hands=pad_hands(), gesture=obs4)
    assert not any(c.type is MusicCommandType.NOTE_ON for c in u4.commands)
    controller.shutdown()


def test_pad_controller_beats_duration():
    p = pad_profile(
        [{"type": "PLAY_NOTE", "note": 62, "instrument": "FLUTE", "duration": {"unit": "BEATS", "value": 0.5}}],
        tempo={"enabled": True, "bpm": 120.0},
    )
    # At 120 BPM, 0.5 beats = 0.250s
    clock = MockClock(0.0)
    scheduler = NoteScheduler(clock=clock, auto_start=False)
    controller = GesturePadController(p, scheduler=scheduler, clock=clock)
    controller.bootstrap()

    u1 = controller.update(timestamp_s=0.0, hands=pad_hands(), gesture=observation(0.0, "OPEN_PALM", "ENTER"))
    assert any(c.type is MusicCommandType.NOTE_ON and c.value == 62 for c in u1.commands)

    # Advance 0.20s: still playing
    clock.advance(0.20)
    u2 = controller.update(timestamp_s=0.20, hands=pad_hands(), gesture=observation(0.20, "OPEN_PALM", None))
    assert not any(c.type is MusicCommandType.NOTE_OFF for c in u2.commands)

    # Advance to 0.25s: expired, Note Off emitted
    clock.advance(0.05)
    u3 = controller.update(timestamp_s=0.25, hands=pad_hands(), gesture=observation(0.25, "OPEN_PALM", None))
    assert any(c.type is MusicCommandType.NOTE_OFF and c.value == 62 for c in u3.commands)
    controller.shutdown()


def test_pad_controller_polyphony():
    # OPEN_PALM -> 60 (MS 400), VICTORY -> 64 (MS 400)
    p = pad_profile([
        {"type": "PLAY_NOTE", "note": 60, "instrument": "PIANO", "duration": {"unit": "MS", "value": 400}},
        {"type": "STOP_ALL"},
        {"type": "PLAY_NOTE", "note": 64, "instrument": "VIOLIN", "duration": {"unit": "MS", "value": 400}},
        {"type": "NONE"},
    ])
    clock = MockClock(0.0)
    scheduler = NoteScheduler(clock=clock, auto_start=False)
    controller = GesturePadController(p, scheduler=scheduler, clock=clock)
    controller.bootstrap()

    # t = 0.0: Voice 1 (OPEN_PALM, note 60, channel 1) starts
    u1 = controller.update(timestamp_s=0.0, hands=pad_hands(), gesture=observation(0.0, "OPEN_PALM", "ENTER"))
    ch1 = controller._channel_map[GestureLabel.OPEN_PALM]
    assert any(c.type is MusicCommandType.NOTE_ON and c.value == 60 and c.channel == ch1 for c in u1.commands)
    assert len(controller.active_voices) == 1

    # t = 0.1: Transition to VICTORY (note 64, channel 3) starts
    # Note 60 is MS 400 so it continues sounding!
    clock.advance(0.1)
    u2 = controller.update(timestamp_s=0.1, hands=pad_hands(), gesture=observation(0.1, "VICTORY", "CHANGE", "OPEN_PALM"))
    ch3 = controller._channel_map[GestureLabel.VICTORY]
    assert any(c.type is MusicCommandType.NOTE_ON and c.value == 64 and c.channel == ch3 for c in u2.commands)
    # Both voices active! Polyphony!
    assert len(controller.active_voices) == 2
    assert u2.state.is_playing is True

    # t = 0.4: Voice 1 (note 60) expires, Voice 2 (note 64) still playing
    clock.advance(0.3)
    u3 = controller.update(timestamp_s=0.4, hands=pad_hands(), gesture=observation(0.4, "VICTORY", None))
    assert any(c.type is MusicCommandType.NOTE_OFF and c.value == 60 and c.channel == ch1 for c in u3.commands)
    assert len(controller.active_voices) == 1
    assert controller.active_voices[0].note == 64

    # t = 0.5: Voice 2 (note 64) expires
    clock.advance(0.1)
    u4 = controller.update(timestamp_s=0.5, hands=pad_hands(), gesture=observation(0.5, "VICTORY", None))
    assert any(c.type is MusicCommandType.NOTE_OFF and c.value == 64 and c.channel == ch3 for c in u4.commands)
    assert len(controller.active_voices) == 0
    assert u4.state.is_playing is False
    controller.shutdown()


def test_pad_controller_repeat_mode():
    p = pad_profile(
        [{"type": "PLAY_NOTE", "note": 60, "instrument": "PIANO",
          "duration": {"unit": "MS", "value": 40},
          "repeat": {"enabled": True, "interval": {"unit": "MS", "value": 100}}}],
    )
    clock = MockClock(0.0)
    scheduler = NoteScheduler(clock=clock, auto_start=False)
    controller = GesturePadController(p, scheduler=scheduler, clock=clock)
    controller.bootstrap()

    # t = 0.0: Start
    u1 = controller.update(timestamp_s=0.0, hands=pad_hands(), gesture=observation(0.0, "OPEN_PALM", "ENTER"))
    assert any(c.type is MusicCommandType.NOTE_ON and c.value == 60 for c in u1.commands)

    # t = 0.04: Note Off for first trigger
    clock.advance(0.04)
    u2 = controller.update(timestamp_s=0.04, hands=pad_hands(), gesture=observation(0.04, "OPEN_PALM", None))
    assert any(c.type is MusicCommandType.NOTE_OFF and c.value == 60 for c in u2.commands)

    # t = 0.10: Repeat fires! Next Note On
    clock.advance(0.06)
    u3 = controller.update(timestamp_s=0.10, hands=pad_hands(), gesture=observation(0.10, "OPEN_PALM", None))
    assert any(c.type is MusicCommandType.NOTE_ON and c.value == 60 for c in u3.commands)

    # Release gesture -> Repeat cancelled
    clock.advance(0.02)
    u4 = controller.update(timestamp_s=0.12, hands=pad_hands(), gesture=observation(0.12, "UNKNOWN", "EXIT", "OPEN_PALM"))

    # Advance past next repeat interval: no repeat fires
    clock.advance(0.2)
    u5 = controller.update(timestamp_s=0.32, hands=pad_hands(), gesture=observation(0.32, "UNKNOWN", None))
    assert not any(c.type is MusicCommandType.NOTE_ON for c in u5.commands)
    controller.shutdown()


def test_pad_controller_stop_all_action():
    p = pad_profile([
        {"type": "PLAY_NOTE", "note": 60, "instrument": "PIANO", "duration": {"unit": "MS", "value": 500}},
        {"type": "STOP_ALL"},
    ])
    clock = MockClock(0.0)
    scheduler = NoteScheduler(clock=clock, auto_start=False)
    controller = GesturePadController(p, scheduler=scheduler, clock=clock)
    controller.bootstrap()

    # Start note on OPEN_PALM
    controller.update(timestamp_s=0.0, hands=pad_hands(), gesture=observation(0.0, "OPEN_PALM", "ENTER"))
    assert len(controller.active_voices) == 1

    # FIST (STOP_ALL)
    u_stop = controller.update(timestamp_s=0.1, hands=pad_hands(), gesture=observation(0.1, "FIST", "CHANGE", "OPEN_PALM"))

    # Active note turned off
    assert any(c.type is MusicCommandType.NOTE_OFF and c.value == 60 for c in u_stop.commands)
    # All notes off CC 123 emitted
    assert any(c.type is MusicCommandType.ALL_NOTES_OFF for c in u_stop.commands)
    # State reset
    assert len(controller.active_voices) == 0
    assert u_stop.state.is_playing is False

    controller.shutdown()


def test_pad_controller_shutdown_safety():
    p = pad_profile()
    clock = MockClock(0.0)
    controller = GesturePadController(p, clock=clock)
    controller.bootstrap()
    controller.update(timestamp_s=0.0, hands=pad_hands(), gesture=observation(0.0, "OPEN_PALM", "ENTER"))

    # Shutdown
    shutdown_update = controller.shutdown()
    assert controller.closed is True
    assert shutdown_update.state.is_playing is False

    # Second shutdown is idempotent
    second = controller.shutdown()
    assert second.commands == ()

    # Update after shutdown raises RuntimeError
    with pytest.raises(RuntimeError, match="controller has been shut down"):
        controller.update(timestamp_s=1.0, hands=pad_hands(), gesture=observation(1.0, "OPEN_PALM", None))


def test_music_session_gesture_pad_integration(tmp_path, monkeypatch):
    from test_music_session import session_runtime
    probe = session_runtime(monkeypatch, tmp_path)
    probe.phase = "pad"
    p = pad_profile([{"type": "PLAY_NOTE", "note": 60, "instrument": "PIANO", "duration": {"unit": "MS", "value": 100}}])

    session = MusicSession(MusicSessionConfig(probe.model, probe.soundfont, profile=p))
    state = session.start()
    assert state.mode is ProfileMode.GESTURE_PAD

    # service_pending runs safely
    assert session.service_pending() == ()

    # Clean stop
    session.stop()
    assert session.lifecycle is SessionLifecycle.STOPPED
