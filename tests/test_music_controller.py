"""Command lifecycle with accepted v0.2 gesture events and no hardware."""

import importlib.abc
import pickle
import random
import subprocess
import sys

import numpy as np
import pytest

from musicpower.gesture.models import (
    FingerState, FingerStates, GestureEvent, GestureEventType, GestureLabel,
    GesturePrediction, GestureStabilizerConfig, GestureUpdate,
)
from musicpower.gesture.stabilizer import GestureStabilizer
from musicpower.music.controller import AirInstrumentController
from musicpower.music.models import (
    HandMode, InstrumentId, MusicCommandType, MusicControllerConfig, PitchMode,
    RoutedHands,
)
from musicpower.vision.models import HandFrame, normalize_landmarks


def hand(y, label="Right"):
    raw = np.zeros((21, 3), dtype=np.float32)
    raw[:, 0] = 0.25 if label == "Right" else 0.75
    raw[:, 1] = y
    raw[9, 0] += 0.1
    return HandFrame(0, label, raw, normalize_landmarks(raw), raw[0])


def prediction(label, score=1.0):
    return GesturePrediction(label, score, FingerStates(*([FingerState.AMBIGUOUS] * 4)))


def gesture(timestamp, label=GestureLabel.OPEN_PALM, event=None,
            previous=GestureLabel.UNKNOWN, raw_label=None):
    raw = prediction(label if raw_label is None else raw_label)
    transition = None if event is None else GestureEvent(event, timestamp, previous, label)
    return GestureUpdate(timestamp, raw, label, transition)


def update(controller, timestamp, label=GestureLabel.OPEN_PALM, event=None,
           play_y=0.5, expression_y=None, previous=GestureLabel.UNKNOWN, raw_label=None):
    return controller.update(
        timestamp_s=timestamp,
        hands=RoutedHands(None if play_y is None else hand(play_y),
                          None if expression_y is None else hand(expression_y, "Left")),
        gesture=gesture(timestamp, label, event, previous, raw_label),
    )


def commands(result):
    return tuple((c.type.value, c.value, c.velocity) for c in result.commands)


@pytest.mark.parametrize("mode, expression", [(HandMode.TWO_HAND, 0), (HandMode.ONE_HAND, 100)])
def test_bootstrap_initial_state_and_exact_order(mode, expression):
    controller = AirInstrumentController(MusicControllerConfig(hand_mode=mode))
    result = controller.bootstrap()
    assert commands(result) == (("PROGRAM_CHANGE", 0, None),
                                ("PITCH_BEND", 8192, None),
                                ("EXPRESSION", expression, None))
    assert result.state.instrument is InstrumentId.PIANO
    assert result.state.pitch_mode is PitchMode.SCALE
    assert result.state.hand_mode is mode
    assert result.state.expression_value == expression
    assert result.state.is_playing is False and result.state.active_note is None
    assert not result.state.play_hand_detected and not result.state.expression_hand_detected
    assert controller.bootstrap() == result


def test_open_palm_event_starts_scale_and_repeated_stable_frames_do_not_retrigger():
    controller = AirInstrumentController()
    assert commands(update(controller, 0)) == ()  # Stable state without new event is insufficient.
    started = update(controller, 0.12, event=GestureEventType.ENTER)
    assert commands(started) == (("NOTE_ON", 67, 100),)
    assert started.state.is_playing and started.state.active_note == 67
    assert started.state.display_note == "G4" and started.state.cents_offset == 0
    assert commands(update(controller, 0.24)) == ()


@pytest.mark.parametrize("label, event", [
    (GestureLabel.FIST, GestureEventType.CHANGE),
    (GestureLabel.UNKNOWN, GestureEventType.EXIT),
])
def test_fist_or_exit_stops_note_then_resets_bend(label, event):
    controller = AirInstrumentController()
    update(controller, 0, event=GestureEventType.ENTER)
    result = update(controller, 0.2, label, event, previous=GestureLabel.OPEN_PALM)
    assert commands(result) == (("NOTE_OFF", 67, None), ("PITCH_BEND", 8192, None))
    assert not result.state.is_playing and result.state.active_note is None
    assert result.state.display_note is None and result.state.cents_offset is None


