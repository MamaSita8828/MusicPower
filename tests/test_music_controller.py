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


# B2 additions below. Existing release assertions above are unchanged.

def b2_profile(*bindings):
    from musicpower.config import default_air_profile, profile_to_dict, validate_profile
    d = profile_to_dict(default_air_profile())
    d["bindings"] = [{"id": f"binding-{label}", "gesture": label, "action": action}
                     for label, action in bindings]
    return validate_profile(d)


@pytest.mark.parametrize("play", [GestureLabel.OPEN_PALM, GestureLabel.FIST,
                                 GestureLabel.VICTORY, GestureLabel.INDEX_UP])
def test_b2_custom_play_gate_tracks_pitch_and_releases_on_none(play):
    stop = next(label for label in (GestureLabel.OPEN_PALM, GestureLabel.FIST) if label is not play)
    controller = AirInstrumentController(profile=b2_profile(
        (play.value, {"type": "PLAY_AIR"}), (stop.value, {"type": "NONE"}),
    ))
    assert commands(update(controller, 0, play, GestureEventType.ENTER, play_y=0.9)) == (
        ("NOTE_ON", 48, 100),)
    assert commands(update(controller, 1, play, play_y=0.1)) == (
        ("NOTE_OFF", 48, None), ("NOTE_ON", 84, 100))
    assert commands(update(controller, 2, play, play_y=0.1)) == ()
    ended = update(controller, 3, stop, GestureEventType.CHANGE, previous=play)
    assert commands(ended) == (("NOTE_OFF", 84, None), ("PITCH_BEND", 8192, None))
    assert not ended.state.is_playing and ended.state.active_note is None
    assert commands(update(controller, 4, stop)) == ()


@pytest.mark.parametrize("stop", ["OPEN_PALM", "FIST", "VICTORY", "INDEX_UP"])
def test_b2_custom_stop_binding_has_no_accidental_instrument_switch(stop):
    play = "FIST" if stop != "FIST" else "VICTORY"
    controller = AirInstrumentController(profile=b2_profile(
        (play, {"type": "PLAY_AIR"}), (stop, {"type": "STOP_ALL"}),
    ))
    update(controller, 0, GestureLabel(play), GestureEventType.ENTER)
    result = update(controller, 1, GestureLabel(stop), GestureEventType.CHANGE,
                    previous=GestureLabel(play))
    assert commands(result) == (("NOTE_OFF", 67, None), ("PITCH_BEND", 8192, None))
    assert result.state.instrument is InstrumentId.PIANO
    assert result.state.pitch_mode is PitchMode.SCALE


def test_b2_next_set_toggle_and_hold_use_actions_not_gesture_identity():
    controller = AirInstrumentController(profile=b2_profile(
        ("FIST", {"type": "PLAY_AIR"}),
        ("OPEN_PALM", {"type": "SET_INSTRUMENT", "instrument": "CELLO"}),
        ("INDEX_UP", {"type": "NEXT_INSTRUMENT"}),
        ("VICTORY", {"type": "TOGGLE_PITCH_MODE"}),
    ))
    update(controller, 0, GestureLabel.FIST, GestureEventType.ENTER)
    selected = update(controller, 1, GestureLabel.OPEN_PALM, GestureEventType.CHANGE)
    assert commands(selected) == (("NOTE_OFF", 67, None), ("PITCH_BEND", 8192, None),
                                  ("PROGRAM_CHANGE", 42, None))
    assert selected.state.instrument is InstrumentId.CELLO
    assert selected.state.pitch_mode is PitchMode.CONTINUOUS
    assert commands(update(controller, 2)) == ()
    cycled = update(controller, 3, GestureLabel.INDEX_UP, GestureEventType.CHANGE)
    assert commands(cycled) == (("PITCH_BEND", 8192, None), ("PROGRAM_CHANGE", 0, None))
    toggled = update(controller, 4, GestureLabel.VICTORY, GestureEventType.CHANGE)
    assert commands(toggled) == (("PITCH_BEND", 8192, None),)
    assert toggled.state.pitch_mode is PitchMode.CONTINUOUS
    started = update(controller, 5, GestureLabel.FIST, GestureEventType.CHANGE)
    assert commands(started) == (("PITCH_BEND", 8192, None), ("NOTE_ON", 66, 100))
    assert commands(update(controller, 6, GestureLabel.FIST, play_y=0.1)) == (
        ("PITCH_BEND", 16381, None),)  # Existing tau=0.12 smoothing is still active.


