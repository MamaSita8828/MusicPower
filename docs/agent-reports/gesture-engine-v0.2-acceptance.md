# MusicPower Gesture Engine v0.2 — Acceptance

## Status

ACCEPTED

Acceptance follows independent whole-stack review, independent CR-002 and
CR-003 reviews, automated current/clean-environment verification and the
user's completed Windows hardware acceptance.

## Accepted integration commit

f72abbae279b08504c8fe76c12edfb5a4793cbdc

Main before publication:
97bb70e3154984cfcf63d242862af508c2793a6c

The accepted integration was published to main by fast-forward only, with no
merge commit. Local main and live remote main were verified at the accepted
integration commit before creating this acceptance record.

## Automated verification

- current full suite: 1026 PASS
- clean full suite: 1026 PASS
- pip check: PASS current / clean
- compileall: PASS current / clean
- import smoke: PASS current / clean
- evaluator smoke: PASS current / clean

Accepted current/new-clean results and environment details are recorded in
[Agent I CR-003 reintegration](gesture-engine-v0.2-agent-i-cr003-reintegration.md).
Clean-environment and evaluator evidence was already accepted; publication
does not substitute the normal environment for that clean-install proof.

Fresh publication checks used
`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`:

- Accepted integration worktree: `python -m pytest -q` —
  **1026 passed in 10.88s**; pip check, compileall and import smoke PASS.
- Main after local fast-forward: `python -m pytest -q` —
  **1026 passed in 9.94s**; pip check, compileall and import smoke PASS.

Integration imports were explicitly resolved to gesture-i src. Main imports
were resolved to the primary MusicPower src without PYTHONPATH override.
No dependency changes were made.

## Environment

- Python 3.11.16
- MediaPipe 0.10.35
- opencv-contrib-python 4.14.0.94
- cv2 4.14.0
- NumPy 2.4.6
- pytest 9.1.1

Exactly one OpenCV provider: opencv-contrib-python. Current installed versions
were checked again during publication and match the accepted environment.

## Manual Windows acceptance

**10/10 PASS**, supplied by the user for the accepted integration candidate:

1. OPEN_PALM stable recognition — PASS
2. FIST stable recognition — PASS
3. VICTORY stable recognition — PASS
4. INDEX_UP stable recognition — PASS
5. Unsupported pose -> UNKNOWN — PASS
6. Brief disturbance temporal behavior — PASS
7. Sustained new gesture -> CHANGE — PASS
8. Sustained hand removal -> EXIT / UNKNOWN — PASS
9. Overlay raw/score/stable/finger/event fields — PASS
10. Vision Core v0.1 capture regression — PASS

These are user-performed hardware results. This publication task repeats the
automated verification and records those accepted hardware observations.

## Vision Core capture evidence

Stable capture: exactly one JSON + one NPZ sample.

Unstable capture: REJECTED_UNSTABLE, with no additional sample files.

## CR-002

Non-decreasing gesture timestamp contract.

Hardware: **PASS**.

No recurrence of the previously observed
`ValueError: timestamp_s must be strictly increasing`.

## CR-003

Two-phase camera shutdown.

Hardware: **PASS**.

Clean Esc exit and immediate reopen: **PASS**.

User observation: Esc -> clean exit -> no camera shutdown RuntimeError ->
immediate application restart succeeds -> second clean Esc exit succeeds.

## Known non-blocking observations

Gesture event text, such as `CHANGE FIST -> VICTORY`, is transient and can be
difficult to read because events are shown only on the transition observation.
This is not a state-machine defect and does not block v0.2 acceptance.

Potential future UX improvement: hold the last event visually for approximately
0.5–1.0 seconds without changing event semantics. No implementation change is
part of this acceptance publication.

## v0.2 scope

Implemented:

- deterministic four-gesture recognition;
- UNKNOWN;
- finger state extraction;
- heuristic score;
- temporal stabilization;
- ENTER / CHANGE / EXIT;
- realtime gesture overlay;
- offline evaluation;
- Vision Core preservation.

Not included:

- ML gesture classifier;
- dynamic gestures;
- MIDI/music engine;
- personalization;
- continual learning/EWC.

## Next planned milestone

Gesture ML v0.3 — planned.