def test_scale_changes_note_off_before_note_on_and_can_jump_many_notes():
    controller = AirInstrumentController()
    assert commands(update(controller, 0, event=GestureEventType.ENTER, play_y=0.9)) == (
        ("NOTE_ON", 48, 100),)
    result = update(controller, 10, play_y=0.1)
    assert commands(result) == (("NOTE_OFF", 48, None), ("NOTE_ON", 84, 100))


def test_scale_controller_uses_smoothing_and_hysteresis():
    controller = AirInstrumentController()
    # Center of cell 7 -> C4. Raw float32 precision does not move the chosen cell.
    start_y = 0.85 - 0.7 * (7 / 21)
    update(controller, 0, event=GestureEventType.ENTER, play_y=start_y)
    # Beyond nominal midpoint but below hysteresis margin: remain C4.
    result = update(controller, 10, play_y=0.85 - 0.7 * (7.6 / 21))
    assert result.state.active_note == 60 and commands(result) == ()
    result = update(controller, 20, play_y=0.85 - 0.7 * (7.7 / 21))
    assert commands(result) == (("NOTE_OFF", 60, None), ("NOTE_ON", 62, 100))


def test_continuous_start_movement_stop_and_equal_time():
    controller = AirInstrumentController()
    update(controller, 0, GestureLabel.INDEX_UP, GestureEventType.ENTER)
    started = update(controller, 0.1, event=GestureEventType.CHANGE)
    assert commands(started) == (("PITCH_BEND", 8192, None), ("NOTE_ON", 66, 100))
    assert started.state.display_note == "F#4" and started.state.cents_offset == 0
    assert commands(update(controller, 0.1, play_y=0.1)) == ()
    assert commands(update(controller, 10, play_y=0.1)) == (("PITCH_BEND", 16383, None),)
    assert commands(update(controller, 11, play_y=0.1)) == ()
    stopped = update(controller, 12, GestureLabel.FIST, GestureEventType.CHANGE)
    assert commands(stopped) == (("NOTE_OFF", 66, None), ("PITCH_BEND", 8192, None))


def test_instrument_cycle_defaults_silence_and_no_repeated_switch():
    controller = AirInstrumentController()
    update(controller, 0, event=GestureEventType.ENTER)
    expected = [(InstrumentId.VIOLIN, 40, PitchMode.CONTINUOUS),
                (InstrumentId.ACOUSTIC_GUITAR, 25, PitchMode.SCALE),
                (InstrumentId.FLUTE, 73, PitchMode.CONTINUOUS),
                (InstrumentId.CELLO, 42, PitchMode.CONTINUOUS),
                (InstrumentId.PIANO, 0, PitchMode.SCALE)]
    for i, (instrument, program, mode) in enumerate(expected):
        result = update(controller, i + 1, GestureLabel.VICTORY, GestureEventType.CHANGE)
        prefix = (("NOTE_OFF", 67, None),) if i == 0 else ()
        assert commands(result) == prefix + (("PITCH_BEND", 8192, None),
                                              ("PROGRAM_CHANGE", program, None))
        assert result.state.instrument is instrument and result.state.pitch_mode is mode
        assert result.state.active_note is None and not result.state.is_playing
        assert commands(update(controller, i + 1.1, GestureLabel.VICTORY)) == ()
        # Raw OPEN jitter cannot restart a switched instrument.
        assert commands(update(controller, i + 1.2, GestureLabel.VICTORY,
                               raw_label=GestureLabel.OPEN_PALM)) == ()


def test_mode_switch_stops_and_requires_new_open_event():
    controller = AirInstrumentController()
    update(controller, 0, event=GestureEventType.ENTER)
    switched = update(controller, 0.2, GestureLabel.INDEX_UP, GestureEventType.CHANGE)
    assert commands(switched) == (("NOTE_OFF", 67, None), ("PITCH_BEND", 8192, None))
    assert switched.state.instrument is InstrumentId.PIANO
    assert switched.state.pitch_mode is PitchMode.CONTINUOUS
    assert commands(update(controller, 0.3, GestureLabel.INDEX_UP)) == ()
    assert commands(update(controller, 0.4)) == ()
    started = update(controller, 0.5, event=GestureEventType.CHANGE)
    assert commands(started) == (("PITCH_BEND", 8192, None), ("NOTE_ON", 66, 100))
    back = update(controller, 0.6, GestureLabel.INDEX_UP, GestureEventType.CHANGE)
    assert back.state.pitch_mode is PitchMode.SCALE


