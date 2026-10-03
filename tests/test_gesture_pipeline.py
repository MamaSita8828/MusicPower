"""Realtime gesture integration without camera, inference, windows or network."""

from dataclasses import asdict, fields, replace
import importlib

import cv2
import numpy as np
import pytest

from musicpower.gesture import (
    GestureEvent, GestureEventType, GestureLabel, GesturePrediction,
    GestureStabilizer, GestureUpdate, recognize_gesture, unknown_prediction,
)
from musicpower.vision.capture import CaptureState
from musicpower.vision.features import extract_features
from musicpower.vision.models import HandFrame, InvalidLandmarksError, normalize_landmarks
from musicpower.vision.motion import MotionEstimator
from musicpower.vision.storage import load_sample
from musicpower.vision.topology import HAND_CONNECTIONS
from test_pipeline import (
    assert_cleaned, assert_features_equal, camera_frame, drawing_calls, hand,
    runtime, stable_frames,
)


def gesture_hand(timestamp, label=GestureLabel.OPEN_PALM, *, wrist_x=0.4):
    """Real landmark geometry: straight fingers or two right-angle bends."""
    extended = {
        GestureLabel.OPEN_PALM: (5, 9, 13, 17),
        GestureLabel.FIST: (),
        GestureLabel.VICTORY: (5, 9),
        GestureLabel.INDEX_UP: (5,),
        GestureLabel.UNKNOWN: (5, 9, 13),  # Unmatched three-finger pose.
    }[label]
    frame = hand(timestamp, wrist_x=wrist_x)
    raw = frame.raw_landmarks.copy()
    for base in (5, 9, 13, 17):
        if base not in extended:
            raw[base + 1] = raw[base] + (0.0, 0.03, 0.0)
            raw[base + 2] = raw[base] + (0.03, 0.03, 0.0)
            raw[base + 3] = raw[base] + (0.03, 0.0, 0.0)
    return HandFrame(timestamp, frame.handedness, raw, normalize_landmarks(raw), raw[0])


def gesture_runtime(monkeypatch, tmp_path, frames, observations, keys=None, *, clocks=None):
    """Reuse v0.1 resource harness and observe real recognizer/stabilizer calls."""
    probe = runtime(monkeypatch, tmp_path, frames, observations, keys, clocks=clocks)
    probe.recognized = []
    probe.unknowns = []
    probe.stabilizers = []
    probe.stabilizer_configs = []
    probe.gesture_calls = []
    probe.gesture_updates = []

    def recognize(features):
        prediction = recognize_gesture(features)
        probe.recognized.append((features, prediction))
        return prediction

    def unknown():
        prediction = unknown_prediction()
        probe.unknowns.append(prediction)
        return prediction

    class Stabilizer(GestureStabilizer):
        def __init__(self, *args, **kwargs):
            self.reset_calls = 0
            probe.stabilizer_configs.append((args, kwargs))
            super().__init__(*args, **kwargs)
            probe.stabilizers.append(self)

        def reset(self):
            self.reset_calls += 1
            return super().reset()

        def update(self, prediction, timestamp_s):
            probe.gesture_calls.append((self, prediction, timestamp_s))
            result = super().update(prediction, timestamp_s)
            probe.gesture_updates.append(result)
            return result

    old_render = probe.app.render_debug_frame

    def render(bgr, hand_frame, features, state, label, fps, message=None,
               gesture_update=None, recognizer_mode=None):
        rendered = old_render(bgr, hand_frame, features, state, label, fps, message)
        probe.rendered[-1].gesture_update = gesture_update
        return rendered

    # These seams are absent before integration; real algorithms still execute.
    monkeypatch.setattr(probe.app, "recognize_gesture", recognize, raising=False)
    monkeypatch.setattr(probe.app, "unknown_prediction", unknown, raising=False)
    monkeypatch.setattr(probe.app, "GestureStabilizer", Stabilizer, raising=False)
    monkeypatch.setattr(probe.app, "render_debug_frame", render)
    return probe


def features_for(frame):
    return extract_features(frame, MotionEstimator().update(frame))


