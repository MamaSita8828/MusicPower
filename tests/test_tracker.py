"""Exercise real adapters with fake inference and controlled camera reads."""

from pathlib import Path
from queue import Queue
from threading import Event, Thread, current_thread
from types import SimpleNamespace

import cv2
import mediapipe as mp
import numpy as np
import pytest

from musicpower.vision import tracker as tracker_module
from musicpower.vision.models import CameraFrame, HandFrame, InvalidLandmarksError
from musicpower.vision.tracker import HandTracker, LatestFrameCamera


class FakeLandmarker:
    def __init__(self) -> None:
        self.result = SimpleNamespace(hand_landmarks=[], hand_world_landmarks=[], handedness=[])
        self.calls: list[tuple[mp.Image, int]] = []
        self.close_calls = 0

    def detect_for_video(self, image: mp.Image, timestamp_ms: int) -> SimpleNamespace:
        self.calls.append((image, timestamp_ms))
        return self.result

    def close(self) -> None:
        self.close_calls += 1


@pytest.fixture
def landmarker_rig(monkeypatch):
    fake = FakeLandmarker()
    options_seen = []

    def create(options):
        options_seen.append(options)
        return fake

    monkeypatch.setattr(mp.tasks.vision.HandLandmarker, "create_from_options", create)
    return fake, options_seen


def hand_result(metadata=True) -> tuple[SimpleNamespace, np.ndarray]:
    raw = np.arange(63, dtype=np.float32).reshape(21, 3) / 100
    raw[0] = (0.35, 0.45, 0.0)
    raw[9] = (0.35, 0.65, -0.01)

    def points(values):
        return [SimpleNamespace(x=float(x), y=float(y), z=float(z), visibility=None, presence=None) for x, y, z in values]

    first_category = SimpleNamespace(category_name="Left", display_name="", score=0.9, index=0)
    second_category = SimpleNamespace(category_name="Right", display_name="", score=0.8, index=1)
    result = SimpleNamespace(
        hand_landmarks=[points(raw), points(raw + 0.25)],
        hand_world_landmarks=[points(raw), points(raw + 0.25)],
        handedness=[[first_category], [second_category]],
    )
    if not metadata:
        del result.handedness
    return result, raw


def bgr_image(value: int = 0) -> np.ndarray:
    return np.full((2, 3, 3), value, dtype=np.uint8)


def test_tracker_passes_external_model_path_and_video_single_hand_config(landmarker_rig) -> None:
    _, options = landmarker_rig
    path = Path("models") / "missing-model.task"
    with HandTracker(path):
        assert len(options) == 1
        assert options[0].base_options.model_asset_path == str(path)
        assert options[0].running_mode == mp.tasks.vision.RunningMode.VIDEO
        assert options[0].num_hands == 1


def test_tracker_returns_none_for_no_hand(landmarker_rig) -> None:
    with HandTracker("missing.task") as tracker:
        assert tracker.process_bgr(bgr_image(), timestamp_s=1.0) is None


def test_tracker_converts_first_hand_and_preserves_global_position(landmarker_rig) -> None:
    fake, _ = landmarker_rig
    fake.result, raw = hand_result()
    with HandTracker("missing.task") as tracker:
        frame = tracker.process_bgr(bgr_image(), timestamp_s=1.25)
    assert isinstance(frame, HandFrame)
    assert frame.timestamp_s == 1.25
    assert frame.handedness == "Left"
    assert frame.raw_landmarks.shape == (21, 3)
    assert frame.raw_landmarks.dtype == np.float32
    assert frame.normalized_landmarks.shape == (21, 3)
    assert frame.normalized_landmarks.dtype == np.float32
    np.testing.assert_array_equal(frame.raw_landmarks, raw)
    np.testing.assert_array_equal(frame.normalized_landmarks[0], np.zeros(3))
    assert np.linalg.norm(frame.normalized_landmarks[9]) == pytest.approx(1.0)
    np.testing.assert_array_equal(frame.wrist_position, raw[0])
    assert not np.shares_memory(frame.wrist_position, frame.raw_landmarks)
    frame.raw_landmarks[0] = 99.0
    np.testing.assert_array_equal(frame.wrist_position, raw[0])


