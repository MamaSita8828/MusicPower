"""Deterministic dwell filtering, driven only by observation timestamps."""

from musicpower.gesture.models import (
    GestureEvent,
    GestureEventType,
    GestureLabel,
    GesturePrediction,
    GestureStabilizerConfig,
    GestureUpdate,
    _require_finite,
)


_KNOWN_LABELS = (GestureLabel.OPEN_PALM, GestureLabel.FIST,
                 GestureLabel.VICTORY, GestureLabel.INDEX_UP)


class GestureStabilizer:
    def __init__(
        self,
        config: GestureStabilizerConfig = GestureStabilizerConfig(),
    ):
        self._config = config
        self.reset()

    def update(
        self,
        prediction: GesturePrediction,
        timestamp_s: float,
    ) -> GestureUpdate:
        _require_finite(timestamp_s, "timestamp_s")
        if self._last_timestamp_s is not None and timestamp_s < self._last_timestamp_s:
            raise ValueError("timestamp_s must be non-decreasing")

        effective = GestureLabel.UNKNOWN
        if prediction.label in _KNOWN_LABELS and prediction.score >= self._config.min_known_score:
            effective = prediction.label

        event = None
        if effective == self._stable_label:
            self._candidate_label = None
            self._candidate_start_s = None
        else:
            candidate_changed = effective != self._candidate_label
            if candidate_changed:
                self._candidate_label = effective
                self._candidate_start_s = timestamp_s
            dwell = (self._config.release_dwell_s if effective == GestureLabel.UNKNOWN
                     else self._config.activation_dwell_s)
            # Compare with the observation-based deadline; no tolerance or
            # fabricated elapsed time. Positive dwell needs time to advance,
            # even if a large timestamp rounds start+dwell to start.
            if dwell == 0 or (not candidate_changed
                              and timestamp_s > self._candidate_start_s
                              and timestamp_s >= self._candidate_start_s + dwell):
                previous = self._stable_label
                self._stable_label = effective
                if previous == GestureLabel.UNKNOWN:
                    event_type = GestureEventType.ENTER
                elif effective == GestureLabel.UNKNOWN:
                    event_type = GestureEventType.EXIT
                else:
                    event_type = GestureEventType.CHANGE
                event = GestureEvent(event_type, timestamp_s, previous, effective)
                self._candidate_label = None
                self._candidate_start_s = None

        self._last_timestamp_s = timestamp_s
        return GestureUpdate(timestamp_s, prediction, self._stable_label, event)

    def reset(self) -> None:
        self._last_timestamp_s = None
        self._candidate_label = None
        self._candidate_start_s = None
        self._stable_label = GestureLabel.UNKNOWN
