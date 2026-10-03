"""Rules/ML runtime contracts with synthetic poses and no camera or windows."""

from dataclasses import replace
import importlib
import inspect
import os
from pathlib import Path
import subprocess
import sys

import cv2
import joblib
import numpy as np
import pytest

from musicpower.gesture import (
    GestureEvent, GestureEventType, GestureLabel, GesturePrediction,
    GestureStabilizer, GestureUpdate, recognize_gesture, unknown_prediction,
)
from musicpower.gesture_ml.artifact import load_artifact, save_artifact
from musicpower.gesture_ml.recognizer import recognize_gesture_ml
from musicpower.vision.capture import CaptureState
from musicpower.vision.models import InvalidLandmarksError
from musicpower.vision.storage import load_sample
from test_gesture_ml_artifact import valid_artifact
from test_gesture_pipeline import features_for, gesture_hand, gesture_update
from test_pipeline import (
    assert_cleaned, assert_features_equal, camera_frame, drawing_calls, runtime,
    stable_frames,
)


def backend_runtime(monkeypatch, tmp_path, frames, observations, keys=None,
                    *, mode="rules", with_model=True, loader=None, ml_backend=None):
    """Reuse real feature/capture/storage; spy only on app backend boundaries."""
    probe = runtime(monkeypatch, tmp_path, frames, observations, keys)
    probe.events, probe.loads, probe.rules, probe.ml = [], [], [], []
    probe.unknowns, probe.stabilizers, probe.gesture_updates = [], [], []
    probe.gesture_model = tmp_path / "gesture.joblib"
    probe.artifact = object()
    if mode is not None:
        probe.argv += ["--recognizer", mode]
    if mode == "ml" and with_model:
        probe.argv += ["--gesture-model", str(probe.gesture_model)]

    def load(path):
        probe.events.append("load")
        probe.loads.append(path)
        return probe.artifact if loader is None else loader(path)

    def rules(features):
        result = recognize_gesture(features)
        probe.rules.append((features, result))
        return result

    def ml(features, artifact):
        result = (GesturePrediction(GestureLabel.FIST, 0.93,
                                    recognize_gesture(features).fingers)
                  if ml_backend is None else ml_backend(features, artifact))
        probe.ml.append((features, artifact, result))
        return result

    def unknown():
        result = unknown_prediction()
        probe.unknowns.append(result)
        return result

    class Stabilizer(GestureStabilizer):
        def __init__(self, *args, **kwargs):
            assert args == () and kwargs == {}  # Both use accepted defaults.
            self.reset_calls = 0
            super().__init__(*args, **kwargs)
            probe.stabilizers.append(self)

        def reset(self):
            self.reset_calls += 1
            return super().reset()

        def update(self, prediction, timestamp_s):
            result = super().update(prediction, timestamp_s)
            probe.gesture_updates.append(result)
            return result

    old_camera, old_tracker = probe.app.LatestFrameCamera, probe.app.HandTracker

    class Camera(old_camera):
        def __init__(self, index):
            probe.events.append("camera_construct")
            super().__init__(index)

        def start(self):
            probe.events.append("camera_start")
            return super().start()

    class Tracker(old_tracker):
        def __init__(self, path):
            probe.events.append("tracker_construct")
            super().__init__(path)

    old_render = probe.app.render_debug_frame

    def render(bgr, hand_frame, features, state, label, fps, message=None,
               gesture_update=None, recognizer_mode=None):
        result = old_render(bgr, hand_frame, features, state, label, fps, message,
                            gesture_update)
        probe.rendered[-1].recognizer_mode = recognizer_mode
        return result

    monkeypatch.setattr(probe.app, "load_artifact", load, raising=False)
    monkeypatch.setattr(probe.app, "recognize_gesture_ml", ml, raising=False)
    monkeypatch.setattr(probe.app, "recognize_gesture", rules)
    monkeypatch.setattr(probe.app, "unknown_prediction", unknown)
    monkeypatch.setattr(probe.app, "GestureStabilizer", Stabilizer)
    monkeypatch.setattr(probe.app, "LatestFrameCamera", Camera)
    monkeypatch.setattr(probe.app, "HandTracker", Tracker)
    monkeypatch.setattr(probe.app, "render_debug_frame", render)
    return probe


