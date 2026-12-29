"""MediaPipe Tasks adapter and a one-slot, latest-frame OpenCV camera."""

from __future__ import annotations

import math
from os import PathLike, fspath
from threading import Event, Lock, Thread
import time
from types import TracebackType
from typing import Self

import cv2
import mediapipe as mp
import numpy as np

from .models import CameraFrame, HandFrame, normalize_landmarks


_CAMERA_GRACEFUL_CLOSE_TIMEOUT_S = 0.5
_CAMERA_FORCED_CLOSE_TIMEOUT_S = 2.0


class HandTracker:
    """Track one hand in VIDEO mode using an externally supplied .task file.

    Call process_bgr sequentially. The adapter owns the landmarker and never
    downloads models or exposes MediaPipe result objects to consumers.
    """

    def __init__(self, model_path: str | PathLike[str]) -> None:
        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=fspath(model_path)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=1,
        )
        self._landmarker = mp.tasks.vision.HandLandmarker.create_from_options(options)
        self._previous_timestamp_ms: int | None = None
        self._closed = False

    def process_bgr(self, frame_bgr: np.ndarray, timestamp_s: float) -> HandFrame | None:
        """Convert BGR to RGB and return only validated NumPy hand contracts."""
        if self._closed:
            raise RuntimeError("HandTracker is closed")
        if (
            not isinstance(frame_bgr, np.ndarray)
            or frame_bgr.ndim != 3
            or frame_bgr.shape[2] != 3
            or frame_bgr.shape[0] == 0
            or frame_bgr.shape[1] == 0
            or frame_bgr.dtype != np.uint8
        ):
            raise ValueError("frame_bgr must be a nonempty uint8 BGR image with shape (H, W, 3)")
        if not math.isfinite(timestamp_s) or timestamp_s < 0:
            raise ValueError("timestamp_s must be finite and nonnegative")

        # MediaPipe converts milliseconds to signed int64 microseconds.
        milliseconds = timestamp_s * 1000
        if not math.isfinite(milliseconds):
            raise ValueError("timestamp_s exceeds the safe MediaPipe timestamp range")
        timestamp_ms = round(milliseconds)
        if self._previous_timestamp_ms is not None:
            timestamp_ms = max(timestamp_ms, self._previous_timestamp_ms + 1)
        if timestamp_ms > (2**63 - 1) // 1000:
            raise ValueError("timestamp_s exceeds the safe MediaPipe timestamp range")

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        self._previous_timestamp_ms = timestamp_ms
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        if not result.hand_landmarks:
            return None

        raw = np.array(
            [(point.x, point.y, point.z) for point in result.hand_landmarks[0]],
            dtype=np.float32,
        )
        normalized = normalize_landmarks(raw)
        categories = getattr(result, "handedness", None)
        handedness = None
        if categories and categories[0]:
            handedness = getattr(categories[0][0], "category_name", None)
        return HandFrame(
            timestamp_s=timestamp_s,
            handedness=handedness,
            raw_landmarks=raw,
            normalized_landmarks=normalized,
            wrist_position=raw[0].copy(),
        )

    def close(self) -> None:
        """Release the landmarker once; further calls are safe."""
        if not self._closed:
            self._closed = True
            self._landmarker.close()

    def __enter__(self) -> Self:
        if self._closed:
            raise RuntimeError("HandTracker is closed")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


class LatestFrameCamera:
    """Capture on a thread, overwriting exactly one latest CameraFrame slot.

    Construction is lazy. start() opens the camera; close() is terminal.
    Returned frames have their own pixels, independent of both the capture
    backend's reused buffers and the stored latest frame.
    """

    def __init__(self, camera_index: int = 0) -> None:
        self._camera_index = camera_index
        self._capture: cv2.VideoCapture | None = None
        self._thread: Thread | None = None
        self._stop = Event()
        self._slot_lock = Lock()
        self._lifecycle_lock = Lock()
        self._release_lock = Lock()
        self._latest: CameraFrame | None = None
        self._sequence = -1
        self._released = False
        self._closed = False

    def start(self) -> None:
        """Open synchronously, then start capture; raise clearly on failure."""
        with self._lifecycle_lock:
            if self._closed:
                raise RuntimeError("LatestFrameCamera is closed")
            if self._thread is not None:
                return
            capture = cv2.VideoCapture(self._camera_index)
            self._capture = capture
            self._released = False
            try:
                opened = capture.isOpened()
            except Exception:
                self._release_capture()
                raise
            if not opened:
                self._release_capture()
                raise RuntimeError(f"Could not open camera {self._camera_index}")
            self._thread = Thread(
                target=self._capture_loop,
                args=(capture,),
                name=f"MusicPowerCamera-{self._camera_index}",
                daemon=True,
            )
            try:
                self._thread.start()
            except Exception:
                self._thread = None
                self._closed = True
                self._release_capture()
                raise

    def _capture_loop(self, capture: cv2.VideoCapture) -> None:
        try:
            while not self._stop.is_set():
                try:
                    success, pixels = capture.read()
                except cv2.error:
                    success, pixels = False, None
                if self._stop.is_set():
                    break
                if not success or pixels is None:
                    # A stop-aware backoff avoids busy spinning on failed reads.
                    self._stop.wait(0.01)
                    continue
                frame = CameraFrame(
                    sequence=self._sequence + 1,
                    timestamp_s=time.monotonic(),
                    bgr=pixels,
                )
                with self._slot_lock:
                    if self._stop.is_set():
                        break
                    self._sequence = frame.sequence
                    self._latest = frame
        finally:
            # Stop-driven cleanup belongs to close(), after its graceful join.
            # Unexpected worker exits still release their own capture.
            if not self._stop.is_set():
                self._release_capture()

    def get_latest(self, after_sequence: int = -1) -> CameraFrame | None:
        """Return a copied latest frame only when its sequence is newer."""
        with self._slot_lock:
            frame = self._latest
            if frame is None or frame.sequence <= after_sequence:
                return None
            return CameraFrame(frame.sequence, frame.timestamp_s, frame.bgr)

    def _release_capture(self) -> None:
        with self._release_lock:
            if self._capture is not None and not self._released:
                self._capture.release()
                self._released = True

    def close(self) -> None:
        """Join gracefully first; release and join again if capture is blocked."""
        with self._lifecycle_lock:
            self._closed = True
            self._stop.set()
            if self._thread is not None and self._thread.is_alive():
                self._thread.join(timeout=_CAMERA_GRACEFUL_CLOSE_TIMEOUT_S)
            if self._thread is not None and self._thread.is_alive():
                self._release_capture()
                self._thread.join(timeout=_CAMERA_FORCED_CLOSE_TIMEOUT_S)
                if self._thread.is_alive():
                    raise RuntimeError("Camera capture thread did not stop after release")
            else:
                self._release_capture()
            with self._slot_lock:
                self._latest = None

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
