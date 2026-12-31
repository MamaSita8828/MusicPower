"""Synthetic collector lifecycle checks. Camera, tracker and GUI are never used."""
import argparse
import csv
import importlib.util
from pathlib import Path
import sys
import tempfile
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch, MagicMock

import numpy as np


# Load the actual collector with only the hardware import isolated. All plan,
# event-loop and CSV functions under test remain production code.
ROOT = Path(__file__).resolve().parents[1]
tracker = ModuleType("musicpower.vision.tracker")
tracker.HandTracker = tracker.LatestFrameCamera = object
spec = importlib.util.spec_from_file_location(
    "collector_lifecycle_under_test", ROOT / "scripts/interactive_accuracy_collector.py"
)
collector = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"musicpower.vision.tracker": tracker}):
    spec.loader.exec_module(collector)


def record(trial_id, session="S01", label="OPEN_PALM"):
    return dict(trial_id=str(trial_id), session_id=session, true_label=label,
                predicted_label="UNKNOWN", latency_ms="0.25", status="NO_HAND")


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class SyntheticCamera:
    def start(self):
        pass

    def get_latest(self, after_sequence):
        return SimpleNamespace(
            sequence=after_sequence + 1, timestamp_s=after_sequence + 2,
            bgr=np.zeros((160, 200, 3), dtype=np.uint8),
        )

    def close(self):
        pass


class SyntheticTracker:
    def process_bgr(self, bgr, timestamp_s):
        return None

    def close(self):
        pass