@pytest.mark.parametrize("metadata", ["absent", "none", "empty", "empty_first"])
def test_tracker_missing_handedness_is_none(landmarker_rig, metadata: str) -> None:
    fake, _ = landmarker_rig
    fake.result, _ = hand_result(metadata=False)
    if metadata != "absent":
        fake.result.handedness = {"none": None, "empty": [], "empty_first": [[]]}[metadata]
    with HandTracker("missing.task") as tracker:
        assert tracker.process_bgr(bgr_image(), 1.0).handedness is None


def test_tracker_converts_bgr_to_rgb_without_mutating_pixels(landmarker_rig) -> None:
    fake, _ = landmarker_rig
    pixels = np.array([[[10, 20, 30], [40, 50, 60]]], dtype=np.uint8)
    before = pixels.copy()
    with HandTracker("missing.task") as tracker:
        tracker.process_bgr(pixels, 1.0)
    image, _ = fake.calls[0]
    assert image.image_format == mp.ImageFormat.SRGB
    np.testing.assert_array_equal(image.numpy_view(), [[[30, 20, 10], [60, 50, 40]]])
    np.testing.assert_array_equal(pixels, before)


@pytest.mark.parametrize("seconds,milliseconds", [(0.0, 0), (1.234, 1234), (1.2346, 1235)])
def test_tracker_converts_seconds_to_integer_milliseconds(landmarker_rig, seconds, milliseconds) -> None:
    fake, _ = landmarker_rig
    with HandTracker("missing.task") as tracker:
        tracker.process_bgr(bgr_image(), seconds)
    assert fake.calls[0][1] == milliseconds
    assert isinstance(fake.calls[0][1], int)


def test_tracker_repeated_close_timestamps_are_monotonic_but_frame_time_is_original(landmarker_rig) -> None:
    fake, _ = landmarker_rig
    fake.result, _ = hand_result()
    timestamps = [1.234, 1.234, 1.2344, 1.2]
    with HandTracker("missing.task") as tracker:
        frames = [tracker.process_bgr(bgr_image(), timestamp) for timestamp in timestamps]
    assert [timestamp for _, timestamp in fake.calls] == [1234, 1235, 1236, 1237]
    assert [frame.timestamp_s for frame in frames] == timestamps


@pytest.mark.parametrize("timestamp", [np.nan, np.inf, -np.inf, -1.0, 1e20, 1e308])
def test_tracker_rejects_unsafe_timestamps_before_inference(landmarker_rig, timestamp: float) -> None:
    fake, _ = landmarker_rig
    with HandTracker("missing.task") as tracker:
        with pytest.raises(ValueError, match="timestamp"):
            tracker.process_bgr(bgr_image(), timestamp)
    assert fake.calls == []


@pytest.mark.parametrize("pixels", [np.zeros((2, 3)), np.zeros((0, 3, 3), dtype=np.uint8), np.zeros((2, 3, 4), dtype=np.uint8)])
def test_tracker_rejects_invalid_bgr_input(landmarker_rig, pixels) -> None:
    with HandTracker("missing.task") as tracker:
        with pytest.raises(ValueError, match="BGR|bgr"):
            tracker.process_bgr(pixels, 1.0)


@pytest.mark.parametrize("invalid", ["shape", "nan", "degenerate"])
def test_tracker_rejects_invalid_landmark_output(landmarker_rig, invalid: str) -> None:
    fake, _ = landmarker_rig
    fake.result, _ = hand_result()
    if invalid == "shape":
        fake.result.hand_landmarks[0].pop()
    elif invalid == "nan":
        fake.result.hand_landmarks[0][4].x = np.nan
    else:
        fake.result.hand_landmarks[0][9] = fake.result.hand_landmarks[0][0]
    with HandTracker("missing.task") as tracker:
        with pytest.raises(InvalidLandmarksError):
            tracker.process_bgr(bgr_image(), 1.0)


