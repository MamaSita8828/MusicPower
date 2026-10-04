"""Role continuity and global raw-image control coordinates, without inference."""

from collections.abc import Sequence
import math

from musicpower.vision.models import HandFrame
from musicpower.vision.topology import PALM_POINTS

from .models import HandMode, HandRoles, RoutedHands, _finite_real


def global_palm_y(hand: HandFrame) -> float:
    """Mean raw image-space Y; these coordinates are not metric distances."""
    return sum(float(hand.raw_landmarks[index, 1]) for index in PALM_POINTS) / len(PALM_POINTS)


def vertical_position(palm_y: float, top: float = 0.15, bottom: float = 0.85) -> float:
    y = _finite_real(palm_y, "palm_y")
    upper = _finite_real(top, "top")
    lower = _finite_real(bottom, "bottom")
    if not 0 <= upper < lower <= 1:
        raise ValueError("vertical zone must satisfy 0 <= top < bottom <= 1")
    return min(1.0, max(0.0, (lower - y) / (lower - upper)))


class TimeSmoother:
    def __init__(self, tau_s: float = 0.12) -> None:
        self._tau_s = _finite_real(tau_s, "tau_s")
        if self._tau_s <= 0:
            raise ValueError("tau_s must be positive")
        self.reset()

    def update(self, target: float, timestamp_s: float) -> float:
        timestamp = _finite_real(timestamp_s, "timestamp_s")
        value = _finite_real(target, "target")
        if self._last_timestamp_s is not None and timestamp < self._last_timestamp_s:
            raise ValueError("timestamp_s must be non-decreasing")
        if self._last_timestamp_s is not None:
            dt = timestamp - self._last_timestamp_s
            alpha = -math.expm1(-dt / self._tau_s)
            # The equivalent weighted form also avoids overflowing target - previous.
            value = (1 - alpha) * self._value + alpha * value
        self._value = value
        self._last_timestamp_s = timestamp
        return value

    def reset(self) -> None:
        self._value: float | None = None
        self._last_timestamp_s: float | None = None


def _unique_nearest(candidates: list[tuple[float, int]]) -> int | None:
    """A numerical distance tie is unresolved, independent of list order."""
    ordered = sorted(candidates)
    if not ordered:
        return None
    if len(ordered) > 1 and math.isclose(ordered[0][0], ordered[1][0], rel_tol=1e-12, abs_tol=1e-12):
        return None
    return ordered[0][1]


class HandRoleRouter:
    def __init__(self, max_continuity_distance: float = 0.25) -> None:
        self._max_distance = _finite_real(max_continuity_distance, "max_continuity_distance")
        if self._max_distance < 0:
            raise ValueError("max_continuity_distance must be non-negative")
        self.reset()

    def route(self, hands: Sequence[HandFrame], hand_mode: HandMode,
              hand_roles: HandRoles) -> RoutedHands:
        if not isinstance(hand_mode, HandMode) or not isinstance(hand_roles, HandRoles):
            raise ValueError("hand_mode and hand_roles must use the public enums")
        if self._hand_roles is not None and hand_roles is not self._hand_roles:
            # Preserve physical-hand history when its configured musical role changes.
            self._previous_xy.reverse()
        self._hand_roles = hand_roles
        # A repeated reference is still one physical observation.
        observed = list({id(hand): hand for hand in hands}.values())
        expected = ("Right", "Left") if hand_roles is HandRoles.NORMAL else ("Left", "Right")
        role_count = 1 if hand_mode is HandMode.ONE_HAND else 2
        matches = {label: [i for i, hand in enumerate(observed) if hand.handedness == label]
                   for label in ("Right", "Left")}
        assigned: list[int | None] = [None, None]
        for role in range(role_count):
            if len(matches[expected[role]]) == 1:
                assigned[role] = matches[expected[role]][0]

        # Each ambiguous hand proposes its uniquely closest unresolved role.
        proposals: list[list[tuple[float, int]]] = [[], []]
        for index, hand in enumerate(observed):
            if index in assigned:
                continue
            label = hand.handedness
            if label in matches and len(matches[label]) == 1:
                continue  # An unambiguous opposite-role label is never reassigned.
            distances = []
            for role in range(role_count):
                previous = self._previous_xy[role]
                if assigned[role] is None and previous is not None:
                    distance = math.hypot(float(hand.wrist_position[0]) - previous[0],
                                          float(hand.wrist_position[1]) - previous[1])
                    if distance <= self._max_distance:
                        distances.append((distance, role))
            role = _unique_nearest(distances)
            if role is not None:
                proposals[role].append((next(d for d, r in distances if r == role), index))
        for role in range(role_count):
            if assigned[role] is None:
                assigned[role] = _unique_nearest(proposals[role])
            if assigned[role] is not None:
                wrist = observed[assigned[role]].wrist_position
                self._previous_xy[role] = (float(wrist[0]), float(wrist[1]))

        return RoutedHands(
            None if assigned[0] is None else observed[assigned[0]],
            None if assigned[1] is None else observed[assigned[1]],
        )

    def reset(self) -> None:
        self._previous_xy: list[tuple[float, float] | None] = [None, None]
        self._hand_roles: HandRoles | None = None