class CollectorLifecycleTests(unittest.TestCase):
    def run_sequence(self, path, keys, times, tracking=None, predicted="UNKNOWN"):
        model = path.with_name("synthetic-model.task")
        model.touch()
        args = argparse.Namespace(output=path, session="S01", trials_per_class=1,
                                  model=model, camera=-1)
        texts = []
        clock = SimpleNamespace(monotonic=iter(times).__next__,
                                perf_counter_ns=time.perf_counter_ns,
                                sleep=lambda _: None)
        with (
            patch.object(collector, "LatestFrameCamera", return_value=SyntheticCamera()),
            patch.object(collector, "HandTracker", return_value=tracking or SyntheticTracker()),
            patch.object(collector, "MotionEstimator", return_value=MagicMock()),
            patch.object(collector, "extract_features"),
            patch.object(collector, "recognize_gesture", return_value=SimpleNamespace(
                label=collector.GestureLabel(predicted), score=0.5)),
            patch.object(collector, "time", clock),
            patch.object(collector.cv2, "namedWindow"),
            patch.object(collector.cv2, "imshow"),
            patch.object(collector.cv2, "destroyAllWindows"),
            patch.object(collector.cv2, "waitKey", side_effect=keys),
            patch.object(collector.cv2, "putText",
                         side_effect=lambda image, text, *args: texts.append(text)),
        ):
            result = collector.run_collection(args)
        self.assertEqual(result, 0)
        return texts

    def test_unknown_target_capture_distinguishes_tracking_and_legacy_resume(self):
        for mode, expected, predicted in (("tracked", "TRACKED", "UNKNOWN"),
                                            ("tracked", "TRACKED", "FIST"),
                                            ("missing", "NOT_DETECTED", "UNKNOWN"),
                                            ("invalid", "INVALID_LANDMARKS", "UNKNOWN")):
            with self.subTest(mode=mode, predicted=predicted), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "synthetic.csv"
                old = [dict(record(i + 1, label=label), status="SUCCESS")
                       for i, label in enumerate(collector.CLASSES[:-1])]
                collector.save_trials(path, old)
                tracking = MagicMock()
                if mode == "tracked":
                    tracking.process_bgr.return_value = SimpleNamespace(
                        landmarks=SimpleNamespace(image_landmarks=[]))
                elif mode == "invalid":
                    tracking.process_bgr.side_effect = collector.InvalidLandmarksError("synthetic invalid")
                else:
                    tracking.process_bgr.return_value = None
                self.run_sequence(path, [32], [0.0], tracking, predicted)
                rows = collector.load_existing_trials(path)
                self.assertEqual(rows[:4], old)
                self.assertEqual(rows[4]["status"], expected)
                self.assertEqual(rows[4]["predicted_label"], predicted)
                self.assertEqual(rows[4]["trial_id"], "5")

    def test_missing_known_pose_is_non_observation_not_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.csv"
            self.run_sequence(path, [32, ord("q")], [0.0, 0.1])
            self.assertEqual(collector.load_existing_trials(path)[0]["status"], "NOT_DETECTED")

    def test_window_init_failure_releases_acquired_resources_and_preserves_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.csv"
            collector.save_trials(path, [record(1)])
            before = path.read_bytes()
            model = path.with_name("synthetic-model.task")
            model.touch()
            args = argparse.Namespace(output=path, session="S01",
                                      trials_per_class=1, model=model, camera=-1)
            camera = SyntheticCamera()
            tracker = SyntheticTracker()
            failure = RuntimeError("synthetic window initialization failure")
            with (
                patch.object(collector, "LatestFrameCamera", return_value=camera),
                patch.object(collector, "HandTracker", return_value=tracker),
                patch.object(camera, "start") as start,
                patch.object(camera, "close") as camera_close,
                patch.object(tracker, "close") as tracker_close,
                patch.object(camera, "get_latest") as get_latest,
                patch.object(collector.cv2, "namedWindow", side_effect=failure),
                patch.object(collector.cv2, "destroyAllWindows") as destroy,
                patch.object(collector, "save_trials") as save,
            ):
                with self.assertRaisesRegex(RuntimeError, "synthetic window initialization failure") as raised:
                    collector.run_collection(args)
                self.assertIs(raised.exception, failure)
                start.assert_called_once_with()
                camera_close.assert_called_once_with()
                tracker_close.assert_called_once_with()
                get_latest.assert_not_called()
                destroy.assert_not_called()
                save.assert_not_called()
            self.assertEqual(path.read_bytes(), before)

    def test_due_skip_takes_priority_and_next_capture_is_b(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.csv"
            feedback = self.run_sequence(
                path, [ord("a"), ord("s"), 32, ord("q")], [0.0, 2.0, 3.0, 3.1],
            )
            rows = read_csv(path)
            self.assertEqual([(r["trial_id"], r["true_label"]) for r in rows],
                             [("1", "FIST")])
            self.assertIn("\u041f\u043e\u043f\u044b\u0442\u043a\u0430 \u043f\u0440\u043e\u043f\u0443\u0449\u0435\u043d\u0430", feedback)

    def test_due_without_key_captures_a_only_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.csv"
            self.run_sequence(path, [ord("a"), 255, ord("q")], [0.0, 2.0, 2.1])
            self.assertEqual([(r["trial_id"], r["true_label"]) for r in read_csv(path)],
                             [("1", "OPEN_PALM")])

    def test_resume_uses_largest_global_id_not_row_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.csv"
            old = [record(1), record(3, "S02", "FIST")]
            collector.save_trials(path, old)
            self.run_sequence(path, [32, ord("q")], [0.0, 0.1])
            rows = read_csv(path)
            self.assertEqual(rows[:2], old)
            self.assertEqual([(r["trial_id"], r["session_id"], r["true_label"])
                              for r in rows[2:]], [("4", "S01", "FIST")])

    def test_malformed_history_is_refused_before_camera_and_not_modified(self):
        header = ",".join(collector.CSV_HEADER)
        good = "1,S01,OPEN_PALM,UNKNOWN,0.25,NO_HAND"
        malformed = {
            "short_row": good + "\n2,S01,FIST,UNKNOWN",
            "extra_field": good + "\n2,S01,FIST,UNKNOWN,1,NO_HAND,extra",
            "duplicate_global_id": good + "\n01,S02,FIST,UNKNOWN,1,NO_HAND",
            "invalid_id": good + "\n0,S01,FIST,UNKNOWN,1,NO_HAND",
            "invalid_session": good + "\n2,S99,FIST,UNKNOWN,1,NO_HAND",
            "invalid_label": good + "\n2,S01,BAD,UNKNOWN,1,NO_HAND",
            "invalid_prediction": good + "\n2,S01,FIST,BAD,1,NO_HAND",
            "invalid_latency": good + "\n2,S01,FIST,UNKNOWN,NaN,NO_HAND",
            "invalid_status": good + "\n2,S01,FIST,UNKNOWN,1,BAD",
            "invalid_quoting": good + '\n2,S01,"FIST,UNKNOWN,1,NO_HAND',
        }
        for kind, rows in malformed.items():
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "synthetic.csv"
                before = (header + "\n" + rows + "\n").encode()
                path.write_bytes(before)
                model = path.with_name("synthetic-model.task")
                model.touch()
                args = argparse.Namespace(output=path, session="S01",
                                          trials_per_class=1, model=model, camera=-1)
                with patch.object(collector, "LatestFrameCamera",
                                  side_effect=AssertionError("camera must not start")) as camera:
                    self.assertEqual(collector.run_collection(args), 1)
                    camera.assert_not_called()
                self.assertEqual(path.read_bytes(), before)

    def test_save_replace_failure_preserves_old_bytes_and_leaves_no_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.csv"
            collector.save_trials(path, [record(1)])
            before = path.read_bytes()
            with patch.object(collector.os, "replace", side_effect=OSError("synthetic write failure")):
                with self.assertRaises(OSError):
                    collector.save_trials(path, [record(1), record(2, label="FIST")])
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_save_invalid_row_cannot_truncate_existing_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic.csv"
            collector.save_trials(path, [record(1)])
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                collector.save_trials(path, [record(1), record(2), dict(record(3), extra="bad")])
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(Path(tmp).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