@pytest.mark.parametrize("label", list(GestureLabel))
def test_synthetic_landmarks_use_the_accepted_real_recognizer(label):
    assert recognize_gesture(features_for(gesture_hand(0.0, label))).label is label


def test_valid_new_sequences_recognize_and_stabilize_current_features_once(monkeypatch, tmp_path):
    frames = stable_frames(count=3)
    labels = [GestureLabel.OPEN_PALM, GestureLabel.FIST, GestureLabel.INDEX_UP]
    probe = gesture_runtime(monkeypatch, tmp_path, frames,
                            [gesture_hand(frame.timestamp_s, label)
                             for frame, label in zip(frames, labels)])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.recognized) == len(probe.gesture_calls) == 3
    assert probe.unknowns == []
    for view, (features, prediction), (_, sent, timestamp) in zip(
        probe.rendered, probe.recognized, probe.gesture_calls,
    ):
        assert features is view.features
        assert sent is prediction
        assert timestamp == features.timestamp_s
        assert view.gesture_update.raw is prediction
    assert [prediction.label for _, prediction in probe.recognized] == labels


def test_one_default_stabilizer_lives_for_the_whole_session(monkeypatch, tmp_path):
    frames = stable_frames(count=4)
    probe = gesture_runtime(monkeypatch, tmp_path, frames,
                            [gesture_hand(0.0), None, None, gesture_hand(0.15)])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.stabilizers) == 1
    assert probe.stabilizer_configs == [((), {})]
    assert all(instance is probe.stabilizers[0] for instance, _, _ in probe.gesture_calls)
    assert len(probe.gesture_calls) == 4
    assert probe.stabilizers[0].reset_calls == 1  # Constructor reset only.


def test_duplicate_older_and_idle_sequences_never_replay_gestures(monkeypatch, tmp_path):
    first, second, third = [camera_frame(seq, timestamp)
                            for seq, timestamp in ((0, 0.0), (4, 0.1), (19, 0.2))]
    probe = gesture_runtime(monkeypatch, tmp_path,
                            [first, second, second, None, first, third],
                            [gesture_hand(0.0), gesture_hand(0.1), gesture_hand(0.2)])
    assert probe.app.main(probe.argv) == 0
    assert [timestamp for _, _, timestamp in probe.gesture_calls] == [0.0, 0.1, 0.2]
    assert len(probe.recognized) == 3 and probe.unknowns == []
    assert len(probe.rendered) == 3 and len(probe.sleeps) == 3


@pytest.mark.parametrize("label", [GestureLabel.OPEN_PALM, GestureLabel.FIST,
                                   GestureLabel.VICTORY, GestureLabel.INDEX_UP])
def test_new_sequences_with_duplicate_timestamps_are_processed_without_advancing_dwell(
    monkeypatch, tmp_path, label,
):
    timestamps = [1.0, 1.0, 1.05, 1.119, 1.12]
    frames = [camera_frame(index, timestamp) for index, timestamp in enumerate(timestamps)]
    probe = gesture_runtime(monkeypatch, tmp_path, frames,
                            [gesture_hand(timestamp, label) for timestamp in timestamps],
                            clocks=[100.0, 200.0, 300.0, 400.0, 500.0])
    assert frames[1].sequence == frames[0].sequence + 1
    assert frames[1].timestamp_s == frames[0].timestamp_s
    assert probe.app.main(probe.argv) == 0
    assert probe.tracker_calls == timestamps
    assert probe.after_sequences == [-1, 0, 1, 2, 3]
    assert len(probe.recognized) == len(probe.gesture_calls) == len(probe.rendered) == 5
    assert [sent for _, _, sent in probe.gesture_calls] == timestamps
    assert [update.timestamp_s for update in probe.gesture_updates] == timestamps
    assert probe.unknowns == probe.sleeps == []
    for view, (features, raw), (_, sent, _) in zip(
        probe.rendered, probe.recognized, probe.gesture_calls,
    ):
        assert features is view.features
        assert raw.label is label and sent is raw
        assert view.gesture_update.raw is raw
    assert all(update.stable_label is GestureLabel.UNKNOWN and update.event is None
               for update in probe.gesture_updates[:-1])
    assert probe.gesture_updates[-1].event == GestureEvent(
        GestureEventType.ENTER, 1.12, GestureLabel.UNKNOWN, label,
    )
    assert_cleaned(probe)


