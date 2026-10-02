# Gesture Engine v0.2 — Agent A Report

## Status

DONE — Task A only. Date: 2026-10-03.

## Baseline

97bb70e3154984cfcf63d242862af508c2793a6c

After `git fetch origin --prune`, local main, origin/main, and initial HEAD
all matched this SHA. Remote: https://github.com/MamaSita8828/MusicPower.git.
This baseline is the documentation-only `docs: define Gesture Engine v0.2`
commit. The documents' d631496e reference describes the accepted state
before the documentation-freeze gate, rather than a different feature baseline.

Design, implementation plan, and roadmap were read completely before edits:

- `docs/2026-10-02-musicpower-gesture-engine-v0.2-design.md`
- `docs/2026-10-03-musicpower-gesture-engine-v0.2-implementation.md`
- `docs/2026-10-02-musicpower-roadmap-v1.0.md`

## Branch

agent-a/gesture-recognizer-v0.2

Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-a`.
Created directly from the frozen baseline. No other agent was launched.

## Source commit

337e28715fcac73daa6fb61bc3aacbd6b02d7a00

Commit message: `feat: add deterministic gesture recognizer`.
Contains exactly the five new gesture source/test files.

## Implemented

- Exact string enums and frozen dataclasses: GestureLabel, FingerState,
  FingerStates, GestureRecognizerConfig, GesturePrediction.
- Local finite/range validation raising ValueError; configuration is never clamped.
- Pure `recognize_gesture(HandFeatures, config)` with four exact rules.
- Private finger-state extraction from the accepted angle/landmark mapping.
- Strict short-segment guard before angle classification.
- Bounded heuristic geometry score; weakest required finger determines a known score.
- `unknown_prediction()` for all-ambiguous UNKNOWN observations.
- Seven public exports; deterministic synthetic tests using the unchanged HandFeatures constructor.

Temporal stabilization, evaluation, runtime integration, UI, ML, music,
personalization, and dynamic gestures were not implemented.

## Frozen contracts

Labels: `OPEN_PALM`, `FIST`, `VICTORY`, `INDEX_UP`, `UNKNOWN`.

States: `EXTENDED`, `CURLED`, `AMBIGUOUS`; finger order is
`(index, middle, ring, pinky)`. Thumb is not a required discriminator.

Defaults: `extended_min_rad=2.60`, `curled_max_rad=2.20`,
`min_segment_length=1e-4`. All values must be finite, with
`0 < curled_max_rad < extended_min_rad < pi` and `min_segment_length > 0`.

| Finger | Angle indices | Landmark chain |
|---|---|---|
| Index | (2, 3) | 5 -> 6 -> 7 -> 8 |
| Middle | (4, 5) | 9 -> 10 -> 11 -> 12 |
| Ring | (6, 7) | 13 -> 14 -> 15 -> 16 |
| Pinky | (8, 9) | 17 -> 18 -> 19 -> 20 |

For eligible geometry, bend is the minimum PIP/DIP angle. Extended uses
`>=`; curled uses `<=`; the intermediate interval is ambiguous.
Any required segment strictly `<` the cutoff makes its finger ambiguous.
Equality remains eligible. Exact tuples are EEEE / CCCC / EECC / ECCC;
all others return UNKNOWN without a class-priority policy.

Score formulas are exactly the frozen clamped margins:

- E: `0.5 + 0.5 * clamp((bend - extended_min_rad) / (pi - extended_min_rad), 0, 1)`.
- C: `0.5 + 0.5 * clamp((curled_max_rad - bend) / curled_max_rad, 0, 1)`.

Known score is the minimum of the four finger scores, in [0.5, 1].
UNKNOWN always has score 0.0. Prediction validation requires a finite real
numeric score in [0, 1]. The score is only a heuristic geometry score.

### Numeric representation

HandFeatures stores float32 arrays. Classification thresholds use their
float32 representation when representable, preserving equality for stored
2.60, 2.20, and 1e-4 values. Tests pin both neighboring float32 values at
the angle cutoffs and below/at/above the segment cutoff. Positive cutoffs
outside float32's nonzero finite range retain the original value.
Configuration fields and score-formula parameters retain their validated
supplied values. Segment subtraction and norms use float64 intermediates
to avoid overflow on finite float32 coordinates.

This is the existing normalized image-landmark space, with no image-size
correction, world coordinates, anatomical/metric 3D claim, or Vision Core change.

## Tests

Interpreter for every Python command:

`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`

Commands ran from the isolated worktree with command-local
`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\gesture-a\src`.
Actual module paths were checked to point into this worktree rather than
the primary checkout's editable package. No installation/dependency change
or clean-install verification was performed.

In the table, `$python` means the absolute interpreter path above.

| Command | Actual result |
|---|---|
| Baseline: `$python -m pytest -q` | 581 passed in 10.17s; exit 0 |
| Models RED: `$python -m pytest tests/test_gesture_models.py -q` | 1 collection error: missing musicpower.gesture; exit 1 |
| Models GREEN: same command | 43 passed in 0.11s; exit 0 |
| Recognizer RED: `$python -m pytest tests/test_gesture_recognizer.py -q` | 1 collection error: missing recognize_gesture export; exit 1 |
| Focused final: `$python -m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py -q` | 186 passed in 0.26s before source commit; exit 0 |
| Focused after source commit: same command | 186 passed in 0.29s; exit 0 |
| Full final: `$python -m pytest -q` | 767 passed in 5.37s before source commit; exit 0 |
| Full after source commit: same command | 767 passed in 5.89s; exit 0 |
| `$python -m pip check` | No broken requirements found; exit 0 |
| `$python -m compileall src tests` | PASS; exit 0 |
| `$python -c "from musicpower.gesture import GestureLabel, GestureRecognizerConfig, recognize_gesture, unknown_prediction; print('Agent A imports OK')"` | Agent A imports OK; exit 0 |

Models: 43 cases. Recognizer: 143 cases. Existing 581 cases remain present,
with no skip/xfail additions or weakening of accepted tests.

Coverage includes all four known rules and all twelve other E/C tuples;
ambiguity in every required finger; both joints of each finger; all twelve
required segments; inclusive thresholds; exact 0.5/1.0 and hand-derived
0.75 scores; weakest-finger aggregation; custom thresholds; thumb exclusion;
handedness independence; deterministic output; all input arrays unchanged,
including successful recognition with read-only arrays.

### Additional observed RED/GREEN and fixture correction

The first combined recognizer run had 183 passes and two failures because
the boundary fixture accidentally made middle MCP->PIP zero while testing
PIP->DIP. Inspecting its lengths gave
`[0.0, 9.999999747378752e-05, 0.7500000066666663]`.
The fixture alone was corrected; the guard and assertions were retained.
The subsequent focused run passed 185 cases.

Self-review then found that valid `min_segment_length=1e100` overflowed
a NumPy scalar comparison under `np.errstate(all="raise")`.
Regression command:

`$python -m pytest tests/test_gesture_recognizer.py -q -k large_finite_segment_cutoff`

RED: 1 failed, 142 deselected; FloatingPointError; exit 1.
GREEN after comparing float32 range bounds as Python floats:
1 passed, 142 deselected; exit 0. The final focused count is 186.

A separate fresh-interpreter probe installed an import blocker for
`cv2` and `mediapipe`: gesture import and execution succeeded.
It also checked finite cutoffs 1e-50 -> OPEN_PALM and 1e100 -> UNKNOWN,
under strict NumPy error handling; exit 0.

## Environment

- Python: 3.11.16, MSC v.1944, 64 bit.
- Base runtime: `C:\Users\isari\Cursor\MusicPower\.venv\base-runtime\python`.
- NumPy: 2.4.6.
- pytest: 9.1.1.
- MediaPipe: 0.10.35.
- Installed OpenCV distribution: opencv-contrib-python 4.14.0.94.
- pyproject.toml and installed dependencies were not changed.

## Files changed

Tracked changes, exactly:

- `src/musicpower/gesture/__init__.py`
- `src/musicpower/gesture/models.py`
- `src/musicpower/gesture/recognizer.py`
- `tests/test_gesture_models.py`
- `tests/test_gesture_recognizer.py`
- `docs/agent-reports/gesture-engine-v0.2-agent-a.md`

Review-only artifacts, to remain untracked:

- `docs/agent-reports/gesture-engine-v0.2-agent-a-review.zip`
- `docs/agent-reports/gesture-engine-v0.2-agent-a-diff.txt`
- `docs/agent-reports/gesture-engine-v0.2-agent-a-review.sha256.txt`

The ZIP is ignored by the existing .gitignore and is not added to Git.
The manifest and diff are ordinary untracked files.

## Contract audit

PASS — author self-review against the complete Design/Implementation Plan
and Task A prompt. Independent acceptance remains a coordinator gate.

| Check | Result |
|---|---|
| A. Exact labels | PASS; five exact enum members |
| B. No additional gestures | PASS; only four known tuples |
| C. Thumb not required | PASS; excluded from maps, tested with degenerate thumb |
| D. Angle indices exact | PASS; (2,3), (4,5), (6,7), (8,9), each joint tested |
| E. Landmark chains exact | PASS; all three segments of each chain tested |
| F. Inclusive angle equality | PASS; equality and immediate float32 neighbors |
| G. Degenerate strict <, not <= | PASS; below/at/above cutoff tests |
| H. Config invariant exact | PASS; finite and open bounds; ValueError; no clamping |
| I. UNKNOWN score = 0 | PASS; unmatched/ambiguous/helper outputs |
| J. Known score formulas exact | PASS; minimum, clamped margins, [0.5,1] |
| K. No MediaPipe/OpenCV in gesture core | PASS; imports inspected and blocked-import execution checked |
| L. No HandFeatures mutation | PASS; byte equality and read-only input arrays |
| M. No v0.1 changes | PASS; all 37 baseline tracked files retain their byte hashes |

The primary checkout's 47 tracked/non-ignored untracked files also retained
their preflight byte hashes; its existing unrelated untracked files were
not staged, deleted, or changed. Source-commit changed-path allowlist and
`git diff --check` passed; staged/unmerged entries were absent before staging.

## Concerns

No unresolved implementation defect found in the Task A self-review.

Automated evidence covers the deterministic contracts/geometric recognizer
and existing regressions. It does not establish real-camera gesture accuracy,
MediaPipe inference quality, hardware/gesture latency, or musical latency.
Clean-install verification and independent whole-stack/manual acceptance
belong to the later integration gates. Only this independent Task A layer
is complete; Gesture Engine v0.2 as a whole is not yet accepted.