@pytest.mark.parametrize("argv,want", [
    ([], "rules"), (["--recognizer", "rules"], "rules"),
    (["--recognizer", "ml"], "ml"),
])
def test_parser_recognizer_modes(argv, want):
    app = importlib.import_module("musicpower.app")
    assert app.build_parser().parse_args(argv).recognizer == want


@pytest.mark.parametrize("value", ["unknown", "ML", ""])
def test_parser_rejects_invalid_recognizer(value):
    app = importlib.import_module("musicpower.app")
    with pytest.raises(SystemExit) as error:
        app.build_parser().parse_args(["--recognizer", value])
    assert error.value.code == 2


def test_parser_gesture_model_is_optional_path_and_existing_defaults_survive():
    app = importlib.import_module("musicpower.app")
    parser = app.build_parser()
    defaults = parser.parse_args([])
    assert defaults.gesture_model is None
    assert defaults.model == Path("models/hand_landmarker.task")
    assert defaults.camera == 0 and defaults.label == "OPEN_PALM"
    assert defaults.data_dir == Path("data/samples")
    explicit = parser.parse_args(["--gesture-model", "models/custom.joblib"])
    assert explicit.gesture_model == Path("models/custom.joblib")


@pytest.mark.parametrize("mode", [None, "rules"])
@pytest.mark.parametrize("supplied", [False, True])
def test_rules_never_loads_or_validates_gesture_model(monkeypatch, tmp_path, mode, supplied):
    def forbidden(path):
        pytest.fail("rules must ignore gesture-model without loading")

    probe = backend_runtime(monkeypatch, tmp_path, [camera_frame(0, 0)],
                            [gesture_hand(0)], mode=mode, loader=forbidden)
    if supplied:
        probe.argv += ["--gesture-model", str(tmp_path / "nonexistent.joblib")]
    assert probe.app.main(probe.argv) == 0
    assert probe.loads == [] and len(probe.rules) == 1 and probe.ml == []
    assert probe.rendered[0].recognizer_mode == "rules"
    assert_cleaned(probe)


def test_ml_requires_model_before_any_camera_or_tracker(monkeypatch, tmp_path, capsys):
    probe = backend_runtime(monkeypatch, tmp_path, [], [], mode="ml", with_model=False)
    assert probe.app.main(probe.argv) != 0
    error = capsys.readouterr().err
    assert "MusicPower error:" in error and "--gesture-model" in error
    assert "Traceback" not in error
    assert probe.events == probe.loads == probe.camera_indices == probe.model_paths == []
    assert probe.camera_started == probe.camera_closed == probe.tracker_closed == 0
    assert probe.windows == []


@pytest.mark.parametrize("kind", ["missing", "directory", "corrupt", "wrapper", "schema"])
def test_invalid_artifact_fails_cleanly_before_resources(
    monkeypatch, tmp_path, capsys, valid_artifact, kind,
):
    probe = backend_runtime(monkeypatch, tmp_path, [], [], mode="ml", loader=load_artifact)
    if kind == "directory":
        probe.gesture_model.mkdir()
    elif kind == "corrupt":
        probe.gesture_model.write_bytes(b"not a joblib model")
    elif kind == "wrapper":
        joblib.dump({"wrong": "wrapper"}, probe.gesture_model)
    elif kind == "schema":
        joblib.dump(replace(valid_artifact, feature_schema_version=2), probe.gesture_model)
    assert probe.app.main(probe.argv) != 0
    error = capsys.readouterr().err
    assert "MusicPower error:" in error and str(probe.gesture_model) in error
    assert "Traceback" not in error
    assert probe.loads == [probe.gesture_model] and probe.events == ["load"]
    assert probe.camera_indices == probe.model_paths == probe.windows == []
    assert probe.camera_started == probe.camera_closed == probe.tracker_closed == 0


