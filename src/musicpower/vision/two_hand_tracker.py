"""Adjacent two-hand MediaPipe adapter; no camera or musical role ownership."""

from __future__ import annotations

import math
from os import PathLike, fspath
from types import TracebackType
from typing import Self

import cv2
import mediapipe as mp
import numpy as np

from .models import HandFrame, normalize_landmarks


class TwoHandTracker:
    """Return up to two validated hands in MediaPipe result order.

    Call process_bgr sequentially. The caller supplies the .task model path;
    the adapter owns only the landmarker and assigns no hand roles.
    """

    def __init__(self, model_path: str | PathLike[str]) -> None:
        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=fspath(model_path)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=2,
        )
        self._landmarker = mp.tasks.vision.HandLandmarker.create_from_options(options)
        self._previous_timestamp_ms: int | None = None
        self._closed = False

    def process_bgr(self, frame_bgr: np.ndarray, timestamp_s: float) -> tuple[HandFrame, ...]:
        """Preserve observation seconds while advancing MediaPipe VIDEO time."""
        if self._closed:
            raise RuntimeError("TwoHandTracker is closed")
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

        # Mirror accepted HandTracker: MediaPipe stores signed int64 microseconds.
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
            return ()
        if len(result.hand_landmarks) > 2:
            raise ValueError("MediaPipe returned more than two hands for num_hands=2")

        categories = getattr(result, "handedness", None)
        frames: list[HandFrame] = []
        for index, landmarks in enumerate(result.hand_landmarks):
            raw = np.array([(point.x, point.y, point.z) for point in landmarks], dtype=np.float32)
            normalized = normalize_landmarks(raw)
            handedness = None
            if categories and index < len(categories) and categories[index]:
                category = categories[index][0]
                handedness = getattr(category, "category_name", None)
                if handedness is None:
                    handedness = getattr(category, "display_name", None)
            frames.append(HandFrame(
                timestamp_s=timestamp_s,
                handedness=handedness,
                raw_landmarks=raw,
                normalized_landmarks=normalized,
                wrist_position=raw[0].copy(),
            ))
        return tuple(frames)

    def close(self) -> None:
        """Release the landmarker once; further calls are safe."""
        if not self._closed:
            self._closed = True
            self._landmarker.close()

    def __enter__(self) -> Self:
        if self._closed:
            raise RuntimeError("TwoHandTracker is closed")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
