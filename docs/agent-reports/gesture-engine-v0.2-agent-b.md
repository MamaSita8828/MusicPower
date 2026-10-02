# Gesture Engine v0.2 — Agent B Report

## Status

DONE — Task B temporal stabilization only. Date: 2026-10-03 (Asia/Bishkek).
Independent Task B acceptance remains a coordinator gate.

## Baseline and parent

- Frozen v0.2 main: `97bb70e3154984cfcf63d242862af508c2793a6c`.
- Accepted Agent A parent: `da97d0b5e5e1439b6af5c4f3070f933cba23f1cf`.
- Accepted Agent A source: `337e28715fcac73daa6fb61bc3aacbd6b02d7a00`.
- Remote: https://github.com/MamaSita8828/MusicPower.git.

After `git fetch origin --prune`, origin/main and the Agent A remote branch
matched the supplied frozen SHAs. Design, implementation plan and roadmap
were read completely before source edits. Their d631496e references describe
the accepted pre-documentation-freeze milestone; the recorded v0.2 baseline
above includes the documentation freeze. No contract drift was found.

## Branch and isolation

Branch: `agent-b/gesture-stabilizer-v0.2`.

Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-b`.

Created directly from the exact accepted Agent A HEAD. Initial tracked,
staged and unmerged state was clean. All implementation and report edits
occurred only in this worktree. No other agent was started.

## Source commit

`87236418a8412aa8fa2a259b3779f83ecbc57b7c`

Message: `feat: add temporal gesture stabilizer`.
Parent: `da97d0b5e5e1439b6af5c4f3070f933cba23f1cf`.
Contains exactly the four allowed source/test paths.
This report has a separate documentation commit; its final HEAD and remote
branch SHA are verified in the final handoff after packaging/publication.

## Public contracts and API

Added frozen `GestureStabilizerConfig`, `GestureEvent`, `GestureUpdate`,
and the exact string enum `GestureEventType` with ENTER / CHANGE / EXIT.

Config defaults are exactly `0.12 / 0.18 / 0.50`. Dwell values must be finite
real numbers >= 0; the score threshold must be finite and in [0,1]. Invalid
values raise ValueError. Zero dwell and threshold endpoints are valid.
Event/update timestamps must be finite real numbers, otherwise ValueError.

```python
class GestureStabilizer:
    def __init__(
        self,
        config: GestureStabilizerConfig = GestureStabilizerConfig(),
    ): ...

    def update(
        self,
        prediction: GesturePrediction,
        timestamp_s: float,
    ) -> GestureUpdate: ...

    def reset(self) -> None: ...
```

Existing Agent A definitions, validation helper, recognizer and score
semantics are preserved. The score remains heuristic geometry confidence.
The original seven package exports remain in their original order;
the five B exports are appended.

## Implemented temporal semantics

- Initial stable state is UNKNOWN. State consists only of immutable config,
  stable label, candidate label/start timestamp and last observation timestamp.
- An effective known label is eligible only for the four frozen known labels
  with score >= min_known_score. Everything else is effective UNKNOWN.
- `GestureUpdate.raw` is the exact supplied prediction object, including
  any low-score known label and its original score/finger states.
- Candidate dwell starts at its first uninterrupted effective observation.
  A different effective label starts a new interval; it inherits no prior dwell.
- ENTER: UNKNOWN -> known after activation dwell; previous UNKNOWN/current known.
- CHANGE: known A -> different known B after activation dwell; previous A/current B.
- EXIT: known -> UNKNOWN after release dwell; previous known/current UNKNOWN.
- Transition timestamps are the current observation timestamps. Boundaries
  are inclusive. Positive dwell requires a later observation; zero dwell
  permits the relevant transition on the first candidate observation.
- Timing compares the current timestamp to candidate_start + configured dwell.
  This uses supplied seconds only, with no tolerance, clock read, frame count,
  background timer, sleep, timestamp clamping or fabricated elapsed time.
- Returning to the stable label clears any competing candidate and emits
  nothing. A brief UNKNOWN followed by the original stable gesture neither
  exits nor changes that gesture. No duplicate ENTER is emitted.
- At most one event object is returned per update; candidates clear on transition.
- The first timestamp after construction/reset can be any finite value.
  Subsequent timestamps must be strictly increasing. Equal, decreasing,
  non-finite and non-real timestamps raise ValueError before state mutation.
- reset() returns None, restores UNKNOWN and clears candidate/start/time history.
  It is idempotent, emits no event, and permits a fresh earlier timestamp.

## TDD and verification

Interpreter for every Python command:

`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`

Commands ran from the B worktree with command-local
`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\gesture-b\src`.
Actual gesture and Vision Core module paths were checked against that tree.
The wrappers restore PYTHONPATH and propagate the Python command exit code.
No dependency or editable-install metadata was changed.

In the table, `$python` is the absolute interpreter above.

| Command | Actual result |
| --- | --- |
| Accepted A baseline: `$python -m pytest -q` | 767 passed in 8.81s; exit 0 |
| RED: `$python -m pytest tests/test_gesture_stabilizer.py -q` before implementation | 1 collection error in 0.25s; exit 2 |
| Stabilizer GREEN: same command | 124 passed in 0.19s; exit 0 |
| Focused before source commit: `$python -m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py -q` | 310 passed in 0.34s; exit 0 |
| Full before source commit: `$python -m pytest -q` | 891 passed in 9.20s; exit 0 |
| Focused after source commit: same focused command | 310 passed in 0.46s; exit 0 |
| Full after source commit: `$python -m pytest -q` | 891 passed in 12.46s; exit 0 |
| `$python -m pip check` | No broken requirements found; exit 0 |
| `$python -m compileall src tests` | PASS; exit 0 |
| `$python -c "from musicpower.gesture import GestureStabilizer, GestureStabilizerConfig, GestureEventType; print('Agent B imports OK')"` | Agent B imports OK; exit 0 |

Actual RED:

```text
tests\test_gesture_stabilizer.py:8: in <module>
    from musicpower.gesture.stabilizer import GestureStabilizer