def test_tracker_close_is_idempotent_and_prevents_further_use(landmarker_rig) -> None:
    fake, _ = landmarker_rig
    tracker = HandTracker("missing.task")
    tracker.close()
    tracker.close()
    assert fake.close_calls == 1
    with pytest.raises(RuntimeError, match="closed"):
        tracker.process_bgr(bgr_image(), 1.0)


def test_tracker_context_closes_on_exception(landmarker_rig) -> None:
    fake, _ = landmarker_rig
    with pytest.raises(RuntimeError, match="consumer failed"):
        with HandTracker("missing.task"):
            raise RuntimeError("consumer failed")
    assert fake.close_calls == 1


class ControlledCapture:
    """The test drives each read; queues are only synchronization in the fake."""

    def __init__(self, opened: bool = True) -> None:
        self.opened = opened
        self.release_calls = 0
        self.read_calls = 0
        self.reader_threads: set[Thread] = set()
        self.commands: Queue = Queue()
        self.read_started: Queue[int] = Queue()

    def isOpened(self) -> bool:
        return self.opened

    def read(self) -> tuple[bool, np.ndarray | None]:
        self.reader_threads.add(current_thread())
        self.read_calls += 1
        self.read_started.put(self.read_calls)
        command = self.commands.get(timeout=5)
        if isinstance(command, Exception):
            raise command
        return command

    def release(self) -> None:
        self.release_calls += 1
        self.opened = False
        self.commands.put((False, None))

    def await_read(self, number: int) -> None:
        assert self.read_started.get(timeout=5) == number

    def deliver(self, command) -> None:
        next_read = self.read_calls + 1
        self.commands.put(command)
        # Entering the next read proves the preceding publication has finished.
        self.await_read(next_read)


class ShutdownCapture:
    """Keep one read active until the test (or forced release) permits exit."""

    def __init__(self) -> None:
        self.read_entered = Event()
        self.read_active = Event()
        self.allow_return = Event()
        self.release_unblocks = False
        self.release_while_reading = False
        self.release_calls = 0
        self.events: list[str] = []
        self.read_result = (True, np.zeros((2, 2, 3), dtype=np.uint8))
        self.read_error: Exception | None = None
        self.worker_error: RuntimeError | None = None

    def isOpened(self) -> bool:
        return self.release_calls == 0

    def read(self) -> tuple[bool, np.ndarray | None]:
        self.read_active.set()
        self.events.append("read_enter")
        self.read_entered.set()
        try:
            assert self.allow_return.wait(5), "test did not permit read to finish"
            if self.read_error is not None:
                raise self.read_error
            return self.read_result
        finally:
            self.read_active.clear()
            self.events.append("read_exit")

    def release(self) -> None:
        self.release_while_reading |= self.read_active.is_set()
        self.events.append("release")
        self.release_calls += 1
        if self.release_unblocks:
            self.allow_return.set()


@pytest.fixture
def shutdown_camera_rig(monkeypatch):
    capture = ShutdownCapture()
    monkeypatch.setattr(tracker_module.cv2, "VideoCapture", lambda index: capture)
    camera = LatestFrameCamera()
    capture_loop = camera._capture_loop

    def run(capture):
        try:
            capture_loop(capture)
        except RuntimeError as error:
            # Observe an unexpected backend exit without an unhandled-thread warning.
            capture.worker_error = error
        finally:
            capture.events.append("worker_exit")

    monkeypatch.setattr(camera, "_capture_loop", run)
    try:
        yield camera, capture
    finally:
        capture.allow_return.set()
        if camera._thread is not None:
            Thread.join(camera._thread, timeout=5)
            assert not camera._thread.is_alive(), "test worker failed to escape"
        camera.close()