@pytest.mark.parametrize("mode", ["rules", "ml"])
def test_hand_model_error_is_preserved_before_resources(monkeypatch, tmp_path, capsys, mode):
    probe = backend_runtime(monkeypatch, tmp_path, [], [], mode=mode)
    probe.argv[1] = str(tmp_path / "missing.task")
    assert probe.app.main(probe.argv) != 0
    error = capsys.readouterr().err
    assert "--model" in error and "regular .task file" in error
    assert probe.events == probe.camera_indices == probe.model_paths == []


def test_valid_real_artifact_loads_once_before_camera_and_reaches_ml(
    monkeypatch, tmp_path, valid_artifact,
):
    frames = stable_frames(count=3)
    hands = [gesture_hand(frame.timestamp_s) for frame in frames]
    probe = backend_runtime(monkeypatch, tmp_path, frames, hands, mode="ml",
                            loader=load_artifact, ml_backend=recognize_gesture_ml)
    save_artifact(valid_artifact, probe.gesture_model)
    assert probe.app.main(probe.argv) == 0
    assert probe.loads == [probe.gesture_model]
    assert probe.events == ["load", "camera_construct", "camera_start", "tracker_construct"]
    assert len(probe.ml) == 3 and probe.rules == []
    loaded = probe.ml[0][1]
    for (features, artifact, prediction), view in zip(probe.ml, probe.rendered):
        assert artifact is loaded and features is view.features
        assert prediction == recognize_gesture_ml(features, loaded)
        assert view.gesture_update.raw is prediction
        assert view.recognizer_mode == "ml"
    assert_cleaned(probe)


@pytest.mark.parametrize("mode", [None, "rules", "ml"])
@pytest.mark.parametrize("label", list(GestureLabel))
def test_current_valid_features_route_only_to_selected_app_backend(
    monkeypatch, tmp_path, mode, label,
):
    probe = backend_runtime(monkeypatch, tmp_path, [camera_frame(0, 0)],
                            [gesture_hand(0, label)], mode=mode)
    assert probe.app.main(probe.argv) == 0
    view = probe.rendered[0]
    if mode == "ml":
        assert probe.rules == [] and len(probe.ml) == 1
        features, artifact, prediction = probe.ml[0]
        assert artifact is probe.artifact
        assert prediction.label is GestureLabel.FIST and prediction.score == 0.93
    else:
        assert probe.ml == [] and len(probe.rules) == 1
        features, prediction = probe.rules[0]
        assert prediction == recognize_gesture(features)  # All frozen scores/fingers.
        assert prediction.label is label
        assert probe.loads == []
    assert features is view.features and view.gesture_update.raw is prediction
    assert probe.updates[0][0] is features and probe.unknowns == []


@pytest.mark.parametrize("mode", ["rules", "ml"])
@pytest.mark.parametrize("lost", [None, InvalidLandmarksError("unsafe scale")])
def test_no_hand_routes_unknown_without_stale_features_or_backend(
    monkeypatch, tmp_path, mode, lost,
):
    probe = backend_runtime(monkeypatch, tmp_path, stable_frames(count=3),
                            [gesture_hand(0), lost, gesture_hand(0.1)], mode=mode)
    assert probe.app.main(probe.argv) == 0
    assert len(probe.rules) + len(probe.ml) == 2 and len(probe.unknowns) == 1
    lost_view = probe.rendered[1]
    assert lost_view.hand is lost_view.features is None
    assert probe.updates[1] == (None, 0.05)
    assert lost_view.gesture_update.raw is probe.unknowns[0]
    assert lost_view.gesture_update.raw == unknown_prediction()
    assert len(probe.stabilizers) == 1 and probe.stabilizers[0].reset_calls == 1


