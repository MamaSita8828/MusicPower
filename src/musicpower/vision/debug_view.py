"""Stateless OpenCV rendering in relative image-landmark coordinates."""

from __future__ import annotations

import cv2
import numpy as np

from musicpower.gesture import GestureUpdate

from .capture import CaptureState
from .models import HandFeatures, HandFrame
from .topology import HAND_CONNECTIONS


def render_debug_frame(
    bgr: np.ndarray,
    hand_frame: HandFrame | None,
    features: HandFeatures | None,
    capture_state: CaptureState,
    active_label: str,
    fps: float,
    message: str | None = None,
    gesture_update: GestureUpdate | None = None,
    recognizer_mode: str | None = None,
) -> np.ndarray:
    """Copy the frame, draw raw landmarks and overlay current pipeline state."""
    mode = None
    if recognizer_mode is not None:
        if not isinstance(recognizer_mode, str) or recognizer_mode.lower() not in ("rules", "ml"):
            raise ValueError("recognizer_mode must be rules or ml")
        mode = recognizer_mode.upper()
    rendered = bgr.copy()
    height, width = rendered.shape[:2]
    if hand_frame is not None:
        # Clamp before multiplying, including finite coordinates far beyond [0,1].
        xy = np.clip(hand_frame.raw_landmarks[:, :2], 0.0, 1.0)
        points = [
            (round(float(x) * (width - 1)), round(float(y) * (height - 1)))
            for x, y in xy
        ]
        for start, end in HAND_CONNECTIONS:
            cv2.line(rendered, points[start], points[end], (80, 220, 80), 2)
        for point in points:
            cv2.circle(rendered, point, 3, (0, 200, 255), -1)

    tracking = "HAND" if hand_frame is not None else "NO HAND"
    handedness = (hand_frame.handedness or "unknown") if hand_frame is not None else "n/a"
    wrist = "n/a"
    velocity = "n/a"
    if hand_frame is not None:
        wrist = "/".join(f"{value:.3f}" for value in hand_frame.wrist_position)
        if features is not None:
            velocity = "/".join(f"{value:.3f}" for value in features.wrist_velocity)
    lines = [
        f"Tracking: {tracking} | Handedness: {handedness}",
        f"Processing FPS: {fps:.1f}",
        f"Wrist x/y/z (relative): {wrist}",
        f"Velocity x/y/z (coord/s): {velocity}",
        f"Capture: {capture_state.value}",
        f"Label: {active_label}",
    ]
    if mode is not None:
        lines.append(f"Recognizer: {mode}")
    if message:
        lines.append(f"Status: {message}")
    if gesture_update is not None:
        raw = gesture_update.raw
        lines.extend([
            f"Raw gesture: {raw.label.value}",
            f"Score: {raw.score:.2f}",
            f"Stable gesture: {gesture_update.stable_label.value}",
            f"Index: {raw.fingers.index.value}",
            f"Middle: {raw.fingers.middle.value}",
            f"Ring: {raw.fingers.ring.value}",
            f"Pinky: {raw.fingers.pinky.value}",
        ])
        event = gesture_update.event
        if event is not None:
            lines.append(
                f"Gesture event: {event.type.value} {event.previous.value} -> {event.current.value}"
            )
    # Fit the extended block in common 240 px previews; keep legacy spacing
    # for callers without gesture state and for taller camera frames.
    line_step = (min(24, max(14, (height - 30) // len(lines)))
                 if gesture_update is not None else 24)
    for index, text in enumerate(lines):
        origin = (8, 22 + index * line_step)
        # Two strokes keep text readable over changing camera pixels.
        cv2.putText(rendered, text, origin, cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(rendered, text, origin, cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (255, 255, 255), 1, cv2.LINE_AA)
    return rendered