@pytest.mark.parametrize("read_outcome", ["success", "failure", "cv2_error"])
def test_camera_normal_close_joins_before_release_without_read_overlap(
    shutdown_camera_rig, monkeypatch, read_outcome,
) -> None:
    camera, capture = shutdown_camera_rig
    if read_outcome == "failure":
        capture.read_result = (False, None)
    elif read_outcome == "cv2_error":
        capture.read_error = cv2.error("transient failure during shutdown")
    camera.start()
    assert capture.read_entered.wait(5)
    worker = camera._thread
    join = worker.join
    timeouts = []

    def graceful_join(timeout=None):
        assert camera._stop.is_set()
        capture.events.append("stop_seen")
        timeouts.append(timeout)
        capture.allow_return.set()
        join(timeout=timeout)

    monkeypatch.setattr(worker, "join", graceful_join)
    camera.close()
    assert not capture.release_while_reading
    assert not worker.is_alive()
    assert capture.worker_error is None
    assert capture.events == [
        "read_enter", "stop_seen", "read_exit", "worker_exit", "release",
    ]
    assert timeouts == [0.5]
    assert tracker_module._CAMERA_FORCED_CLOSE_TIMEOUT_S == 2.0
    assert capture.release_calls == 1
    camera.close()
    assert capture.release_calls == 1 and camera._thread is worker
    assert timeouts == [0.5] and camera.get_latest() is None


def test_camera_forced_close_unblocks_read_only_after_graceful_join(
    shutdown_camera_rig, monkeypatch,
) -> None:
    camera, capture = shutdown_camera_rig
    capture.release_unblocks = True
    monkeypatch.setattr(tracker_module, "_CAMERA_GRACEFUL_CLOSE_TIMEOUT_S", 0.0,
                        raising=False)
    monkeypatch.setattr(tracker_module, "_CAMERA_FORCED_CLOSE_TIMEOUT_S", 1.0,
                        raising=False)
    camera.start()
    assert capture.read_entered.wait(5)
    worker, timeouts = camera._thread, []
    join = worker.join

    def recorded_join(timeout=None):
        assert camera._stop.is_set()
        timeouts.append(timeout)
        capture.events.append(f"join_{len(timeouts)}")
        join(timeout=timeout)

    monkeypatch.setattr(worker, "join", recorded_join)
    camera.close()
    assert timeouts == [0.0, 1.0]
    assert capture.events.index("join_1") < capture.events.index("release")
    assert capture.events.index("release") < capture.events.index("join_2")
    assert capture.events.index("read_exit") < capture.events.index("worker_exit")
    assert capture.release_while_reading  # Concurrency is intentional in fallback.
    assert not worker.is_alive() and capture.worker_error is None
    camera.close()
    assert capture.release_calls == 1 and camera._thread is worker
    assert timeouts == [0.0, 1.0] and camera.get_latest() is None


def test_camera_stubborn_worker_still_raises_after_both_close_phases(
    shutdown_camera_rig, monkeypatch,
) -> None:
    camera, capture = shutdown_camera_rig
    monkeypatch.setattr(tracker_module, "_CAMERA_GRACEFUL_CLOSE_TIMEOUT_S", 0.0,
                        raising=False)
    monkeypatch.setattr(tracker_module, "_CAMERA_FORCED_CLOSE_TIMEOUT_S", 0.0,
                        raising=False)
    camera.start()
    assert capture.read_entered.wait(5)
    worker, timeouts = camera._thread, []
    join = worker.join

    def recorded_join(timeout=None):
        assert camera._stop.is_set()
        timeouts.append(timeout)
        capture.events.append(f"join_{len(timeouts)}")
        # Keep even the old hardcoded timeout fast while observing its argument.
        join(timeout=0.0)

    monkeypatch.setattr(worker, "join", recorded_join)
    with pytest.raises(RuntimeError, match="Camera capture thread did not stop after release"):
        camera.close()
    assert timeouts == [0.0, 0.0]
    assert capture.events == ["read_enter", "join_1", "release", "join_2"]
    assert capture.release_calls == 1 and worker.is_alive()
    # The fixture also permits escape if any earlier assertion fails.
    capture.allow_return.set()
    join(timeout=5)
    assert not worker.is_alive() and capture.worker_error is None
    camera.close()
    assert capture.release_calls == 1 and timeouts == [0.0, 0.0]