def test_b2_play_to_play_is_continuous_and_unassigned_change_terminates():
    controller = AirInstrumentController(profile=b2_profile(
        ("FIST", {"type": "PLAY_AIR"}), ("VICTORY", {"type": "PLAY_AIR"}),
    ))
    update(controller, 0, GestureLabel.FIST, GestureEventType.ENTER)
    assert commands(update(controller, 1, GestureLabel.VICTORY, GestureEventType.CHANGE,
                           previous=GestureLabel.FIST)) == ()
    stopped = update(controller, 2, GestureLabel.INDEX_UP, GestureEventType.CHANGE,
                     previous=GestureLabel.VICTORY)
    assert commands(stopped) == (("NOTE_OFF", 67, None), ("PITCH_BEND", 8192, None))


def test_b2_none_does_not_play_or_switch_when_no_gate_is_active():
    controller = AirInstrumentController(profile=b2_profile(("OPEN_PALM", {"type": "NONE"})))
    result = update(controller, 0, event=GestureEventType.ENTER)
    assert commands(result) == () and not result.state.is_playing
    assert result.state.instrument is InstrumentId.PIANO


def test_b2_custom_play_missing_hand_does_not_start_later_on_hold():
    controller = AirInstrumentController(profile=b2_profile(("FIST", {"type": "PLAY_AIR"})))
    assert commands(update(controller, 0, GestureLabel.FIST, GestureEventType.ENTER,
                           play_y=None)) == ()
    assert commands(update(controller, 1, GestureLabel.FIST)) == ()
    update(controller, 2, GestureLabel.UNKNOWN, GestureEventType.EXIT)
    assert commands(update(controller, 3, GestureLabel.FIST, GestureEventType.ENTER)) == (
        ("NOTE_ON", 67, 100),)


def test_b2_custom_play_loss_and_return_preserve_stabilized_release_semantics():
    controller = AirInstrumentController(profile=b2_profile(("FIST", {"type": "PLAY_AIR"})))
    stabilizer = GestureStabilizer()
    seen = []
    for timestamp, label, present in [
        (0, GestureLabel.FIST, True), (0.12, GestureLabel.FIST, True),
        (0.2, GestureLabel.UNKNOWN, False), (0.3, GestureLabel.FIST, True),
        (0.4, GestureLabel.UNKNOWN, False), (0.59, GestureLabel.UNKNOWN, False),
        (0.7, GestureLabel.FIST, True), (0.83, GestureLabel.FIST, True),
    ]:
        g = stabilizer.update(prediction(label), timestamp)
        seen.append(controller.update(timestamp_s=timestamp,
            hands=RoutedHands(hand(0.5) if present else None, None), gesture=g))
    assert [r.state.active_note for r in seen] == [None, 67, 67, 67, 67, None, None, 67]
    assert commands(seen[2]) == commands(seen[3]) == commands(seen[4]) == ()
    assert commands(seen[5]) == (("NOTE_OFF", 67, None), ("PITCH_BEND", 8192, None))


@pytest.mark.parametrize("hand_mode", [HandMode.ONE_HAND, HandMode.TWO_HAND])
@pytest.mark.parametrize("roles", ["NORMAL", "SWAPPED"])
def test_b2_profile_roles_and_expression_keep_existing_hand_router(hand_mode, roles):
    from dataclasses import replace
    from musicpower.config import HandRoles, HandSettings
    from musicpower.music.hand_control import HandRoleRouter
    p = b2_profile(("FIST", {"type": "PLAY_AIR"}))
    p = replace(p, hands=HandSettings(hand_mode, HandRoles(roles)))
    controller = AirInstrumentController(profile=p)
    routed = HandRoleRouter().route((hand(0.1, "Right"), hand(0.9, "Left")),
                                    hand_mode, HandRoles(roles))
    result = controller.update(timestamp_s=0, hands=routed,
                               gesture=gesture(0, GestureLabel.FIST, GestureEventType.ENTER))
    assert result.state.active_note == (84 if roles == "NORMAL" else 48)
    assert result.state.hand_roles.value == roles
    assert result.state.expression_value == (100 if hand_mode is HandMode.ONE_HAND
                                              else 0 if roles == "NORMAL" else 127)


def test_b2_repeated_bootstrap_and_terminal_cleanup_keep_old_lifecycle():
    p = b2_profile(("FIST", {"type": "PLAY_AIR"}))
    controller = AirInstrumentController(profile=p)
    assert controller.bootstrap() == controller.bootstrap()
    update(controller, 0, GestureLabel.FIST, GestureEventType.ENTER)
    with pytest.raises(RuntimeError):
        controller.bootstrap()
    stopped = controller.shutdown()
    assert commands(stopped) == (("NOTE_OFF", 67, None), ("ALL_NOTES_OFF", None, None),
                                  ("PITCH_BEND", 8192, None))
    assert commands(controller.shutdown()) == ()
    with pytest.raises(RuntimeError):
        update(controller, 1, GestureLabel.FIST)
    assert not AirInstrumentController(profile=p).bootstrap().state.is_playing


