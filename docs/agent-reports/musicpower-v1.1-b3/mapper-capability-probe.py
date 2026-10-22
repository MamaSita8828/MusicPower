"""Read-only proof of the frozen B2 entrypoint limitation. No device startup."""

import inspect
import json

from musicpower.config import ProfileValidationError, validate_profile
from musicpower.music.actions import GestureActionMapper

document = {
    "schema_version": 1,
    "metadata": {"id": "b3-probe", "name": "B3 capability probe"},
    "mode": "GESTURE_PAD",
    "bindings": [{
        "id": "piano-c4", "gesture": "OPEN_PALM",
        "action": {"type": "PLAY_NOTE", "note": 60, "instrument": "PIANO",
                   "duration": {"unit": "MS", "value": 250}},
    }],
}
profile = validate_profile(document)
evidence = {
    "profile_validation": "PASS", "mode": profile.mode.value,
    "action": profile.bindings[0].action.type.value,
    "mapper_signature": str(inspect.signature(GestureActionMapper)),
    "B1_schema_gap": False,
    "runtime_entrypoint_gap": "B2_MAPPER_HAS_NO_PAD_CAPABILITY_ENTRYPOINT",
    "source_changed": False,
}
try:
    GestureActionMapper(profile)
except ProfileValidationError as cause:
    evidence.update(mapper_result="REJECTED", field=cause.field, reason=cause.reason)
    assert cause.field == "$.mode"
else:
    raise AssertionError("frozen B2 entrypoint unexpectedly accepted Pad")
print(json.dumps(evidence, indent=2))