@pytest.mark.parametrize("stop_requested", [False, True])
def test_camera_close_handles_worker_already_exited(
    shutdown_camera_rig, monkeypatch, stop_requested,
) -> None:
    camera, capture = shutdown_camera_rig
    camera.start()
    assert capture.read_entered.wait(5)
    worker = camera._thread
    if stop_requested:
        camera._stop.set()
    else:
        capture.read_error = RuntimeError("backend stopped unexpectedly")
    capture.allow_return.set()
    worker.join(timeout=5)
    assert not worker.is_alive()
    assert capture.release_calls == (0 if stop_requested else 1)
    if not stop_requested:
        assert str(capture.worker_error) == "backend stopped unexpectedly"
    timeouts = []
    monkeypatch.setattr(worker, "join", lambda timeout=None: timeouts.append(timeout))
    camera.close()
    camera.close()
    assert timeouts == []
    assert capture.release_calls == 1 and not capture.release_while_reading


@pytest.fixture
def camera_rig(monkeypatch):
    # Queue-controlled reads need fallback; exercise it without a real grace delay.
    monkeypatch.setattr(tracker_module, "_CAMERA_GRACEFUL_CLOSE_TIMEOUT_S", 0.0,
                        raising=False)
    capture = ControlledCapture()
    sources = []

    def create(source):
        sources.append(source)
        return capture

    monkeypatch.setattr(tracker_module.cv2, "VideoCapture", create)
    camera = LatestFrameCamera(camera_index=2)
    yield camera, capture, sources
    camera.close()


def start_camera(camera: LatestFrameCamera, capture: ControlledCapture) -> None:
    camera.start()
    capture.await_read(1)


def test_camera_startup_open_failure_is_clear_and_releases(monkeypatch) -> None:
    capture = ControlledCapture(opened=False)
    monkeypatch.setattr(tracker_module.cv2, "VideoCapture", lambda source: capture)
    camera = LatestFrameCamera(camera_index=2)
    try:
        with pytest.raises(RuntimeError, match="camera.*2"):
            camera.start()
    finally:
        camera.close()
    assert capture.release_calls == 1
    assert capture.read_calls == 0


def test_camera_is_opened_exception_releases_before_caller_cleanup(monkeypatch) -> None:
    capture = ControlledCapture()
    failure = RuntimeError("synthetic isOpened failure")

    def fail_open_check():
        raise failure

    monkeypatch.setattr(capture, "isOpened", fail_open_check)
    monkeypatch.setattr(tracker_module.cv2, "VideoCapture", lambda source: capture)
    worker_starts = []
    monkeypatch.setattr(Thread, "start", lambda thread: worker_starts.append(thread))
    camera = LatestFrameCamera(camera_index=2)
    try:
        with pytest.raises(RuntimeError, match="synthetic isOpened failure") as raised:
            camera.start()
        assert raised.value is failure
        assert capture.release_calls == 1
        assert capture.read_calls == 0
        assert worker_starts == []
    finally:
        camera.close()
    assert capture.release_calls == 1


def test_camera_is_lazy_and_returns_none_before_publication(camera_rig) -> None:
    camera, capture, sources = camera_rig
    assert sources == []
    assert camera.get_latest() is None
    start_camera(camera, capture)
    assert sources == [2]
    assert camera.get_latest() is None


def test_camera_publishes_frame_with_monotonic_clock(camera_rig, monkeypatch) -> None:
    camera, capture, _ = camera_rig
    monkeypatch.setattr(tracker_module, "time", SimpleNamespace(monotonic=lambda: 42.125))
    start_camera(camera, capture)
    capture.deliver((True, bgr_image(7)))
    frame = camera.get_latest()
    assert isinstance(frame, CameraFrame)
    assert frame.timestamp_s == 42.125
    np.testing.assert_array_equal(frame.bgr, bgr_image(7))


