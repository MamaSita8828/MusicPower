# Gesture Engine v0.2 — Agent D Report

## Parent

`bb737461c76b5b3bf1c040ce9c45bb684a3ce7d8`

Fresh fetch confirmed the accepted Agent B remote HEAD. Accepted Agent A
`da97d0b5e5e1439b6af5c4f3070f933cba23f1cf` and documentation baseline
`97bb70e3154984cfcf63d242862af508c2793a6c` are ancestors of this parent.
The complete design, implementation plan, and roadmap were read before edits.
The isolated parent suite passed: **891 passed in 6.43s**.

## Branch

`agent-d/gesture-runtime-v0.2`

Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-d`
Created directly from the accepted B HEAD. The primary checkout stayed on
`main` at the documentation baseline, with its pre-existing untracked files intact.

## Source commit

`3ad66c8da8b90b3a357fe815d7b3f869b9d7b4bc` — `feat: integrate realtime gesture engine`

## Runtime integration

One default `GestureStabilizer()` is created per `_run()` session.
Only a camera sequence newer than `last_sequence` is processed.
A valid observation retains the existing tracker, motion, feature extraction,
and capture update; its current `HandFeatures` is passed once to the accepted
`recognize_gesture()`. Exactly one stabilizer update receives the resulting
prediction and `CameraFrame.timestamp_s`.

The resulting `GestureUpdate` is passed as the final renderer argument.
Duplicate, older, and missing camera frames follow the existing idle/key-polling
path without recognition, synthetic UNKNOWN observations, stabilization, or
replayed events. Processing FPS and Space debounce keep their existing wall-clock
behavior; gesture dwell uses only camera observation timestamps.

## Hand-loss behavior

Tracker `None` and the existing handled `InvalidLandmarksError` path both clear
the current hand/features, reset motion, and update capture with `None` at the
camera timestamp. They then send `unknown_prediction()` once to the stabilizer:
raw UNKNOWN, score 0.0, and four AMBIGUOUS finger states.

Hand loss never resets the gesture stabilizer. A known stable gesture survives
transient loss and exits naturally when new uninterrupted UNKNOWN observations
reach the default 0.18 s release deadline. Returning to the stable known gesture
cancels the pending exit. Known activation/CHANGE retains the default 0.12 s dwell.
Idle polling advances neither activation nor release.

## Debug overlay

The existing OpenCV renderer accepts a final optional
`gesture_update: GestureUpdate | None = None`; old positional calls remain valid.
Additional lines are:

- `Raw gesture: <raw label>`
- `Score: <score to two decimal places>`
- `Stable gesture: <stable label>`
- `Index: <state>`, `Middle: <state>`, `Ring: <state>`, `Pinky: <state>`
- When present: `Gesture event: <type> <previous> -> <current>`

The score label preserves its heuristic meaning. Existing tracking, handedness,
processing FPS, relative wrist coordinates, velocity, capture, explicit sample
label, and status text remain. UNKNOWN is shown during loss while the stable
label may still be known. No-hand rendering suppresses stale wrist/velocity and
raw landmark drawing.

Rendering copies the source BGR first, stores no history, and preserves every
input contract and the original raw landmark/topology drawing. Gesture overlays
use compact line spacing on 240 px previews; 480 px and old calls retain the
original spacing. All 15 lines including status and event were checked within
240/480 px bounds. A real OpenCV-rendered 240 px image was also inspected without
opening a window; its temporary PNG was removed.

## Vision Core preservation

Latest-frame sequence filtering, motion loss reset, current features/None capture
updates, pose-medoid selection, stable-window rejection, and exactly-once saving
remain intact. A real unsupported pose with raw/stable UNKNOWN still produces one
accepted JSON+NPZ pair after Space, under the user's explicit sample label.
Storage retains schema 0.1 and distinct representative/capture timestamps.

The capture, storage, tracking, motion, geometry, and accepted gesture contracts
and their tests were not edited. CLI parser, `_space_event()`, and `main()` have
identical ASTs to B. Model preflight, Space timing/debounce, Q/q/Esc exits, error
handling, resource cleanup, and side-effect-free imports remain covered by the
unchanged existing tests.

`tests/test_pipeline.py` changed only its fake renderer's final optional argument
and corresponding record field. All **29 original test-function ASTs** are
identical to the parent; parametrization still produces **42 passing cases**.
No skips or expected-failure conversions were introduced.

## Tests

All commands ran from the isolated worktree using
`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe` and command-local
`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\gesture-d\src`.
Both app and gesture import locations were explicitly verified under this src.
The harness reuses v0.1 external-resource fakes while keeping real motion,
feature extraction, capture, storage, recognizer, and stabilizer implementations.
No webcam, model inference, GUI window, or network is used.

| Verification | Actual result |
|---|---|
| Initial TDD RED: `-m pytest tests/test_gesture_pipeline.py -q`, before production edits | **36 failed, 6 passed in 1.52s**, exit 1 |
| Initial GREEN, same command | **42 passed in 1.19s**, exit 0 |
| Overlay regression RED: `-m pytest tests/test_gesture_pipeline.py -q -k complete_overlay` | **1 failed, 1 passed, 42 deselected in 0.23s**, exit 1 |
| Final new D tests: `-m pytest tests/test_gesture_pipeline.py -q` | **44 passed in 0.74s**, exit 0 |
| Gesture focused: `-m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py tests/test_gesture_pipeline.py -q` | **354 passed in 1.45s**, exit 0 |
| v0.1 pipeline: `-m pytest tests/test_pipeline.py -q` | **42 passed in 1.64s**, exit 0 |
| Full suite: `-m pytest -q` | **935 passed in 6.30s**, exit 0 |
| `-m pip check` | `No broken requirements found.`, exit 0 |
| `-m compileall src tests` | PASS, exit 0 |
| Import smoke: `import musicpower.app; import musicpower.vision.debug_view; from musicpower.gesture import GestureStabilizer; print('Agent D imports OK')` | `Agent D imports OK`, exit 0 |
| `git diff --check` | PASS |

Initial RED was caused by absent runtime recognizer/stabilizer calls and the
renderer lacking the new argument. The six passing cases covered real synthetic
gesture-fixture recognition and legacy positional rendering.
The later regression RED proved the 240 px extended overlay was clipped; compact
spacing fixed it before the final full verification.

Independent Agent E review: **PASS / READY_FOR_AGENT_D_HANDOFF** with no Critical,
Important, or Minor findings. Agent E independently reran D tests (44), old
pipeline (42), full suite (935), pip check, import smoke, and syntax checks, and
confirmed unchanged original test ASTs and frozen source hashes. Review was
read-only. Manual hardware and whole-stack acceptance remain outside this task,
as instructed.

## Files changed

- `src/musicpower/app.py`
- `src/musicpower/vision/debug_view.py`
- `tests/test_gesture_pipeline.py` (new)
- `tests/test_pipeline.py` (mechanical fake-renderer compatibility only)
- `docs/agent-reports/gesture-engine-v0.2-agent-d.md` (this report)

Review ZIP, manifest, and diff are separate uncommitted artifacts.

## Contract audit

| Check | Result and source evidence |
|---|---|
| A. One stabilizer per app session | PASS — `app.py:70`, outside the loop |
| B. One update per new observation | PASS — `app.py:78-100`, one common update |
| C. No idle update | PASS — `app.py:127-129`, sleep only before key polling |
| D. Current valid features | PASS — `app.py:94-97`, motion/extract/current recognition |
| E. UNKNOWN on hand loss | PASS — `app.py:89-92`, accepted unknown helper |
| F. No stale recognizer input | PASS — `app.py:87-97`, clear features, recognize only valid hand |
| G. No stabilizer reset on loss | PASS — `app.py:89-100`, only motion resets |
| H. EXIT after release dwell | PASS — unchanged B stabilizer; new pipeline test pins just before and exactly at 0.18 s deadline |
| I. Transient loss survival | PASS — new pipeline test returns to stable gesture before release and cancels exit |
| J. Observation timestamps | PASS — `app.py:100`; separate feature/wall-clock test |
| K. Capture unchanged | PASS — `app.py:91,96,102-115`; real capture/save-once and old tests |
| L. Storage schema unchanged | PASS — capture/storage source unchanged; real v0.1 round trip with both timestamps |
| M. Space unchanged | PASS — `app.py:134-141`; parser/debounce/main ASTs unchanged |
| N. Backward-compatible debug | PASS — `debug_view.py:15-23`; final optional argument and old direct calls |
| O. Heuristic score wording | PASS — `debug_view.py:62` uses `Score`; no probability wording |
| P. Relative z wording | PASS — `debug_view.py:51-52`, relative/coordinate units retained |
| Q. Stateless/nonmutating rendering | PASS — `debug_view.py:26-85`; copied BGR, no retained state; real drawing mutation test |
| R. Original v0.1 tests preserved | PASS — identical 29 test-function ASTs; 42 old pipeline cases pass |
| S. Scope preserved | PASS — exact changed-path allowlist; no evaluator, CLI flags, ML, music, or accepted-contract changes |

## Concerns

None within the authorized Agent D scope.
