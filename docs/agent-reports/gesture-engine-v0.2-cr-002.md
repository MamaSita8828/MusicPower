# Gesture Engine v0.2 — CR-002

## Status and baseline

CR-002 implementation and deterministic verification: DONE.

- Parent integration candidate: `ff3819687d4c5862ec1d736f57f17f7f4b7f1f7f`.
- Frozen documentation/main baseline: `97bb70e3154984cfcf63d242862af508c2793a6c`.
- Branch: `cr-002/nondecreasing-gesture-timestamps`.
- Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-cr002`.
- Source commit: `cadd92c8e1c62c49d812658fcfd775c02ef181de`.
- Preflight `git fetch origin --prune` confirmed the exact remote integration and main SHAs above.
- Gesture Engine v0.2 is NOT ACCEPTED. No merge to main or integration-branch rewrite is part of this correction.

## Trigger

Manual Windows acceptance crashed with:

```text
ValueError: timestamp_s must be strictly increasing
```

During exception cleanup, the same run also emitted:

```text
RuntimeError: Camera capture thread did not stop after release
```

The cleanup error remains unproven as an independent defect. CR-002 does not modify camera threads or cleanup; that observation requires a separate hardware re-test.

## Root cause

GestureStabilizer imposed a stronger timestamp requirement than Vision Core guarantees. Vision Core timestamps are monotonic feature timestamps, but adjacent observations are not guaranteed to be strictly distinct. Runtime integration passed `frame.timestamp_s` correctly. The stabilizer contract must accept non-decreasing observation time; the application must not synthesize unique timestamps.

## Decision

Replace `timestamp[n] > timestamp[n-1]` with `timestamp[n] >= timestamp[n-1]`. The validator rejects only decreasing timestamps and reports `timestamp_s must be non-decreasing`. Finite validation remains first, before any state mutation.

## Semantics

- Equal timestamp: valid; contributes zero elapsed dwell. The exact supplied timestamp and raw prediction are preserved.
- Decreasing, NaN, or infinite timestamp: invalid; raises `ValueError` without advancing history, stable state, candidate, or candidate start.
- Activation remains `0.12 s`; release remains `0.18 s`; minimum known score remains `0.50`; transition boundaries remain inclusive.
- Dwell remains based on the first uninterrupted candidate observation. The existing absolute observation-time deadline comparison is retained; no accumulated dt or frame count is introduced.
- For positive dwell, observation time must advance beyond candidate start. This guard prevents a duplicate timestamp from triggering a transition if `candidate_start + dwell` rounds back to candidate start at large finite values. Zero dwell still permits immediate ENTER/CHANGE/EXIT, including at equal timestamps.
- Candidate interruption, return to the stable gesture, low-score effective UNKNOWN, reset, and the one-event-per-update contract are preserved.
- A distinct new camera sequence with equal timestamp is processed. Repeated/older sequences and no-new-frame polling remain ignored.
- No epsilon, timestamp increment, nextafter, wall-clock, or time.monotonic substitution is added to the stabilizer or runtime timebase.

## Files changed

- `src/musicpower/gesture/stabilizer.py`
- `tests/test_gesture_stabilizer.py`
- `tests/test_gesture_pipeline.py`
- `docs/2026-10-02-musicpower-gesture-engine-v0.2-design.md`
- `docs/2026-10-03-musicpower-gesture-engine-v0.2-implementation.md`
- `docs/agent-reports/gesture-engine-v0.2-cr-002.md` (separate report commit)

README audit found timestamp wording about capture, but no strict stabilizer timestamp claim; README remains unchanged. App, Gesture models/recognizer/evaluator/CLI, all Vision Core files, dependencies, and capture/storage schemas remain unchanged.

## Tests

All commands ran from the correction worktree with this worktree's `src` on command-local PYTHONPATH, restored afterward. Interpreter: `C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe` (`python` below). Import paths were checked to resolve to `gesture-cr002\src`.

| Command / phase | Actual result |
|---|---|
| Baseline: `python -m pytest tests/test_gesture_stabilizer.py tests/test_gesture_pipeline.py -q` | `168 passed in 2.02s` |
| RED before implementation: `python -m pytest tests/test_gesture_stabilizer.py -q` | `17 failed, 122 passed in 0.56s`; equal timestamps raised `ValueError: timestamp_s must be strictly increasing` |
| Runtime RED before implementation: `python -m pytest tests/test_gesture_pipeline.py -q -k new_sequences_with_duplicate_timestamps --tb=short` | `4 failed, 44 deselected in 1.01s`; app.main -> app._run -> stabilizer.update rejected the second new sequence at equal time |
| Intermediate RED after changing only timestamp ordering: `python -m pytest tests/test_gesture_stabilizer.py -q --tb=short` | `6 failed, 133 passed in 0.50s`; prewritten large-finite duplicate tests exposed false ENTER/CHANGE/EXIT from deadline rounding |
| Stabilizer GREEN: `python -m pytest tests/test_gesture_stabilizer.py -q` | `139 passed in 0.27s` |
| New stabilizer cases: `python -m pytest tests/test_gesture_stabilizer.py -q -k "equal_timestamp or duplicate_timestamp or equal_large_timestamp or decreasing_timestamp_preserves or reset_after_duplicates"` | `17 passed, 122 deselected in 0.11s` |
| Runtime duplicate regression: `python -m pytest tests/test_gesture_pipeline.py -q -k new_sequences_with_duplicate_timestamps` | `4 passed, 44 deselected in 1.25s` |
| Focused: `python -m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py tests/test_gesture_pipeline.py -q` | `373 passed in 1.37s` |
| Evaluation: `python -m pytest tests/test_gesture_evaluation.py -q` | `65 passed in 2.92s` |
| v0.1 pipeline: `python -m pytest tests/test_pipeline.py -q` | `42 passed in 1.76s` |
| Full suite: `python -m pytest -q` | `1019 passed in 10.63s` |
| `python -m pip check` | PASS; `No broken requirements found.` |
| `python -m compileall src tests` | PASS; exit code 0 |
| `python -c "import musicpower; import musicpower.app; import musicpower.gesture; import musicpower.gesture_eval; print('CR-002 imports OK')"` | PASS; `CR-002 imports OK` |
| `git diff --check` | PASS |

The two obsolete equal-timestamp rejection cases were replaced by acceptance, zero-elapsed, candidate interruption/cancellation, and zero-dwell coverage. Decreasing and non-finite rejection coverage was retained. Net suite growth is 19 cases.

The runtime regression uses the existing gesture_runtime/app.main harness with real geometry extraction, recognizer, stabilizer, motion, and capture logic. Five distinct sequences include adjacent equal camera timestamps; all five reach tracker, recognizer, stabilizer, and rendering. Unrelated processing clocks advance while gesture timestamps remain unchanged; ENTER occurs only at the camera-time dwell boundary. Fake camera/tracker/window cleanup is asserted once each. Existing replay/idle and processing-exception cleanup tests remain green.

## Contract audit

| Item | Result and evidence |
|---|---|
| A — Equal timestamps accepted | PASS; duplicate observations preserve their exact timestamps, including large finite values. |
| B — Decreasing timestamps rejected | PASS; retained rejection tests and new pending ENTER/CHANGE/EXIT cases. |
| C — Non-finite timestamps rejected | PASS; finite validation remains first; NaN and both infinities covered. |
| D — Invalid timestamp cannot mutate state | PASS; ordering validation precedes all writes; behavioral tests pin unchanged history, stable state, candidate, and start across failures. |
| E — Duplicate timestamp adds zero elapsed dwell | PASS; separate activation/release/change regressions, plus rounded-deadline guard tests. |
| F — Activation boundary remains >=0.12 | PASS; unchanged defaults and inclusive deadline; before/exact boundary coverage. |
| G — Release boundary remains >=0.18 | PASS; unchanged defaults and inclusive deadline; before/exact boundary coverage. |
| H — CHANGE semantics unchanged | PASS; candidate dwell/interruption and exact previous/current event preserved. |
| I — Reset semantics unchanged | PASS; clears history/candidate/stable, emits nothing, and permits earlier timestamps after duplicates. |
| J — One update per NEW observation unchanged | PASS; unchanged app sequence gate; runtime call counts and sequence cursors pinned. |
| K — NEW frame with duplicate timestamp processed | PASS; four known gestures tested through app.main and real recognizer/stabilizer. |
| L — No-new-frame polling still ignored | PASS; existing duplicate/older/idle and no-new activation/release tests remain green. |
| M — frame.timestamp_s remains runtime timebase | PASS; unchanged app passes camera timestamp; camera/feature/wall-clock separation test remains green. |
| N — app.py unchanged | PASS; bytes match the parent with Git checkout filters. |
| O — Vision Core unchanged | PASS; all Vision Core bytes match the parent with Git checkout filters. |
| P — No artificial timestamp generation | PASS; source diff adds only validation, error wording, and positive elapsed-time guard; no clocks or time adjustments. |
| Q — No camera cleanup changes | PASS; tracker/camera and app bytes unchanged; existing fake exception-cleanup tests retained. |
| R — Evaluator unaffected | PASS; source/CLI unchanged; 65 evaluation tests pass. |
| S — v0.1 capture/storage unaffected | PASS; contracts/implementation/schema unchanged; 42 pipeline tests and full suite pass. |

All 48 tracked parent files outside the five source/test/documentation changes were byte-compared against the parent after Git checkout filtering; no differences were found. The source commit contains only the five authorized paths. This report is committed separately; review ZIP, manifest, and diff remain uncommitted coordination artifacts.

## Hardware status

FAILED / RETEST REQUIRED. This correction's tests use synthetic observations, with no physical camera or real model inference. Repeat manual Windows acceptance after independent correction review. Passing deterministic tests does not make v0.2 ACCEPTED.

## Concerns

The camera-thread shutdown observation must be checked during the next manual run. It was not modified by CR-002 and is not claimed fixed.