def test_b2_invalid_profile_or_conflicting_config_rejected_before_runtime():
    from musicpower.config import ProfileValidationError, default_air_profile, profile_to_dict
    with pytest.raises(ProfileValidationError):
        AirInstrumentController(profile=profile_to_dict(default_air_profile()))
    with pytest.raises(ValueError, match="config.*profile"):
        AirInstrumentController(MusicControllerConfig(), profile=default_air_profile())
    with pytest.raises(ProfileValidationError, match="unsupported"):
        AirInstrumentController(profile=b2_profile(("FIST", {"type": "SET_PAN", "value": 64})))


def b2_release_controller_class():
    """Compile trusted immutable release source, never user/profile-supplied code."""
    from pathlib import Path
    source = subprocess.check_output([
        "git", "-C", str(Path(__file__).resolve().parents[1]), "show",
        "27e576db735df75f1ad7451704e0784cb7192562:src/musicpower/music/controller.py",
    ], text=True, encoding="utf-8")
    namespace = {"__name__": "musicpower.music._b2_verified_release", "__package__": "musicpower.music"}
    exec(compile(source, "v1.0/controller.py", "exec"), namespace)
    return namespace["AirInstrumentController"]


@pytest.mark.parametrize("initial", list(InstrumentId))
@pytest.mark.parametrize("mode", [HandMode.ONE_HAND, HandMode.TWO_HAND])
@pytest.mark.parametrize("roles", ["NORMAL", "SWAPPED"])
def test_b2_exact_command_and_state_trace_matches_verified_v10(initial, mode, roles):
    from musicpower.config import HandRoles, default_air_profile, profile_to_dict, validate_profile
    from musicpower.music.hand_control import HandRoleRouter
    d = profile_to_dict(default_air_profile())
    d["hands"] = {"mode": mode.value, "roles": roles}
    d["air_instrument"].update(initial_instrument=initial.value)
    del d["air_instrument"]["pitch_mode"]
    p = validate_profile(d)
    cfg = MusicControllerConfig(hand_mode=mode, hand_roles=HandRoles(roles), initial_instrument=initial)
    old = b2_release_controller_class()(cfg)
    new = AirInstrumentController(profile=p)
    assert old.bootstrap() == new.bootstrap()
    stabilizer, router = GestureStabilizer(), HandRoleRouter()
    sequence = [
        (0, "OPEN_PALM", 0.9, 0.1), (0, "OPEN_PALM", 0.9, 0.1),
        (0.12, "OPEN_PALM", 0.9, 0.1), (1, "OPEN_PALM", 0.1, 0.9),
        (1.1, "VICTORY", 0.5, 0.5), (1.15, "OPEN_PALM", 0.5, 0.5),
        (1.2, "UNKNOWN", None, None), (1.3, "OPEN_PALM", 0.5, 0.5),
        (2, "INDEX_UP", 0.5, 0.5), (2.13, "INDEX_UP", 0.5, 0.5),
        (3, "OPEN_PALM", 0.5, 0.5), (3.13, "OPEN_PALM", 0.5, 0.5),
        (4, "OPEN_PALM", 0.1, None), (4.18, "OPEN_PALM", 0.1, None),
        (4.53, "OPEN_PALM", 0.1, None),
        (5, "FIST", 0.5, 0.5), (5.13, "FIST", 0.5, 0.5),
        (6, "VICTORY", 0.5, 0.5), (6.13, "VICTORY", 0.5, 0.5),
        (7, "OPEN_PALM", 0.5, 0.5), (7.13, "OPEN_PALM", 0.5, 0.5),
        (8, "UNKNOWN", None, None), (8.19, "UNKNOWN", None, None),
        (9, "OPEN_PALM", 0.5, 0.5), (9.13, "OPEN_PALM", 0.5, 0.5),
    ]
    for timestamp, label, y_right, y_left in sequence:
        hands = tuple(h for h in (
            hand(y_right, "Right") if y_right is not None else None,
            hand(y_left, "Left") if y_left is not None else None,
        ) if h is not None)
        routed = router.route(hands, mode, HandRoles(roles))
        raw_label = GestureLabel(label) if routed.play is not None else GestureLabel.UNKNOWN
        g = stabilizer.update(prediction(raw_label), timestamp)
        assert old.update(timestamp_s=timestamp, hands=routed, gesture=g) == new.update(
            timestamp_s=timestamp, hands=routed, gesture=g), (timestamp, label, initial, mode, roles)
    assert old.shutdown() == new.shutdown()
    assert old.shutdown() == new.shutdown()


