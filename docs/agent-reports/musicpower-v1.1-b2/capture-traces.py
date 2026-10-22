"""Reproduce offline old/new traces from verified v1.0 source and current B2.

Run with the existing release venv, -B, cwd at this candidate root and PYTHONPATH=src.
No camera, native audio, GUI or performance measurements are started.
"""

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

from musicpower.config import default_air_profile, profile_to_dict, validate_profile
from musicpower.gesture.models import GestureLabel
from musicpower.gesture.stabilizer import GestureStabilizer
from musicpower.music.controller import AirInstrumentController
from musicpower.music.hand_control import HandRoleRouter
from musicpower.music.models import HandMode, HandRoles, InstrumentId, MusicControllerConfig


ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
SHA = "27e576db735df75f1ad7451704e0784cb7192562"
assert ROOT == Path.cwd().resolve(), "run from the B2 candidate root"
assert subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == SHA
helpers = runpy.run_path(str(ROOT / "tests/test_music_controller.py"))
LegacyController = helpers["b2_release_controller_class"]()
hand, prediction = helpers["hand"], helpers["prediction"]

sequence = [
    (0, "OPEN_PALM", 0.9, 0.1), (0, "OPEN_PALM", 0.9, 0.1),
    (0.12, "OPEN_PALM", 0.9, 0.1), (1, "OPEN_PALM", 0.1, 0.9),
    (1.1, "VICTORY", 0.5, 0.5), (1.15, "OPEN_PALM", 0.5, 0.5),
    (1.2, "UNKNOWN", None, None), (1.3, "OPEN_PALM", 0.5, 0.5),
    (2, "INDEX_UP", 0.5, 0.5), (2.13, "INDEX_UP", 0.5, 0.5),
    (3, "OPEN_PALM", 0.5, 0.5), (3.13, "OPEN_PALM", 0.5, 0.5),
    (4, "OPEN_PALM", 0.1, None), (4.18, "OPEN_PALM", 0.1, None),
    (4.53, "OPEN_PALM", 0.1, None), (5, "FIST", 0.5, 0.5),
    (5.13, "FIST", 0.5, 0.5), (6, "VICTORY", 0.5, 0.5),
    (6.13, "VICTORY", 0.5, 0.5), (7, "OPEN_PALM", 0.5, 0.5),
    (7.13, "OPEN_PALM", 0.5, 0.5), (8, "UNKNOWN", None, None),
    (8.19, "UNKNOWN", None, None), (9, "OPEN_PALM", 0.5, 0.5),
    (9.13, "OPEN_PALM", 0.5, 0.5),
]


def pair(stage, old, new, **input_fields):
    assert old == new, (stage, input_fields, old, new)
    return {"stage": stage, **input_fields, "old": asdict(old), "new": asdict(new), "equal": True}


cases = []
for roles in HandRoles:
    for mode in HandMode:
        for initial in InstrumentId:
            d = profile_to_dict(default_air_profile())
            d["hands"] = {"mode": mode.value, "roles": roles.value}
            d["air_instrument"]["initial_instrument"] = initial.value
            del d["air_instrument"]["pitch_mode"]
            p = validate_profile(d)
            cfg = MusicControllerConfig(hand_mode=mode, hand_roles=roles, initial_instrument=initial)
            old, new = LegacyController(cfg), AirInstrumentController(profile=p)
            router, stabilizer = HandRoleRouter(), GestureStabilizer()
            frames = [pair("bootstrap", old.bootstrap(), new.bootstrap())]
            for timestamp, label, y_right, y_left in sequence:
                hands = tuple(h for h in (
                    hand(y_right, "Right") if y_right is not None else None,
                    hand(y_left, "Left") if y_left is not None else None,
                ) if h is not None)
                routed = router.route(hands, mode, roles)
                raw = GestureLabel(label) if routed.play is not None else GestureLabel.UNKNOWN
                g = stabilizer.update(prediction(raw), timestamp)
                a = old.update(timestamp_s=timestamp, hands=routed, gesture=g)
                b = new.update(timestamp_s=timestamp, hands=routed, gesture=g)
                frames.append(pair("update", a, b, timestamp_s=timestamp, raw_label=raw.value,
                                   stable_label=g.stable_label.value,
                                   event=None if g.event is None else asdict(g.event),
                                   right_y=y_right, left_y=y_left))
            frames.append(pair("shutdown", old.shutdown(), new.shutdown()))
            frames.append(pair("shutdown_again", old.shutdown(), new.shutdown()))
            cases.append({"instrument": initial.value, "hand_mode": mode.value,
                          "roles": roles.value, "frames": frames})

reference = subprocess.check_output(["git", "show", SHA + ":src/musicpower/music/controller.py"])
data = {"RESULT": "PASS", "reference_sha": SHA,
        "reference_controller_git_blob_sha256": hashlib.sha256(reference).hexdigest(),
        "candidate_controller_sha256": hashlib.sha256(
            (ROOT / "src/musicpower/music/controller.py").read_bytes()).hexdigest(),
        "cases": cases, "case_count": len(cases),
        "paired_updates": sum(len(c["frames"]) for c in cases),
        "mismatches": 0, "hardware_or_native_audio_started": False}
(OUT / "legacy-command-traces.json").write_text(
    json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"PASS: {data['case_count']} cases, {data['paired_updates']} paired states/command arrays, 0 mismatches")
