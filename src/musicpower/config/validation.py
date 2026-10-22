"""Strict, dependency-free validation of the bundled trusted profile schema.

This is deliberately not a general JSON Schema engine. Only the keywords used in
profile.schema.json are evaluated, with no network refs, plugins or user schemas.
Runtime capability validation is a separate, fail-closed v1.0 compatibility gate.
"""

from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from importlib.resources import files
import json
import math
import re

from . import models as m
from musicpower.gesture.models import GestureStabilizerConfig
from musicpower.music.models import INSTRUMENT_PROFILES


class ProfileValidationError(ValueError):
    def __init__(self, field: str, reason: str):
        self.field = field
        self.reason = reason
        super().__init__(f"{field}: {reason}")


@lru_cache(maxsize=1)
def _schema() -> dict:
    return json.loads(files("musicpower.config").joinpath("profile.schema.json").read_text(encoding="utf-8"))


def load_profile_schema() -> dict:
    """Return a detached copy; JSON Schema defaults are annotations only."""
    return deepcopy(_schema())


def _resolve(schema: dict) -> dict:
    if "$ref" not in schema:
        return schema
    key = schema["$ref"].removeprefix("#/$defs/")
    return {**_schema()["$defs"][key], **{k: v for k, v in schema.items() if k != "$ref"}}


def _branch(schema: dict, value, path: str) -> dict:
    choices = schema["oneOf"]
    for discriminator in ("type", "unit"):
        tags = [s.get("properties", {}).get(discriminator, {}).get("const") for s in choices]
        if all(tag is not None for tag in tags):
            if type(value) is not dict or value.get(discriminator) not in tags:
                raise ProfileValidationError(f"{path}.{discriminator}", f"expected one of {tags}")
            return choices[tags.index(value[discriminator])]
    raise RuntimeError("bundled schema uses an unsupported union")


def _matches(value, schema: dict, path: str) -> bool:
    try:
        _check(value, schema, path)
    except ProfileValidationError:
        return False
    return True