def test_b2_rapid_custom_transitions_never_leave_a_stale_or_overlapping_note():
    controller = AirInstrumentController(profile=b2_profile(
        ("FIST", {"type": "PLAY_AIR"}), ("VICTORY", {"type": "NONE"}),
        ("INDEX_UP", {"type": "SET_INSTRUMENT", "instrument": "VIOLIN"}),
        ("OPEN_PALM", {"type": "STOP_ALL"}),
    ))
    stabilizer = GestureStabilizer(GestureStabilizerConfig(activation_dwell_s=0, release_dwell_s=0))
    active = set()
    for i, label in enumerate((
        GestureLabel.FIST, GestureLabel.FIST, GestureLabel.VICTORY,
        GestureLabel.FIST, GestureLabel.INDEX_UP, GestureLabel.FIST,
        GestureLabel.UNKNOWN, GestureLabel.FIST, GestureLabel.OPEN_PALM,
    ) * 12):
        timestamp = (i // 2) * 0.01  # Equal-time different observations are legal.
        result = controller.update(timestamp_s=timestamp,
            hands=RoutedHands(hand(0.1 if i % 2 else 0.9), None),
            gesture=stabilizer.update(prediction(label), timestamp))
        for cmd in result.commands:
            if cmd.type is MusicCommandType.NOTE_ON:
                assert not active
                active.add(cmd.value)
            elif cmd.type is MusicCommandType.NOTE_OFF:
                assert cmd.value in active
                active.remove(cmd.value)
        assert active == ({result.state.active_note} if result.state.is_playing else set())
        if label in (GestureLabel.VICTORY, GestureLabel.UNKNOWN, GestureLabel.OPEN_PALM):
            assert not active
    assert not controller.shutdown().state.is_playing


def test_b2_duplicate_event_does_not_repeat_next_or_retrigger_continuous_note():
    controller = AirInstrumentController(profile=b2_profile(
        ("FIST", {"type": "PLAY_AIR"}), ("OPEN_PALM", {"type": "NEXT_INSTRUMENT"}),
    ))
    obs = gesture(0, GestureLabel.OPEN_PALM, GestureEventType.ENTER)
    first = controller.update(timestamp_s=0, hands=RoutedHands(hand(0.5), None), gesture=obs)
    again = controller.update(timestamp_s=1, hands=RoutedHands(hand(0.5), None), gesture=obs)
    assert first.state.instrument is again.state.instrument is InstrumentId.VIOLIN
    assert commands(again) == ()
    play_obs = gesture(2, GestureLabel.FIST, GestureEventType.CHANGE, GestureLabel.OPEN_PALM)
    started = controller.update(timestamp_s=2, hands=RoutedHands(hand(0.5), None), gesture=play_obs)
    assert commands(started) == (("PITCH_BEND", 8192, None), ("NOTE_ON", 66, 100))
    held = controller.update(timestamp_s=3, hands=RoutedHands(hand(0.5), None), gesture=play_obs)
    assert commands(held) == () and held.state.active_note == 66


def test_b2_selecting_current_instrument_stops_note_and_restores_instrument_pitch_default():
    controller = AirInstrumentController(profile=b2_profile(
        ("FIST", {"type": "PLAY_AIR"}),
        ("OPEN_PALM", {"type": "SET_INSTRUMENT", "instrument": "PIANO"}),
        ("VICTORY", {"type": "TOGGLE_PITCH_MODE"}),
    ))
    update(controller, 0, GestureLabel.VICTORY, GestureEventType.ENTER)
    update(controller, 1, GestureLabel.FIST, GestureEventType.CHANGE)
    result = update(controller, 2, GestureLabel.OPEN_PALM, GestureEventType.CHANGE)
    assert commands(result) == (("NOTE_OFF", 66, None), ("PITCH_BEND", 8192, None),
                                ("PROGRAM_CHANGE", 0, None))
    assert result.state.pitch_mode is PitchMode.SCALE and not result.state.is_playing


def test_b2_import_both_orders_without_native_runtime_imports():
    for first, second in (("musicpower.config", "musicpower.music.controller"),
                          ("musicpower.music.actions", "musicpower.config")):
        script = f'''
import importlib, importlib.abc, sys
class BlockRuntime(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {{'cv2', 'mediapipe', 'fluidsynth', 'PIL', 'PySide6'}}:
            raise AssertionError('Runtime dependency imported: ' + fullname)
sys.meta_path.insert(0, BlockRuntime())
importlib.import_module({first!r})
importlib.import_module({second!r})
from musicpower.config import default_air_profile
from musicpower.music.controller import AirInstrumentController
assert not AirInstrumentController(profile=default_air_profile()).bootstrap().state.is_playing
'''
        result = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