@pytest.mark.parametrize("lost", [None, InvalidLandmarksError("unsafe scale")])
def test_hand_loss_sends_unknown_without_recognizing_stale_features(monkeypatch, tmp_path, lost):
    probe = gesture_runtime(monkeypatch, tmp_path, stable_frames(count=3),
                            [gesture_hand(0.0), lost, gesture_hand(0.1)])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.recognized) == 2 and len(probe.unknowns) == 1
    assert len(probe.gesture_calls) == 3
    update = probe.rendered[1].gesture_update
    assert update.raw is probe.unknowns[0]
    assert update.raw == unknown_prediction()
    assert update.timestamp_s == 0.05
    assert probe.rendered[1].hand is probe.rendered[1].features is None
    assert probe.updates[1] == (None, 0.05)
    assert probe.stabilizers[0].reset_calls == 1


@pytest.mark.parametrize("lost", [None, InvalidLandmarksError("unsafe scale")])
def test_motion_history_still_resets_on_hand_loss(monkeypatch, tmp_path, lost):
    probe = gesture_runtime(monkeypatch, tmp_path, stable_frames(count=4),
                            [gesture_hand(0.0), gesture_hand(0.05, wrist_x=0.5),
                             lost, gesture_hand(0.15, wrist_x=0.8)])
    assert probe.app.main(probe.argv) == 0
    assert np.linalg.norm(probe.rendered[1].features.wrist_velocity) > 0
    np.testing.assert_array_equal(probe.rendered[3].features.wrist_velocity, [0, 0, 0])
    assert probe.rendered[3].features.wrist_acceleration is None
    assert probe.rendered[2].gesture_update.raw == unknown_prediction()


def test_capture_receives_current_valid_features_independent_of_gestures(monkeypatch, tmp_path):
    frames = stable_frames(count=3)
    probe = gesture_runtime(monkeypatch, tmp_path, frames,
                            [gesture_hand(frame.timestamp_s) for frame in frames])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.gesture_calls) == len(probe.updates) == 3
    for (features, timestamp), view in zip(probe.updates, probe.rendered):
        assert features is view.features and timestamp == features.timestamp_s


def test_sustained_loss_exits_at_release_deadline_without_reset(monkeypatch, tmp_path):
    deadline = 0.2 + 0.18
    timestamps = [0.0, 0.12, 0.2, float(np.nextafter(deadline, -np.inf)), deadline, 0.5]
    frames = [camera_frame(index, timestamp) for index, timestamp in enumerate(timestamps)]
    probe = gesture_runtime(monkeypatch, tmp_path, frames,
                            [gesture_hand(0.0), gesture_hand(0.12)] + [None] * 4)
    assert probe.app.main(probe.argv) == 0
    assert len(probe.gesture_updates) == 6
    updates = probe.gesture_updates
    assert updates[1].event.type is GestureEventType.ENTER
    assert updates[2].stable_label is updates[3].stable_label is GestureLabel.OPEN_PALM
    assert updates[2].event is updates[3].event is None
    assert updates[4].event == GestureEvent(
        GestureEventType.EXIT, deadline, GestureLabel.OPEN_PALM, GestureLabel.UNKNOWN,
    )
    assert updates[4].stable_label is updates[5].stable_label is GestureLabel.UNKNOWN
    assert updates[5].event is None
    assert probe.stabilizers[0].reset_calls == 1


def test_transient_loss_preserves_stable_gesture_and_cancels_exit(monkeypatch, tmp_path):
    timestamps = [0.0, 0.12, 0.2, 0.3, 0.4]
    frames = [camera_frame(index, timestamp) for index, timestamp in enumerate(timestamps)]
    probe = gesture_runtime(monkeypatch, tmp_path, frames,
                            [gesture_hand(0.0), gesture_hand(0.12), None,
                             gesture_hand(0.3), gesture_hand(0.4)])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.gesture_updates) == 5
    assert all(update.stable_label is GestureLabel.OPEN_PALM
               for update in probe.gesture_updates[1:])
    assert all(update.event is None for update in probe.gesture_updates[2:])
    assert probe.stabilizers[0].reset_calls == 1


