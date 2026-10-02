# Gesture Engine v0.2 — Agent I Integration Report

Status: implementation integrated and verified; ready for final independent review.
This report does not declare v0.2 accepted. Hardware acceptance is NOT RUN.

## Inputs

| Authority | Exact SHA |
|---|---|
| Frozen documentation baseline / unchanged main | `97bb70e3154984cfcf63d242862af508c2793a6c` |
| Accepted A — recognizer | `da97d0b5e5e1439b6af5c4f3070f933cba23f1cf` |
| Accepted B — stabilizer | `bb737461c76b5b3bf1c040ce9c45bb684a3ce7d8` |
| Accepted C — evaluation | `646393f48095ce8b98df3905711d59871c20bb92` |
| Accepted D — runtime | `7e26757e3f8b3a878d64f924ee31e8abd63546aa` |

All remote refs matched after `git fetch origin --prune`.
Ancestry checks A → B, B → D, A → C and baseline → A exited 0.
The design, implementation plan and roadmap were read completely before integration.

## Integration

- Branch: `agent-i/gesture-v0.2-integration`.
- Isolated worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-i`.
- Worktree began at exact accepted D HEAD.
- C was merged with `git merge --no-ff`; merge parents are D, then C.
- The only conflict was `src/musicpower/gesture/__init__.py`.
- Resolution was a mechanical union of the accepted imports and `__all__`, without wrappers, renamed symbols or changed defaults.
- Integrated code SHA: `f9620574831b024c0af132992bb7c4d757f821e6`.
- README commit: `4c1c41b5134d2148c5fcb56ecb377c3c6912d17f` (`docs: document Gesture Engine v0.2`).
- No accepted algorithm, test, dependency pin or storage implementation was edited by Agent I.
- No unresolved index entries; `git diff --check` passed; both accepted lineages are in the merge graph.

The combined 16-name public API is:

```text
GestureLabel FingerState FingerStates GestureRecognizerConfig GesturePrediction
recognize_gesture unknown_prediction
GestureStabilizerConfig GestureEventType GestureEvent GestureUpdate GestureStabilizer
EvaluationError EvaluationReport evaluate_samples evaluate_directory
```

C intentionally exported `EvaluationError`; it is preserved with its other evaluation exports.
Before merging, the intersection of C's delta with B+D's delta from A was exactly this `__init__.py`.

At the merge commit, all 47 non-`__init__.py` files from D and all four non-`__init__.py` files in C's delta matched their accepted Git blobs.
After the README change, the other 46 D files and four C-delta files still match.
The nine Vision Core modules other than the accepted D debug-view extension, plus
`pyproject.toml` and `.gitignore`, match the frozen baseline blobs exactly.

Canonical main was left at the baseline. Before this report, SHA256 checks confirmed
all 59 snapshotted canonical tracked/user files were unchanged, including models,
samples, old review artifacts and local documents. The ten original untracked paths,
normal environment configuration/executables and 27 installed distribution versions
were preserved. No reset, rebase, force, main merge, cleanup or user-data evaluation occurred.

## Current environment

Interpreter: `C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`.

All commands ran from the integration worktree with
`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\gesture-i\src`.
The imported `musicpower.__file__` resolved to that worktree.

| Verification | Observed result |
|---|---|
| Five gesture test files: models, recognizer, stabilizer, evaluation, pipeline | **419 passed in 5.85s** |
| Existing `tests/test_pipeline.py` | **42 passed in 1.57s** |
| Full `python -m pytest -q` | **1000 passed in 10.53s** |
| `python -m pip check` | PASS — `No broken requirements found.` |
| `python -m compileall src tests` | PASS, exit 0 |
| Import smoke, including package exports `GestureStabilizer` and `evaluate_directory` | PASS — `Gesture Engine v0.2 integrated imports OK` |
| Evaluator on a newly created empty external temporary directory | PASS, exit 0, stderr empty |

The empty evaluator reported total/correct/unknown count 0, zero accuracy and unknown
rate, four zero per-class results, the exact prediction column order, and a zero 4×5
confusion matrix. Only the owned empty temporary directory was removed.

Reproduction commands, using the interpreter above:

```powershell
python -m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py tests/test_gesture_evaluation.py tests/test_gesture_pipeline.py -q
python -m pytest tests/test_pipeline.py -q
python -m pytest -q
python -m pip check
python -m compileall src tests
python -c "import musicpower; import musicpower.app; import musicpower.gesture; import musicpower.gesture_eval; from musicpower.gesture import GestureStabilizer, evaluate_directory; print('Gesture Engine v0.2 integrated imports OK')"
python -m musicpower.gesture_eval --data-dir <owned-empty-temporary-directory>
```

A further normal-environment full suite is required after this report commit.
Its actual result and final commit/package/remote identities will be recorded in
the final handoff; they are not claimed prospectively here.

## Clean environment

A new environment was created specifically for this integration:

`C:\Users\isari\Cursor\MusicPower\.venv\gesture-v0.2-final-verification-dcb96979-69c4-49cb-82fd-ddb859fee5df`

Base executable:

`C:\Users\isari\Cursor\MusicPower\.venv\base-runtime\python\python.exe`

Standard `python -m venv` created clean site-packages with
`include-system-site-packages = false`. The ordinary project environment was not
used as the clean-install proof. `PYTHONPATH` was removed for clean commands.
The canonical environment's site-packages was absent from `sys.path`;
`cv2.__file__` resolved inside the new environment and editable `musicpower`
resolved to integration-worktree source. Caches and test temporary files used
owned environment paths outside tracked content.

From the integration worktree, the new interpreter ran
`python -m pip install -e ".[dev]"`: **PASS, exit 0**.
No pins or dependency declarations were changed, and pip was not upgraded.
The complete installation log is retained at the new environment's `install.log`.

| Component | Current environment | New clean environment |
|---|---|---|
| Python | 3.11.16 | 3.11.16 |
| MediaPipe | 0.10.35 | 0.10.35 |
| OpenCV distribution / sole cv2 provider | opencv-contrib-python 4.14.0.94 | opencv-contrib-python 4.14.0.94 |
| cv2 API version | 4.14.0 | 4.14.0 |
| NumPy | 2.4.6 | 2.4.6 |
| pytest | 9.1.1 | 9.1.1 |

Clean pip: **24.0**, located in the new environment.
Both `pip list` and installed distribution file metadata were checked.
Exactly one distribution provides `cv2`; no `opencv-python`,
`opencv-python-headless` or other OpenCV wheel is installed.

| Clean verification | Observed result |
|---|---|
| Editable dev installation | PASS, exit 0 |
| Package/provider/isolation audit | PASS |
| `python -m pip check` | PASS — `No broken requirements found.` |
| Full `python -m pytest -q` | **1000 passed in 7.47s** |
| `python -m compileall src tests` | PASS, exit 0 |
| Import smoke | PASS — `clean v0.2 imports OK` |
| Empty-directory evaluator smoke | PASS, exit 0, stderr empty; all zero metrics and exact matrix/label ordering |

The owned empty clean-evaluation directory was removed with a nonrecursive
empty-directory removal. User `data/samples` was not touched.

One smoke harness assertion initially expected different text headings.
The evaluator itself had returned 0 with the accepted headings
`Unknown predictions:`, `Per-class accuracy:` and `Prediction columns:`.
The assertion was corrected and the complete zero-report smoke passed.
No product-code change was made for this harness correction.

## Contract audit

The frozen planning documents, current source/tests and README were reviewed together.
PASS below means consistency with the approved contract, not hardware or accuracy acceptance.

| Item | Result | Checked contract and evidence |
|---|---|---|
| A — vocabulary | PASS | Exactly OPEN_PALM, FIST, VICTORY, INDEX_UP, UNKNOWN. `gesture/models.py:9`; `test_gesture_models.py:19`. |
| B — finger states | PASS | Exactly EXTENDED, CURLED, AMBIGUOUS for index/middle/ring/pinky. `gesture/models.py:17`; `test_gesture_models.py:31`. |
| C — recognizer defaults | PASS | 2.60 rad, 2.20 rad, 1e-4. `gesture/models.py:43`; `test_gesture_models.py:41`. |
| D — configuration invariant | PASS | Finite values and `0 < curled_max_rad < extended_min_rad < pi`; positive segment threshold. `gesture/models.py:48`; `test_gesture_models.py:55`. |
| E — degeneracy | PASS | Segment length below threshold gives AMBIGUOUS; equality remains eligible in the accepted float32 feature space. All 12 required segments have below/equality tests. `gesture/recognizer.py:36`; `test_gesture_recognizer.py:157`, `:173`. |
| F — rules | PASS | OPEN_PALM=EEEE, FIST=CCCC, VICTORY=EECC, INDEX_UP=ECCC. Thumb is excluded. `gesture/recognizer.py:17`, `:24`; `test_gesture_recognizer.py:82`, `:268`. |
| G — UNKNOWN | PASS | Unmatched/ambiguous recognizer output has UNKNOWN and score 0; no-hand helper gives four AMBIGUOUS states. `gesture/recognizer.py:83`, `:92`; `test_gesture_recognizer.py:97`. |
| H — score formulas | PASS | Extended margin `(angle-extended)/(pi-extended)`; curled margin `(curled-angle)/curled`; finger score `0.5+0.5*clamp(margin,0,1)`; known gesture takes the weakest required finger. Known score in [0.5,1], heuristic, not probability. `gesture/recognizer.py:59`, `:87`; `test_gesture_recognizer.py:197`, `:203`, `:213`, `:236`; README:23. |
| I — stabilizer defaults | PASS | Activation 0.12 s, release 0.18 s, minimum known score 0.50. `gesture/models.py:73`; README:26. |
| J — transitions | PASS | ENTER/CHANGE/EXIT, inclusive dwell deadline, candidate interruption, low-score effective UNKNOWN, strict finite/increasing timestamps checked before mutation, reset clears history/candidate/stable state without an event. `gesture/stabilizer.py:26`, `:70`; `test_gesture_stabilizer.py:180`, `:194`, `:245`, `:289`, `:361`, `:392`. |
| K — runtime | PASS | One session stabilizer, one update per new observation, none on idle/duplicate, current features only, no-hand/invalid UNKNOWN, motion reset without stabilizer reset, `frame.timestamp_s` timebase. `app.py:70`, `:77`, `:87`, `:100`, `:127`; `test_gesture_pipeline.py:135`, `:188`, `:208`, `:240`, `:266`. |
| L — debug | PASS | Raw label/score, stable label, four finger states and current event; copied BGR frame; no stale skeleton/wrist/velocity on hand loss; relative coordinates and processing FPS. `vision/debug_view.py:26`, `:40`, `:58`; `test_gesture_pipeline.py:355`, `:412`; README:95. |
| M — v0.1 preservation | PASS | Explicit Space label, 0.5 s window, exactly-once emission/save, unchanged schema 0.1/JSON+NPZ/hard-link publication, latest-only camera and cleanup. Nine core vision files are baseline-identical. `app.py:102`, `:140`, `:158`; `vision/capture.py:91`, `:116`; `vision/storage.py:181`, `:196`; `vision/tracker.py:180`; `test_gesture_pipeline.py:276`, `:315`; existing pipeline 42 PASS. |
| N — evaluation | PASS | `load_sample` only; four exact GT labels, UNKNOWN GT rejected, no normalization; direct-child JSON sorted by name; exact 4×5 order; empty zero report; corruption contextual and explicit, original cause retained. `gesture/evaluation.py:15`, `:50`, `:55`, `:60`, `:95`; `test_gesture_evaluation.py:179`, `:217`, `:240`, `:276`; both empty-dir CLI smokes PASS. |
| O — scope | PASS | No gesture ML/PyTorch/ONNX, dynamic gestures, music/MIDI, personalization/EWC or automatic optimization. Source search found none of the prohibited additions. The existing MediaPipe hand-landmark model remains the v0.1 dependency. `pyproject.toml` is baseline-identical; README:178. |

All source/test paths in this table are under `src/musicpower/` or `tests/`
respectively. Both threshold formulas and observation-time transitions were
compared with the frozen design and implementation requirements, rather than
using green tests as contract authority.

## README audit

README: **PASS**, with the following explicit checks.

| Check | Result | Evidence |
|---|---|---|
| Setup current | PASS | Python 3.11 venv and editable dev install, README:40–59. |
| Model instructions current | PASS | Official documentation link, external regular .task file, no automatic download, README:61–68. |
| Realtime command current | PASS | Existing model/camera/label/data-dir CLI and exact defaults, README:70–81; `app.build_parser()`. |
| Controls current | PASS | Space window/debounce and q/Q/Esc cleanup, README:83–93. |
| v0.2 vocabulary current | PASS | Four known static gestures plus UNKNOWN, one hand and thumb semantics, README:15–21. |
| Heuristic wording correct | PASS | Explicitly not probability, README:23–24. |
| Evaluator command current | PASS | `python -m musicpower.gesture_eval --data-dir data/samples`, README:125–129. |
| Evaluator labels exact | PASS | Four GT classes only, UNKNOWN GT rejected and no normalization, README:136–139. |
| Storage limitation retained | PASS | NPZ before JSON, hard links, NTFS development target, unsupported OSError/no unsafe fallback, README:110–123. |
| Non-goals explicit | PASS | No ML classifier, dynamic gestures, MIDI/music, personalization or continual learning/EWC, README:178–187. |
| No unmeasured accuracy/latency claims | PASS | No measured performance, robustness or recognition-accuracy claim is made. Processing FPS is qualified, README:105–108. |
| Not falsely marked ACCEPTED | PASS | Implemented / under final acceptance; remaining review/hardware gates explicit, README:3–5, `:163`. |

No tests/tooling referring to README or Markdown content were found in `tests/`
via `rg`. The clean full suite passed after the README commit, and the mandatory
post-report normal full suite remains a separate final gate.

## Manual hardware acceptance

**NOT RUN.** No webcam, physical model inference or hardware recognition result
was produced by this integration task. Deterministic/clean-environment results
do not replace these later Windows checks:

1. OPEN_PALM stable recognition.
2. FIST stable recognition.
3. VICTORY stable recognition.
4. INDEX_UP stable recognition.
5. Unsupported pose → UNKNOWN.
6. Brief disturbance suppressed.
7. Sustained new gesture → CHANGE.
8. Sustained hand removal → EXIT / UNKNOWN.
9. Overlay fields correct.
10. v0.1 Space capture/storage still works.

The later hardware protocol must record the actual model source/version/SHA256.
No model checksum or accuracy/latency result is invented here.

## Concerns

No integration or contract defect was found. Current and new clean environments
both pass 1000 tests with the same accepted dependency family and one cv2 provider.
Sample publication still requires a hard-link-capable filesystem (verified
development target: NTFS); no portability beyond the documented target is claimed.

Final independent whole-stack review and the ten manual Windows checks remain
required before v0.2 acceptance. Main will not be merged or updated by this task.
The package metadata/version and existing runtime window/parser title still
identify the accepted Vision Core foundation; they were retained without
dependency or accepted runtime edits. No v0.3 work was started.