E   ModuleNotFoundError: No module named 'musicpower.gesture.stabilizer'
ERROR tests/test_gesture_stabilizer.py
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.25s
```

The initial RED wrapper showed the same missing-module error but did not
propagate the native exit code after restoring its environment. This wrapper
was corrected and RED was rerun, still before any B implementation existed.
No unrelated import was broken. Stabilizer behavior tests passed on the first
implementation run; no unresolved failed test remains.

The 124 new cases cover config/model validation, exact frozen layouts,
all four known ENTER labels, before/at/after dwell boundaries, sparse/dense
observations, maintenance, known CHANGE, sustained/transient UNKNOWN,
every candidate-interruption direction, low-score raw preservation,
inclusive score thresholds including 0/1, zero dwell, invalid timestamps
without candidate/history mutation, arbitrary finite first times, reset
and identical-sequence determinism. Boundary tests use math.nextafter for
the immediately preceding observation; nonzero interval boundaries use
the corresponding represented candidate-start plus configured dwell.
No skip/xfail additions, physical camera, model file or network are used.

## Contract audit

PASS — source and deterministic evidence checked against the frozen Task B
prompt and complete Design/Implementation Plan.

| Check | Result |
| --- | --- |
| A. Agent A public contracts unchanged | PASS; exact accepted model text/AST prefix and old exports preserved; recognizer/A tests retain SHA256 |
| B. Defaults exact | PASS; 0.12 / 0.18 / 0.50 and frozen config tests |
| C. Elapsed time, not frames | PASS; sparse/dense observation tests and timestamp-only source |
| D. Inclusive threshold equality | PASS; dwell and score equality plus immediate preceding float observations |
| E. Low-score known -> effective UNKNOWN | PASS; same/different known labels and changing low-score labels |
| F. Raw prediction preserved | PASS; object identity, original known label/score retained |
| G. Transient UNKNOWN does not prematurely EXIT | PASS; stable return cancels release candidate and next interval restarts |
| H. Candidate cannot inherit dwell | PASS; competing known candidates and both known/UNKNOWN interruption directions |
| I. Strictly increasing timestamps | PASS; equal/decreasing/non-finite/non-real calls raise ValueError |
| J. Invalid timestamp cannot mutate state | PASS; interrupted ENTER/EXIT continuation and failed-first-call tests |
| K. Reset clears stable/candidate/timestamp | PASS; earlier timestamp, pending candidate and pending EXIT reset cases |
| L. Zero dwell immediate | PASS; immediate ENTER / CHANGE / EXIT |
| M. One event max/update | PASS; singular optional event and zero-dwell transition sequence |
| N. No camera/OpenCV/MediaPipe dependency | PASS; stabilizer imports models only; separate fresh-interpreter import blocker for cv2/mediapipe passed |

## Changed files and integrity

Tracked changes from accepted A HEAD, exactly:

- `src/musicpower/gesture/models.py`
- `src/musicpower/gesture/__init__.py`
- `src/musicpower/gesture/stabilizer.py`
- `tests/test_gesture_stabilizer.py`
- `docs/agent-reports/gesture-engine-v0.2-agent-b.md`

The source-commit staged manifest and git diff --check passed. All 41 protected
tracked files in the B worktree retained their initial byte hashes. The only
pre-existing source paths changed are the two explicitly allowed contract/export
files, with append-only contract definitions and additive exports. All 47
tracked/non-ignored untracked files in the primary checkout also retained their
preflight byte hashes. Unrelated files and other worktrees were not edited.
Final tracked/staged/unmerged state and publication refs are checked again
after packaging in the final handoff.

Review artifacts remain uncommitted:

- `docs/agent-reports/gesture-engine-v0.2-agent-b-review.zip`
- `docs/agent-reports/gesture-engine-v0.2-agent-b-review.sha256.txt`
- `docs/agent-reports/gesture-engine-v0.2-agent-b-diff.txt`

The review ZIP contains the exact requested 12 source/test/contract/document/report
paths plus the diff from accepted Agent A HEAD to final B HEAD: 13 entries.
CRC, exact allowlist, uniqueness, safe relative paths and archived/current
SHA256 equality are verified after this report's commit. ZIP SHA256 and final
remote SHA are supplied in the final handoff.

No Vision Core, recognizer, evaluation, CLI, runtime/debug integration, README,
ML, music, personalization or dynamic-gesture implementation was introduced.
No reset/rebase/merge/amend/force push or main publication was performed.

## Concerns

none