def test_known_gesture_transition_emits_change_after_activation_dwell(monkeypatch, tmp_path):
    deadline = 0.2 + 0.12
    timestamps = [0.0, 0.12, 0.2, float(np.nextafter(deadline, -np.inf)), deadline]
    frames = [camera_frame(index, timestamp) for index, timestamp in enumerate(timestamps)]
    labels = [GestureLabel.FIST] * 2 + [GestureLabel.VICTORY] * 3
    probe = gesture_runtime(monkeypatch, tmp_path, frames,
                            [gesture_hand(timestamp, label)
                             for timestamp, label in zip(timestamps, labels)])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.gesture_updates) == 5
    assert probe.gesture_updates[1].stable_label is GestureLabel.FIST
    assert probe.gesture_updates[3].stable_label is GestureLabel.FIST
    assert probe.gesture_updates[3].event is None
    assert probe.gesture_updates[-1].event == GestureEvent(
        GestureEventType.CHANGE, deadline, GestureLabel.FIST, GestureLabel.VICTORY,
    )


def test_no_new_frame_does_not_invent_unknown_or_advance_release(monkeypatch, tmp_path):
    first, active, lost, later = [camera_frame(index, timestamp)
                                 for index, timestamp in enumerate((0.0, 0.12, 0.2, 0.21))]
    probe = gesture_runtime(monkeypatch, tmp_path,
                            [first, active, lost, None, lost, None, later],
                            [gesture_hand(0.0), gesture_hand(0.12), None, None],
                            clocks=[0.0, 0.12, 0.2, 10.0, 20.0, 30.0, 40.0])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.unknowns) == 2 and len(probe.recognized) == 2
    assert [timestamp for _, _, timestamp in probe.gesture_calls] == [0.0, 0.12, 0.2, 0.21]
    assert probe.gesture_updates[-1].stable_label is GestureLabel.OPEN_PALM
    assert probe.gesture_updates[-1].event is None


def test_no_new_frame_does_not_advance_activation(monkeypatch, tmp_path):
    first, later = camera_frame(0, 0.0), camera_frame(1, 0.05)
    probe = gesture_runtime(monkeypatch, tmp_path, [first, None, first, None, later],
                            [gesture_hand(0.0), gesture_hand(0.05)],
                            clocks=[0.0, 10.0, 20.0, 30.0, 40.0])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.recognized) == len(probe.gesture_updates) == 2
    assert probe.unknowns == []
    assert all(update.stable_label is GestureLabel.UNKNOWN and update.event is None
               for update in probe.gesture_updates)


def test_camera_timestamp_drives_gestures_not_feature_or_wall_clock(monkeypatch, tmp_path):
    probe = gesture_runtime(monkeypatch, tmp_path, stable_frames(count=3),
                            [gesture_hand(10.0), gesture_hand(10.05), gesture_hand(10.1)],
                            clocks=[100.0, 200.0, 300.0])
    assert probe.app.main(probe.argv) == 0
    assert [timestamp for _, _, timestamp in probe.gesture_calls] == [0.0, 0.05, 0.1]
    assert [features.timestamp_s for features, _ in probe.recognized] == [10.0, 10.05, 10.1]
    assert all(update.stable_label is GestureLabel.UNKNOWN for update in probe.gesture_updates)