def test_play_hand_absence_holds_pitch_until_true_stabilized_exit():
    controller = AirInstrumentController()
    update(controller, 0, event=GestureEventType.ENTER)
    missing = update(controller, 0.1, play_y=None, raw_label=GestureLabel.UNKNOWN)
    assert missing.state.active_note == 67 and commands(missing) == ()
    assert not missing.state.play_hand_detected
    exited = update(controller, 0.3, GestureLabel.UNKNOWN, GestureEventType.EXIT, play_y=None)
    assert commands(exited) == (("NOTE_OFF", 67, None), ("PITCH_BEND", 8192, None))


def test_open_event_without_play_hand_does_not_invent_pitch_or_start_later_without_event():
    controller = AirInstrumentController()
    assert commands(update(controller, 0, event=GestureEventType.ENTER, play_y=None)) == ()
    assert commands(update(controller, 0.1, play_y=0.5)) == ()


def test_expression_independent_mapping_smoothing_and_command_deduplication():
    controller = AirInstrumentController()
    first = update(controller, 0, GestureLabel.FIST, expression_y=0.9)
    assert first.state.expression_value == 0 and commands(first) == ()
    moved = update(controller, 0.12, GestureLabel.FIST, expression_y=0.1)
    assert moved.state.expression_value == 80
    assert commands(moved) == (("EXPRESSION", 80, None),)
    equal = update(controller, 0.12, GestureLabel.FIST, expression_y=0.9)
    assert equal.state.expression_value == 80 and commands(equal) == ()
    assert equal.state.expression_hand_detected


def test_expression_hold_linear_fade_zero_and_duplicate_timestamp():
    controller = AirInstrumentController()
    assert commands(update(controller, 0, GestureLabel.FIST, expression_y=0.1)) == (
        ("EXPRESSION", 127, None),)
    held = update(controller, 0.18, GestureLabel.FIST)
    assert held.state.expression_value == 127 and commands(held) == ()
    faded = update(controller, 0.355, GestureLabel.FIST)
    assert faded.state.expression_value == 64
    assert commands(faded) == (("EXPRESSION", 64, None),)
    assert commands(update(controller, 0.355, GestureLabel.FIST)) == ()
    zero = update(controller, 0.53, GestureLabel.FIST)
    assert zero.state.expression_value == 0 and commands(zero) == (("EXPRESSION", 0, None),)
    assert commands(update(controller, 10, GestureLabel.FIST)) == ()


def test_expression_return_resumes_smoothing_from_faded_value():
    controller = AirInstrumentController()
    update(controller, 0, GestureLabel.FIST, expression_y=0.1)
    update(controller, 0.53, GestureLabel.FIST)
    returned = update(controller, 0.53, GestureLabel.FIST, expression_y=0.1)
    assert returned.state.expression_value == 0 and commands(returned) == ()
    resumed = update(controller, 0.65, GestureLabel.FIST, expression_y=0.1)
    assert resumed.state.expression_value == 80
    assert commands(resumed) == (("EXPRESSION", 80, None),)


def test_two_hand_expression_never_falls_back_to_play_hand():
    controller = AirInstrumentController()
    result = update(controller, 0, event=GestureEventType.ENTER, play_y=0.1)
    assert result.state.active_note == 84 and result.state.expression_value == 0
    assert not result.state.expression_hand_detected
    assert all(c.type is not MusicCommandType.EXPRESSION for c in result.commands)


def test_one_hand_fixed_expression_has_no_loss_timer_or_command_spam():
    controller = AirInstrumentController(MusicControllerConfig(hand_mode=HandMode.ONE_HAND))
    controller.bootstrap()
    for i, y in enumerate([0.1, None, 0.9, None]):
        result = update(controller, i, GestureLabel.FIST, expression_y=y)
        assert result.state.expression_value == 100 and not result.state.expression_hand_detected
        assert commands(result) == ()


