"""B2 Air capability authority and observation-driven gesture action mapping.

Recognition supplies stabilized events; this module never inspects raw predictions,
starts audio, or schedules notes. Frozen B1 contracts and its v1.0 gate stay intact.
"""

from dataclasses import dataclass, replace
from typing import Callable

from musicpower.config import (
    ActionType, GestureAction, ProfileConfig, ProfileMode, ProfileValidationError,
    default_air_profile, profile_to_dict, validate_profile, validate_runtime_profile,
)
from musicpower.gesture.models import GestureEvent, GestureEventType, GestureLabel, GestureUpdate

from .models import MusicControllerConfig, _finite_real


_LEGACY_BINDINGS = default_air_profile().bindings
_AIR_ACTIONS = frozenset((
    ActionType.PLAY_AIR, ActionType.STOP_ALL, ActionType.NEXT_INSTRUMENT,
    ActionType.TOGGLE_PITCH_MODE, ActionType.SET_INSTRUMENT, ActionType.NONE,
))


def validate_air_profile(profile: ProfileConfig) -> ProfileConfig:
    """B2 support check, distinct from the frozen B1 v1.0 compatibility check.

    Only custom bindings are newly executable. All other capability restrictions
    still apply, including the current session's default stabilization/audio.
    """
    if type(profile) is not ProfileConfig:
        raise ProfileValidationError("$", "expected validated ProfileConfig")
    validate_profile(profile_to_dict(profile))
    if profile.mode is not ProfileMode.AIR_INSTRUMENT:
        raise ProfileValidationError("$.mode", "unsupported by B2 Air runtime")
    for i, binding in enumerate(profile.bindings):
        if binding.action.type not in _AIR_ACTIONS:
            raise ProfileValidationError(f"$.bindings[{i}].action.type",
                                         f"unsupported by B2 Air runtime: {binding.action.type.value}")
    # Project only the settings into B1's legacy gate. This never authorizes the
    # original bindings: the independent B2 allowlist above does that explicitly.
    validate_runtime_profile(replace(profile, bindings=_LEGACY_BINDINGS))
    return profile


def air_controller_config(profile: ProfileConfig) -> MusicControllerConfig:
    """Pure settings projection; never rewrite or activate the supplied profile."""
    validate_air_profile(profile)
    return replace(profile, bindings=_LEGACY_BINDINGS).to_legacy_controller_config()


@dataclass(frozen=True, slots=True)
class MappedGestureUpdate:
    """Gate is gesture permission, not proof that an audible note has started.

    actions are emitted once per accepted event. transition is None on holds and
    replayed deliveries. safety_stop also covers stable UNKNOWN without an event.
    """
    timestamp_s: float
    actions: tuple[GestureAction, ...]
    playing_gate: bool
    gate_opened: bool
    gate_released: bool
    transition: GestureEvent | None
    safety_stop: bool


class GestureActionMapper:
    def __init__(self, profile: ProfileConfig, *,
                 capability_validator: Callable[[ProfileConfig], ProfileConfig] = validate_air_profile) -> None:
        # A capability callback may restrict execution, never bypass B1 validity.
        if type(profile) is not ProfileConfig:
            raise ProfileValidationError("$", "expected validated ProfileConfig")
        validate_profile(profile_to_dict(profile))
        self._profile = capability_validator(profile)
        if self._profile is not profile:
            raise ProfileValidationError("$", "capability validator must return the original profile")
        self._bindings = {binding.gesture: binding.action for binding in profile.bindings}
        self.reset()

    @property
    def profile(self) -> ProfileConfig:
        return self._profile

    @property
    def playing_gate(self) -> bool:
        return self._playing_gate

    def reset(self) -> None:
        """Begin an independent observation stream, with no open gate or clock."""
        self._playing_gate = False
        self._last_timestamp_s: float | None = None
        self._last_event: GestureEvent | None = None

    def update(self, gesture: GestureUpdate, *, timestamp_s: float | None = None) -> MappedGestureUpdate:
        """Map one stabilized observation without consulting the wall clock.

        The explicit clock, if provided, is the controller's monotonic timestamp.
        Equal timestamps and an arbitrary first origin are accepted, as in v1.0.
        Invalid inputs leave all mapper state unchanged.
        """
        if type(gesture) is not GestureUpdate:
            raise ValueError("gesture must be GestureUpdate")
        now = _finite_real(gesture.timestamp_s if timestamp_s is None else timestamp_s, "timestamp_s")
        _finite_real(gesture.timestamp_s, "gesture.timestamp_s")
        if self._last_timestamp_s is not None and now < self._last_timestamp_s:
            raise ValueError("timestamp_s must be non-decreasing")
        if type(gesture.stable_label) is not GestureLabel:
            raise ValueError("stable_label must be GestureLabel")
        event = gesture.event
        if event is not None:
            if type(event) is not GestureEvent or type(event.type) is not GestureEventType:
                raise ValueError("event must use GestureEvent and GestureEventType")
            if type(event.current) is not GestureLabel or type(event.previous) is not GestureLabel:
                raise ValueError("event labels must use GestureLabel")
            event_time = _finite_real(event.timestamp_s, "event.timestamp_s")
            if self._last_event is not None and event_time < self._last_event.timestamp_s:
                raise ValueError("event.timestamp_s must be non-decreasing")
            if event.current is not gesture.stable_label:
                raise ValueError("event.current must equal stable_label")

        previous_gate = self._playing_gate
        binding = self._bindings.get(gesture.stable_label)
        gate = previous_gate and binding is not None and binding.type is ActionType.PLAY_AIR
        transition = event if event is not None and event != self._last_event else None
        actions: tuple[GestureAction, ...] = ()
        safety_stop = False
        if transition is not None:
            if transition.type is GestureEventType.EXIT or transition.current is GestureLabel.UNKNOWN:
                gate = False
                safety_stop = True
            else:
                actions = (binding,) if binding is not None else ()
                gate = binding is not None and binding.type is ActionType.PLAY_AIR
        elif gesture.stable_label is GestureLabel.UNKNOWN:
            gate = False
            safety_stop = previous_gate

        result = MappedGestureUpdate(now, actions, gate, gate and not previous_gate,
                                     previous_gate and not gate, transition, safety_stop)
        # Commit only after every validation and decision succeeds.
        self._playing_gate = gate
        self._last_timestamp_s = now
        if transition is not None:
            self._last_event = transition
        return result


__all__ = [
    "GestureActionMapper", "MappedGestureUpdate", "validate_air_profile", "air_controller_config",
]