@pytest.mark.parametrize("mode", ["rules", "ml"])
def test_replay_idle_and_equal_timestamp_new_sequence_preserve_cr002(monkeypatch, tmp_path, mode):
    first, same_time, later = [camera_frame(seq, ts) for seq, ts in
                              ((0, 1.0), (1, 1.0), (7, 1.12))]
    probe = backend_runtime(monkeypatch, tmp_path,
                            [first, first, None, same_time, first, later],
                            [gesture_hand(1), gesture_hand(1), gesture_hand(1.12)], mode=mode)
    assert probe.app.main(probe.argv) == 0
    assert len(probe.rules) + len(probe.ml) == len(probe.gesture_updates) == 3
    assert probe.tracker_calls == [1.0, 1.0, 1.12] and len(probe.sleeps) == 3
    assert [u.timestamp_s for u in probe.gesture_updates] == [1.0, 1.0, 1.12]
    assert all(u.event is None for u in probe.gesture_updates[:2])
    active = GestureLabel.FIST if mode == "ml" else GestureLabel.OPEN_PALM
    assert probe.gesture_updates[-1].event == GestureEvent(
        GestureEventType.ENTER, 1.12, GestureLabel.UNKNOWN, active,
    )
    assert probe.loads == ([probe.gesture_model] if mode == "ml" else [])


@pytest.mark.parametrize("mode", ["rules", "ml"])
def test_default_activation_transient_loss_and_release_dwell_are_shared(monkeypatch, tmp_path, mode):
    deadline = 0.4 + 0.18
    timestamps = [0.0, 0.119, 0.12, 0.2, 0.3, 0.4,
                  float(np.nextafter(deadline, -np.inf)), deadline]
    frames = [camera_frame(i, ts) for i, ts in enumerate(timestamps)]
    hands = [gesture_hand(ts) if i in (0, 1, 2, 4) else None
             for i, ts in enumerate(timestamps)]
    probe = backend_runtime(monkeypatch, tmp_path, frames, hands, mode=mode)
    assert probe.app.main(probe.argv) == 0
    active = GestureLabel.FIST if mode == "ml" else GestureLabel.OPEN_PALM
    updates = probe.gesture_updates
    assert updates[0].stable_label is updates[1].stable_label is GestureLabel.UNKNOWN
    assert updates[2].event == GestureEvent(GestureEventType.ENTER, 0.12,
                                           GestureLabel.UNKNOWN, active)
    assert all(u.stable_label is active and u.event is None for u in updates[3:7])
    assert updates[7].event == GestureEvent(GestureEventType.EXIT, deadline,
                                           active, GestureLabel.UNKNOWN)
    assert len(probe.stabilizers) == 1 and probe.stabilizers[0].reset_calls == 1


@pytest.mark.parametrize("mode", ["rules", "ml"])
def test_space_capture_keeps_explicit_label_and_v01_storage(monkeypatch, tmp_path, mode):
    frames = stable_frames(count=15)
    probe = backend_runtime(monkeypatch, tmp_path, frames,
                            [gesture_hand(f.timestamp_s) for f in frames],
                            [32] + [-1] * 13 + [ord("q")], mode=mode)
    assert probe.app.main(probe.argv + ["--label", "OPEN_PALM"]) == 0
    assert probe.requests == [("OPEN_PALM", 0.0)] and len(probe.samples) == 1
    assert probe.capture.state is CaptureState.ACCEPTED
    if mode == "ml":
        assert all(u.raw.label is GestureLabel.FIST for u in probe.gesture_updates)
    loaded = load_sample(next(probe.data_dir.glob("*.json")))
    assert loaded.label == "OPEN_PALM" and loaded.schema_version == "0.1"
    assert loaded.capture_timestamp_s == 0.5 and loaded.features.timestamp_s == 0.05
    assert_features_equal(loaded.features, probe.samples[0].features)
    assert sorted(p.suffix for p in probe.data_dir.iterdir()) == [".json", ".npz"]
    assert_cleaned(probe)