def test_space_capture_of_unknown_pose_keeps_user_label_and_saves_once(monkeypatch, tmp_path):
    frames = stable_frames(count=20)
    probe = gesture_runtime(monkeypatch, tmp_path, frames,
                            [gesture_hand(frame.timestamp_s, GestureLabel.UNKNOWN)
                             for frame in frames], [32] + [-1] * 18 + [ord("q")])
    saves, real_save = [], probe.app.save_sample

    def save(sample, root):
        saves.append(sample)
        return real_save(sample, root)

    monkeypatch.setattr(probe.app, "save_sample", save)
    assert probe.app.main(probe.argv + ["--label", "MY_EXPLICIT_LABEL"]) == 0
    assert len(probe.gesture_updates) == 20
    assert all(update.raw.label is update.stable_label is GestureLabel.UNKNOWN
               for update in probe.gesture_updates)
    assert probe.requests == [("MY_EXPLICIT_LABEL", 0.0)]
    assert len(saves) == len(probe.samples) == 1
    assert probe.capture.state is CaptureState.ACCEPTED
    assert sorted(path.suffix for path in probe.data_dir.iterdir()) == [".json", ".npz"]
    loaded = load_sample(next(probe.data_dir.glob("*.json")))
    assert loaded.schema_version == "0.1" and loaded.label == "MY_EXPLICIT_LABEL"
    assert loaded.capture_timestamp_s == 0.5
    assert loaded.features.timestamp_s == 0.05
    assert_features_equal(loaded.features, saves[0].features)
    assert_cleaned(probe)


def test_space_during_idle_still_requests_current_displayed_timestamp(monkeypatch, tmp_path):
    probe = gesture_runtime(monkeypatch, tmp_path, [camera_frame(0, 0.0), None, None],
                            [None], [-1, 32, ord("q")], clocks=[0.0, 10.0, 20.0])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.gesture_calls) == 1 and len(probe.unknowns) == 1
    assert probe.requests == [("OPEN_PALM", 0.0)]
    assert probe.capture.state is CaptureState.CAPTURING
    assert probe.samples == []


@pytest.mark.parametrize("key", [ord("Q"), ord("q"), 27])
def test_gesture_session_exit_releases_resources(monkeypatch, tmp_path, key):
    probe = gesture_runtime(monkeypatch, tmp_path, [camera_frame(0, 0.0)], [None], [key])
    assert probe.app.main(probe.argv) == 0
    assert len(probe.gesture_updates) == 1
    assert_cleaned(probe)


@pytest.mark.parametrize("failure", [ValueError("tracker defect"), RuntimeError("tracker failed")])
def test_tracker_failure_still_cleans_gesture_session(monkeypatch, tmp_path, failure):
    probe = gesture_runtime(monkeypatch, tmp_path, [camera_frame(0, 0.0)], [failure])
    with pytest.raises(type(failure), match=str(failure)):
        probe.app.main(probe.argv)
    assert len(probe.stabilizers) == 1
    assert probe.gesture_calls == probe.recognized == []
    assert_cleaned(probe)


@pytest.mark.parametrize("boundary", ["recognizer", "stabilizer"])
def test_gesture_runtime_exception_does_not_leak_resources(monkeypatch, tmp_path, boundary):
    probe = gesture_runtime(monkeypatch, tmp_path, [camera_frame(0, 0.0)], [gesture_hand(0.0)])

    def fail(*args):
        raise RuntimeError("gesture boundary failed")

    if boundary == "recognizer":
        monkeypatch.setattr(probe.app, "recognize_gesture", fail)
    else:
        monkeypatch.setattr(probe.app.GestureStabilizer, "update", fail)
    with pytest.raises(RuntimeError, match="gesture boundary failed"):
        probe.app.main(probe.argv)
    assert_cleaned(probe)


def gesture_update(label=GestureLabel.VICTORY, *, stable=None, event=None):
    prediction = recognize_gesture(features_for(gesture_hand(1.0, label)))
    if label is not GestureLabel.UNKNOWN:
        prediction = GesturePrediction(label, 0.87, prediction.fingers)
    return GestureUpdate(1.0, prediction, label if stable is None else stable, event)


def test_debug_original_seven_argument_call_is_preserved(monkeypatch):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    debug.render_debug_frame(np.zeros((480, 640, 3), np.uint8), None, None,
                             CaptureState.READY, "GROUND_TRUTH", 12.5, "old caller")
    text = "\n".join(calls.texts)
    assert "Label: GROUND_TRUTH" in text and "Status: old caller" in text
    assert "Tracking: NO HAND" in text and "Processing FPS: 12.5" in text
    assert "Raw gesture:" not in text


