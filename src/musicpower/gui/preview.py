"""Pure raw-landmark role overlays; no Qt widgets or musical decisions."""

import cv2
import numpy as np

from musicpower.music.models import RoutedHands
from musicpower.vision.topology import HAND_CONNECTIONS

from .theme import EXPRESSION_ROLE, PLAY_ROLE


def _bgr(color: str) -> tuple[int, int, int]:
    return tuple(int(color[index:index + 2], 16) for index in (5, 3, 1))


def render_role_preview(frame_bgr: np.ndarray, routed_hands: RoutedHands) -> np.ndarray:
    """Return an owned uint8 BGR copy with the already assigned hand roles.

    Image-relative X/Y are clamped before conversion to pixel coordinates.
    Z and handedness do not participate in drawing or role assignment.
    """
    if (
        not isinstance(frame_bgr, np.ndarray)
        or frame_bgr.dtype != np.uint8
        or frame_bgr.ndim != 3
        or frame_bgr.shape[2] != 3
        or frame_bgr.shape[0] == 0
        or frame_bgr.shape[1] == 0
    ):
        raise ValueError("frame_bgr must be a nonempty uint8 H x W x 3 BGR array")
    output = frame_bgr.copy()
    height, width = output.shape[:2]
    for hand, role, color in (
        (routed_hands.play, "PLAY", _bgr(PLAY_ROLE)),
        (routed_hands.expression, "EXPRESSION", _bgr(EXPRESSION_ROLE)),
    ):
        if hand is None:
            continue
        xy = np.clip(hand.raw_landmarks[:, :2], 0.0, 1.0).astype(np.float64)
        xy *= (width - 1, height - 1)
        points = [tuple(int(value) for value in point) for point in xy]
        for start, end in HAND_CONNECTIONS:
            cv2.line(output, points[start], points[end], color, 2, cv2.LINE_AA)
        for point in points:
            cv2.circle(output, point, 3, color, -1, cv2.LINE_AA)
        (text_width, text_height), _ = cv2.getTextSize(
            role, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
        )
        x = min(points[0][0], max(0, width - text_width - 1))
        y = min(height - 1, max(text_height, points[0][1] - 8))
        cv2.putText(
            output, role, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA
        )
    return output