@pytest.mark.parametrize("mode", ["rules", "ml"])
@pytest.mark.parametrize("boundary", ["tracker", "backend", "stabilizer"])
def test_runtime_exception_paths_keep_exitstack_cleanup(monkeypatch, tmp_path, mode, boundary):
    probe = backend_runtime(monkeypatch, tmp_path, [camera_frame(0, 0)],
                            [gesture_hand(0)], mode=mode)

    def fail(*args):
        raise RuntimeError("injected runtime failure")

    if boundary == "tracker":
        monkeypatch.setattr(probe.app.HandTracker, "process_bgr", fail)
    elif boundary == "stabilizer":
        monkeypatch.setattr(probe.app.GestureStabilizer, "update", fail)
    else:
        monkeypatch.setattr(probe.app, "recognize_gesture_ml" if mode == "ml"
                            else "recognize_gesture", fail)
    with pytest.raises(RuntimeError, match="injected runtime failure"):
        probe.app.main(probe.argv)
    assert_cleaned(probe)


def test_ml_tracker_startup_failure_closes_started_camera(monkeypatch, tmp_path, capsys):
    probe = backend_runtime(monkeypatch, tmp_path, [], [], mode="ml")

    def fail(path):
        raise ValueError("bad hand model")

    monkeypatch.setattr(probe.app, "HandTracker", fail)
    assert probe.app.main(probe.argv) != 0
    assert "bad hand model" in capsys.readouterr().err
    assert probe.events == ["load", "camera_construct", "camera_start"]
    assert probe.camera_closed == probe.destroyed == 1 and probe.tracker_closed == 0


def test_renderer_new_argument_is_last_optional_and_old_positional_call_works(monkeypatch):
    debug = importlib.import_module("musicpower.vision.debug_view")
    parameters = list(inspect.signature(debug.render_debug_frame).parameters.values())
    assert parameters[-1].name == "recognizer_mode" and parameters[-1].default is None
    calls = drawing_calls(monkeypatch)
    debug.render_debug_frame(np.zeros((240, 320, 3), np.uint8), None, None,
                             CaptureState.READY, "LABEL", 0, "old", gesture_update())
    assert "Raw gesture: VICTORY" in calls.texts
    assert not any(t.startswith("Recognizer:") for t in calls.texts)


@pytest.mark.parametrize("mode,want", [("rules", "RULES"), ("ml", "ML"),
                                      ("RULES", "RULES"), ("ML", "ML")])
def test_overlay_retains_all_fields_score_and_event_without_probability_claim(monkeypatch, mode, want):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    frame = gesture_hand(1, GestureLabel.VICTORY)
    update = gesture_update(event=GestureEvent(GestureEventType.CHANGE, 1,
                                               GestureLabel.FIST, GestureLabel.VICTORY))
    debug.render_debug_frame(np.zeros((480, 640, 3), np.uint8), frame, features_for(frame),
                             CaptureState.CAPTURING, "LABEL", 10, "status", update, mode)
    assert f"Recognizer: {want}" in calls.texts
    for prefix in ("Tracking: HAND", "Processing FPS:", "Wrist x/y/z", "Velocity x/y/z",
                   "Capture: CAPTURING", "Label: LABEL", "Status: status",
                   "Raw gesture: VICTORY", "Score: 0.87", "Stable gesture: VICTORY",
                   "Index:", "Middle:", "Ring:", "Pinky:",
                   "Gesture event: CHANGE FIST -> VICTORY"):
        assert any(t.startswith(prefix) for t in calls.texts)
    assert "Handedness: Right" in "\n".join(calls.texts)
    assert "probability" not in "\n".join(calls.texts).lower()