@pytest.mark.parametrize("label", [GestureLabel.OPEN_PALM, GestureLabel.FIST,
                                   GestureLabel.VICTORY, GestureLabel.INDEX_UP])
def test_debug_displays_known_raw_stable_score_and_all_fingers(monkeypatch, label):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    frame, update = gesture_hand(1.0, label), gesture_update(label)
    debug.render_debug_frame(np.zeros((480, 640, 3), np.uint8), frame, features_for(frame),
                             CaptureState.CAPTURING, "GROUND_TRUTH", 10.0, "capturing", update)
    assert f"Raw gesture: {label.value}" in calls.texts
    assert "Score: 0.87" in calls.texts
    assert f"Stable gesture: {label.value}" in calls.texts
    for name in ("index", "middle", "ring", "pinky"):
        assert f"{name.title()}: {getattr(update.raw.fingers, name).value}" in calls.texts
    assert "Label: GROUND_TRUTH" in calls.texts
    assert "Capture: CAPTURING" in calls.texts and "Status: capturing" in calls.texts
    assert not any(text.startswith("Gesture event:") for text in calls.texts)


@pytest.mark.parametrize("kind,previous,current", [
    (GestureEventType.ENTER, GestureLabel.UNKNOWN, GestureLabel.FIST),
    (GestureEventType.CHANGE, GestureLabel.FIST, GestureLabel.VICTORY),
    (GestureEventType.EXIT, GestureLabel.FIST, GestureLabel.UNKNOWN),
])
def test_debug_displays_exact_transition_event(monkeypatch, kind, previous, current):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    raw = unknown_prediction() if current is GestureLabel.UNKNOWN else gesture_update(current).raw
    update = GestureUpdate(1.0, raw, current, GestureEvent(kind, 1.0, previous, current))
    debug.render_debug_frame(np.zeros((480, 640, 3), np.uint8), None, None,
                             CaptureState.READY, "LABEL", 0, gesture_update=update)
    assert f"Gesture event: {kind.value} {previous.value} -> {current.value}" in calls.texts


def test_debug_unknown_observation_displays_zero_and_all_ambiguous(monkeypatch):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    update = GestureUpdate(1.0, unknown_prediction(), GestureLabel.UNKNOWN, None)
    debug.render_debug_frame(np.zeros((480, 640, 3), np.uint8), None, None,
                             CaptureState.REJECTED_NO_HAND, "LABEL", 0, gesture_update=update)
    assert "Raw gesture: UNKNOWN" in calls.texts
    assert "Stable gesture: UNKNOWN" in calls.texts and "Score: 0.00" in calls.texts
    for name in ("Index", "Middle", "Ring", "Pinky"):
        assert f"{name}: AMBIGUOUS" in calls.texts
    assert calls.points == calls.lines == []


def test_debug_hand_loss_keeps_delayed_stable_label_without_stale_geometry(monkeypatch):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    estimator = MotionEstimator()
    estimator.update(gesture_hand(0.0))
    stale_frame = gesture_hand(0.05, wrist_x=0.5)
    stale = extract_features(stale_frame, estimator.update(stale_frame))
    assert np.linalg.norm(stale.wrist_velocity) > 0
    update = GestureUpdate(0.1, unknown_prediction(), GestureLabel.OPEN_PALM, None)
    debug.render_debug_frame(np.zeros((480, 640, 3), np.uint8), None, stale,
                             CaptureState.CAPTURING, "LABEL", 0, gesture_update=update)
    assert "Raw gesture: UNKNOWN" in calls.texts and "Stable gesture: OPEN_PALM" in calls.texts
    assert "Wrist x/y/z (relative): n/a" in calls.texts
    assert "Velocity x/y/z (coord/s): n/a" in calls.texts
    assert calls.points == calls.lines == []
    assert not any(text.startswith("Gesture event:") for text in calls.texts)