def test_configured_velocity_and_one_hand_expression_are_consumed():
    controller = AirInstrumentController(MusicControllerConfig(
        hand_mode=HandMode.ONE_HAND, one_hand_expression=90, note_velocity=65,
    ))
    assert commands(controller.bootstrap())[-1] == ("EXPRESSION", 90, None)
    assert commands(update(controller, 0, event=GestureEventType.ENTER)) == (("NOTE_ON", 67, 65),)


@pytest.mark.parametrize("bad", [-0.1, float("nan"), float("inf"), float("-inf"), "0.2"])
def test_timestamp_validation_is_transactional_across_all_controller_state(bad):
    controller = AirInstrumentController()
    update(controller, 0, event=GestureEventType.ENTER, expression_y=0.1)
    update(controller, 0.1, expression_y=None)
    before = pickle.dumps(controller)
    with pytest.raises(ValueError):
        controller.update(timestamp_s=bad, hands=RoutedHands(hand(0.9), hand(0.9, "Left")),
                          gesture=gesture(0.2, GestureLabel.VICTORY, GestureEventType.CHANGE))
    assert pickle.dumps(controller) == before
    assert commands(update(controller, 0.1)) == ()


def test_arbitrary_first_and_equal_controller_timestamps_are_valid():
    controller = AirInstrumentController()
    first = update(controller, -10, event=GestureEventType.ENTER, play_y=0.9)
    equal = update(controller, -10, play_y=0.1)
    assert first.state.active_note == equal.state.active_note == 48
    assert commands(equal) == ()


@pytest.mark.parametrize("active", [False, True])
def test_shutdown_exact_safety_order_and_idempotency(active):
    controller = AirInstrumentController()
    if active:
        update(controller, 0, event=GestureEventType.ENTER)
    shutdown = controller.shutdown()
    expected = (("NOTE_OFF", 67, None),) if active else ()
    assert commands(shutdown) == expected + (("ALL_NOTES_OFF", None, None),
                                              ("PITCH_BEND", 8192, None))
    assert not shutdown.state.is_playing and shutdown.state.active_note is None
    again = controller.shutdown()
    assert again.state == shutdown.state and commands(again) == ()


def test_real_stabilizer_filters_raw_jitter_duplicate_time_and_transient_loss():
    stabilizer, controller = GestureStabilizer(), AirInstrumentController()
    for timestamp, label, score, expected_note in [
        (0, GestureLabel.OPEN_PALM, 1, None),
        (0, GestureLabel.OPEN_PALM, 1, None),
        (0.12, GestureLabel.OPEN_PALM, 1, 67),
        (0.13, GestureLabel.VICTORY, 1, 67),
        (0.14, GestureLabel.OPEN_PALM, 1, 67),
        (0.15, GestureLabel.OPEN_PALM, 0.1, 67),
        (0.16, GestureLabel.OPEN_PALM, 1, 67),
        (0.2, GestureLabel.UNKNOWN, 0, 67),
        (0.38, GestureLabel.UNKNOWN, 0, None),
    ]:
        stable = stabilizer.update(prediction(label, score), timestamp)
        result = controller.update(timestamp_s=timestamp, hands=RoutedHands(hand(0.5), None),
                                   gesture=stable)
        assert result.state.active_note == expected_note
        assert result.state.instrument is InstrumentId.PIANO