@pytest.mark.parametrize("mode", ["garbage", "ml\nInjected overlay"])
def test_renderer_rejects_arbitrary_mode_text_before_rendering(monkeypatch, mode):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    with pytest.raises(ValueError, match="recognizer_mode"):
        debug.render_debug_frame(np.zeros((240, 320, 3), np.uint8), None, None,
                                 CaptureState.READY, "LABEL", 0, recognizer_mode=mode)
    assert calls.texts == []


@pytest.mark.parametrize("mode", ["rules", "ml"])
def test_overlay_no_hand_avoids_stale_geometry(monkeypatch, mode):
    debug = importlib.import_module("musicpower.vision.debug_view")
    calls = drawing_calls(monkeypatch)
    stale = features_for(gesture_hand(1))
    update = GestureUpdate(1, unknown_prediction(), GestureLabel.OPEN_PALM, None)
    debug.render_debug_frame(np.zeros((240, 320, 3), np.uint8), None, stale,
                             CaptureState.CAPTURING, "LABEL", 0, None, update, mode)
    assert calls.points == calls.lines == []
    assert "Wrist x/y/z (relative): n/a" in calls.texts
    assert "Velocity x/y/z (coord/s): n/a" in calls.texts
    assert "Raw gesture: UNKNOWN" in calls.texts and "Stable gesture: OPEN_PALM" in calls.texts


@pytest.mark.parametrize("mode", ["rules", "ml"])
def test_real_overlay_copies_bgr_and_leaves_features_unchanged(mode):
    debug = importlib.import_module("musicpower.vision.debug_view")
    frame = gesture_hand(1)
    features = features_for(frame)
    before = replace(features)
    image = np.full((480, 640, 3), 42, np.uint8)
    rendered = debug.render_debug_frame(image, frame, features, CaptureState.READY,
                                       "LABEL", 0, None, gesture_update(), mode)
    assert np.all(image == 42) and not np.shares_memory(image, rendered)
    assert np.any(rendered != image)
    assert_features_equal(features, before)


@pytest.mark.parametrize("mode", ["rules", "ml"])
@pytest.mark.parametrize("height", [240, 480])
def test_complete_overlay_with_backend_fits_preview(monkeypatch, mode, height):
    debug = importlib.import_module("musicpower.vision.debug_view")
    strokes = []

    def text(image, value, origin, font, scale, color, thickness, line_type):
        strokes.append((value, origin, font, scale, thickness))

    monkeypatch.setattr(cv2, "putText", text)
    update = gesture_update(event=GestureEvent(GestureEventType.CHANGE, 1,
                                               GestureLabel.FIST, GestureLabel.VICTORY))
    debug.render_debug_frame(np.zeros((height, 640, 3), np.uint8), None, None,
                             CaptureState.READY, "LABEL", 0, "status", update, mode)
    assert len({t for t, *_ in strokes}) == 16
    for _, (_, y), font, scale, thickness in strokes:
        (_, glyph_height), baseline = cv2.getTextSize("Ag", font, scale, thickness)
        assert y - glyph_height >= 0 and y + baseline <= height


def test_import_does_not_open_camera_load_models_or_train():
    script = """
import cv2, joblib
import mediapipe as mp
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
def forbidden(*args, **kwargs):
    raise AssertionError('import performed a runtime operation')
cv2.VideoCapture = forbidden
cv2.imshow = forbidden
cv2.waitKey = forbidden
cv2.destroyAllWindows = forbidden
joblib.load = forbidden
joblib.dump = forbidden
MLPClassifier.fit = forbidden
StandardScaler.fit = forbidden
mp.tasks.vision.HandLandmarker.create_from_options = forbidden
import musicpower.app as app
import musicpower.vision.debug_view as debug
from pathlib import Path
root = Path.cwd() / 'src'
assert Path(app.__file__).is_relative_to(root)
assert Path(debug.__file__).is_relative_to(root)
print('side-effect-free imports OK')
"""
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    result = subprocess.run([sys.executable, "-c", script], cwd=root, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "side-effect-free imports OK" in result.stdout