def test_debug_score_language_remains_heuristic_and_coordinates_relative(monkeypatch):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    frame = gesture_hand(1.0)
    debug.render_debug_frame(np.zeros((480, 640, 3), np.uint8), frame, features_for(frame),
                             CaptureState.READY, "LABEL", 0, gesture_update=gesture_update())
    text = "\n".join(calls.texts).lower()
    assert "score: 0.87" in text and "relative" in text
    assert all(word not in text for word in (
        "probability", "likelihood", "ml confidence", "model probability", "meters", "m/s",
    ))


def test_real_debug_drawing_does_not_mutate_any_input():
    debug = importlib.import_module("musicpower.vision.debug_view")
    frame = gesture_hand(1.0, GestureLabel.VICTORY)
    features = features_for(frame)
    update = gesture_update(event=GestureEvent(
        GestureEventType.CHANGE, 1.0, GestureLabel.FIST, GestureLabel.VICTORY,
    ))
    image = np.full((480, 640, 3), 42, np.uint8)
    image_before, frame_before = image.copy(), replace(frame)
    features_before, update_before = replace(features), asdict(update)
    rendered = debug.render_debug_frame(
        image, frame, features, CaptureState.CAPTURING, "LABEL", 10.0, "capturing", update,
    )
    np.testing.assert_array_equal(image, image_before)
    for field in fields(HandFrame):
        actual, expected = getattr(frame, field.name), getattr(frame_before, field.name)
        if isinstance(expected, np.ndarray):
            np.testing.assert_array_equal(actual, expected)
        else:
            assert actual == expected
    assert_features_equal(features, features_before)
    assert asdict(update) == update_before
    assert not np.shares_memory(rendered, image)
    assert np.any(rendered != image)  # Real OpenCV strokes execute on the copy.


def test_debug_gesture_block_keeps_original_raw_topology(monkeypatch):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    frame = gesture_hand(1.0, GestureLabel.VICTORY)
    debug.render_debug_frame(np.zeros((480, 640, 3), np.uint8), frame, features_for(frame),
                             CaptureState.READY, "LABEL", 0, gesture_update=gesture_update())
    assert len(calls.points) == 21
    assert calls.lines == [(calls.points[a], calls.points[b]) for a, b in HAND_CONNECTIONS]
    assert calls.points[0] == (round(0.4 * 639), round(0.5 * 479))


def test_debug_has_no_hidden_gesture_or_event_history(monkeypatch):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    image = np.zeros((480, 640, 3), np.uint8)
    debug.render_debug_frame(image, None, None, CaptureState.READY, "LABEL", 0,
                             gesture_update=gesture_update())
    calls.texts.clear()
    debug.render_debug_frame(image, None, None, CaptureState.READY, "LABEL", 0)
    assert not any("gesture:" in text.lower() for text in calls.texts)
    calls.texts.clear()
    update = GestureUpdate(2.0, unknown_prediction(), GestureLabel.UNKNOWN, None)
    debug.render_debug_frame(image, None, None, CaptureState.READY, "LABEL", 0,
                             gesture_update=update)
    assert "Raw gesture: UNKNOWN" in calls.texts and "Stable gesture: UNKNOWN" in calls.texts
    assert not any(text.startswith("Gesture event:") for text in calls.texts)


@pytest.mark.parametrize("height", [240, 480])
def test_debug_complete_overlay_fits_common_preview_heights(monkeypatch, height):
    debug = importlib.import_module("musicpower.vision.debug_view")
    strokes = []

    def text_stroke(image, text, origin, font, scale, color, thickness, line_type):
        strokes.append((text, origin, font, scale, thickness))

    monkeypatch.setattr(cv2, "putText", text_stroke)
    update = gesture_update(event=GestureEvent(
        GestureEventType.CHANGE, 1.0, GestureLabel.FIST, GestureLabel.VICTORY,
    ))
    debug.render_debug_frame(np.zeros((height, 640, 3), np.uint8), None, None,
                             CaptureState.READY, "LABEL", 0, "status", update)
    assert len({text for text, *_ in strokes}) == 15
    for _, (_, y), font, scale, thickness in strokes:
        (_, glyph_height), baseline = cv2.getTextSize("Ag", font, scale, thickness)
        assert y - glyph_height >= 0
        assert y + baseline <= height