def test_monophony_through_seeded_real_stabilized_transition_sequence():
    rng = random.Random(20404)
    stabilizer = GestureStabilizer(GestureStabilizerConfig(activation_dwell_s=0,
                                                         release_dwell_s=0))
    controller = AirInstrumentController()
    active = set()

    def consume(result):
        for command in result.commands:
            if command.type is MusicCommandType.NOTE_ON:
                assert not active, "NOTE_ON arrived before old note was stopped"
                active.add(command.value)
            elif command.type is MusicCommandType.NOTE_OFF:
                assert command.value in active
                active.remove(command.value)
            elif command.type is MusicCommandType.ALL_NOTES_OFF:
                active.clear()
            assert len(active) <= 1
        assert active == ({result.state.active_note} if result.state.is_playing else set())

    consume(controller.bootstrap())
    for i in range(300):
        timestamp = (i // 2) * 0.05  # Real new observations may share timestamps.
        label = rng.choice(tuple(GestureLabel))
        stable = stabilizer.update(prediction(label), timestamp)
        result = controller.update(
            timestamp_s=timestamp,
            hands=RoutedHands(hand(rng.choice([0.1, 0.5, 0.9])) if rng.random() > 0.1 else None,
                              hand(rng.choice([0.1, 0.5, 0.9]), "Left") if rng.random() > 0.3 else None),
            gesture=stable,
        )
        consume(result)
    consume(controller.shutdown())
    consume(controller.shutdown())


def test_music_import_and_bootstrap_need_no_optional_runtime_dependencies():
    # Block imports rather than merely checking source text. No camera/audio objects are created.
    script = '''
import importlib.abc, sys
class BlockRuntime(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'cv2', 'mediapipe', 'fluidsynth', 'PIL'}:
            raise AssertionError('Runtime dependency imported: ' + fullname)
sys.meta_path.insert(0, BlockRuntime())
from musicpower.music import AirInstrumentController
controller = AirInstrumentController()
assert not controller.bootstrap().state.is_playing
assert not controller.shutdown().state.is_playing
print('pure core OK')
'''
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "pure core OK"


@pytest.mark.parametrize("instrument, pitch_mode, program", [
    (InstrumentId.PIANO, PitchMode.SCALE, 0),
    (InstrumentId.VIOLIN, PitchMode.CONTINUOUS, 40),
    (InstrumentId.ACOUSTIC_GUITAR, PitchMode.SCALE, 25),
    (InstrumentId.FLUTE, PitchMode.CONTINUOUS, 73),
    (InstrumentId.CELLO, PitchMode.CONTINUOUS, 42),
])
@pytest.mark.parametrize("hand_mode, expression", [
    (HandMode.TWO_HAND, 0), (HandMode.ONE_HAND, 100),
])
def test_initial_instrument_state_and_bootstrap(instrument, pitch_mode, program,
                                              hand_mode, expression):
    controller = AirInstrumentController(MusicControllerConfig(
        initial_instrument=instrument, hand_mode=hand_mode,
    ))
    result = controller.bootstrap()
    assert result.state.instrument is instrument
    assert result.state.pitch_mode is pitch_mode
    assert result.state.hand_mode is hand_mode
    assert result.state.expression_value == expression
    assert result.state.is_playing is False
    assert result.state.active_note is None
    assert result.state.display_note is None
    assert result.state.cents_offset is None
    assert not result.state.play_hand_detected
    assert not result.state.expression_hand_detected
    assert commands(result) == (
        ("PROGRAM_CHANGE", program, None),
        ("PITCH_BEND", 8192, None),
        ("EXPRESSION", expression, None),
    )
    assert controller.bootstrap() == result


@pytest.mark.parametrize("initial, next_instrument, next_mode, next_program", [
    (InstrumentId.PIANO, InstrumentId.VIOLIN, PitchMode.CONTINUOUS, 40),
    (InstrumentId.VIOLIN, InstrumentId.ACOUSTIC_GUITAR, PitchMode.SCALE, 25),
    (InstrumentId.ACOUSTIC_GUITAR, InstrumentId.FLUTE, PitchMode.CONTINUOUS, 73),
    (InstrumentId.FLUTE, InstrumentId.CELLO, PitchMode.CONTINUOUS, 42),
    (InstrumentId.CELLO, InstrumentId.PIANO, PitchMode.SCALE, 0),
])
@pytest.mark.parametrize("event", [GestureEventType.ENTER, GestureEventType.CHANGE])
def test_initial_instrument_victory_advances_from_selected_profile(
        initial, next_instrument, next_mode, next_program, event):
    controller = AirInstrumentController(MusicControllerConfig(initial_instrument=initial))
    controller.bootstrap()
    switched = update(controller, 0, GestureLabel.VICTORY, event)
    assert switched.state.instrument is next_instrument
    assert switched.state.pitch_mode is next_mode
    assert not switched.state.is_playing and switched.state.active_note is None
    assert commands(switched) == (
        ("PITCH_BEND", 8192, None),
        ("PROGRAM_CHANGE", next_program, None),
    )
    held = update(controller, 0.1, GestureLabel.VICTORY)
    assert held.state.instrument is next_instrument
    assert held.state.pitch_mode is next_mode
    assert commands(held) == ()