def _check(value, schema: dict, path: str) -> None:
    schema = _resolve(schema)
    if "oneOf" in schema:
        _check(value, _branch(schema, value, path), path)
    kind = schema.get("type")
    valid = {
        "object": type(value) is dict, "array": type(value) is list,
        "string": type(value) is str, "integer": type(value) is int,
        "number": type(value) in (int, float), "boolean": type(value) is bool,
    }
    if kind is not None and not valid[kind]:
        raise ProfileValidationError(path, f"expected {kind} (no coercion)")
    if type(value) in (int, float):
        try:
            finite = math.isfinite(value)
        except OverflowError:
            finite = False
        if not finite:
            raise ProfileValidationError(path, "must be finite")
    if "const" in schema and (type(value) is not type(schema["const"]) or value != schema["const"]):
        raise ProfileValidationError(path, schema.get("description", f"expected {schema['const']!r}"))
    if "enum" in schema and value not in schema["enum"]:
        raise ProfileValidationError(path, f"expected one of {schema['enum']}")
    if type(value) is dict:
        for key in schema.get("required", []):
            if key not in value:
                raise ProfileValidationError(f"{path}.{key}", "required field is missing")
        props = schema.get("properties", {})
        for key, child in value.items():
            if key in props:
                _check(child, props[key], f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                raise ProfileValidationError(f"{path}.{key}", "unknown field")
    if type(value) is list:
        if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", math.inf):
            raise ProfileValidationError(path, "array length outside allowed range")
        if schema.get("uniqueItems"):
            for i, child in enumerate(value):
                if child in value[:i]:
                    raise ProfileValidationError(f"{path}[{i}]", "duplicate array value")
        if "items" in schema:
            for i, child in enumerate(value):
                _check(child, schema["items"], f"{path}[{i}]")
    if type(value) is str:
        if len(value) < schema.get("minLength", 0) or len(value) > schema.get("maxLength", math.inf):
            raise ProfileValidationError(path, "string length outside allowed range")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            raise ProfileValidationError(path, "must contain non-whitespace text")
    for keyword, compare, description in (
        ("minimum", lambda x, y: x >= y, "at least"),
        ("maximum", lambda x, y: x <= y, "at most"),
        ("exclusiveMinimum", lambda x, y: x > y, "greater than"),
    ):
        if keyword in schema and not compare(value, schema[keyword]):
            raise ProfileValidationError(path, f"must be {description} {schema[keyword]}")
    for sub in schema.get("allOf", []):
        _check(value, sub, path)
    if "if" in schema:
        branch = "then" if _matches(value, schema["if"], path) else "else"
        if branch in schema:
            _check(value, schema[branch], path)
    if "not" in schema and _matches(value, schema["not"], path):
        raise ProfileValidationError(path, "forbidden field combination")


def _json_values(value, path: str = "$") -> None:
    if type(value) is dict:
        for key, child in value.items():
            if type(key) is not str:
                raise ProfileValidationError(path, "JSON object keys must be strings")
            _json_values(child, f"{path}.{key}")
    elif type(value) is list:
        for i, child in enumerate(value):
            _json_values(child, f"{path}[{i}]")
    elif type(value) in (int, float):
        try:
            finite = math.isfinite(value)
        except OverflowError:
            finite = False
        if not finite:
            raise ProfileValidationError(path, "must be a finite JSON number")
    elif value is not None and type(value) not in (str, bool):
        raise ProfileValidationError(path, "expected a JSON value")


def validate_schema_document(document: dict) -> None:
    """Check raw structure only; does not normalize or certify playability."""
    _json_values(document)
    _check(document, _schema(), "$")


def _normalize(value, schema: dict, path: str):
    schema = _resolve(schema)
    if "oneOf" in schema:
        return _normalize(value, _branch(schema, value, path), path)
    if type(value) is dict:
        result = deepcopy(value)
        for key, sub in schema.get("properties", {}).items():
            resolved = _resolve(sub)
            if key not in result and "default" in resolved:
                result[key] = deepcopy(resolved["default"])
            if key in result:
                result[key] = _normalize(result[key], sub, f"{path}.{key}")
        return result
    if type(value) is list and "items" in schema:
        return [_normalize(v, schema["items"], f"{path}[{i}]") for i, v in enumerate(value)]
    return value


def normalize_profile(document: dict) -> dict:
    """Explicit schema-annotated defaults; never clamp, coerce or mutate input.

    This returns JSON data, not a validation certificate. Call validate_profile.
    """
    _json_values(document)
    if type(document) is not dict:
        raise ProfileValidationError("$", "expected profile object")
    source = deepcopy(document)
    air = source.get("air_instrument")
    if type(air) is dict and "pitch_mode" not in air:
        initial = air.get("initial_instrument", m.InstrumentId.PIANO.value)
        instrument = next((p for p in INSTRUMENT_PROFILES if p.id.value == initial), None)
        if instrument is not None:
            air["pitch_mode"] = instrument.default_pitch_mode.value
    return _normalize(source, _schema(), "$")


def _semantics(value: dict, key: str, path: str) -> None:
    if key == "air" and value.get("vertical_top", 0.15) >= value.get("vertical_bottom", 0.85):
        raise ProfileValidationError(f"{path}.vertical_top", "must be less than vertical_bottom")
    if key == "control" and value.get("input_min", 0) >= value.get("input_max", 1):
        raise ProfileValidationError(f"{path}.input_min", "must be less than input_max")
    if key == "action":
        if (value.get("type") == "PLAY_NOTE" and value["duration"]["unit"] == "GATE"
                and value.get("repeat", {}).get("enabled", False)):
            raise ProfileValidationError(f"{path}.repeat", "repeat cannot be enabled with GATE")
        if "control" in value:
            _semantics(value["control"], "control", f"{path}.control")
    if key == "profile":
        _semantics(value.get("air_instrument", {}), "air", f"{path}.air_instrument")
        ids, gestures = set(), set()
        for i, binding in enumerate(value["bindings"]):
            bp = f"{path}.bindings[{i}]"
            for name, seen in (("id", ids), ("gesture", gestures)):
                if binding[name] in seen:
                    raise ProfileValidationError(f"{bp}.{name}", "duplicate binding assignment")
                seen.add(binding[name])
            action = binding["action"]
            kind = action["type"]
            air_only = ("PLAY_AIR", "TOGGLE_PITCH_MODE")
            pad_only = ("PLAY_NOTE", "SET_TEMPO")
            if ((value["mode"] == "AIR_INSTRUMENT" and kind in pad_only)
                    or (value["mode"] == "GESTURE_PAD" and kind in air_only)):
                raise ProfileValidationError(f"{bp}.action.type", f"{kind} invalid in mode {value['mode']}")
            _semantics(action, "action", f"{bp}.action")


def _validate_fragment(value: dict, key: str) -> None:
    schema = _schema() if key == "profile" else _schema()["$defs"][key]
    # Give the causal duration/repeat relation before the structural conditional.
    if (key == "action" and value.get("type") == "PLAY_NOTE"
            and isinstance(value.get("duration"), dict)
            and value["duration"].get("unit") == "GATE"
            and isinstance(value.get("repeat"), dict)
            and value["repeat"].get("enabled") is True):
        raise ProfileValidationError("$.repeat", "repeat cannot be enabled with GATE")
    _check(value, schema, "$")
    _semantics(value, key, "$")


def _duration(d: dict) -> m.Duration:
    return m.Duration(m.DurationUnit(d["unit"]), d.get("value"))


def _action(d: dict) -> m.GestureAction:
    values = {k: v for k, v in d.items() if k != "type"}
    kind = m.ActionType(d["type"])
    classes = {
        m.ActionType.PLAY_AIR: m.PlayAirAction, m.ActionType.STOP_ALL: m.StopAllAction,
        m.ActionType.NEXT_INSTRUMENT: m.NextInstrumentAction,
        m.ActionType.TOGGLE_PITCH_MODE: m.TogglePitchModeAction,
        m.ActionType.NONE: m.NoneAction, m.ActionType.SET_INSTRUMENT: m.SetInstrumentAction,
        m.ActionType.SET_TEMPO: m.SetTempoAction, m.ActionType.PLAY_NOTE: m.PlayNoteAction,
        m.ActionType.SET_EXPRESSION: m.SetExpressionAction, m.ActionType.SET_PAN: m.SetPanAction,
        m.ActionType.SET_REVERB_SEND: m.SetReverbSendAction,
    }
    for key, enum in (("instrument", m.InstrumentId), ("expression_source", m.ExpressionSource),
                      ("source", m.ExpressionSource)):
        if key in values:
            values[key] = enum(values[key])
    if "duration" in values:
        values["duration"] = _duration(values["duration"])
    if "repeat" in values:
        repeat = values["repeat"]
        values["repeat"] = m.RepeatConfig(repeat["enabled"],
                                           _duration(repeat["interval"]) if "interval" in repeat else None)
    if "control" in values:
        control = values["control"]
        values["control"] = m.HandPositionControl(**{
            **control, "hand": m.ControlHand(control["hand"]), "axis": m.PositionAxis(control["axis"]),
        })
    return classes[kind](**values)


def validate_profile(document: dict) -> m.ProfileConfig:
    """Normalize, structurally/semantically validate and build immutable models."""
    d = normalize_profile(document)
    validate_schema_document(d)
    _semantics(d, "profile", "$")
    a = d["air_instrument"]
    return m.ProfileConfig(
        metadata=m.ProfileMetadata(**d["metadata"]), mode=m.ProfileMode(d["mode"]),
        schema_version=d["schema_version"],
        hands=m.HandSettings(m.HandMode(d["hands"]["mode"]), m.HandRoles(d["hands"]["roles"])),
        air_instrument=m.AirInstrumentSettings(**{
            **a, "initial_instrument": m.InstrumentId(a["initial_instrument"]),
            "pitch_mode": m.PitchMode(a["pitch_mode"]),
            "stabilization": GestureStabilizerConfig(**a["stabilization"]),
        }), tempo=m.TempoConfig(**d["tempo"]), audio=m.AudioConfig(**d["audio"]),
        midi_capabilities=tuple(m.MidiCapability(v) for v in d["midi_capabilities"]),
        bindings=tuple(m.GestureBinding(b["id"], m.GestureLabel(b["gesture"]), _action(b["action"]))
                       for b in d["bindings"]),
    )


class _Pairs(list):
    """Distinguish JSON objects from arrays until duplicate-key checking."""


def _materialize(value, path: str = "$"):
    if isinstance(value, _Pairs):
        result = {}
        for key, child in value:
            cp = f"{path}.{key}"
            if key in result:
                raise ProfileValidationError(cp, "duplicate JSON key")
            result[key] = _materialize(child, cp)
        return result
    if isinstance(value, list):
        return [_materialize(child, f"{path}[{i}]") for i, child in enumerate(value)]
    return value


def parse_profile_json(text: str) -> m.ProfileConfig:
    """Parse JSON only. Duplicate keys and non-finite numbers are errors."""
    if type(text) is not str:
        raise ProfileValidationError("$", "expected JSON text")
    try:
        parsed = json.loads(text, object_pairs_hook=_Pairs)
    except (ValueError, RecursionError) as cause:
        raise ProfileValidationError("$", f"invalid JSON: {cause}") from cause
    try:
        return validate_profile(_materialize(parsed))
    except RecursionError as cause:
        raise ProfileValidationError("$", f"invalid JSON: {cause}") from cause


def profile_to_dict(profile: m.ProfileConfig) -> dict:
    if type(profile) is not m.ProfileConfig:
        raise ProfileValidationError("$", "expected ProfileConfig")
    return m._plain(profile)


def validate_runtime_profile(profile: m.ProfileConfig) -> m.ProfileConfig:
    """Require representability by the unmodified v1.0 Air controller.

    This is not runtime integration or a hardware/playback certificate. Profiles
    cannot grant capabilities. A future implementation must add its own measured,
    tested capability authority rather than changing profile self-declarations.
    """
    if type(profile) is not m.ProfileConfig:
        raise ProfileValidationError("$", "expected validated ProfileConfig")
    _validate_fragment(profile_to_dict(profile), "profile")

    def unsupported(path, reason):
        raise ProfileValidationError(path, f"unsupported by current runtime: {reason}")

    if profile.mode is not m.ProfileMode.AIR_INSTRUMENT:
        unsupported("$.mode", "GESTURE_PAD has no executor")
    expected = {
        m.GestureLabel.OPEN_PALM: m.ActionType.PLAY_AIR,
        m.GestureLabel.FIST: m.ActionType.STOP_ALL,
        m.GestureLabel.VICTORY: m.ActionType.NEXT_INSTRUMENT,
        m.GestureLabel.INDEX_UP: m.ActionType.TOGGLE_PITCH_MODE,
    }
    if (len(profile.bindings) != 4
            or any(expected.get(b.gesture) is not b.action.type for b in profile.bindings)):
        unsupported("$.bindings", "v1.0 has fixed gesture assignments; no configurable mapper")
    if profile.tempo.enabled:
        unsupported("$.tempo.enabled", "tempo scheduler is not implemented")
    if profile.audio != m.AudioConfig():
        unsupported("$.audio", "audio overrides are not applied by the current session")
    if set(profile.midi_capabilities) != set(m.LEGACY_MIDI_CAPABILITIES):
        unsupported("$.midi_capabilities", "v1.0 requires exactly its existing MIDI capabilities")
    a = profile.air_instrument
    if a.stabilization != GestureStabilizerConfig():
        unsupported("$.air_instrument.stabilization", "current session uses default dwell filtering")
    initial = next(p for p in INSTRUMENT_PROFILES if p.id is a.initial_instrument)
    if a.pitch_mode is not initial.default_pitch_mode:
        unsupported("$.air_instrument.pitch_mode", "initial mode follows the instrument in v1.0")
    return profile