def test_camera_newest_frame_overwrites_previous_and_sequence_increases(camera_rig) -> None:
    camera, capture, _ = camera_rig
    start_camera(camera, capture)
    capture.deliver((True, bgr_image(1)))
    first = camera.get_latest()
    capture.deliver((True, bgr_image(2)))
    capture.deliver((True, bgr_image(3)))
    newest = camera.get_latest(after_sequence=first.sequence)
    assert newest.sequence == first.sequence + 2
    np.testing.assert_array_equal(newest.bgr, bgr_image(3))
    assert camera.get_latest(after_sequence=newest.sequence) is None
    assert camera.get_latest(after_sequence=newest.sequence + 10) is None
    assert camera.get_latest(after_sequence=newest.sequence - 1).sequence == newest.sequence


def test_camera_publication_is_safe_if_capture_reuses_array(camera_rig) -> None:
    camera, capture, _ = camera_rig
    start_camera(camera, capture)
    reusable_buffer = bgr_image(1)
    capture.deliver((True, reusable_buffer))
    reusable_buffer[:] = 9
    first = camera.get_latest()
    np.testing.assert_array_equal(first.bgr, bgr_image(1))
    capture.deliver((True, reusable_buffer))
    np.testing.assert_array_equal(camera.get_latest().bgr, bgr_image(9))
    np.testing.assert_array_equal(first.bgr, bgr_image(1))


def test_camera_consumer_array_writes_do_not_mutate_latest_slot(camera_rig) -> None:
    camera, capture, _ = camera_rig
    start_camera(camera, capture)
    capture.deliver((True, bgr_image(1)))
    first = camera.get_latest()
    first.bgr[:] = 99
    np.testing.assert_array_equal(camera.get_latest().bgr, bgr_image(1))


@pytest.mark.parametrize("failure", [(False, None), (True, None), cv2.error("transient read failure")])
def test_camera_transient_read_failure_does_not_kill_capture(camera_rig, failure) -> None:
    camera, capture, _ = camera_rig
    start_camera(camera, capture)
    capture.deliver(failure)
    assert camera.get_latest() is None
    capture.deliver((True, bgr_image(4)))
    frame = camera.get_latest()
    np.testing.assert_array_equal(frame.bgr, bgr_image(4))
    capture.deliver((False, None))
    assert camera.get_latest(after_sequence=frame.sequence) is None
    capture.deliver((True, bgr_image(5)))
    assert camera.get_latest().sequence == frame.sequence + 1


def test_camera_close_releases_once_and_joins_blocked_read(camera_rig) -> None:
    camera, capture, _ = camera_rig
    start_camera(camera, capture)
    camera.close()
    camera.close()
    assert capture.release_calls == 1
    assert all(not thread.is_alive() for thread in capture.reader_threads)
    assert camera.get_latest() is None


def test_camera_start_is_idempotent(camera_rig) -> None:
    camera, capture, sources = camera_rig
    start_camera(camera, capture)
    camera.start()
    assert sources == [2]


def test_camera_close_before_start_is_safe_and_cannot_reopen(camera_rig) -> None:
    camera, capture, sources = camera_rig
    camera.close()
    camera.close()
    with pytest.raises(RuntimeError, match="closed"):
        camera.start()
    assert sources == []
    assert capture.release_calls == 0


def test_camera_context_starts_and_releases_on_exception(camera_rig) -> None:
    camera, capture, _ = camera_rig
    with pytest.raises(RuntimeError, match="consumer failed"):
        with camera as opened:
            assert opened is camera
            capture.await_read(1)
            raise RuntimeError("consumer failed")
    assert capture.release_calls == 1
    assert all(not thread.is_alive() for thread in capture.reader_threads)


def test_camera_releases_if_thread_start_fails(camera_rig, monkeypatch) -> None:
    camera, capture, _ = camera_rig

    def fail_start(self):
        raise RuntimeError("thread start failed")

    monkeypatch.setattr(Thread, "start", fail_start)
    with pytest.raises(RuntimeError, match="thread start failed"):
        camera.start()
    camera.close()
    assert capture.release_calls == 1
