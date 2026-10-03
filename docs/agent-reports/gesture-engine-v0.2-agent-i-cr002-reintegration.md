# Gesture Engine v0.2 — Agent I CR-002 Reintegration

Status: **DONE_WITH_CONCERNS** for the integration task. Automated verification and
contract audit passed. Gesture Engine v0.2 is not marked accepted; real Windows
camera acceptance and the camera-thread cleanup observation require a re-test.

## Inputs

| Authority | Exact SHA |
|---|---|
| Frozen v0.2 documentation / main baseline | `97bb70e3154984cfcf63d242862af508c2793a6c` |
| Pre-CR002 integration | `ff3819687d4c5862ec1d736f57f17f7f4b7f1f7f` |
| Accepted CR-002 | `5fdc3b74d9cf7c3223d42db6505e5d49bf584f23` |
| CR-002 source commit | `cadd92c8e1c62c49d812658fcfd775c02ef181de` |

Fresh `git fetch origin --prune` confirmed all three required remote refs:
main at the baseline, integration at the pre-CR002 SHA, and
`cr-002/nondecreasing-gesture-timestamps` at the accepted CR-002 SHA.
`git merge-base --is-ancestor` confirmed pre-CR002 integration is an ancestor of
accepted CR-002 (exit 0). The descendant lineage contains the source commit and
its separate correction report commit.

Current corrected design, implementation plan and roadmap were read, along with
the accepted CR-002 report, source, regression tests and README. The accepted
CR-002 timestamp revision is current authority. The older Agent I integration
report describes historical pre-CR002 strict timestamps and 1000-test evidence;
those statements are superseded here, without rewriting that historical report.

## Integration mode

**FAST-FORWARD ONLY — PASS.**

- Existing branch: `agent-i/gesture-v0.2-integration`.
- Existing worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-i`.
- Initial branch/HEAD matched the required pre-CR002 candidate.
- Tracked/staged/unmerged state was clean; old untracked review files were retained.
- Command: `git merge --ff-only 5fdc3b74d9cf7c3223d42db6505e5d49bf584f23`.
- Resulting code HEAD: `5fdc3b74d9cf7c3223d42db6505e5d49bf584f23`.
- No merge commit, algorithm edit, conflict resolution, reset, rebase or force.
- `git diff --check` passed.

All 48 pre-CR002 files outside the exact correction scope have unchanged Git blobs,
including app.py, all ten Vision Core files, recognizer/models/evaluation,
README, package exports and dependency declarations. Before this report,
all 54 tracked files matched accepted CR-002 exactly.

The 59 snapshotted canonical tracked/user files, three old integration review
artifacts, ordinary environment configuration/executables and installed versions
were checked unchanged. Main remains on the baseline. No user models/samples were
evaluated, deleted, staged or included in the new review allowlist.

## CR-002 scope

The exact delta from pre-CR002 integration to accepted CR-002 is:

- `docs/2026-10-02-musicpower-gesture-engine-v0.2-design.md`
- `docs/2026-10-03-musicpower-gesture-engine-v0.2-implementation.md`
- `docs/agent-reports/gesture-engine-v0.2-cr-002.md`
- `src/musicpower/gesture/stabilizer.py`
- `tests/test_gesture_pipeline.py`
- `tests/test_gesture_stabilizer.py`

The source commit changes the two planning documents, stabilizer and two tests.
The accepted head adds the separate CR-002 report. No other tracked path changed.

Actual stabilizer validation is:

```python
_require_finite(timestamp_s, "timestamp_s")
if self._last_timestamp_s is not None and timestamp_s < self._last_timestamp_s:
    raise ValueError("timestamp_s must be non-decreasing")
```

Finite and ordering checks occur before any state mutation.
Equal timestamps are accepted and add zero elapsed time. Dwell remains the
absolute deadline from the first uninterrupted candidate. For positive dwell,
the accepted additional `timestamp_s > candidate_start` guard prevents duplicate
large timestamps from satisfying a deadline rounded back to candidate start.
Zero dwell still allows immediate transitions, including equal timestamps.

No nextafter/epsilon increment, synthetic dt, clock substitution or
`time.monotonic()` was introduced inside the stabilizer. app.py has no CR-002
change and continues passing the original `frame.timestamp_s`.

## Current environment

Interpreter:

`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`

Commands ran from the integration worktree with command-local
`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\gesture-i\src`.
Import resolution was asserted against that source directory. Test temporary
files/caches used a new owned evidence directory outside tracked content.

| Verification | Actual result |
|---|---|
| models + recognizer + stabilizer + gesture pipeline | **373 passed in 8.17s** |
| gesture evaluation | **65 passed in 2.63s** |
| existing v0.1 pipeline | **42 passed in 1.55s** |
| full `python -m pytest -q` | **1019 passed in 12.23s** |
| `python -m pip check` | PASS — `No broken requirements found.` |
| `python -m compileall src tests` | PASS, exit 0 |
| import smoke | PASS — `v0.2 CR-002 integration imports OK` |
| empty-directory evaluator smoke | PASS, exit 0, stderr empty |

The four-file focused command was:

```powershell
python -m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py tests/test_gesture_pipeline.py -q
python -m pytest tests/test_gesture_evaluation.py -q
python -m pytest tests/test_pipeline.py -q
python -m pytest -q
python -m pip check
python -m compileall src tests
python -c "import musicpower; import musicpower.app; import musicpower.gesture; import musicpower.gesture_eval; print('v0.2 CR-002 integration imports OK')"
python -m musicpower.gesture_eval --data-dir <owned-empty-temporary-directory>
```

The empty evaluator printed total/correct/unknown count 0, zero accuracy/unknown
rate, all four zero per-class results, exact prediction-column order and a zero
4×5 matrix. Only the newly created empty directory was removed, nonrecursively.

The mandatory post-report normal-environment full suite is a separate final gate.
Its observed result and final HEAD/remote/package hashes will appear in the final
handoff; they are not claimed prospectively in this pre-commit report.

## Clean environment

A **new** environment was created for this correction; the normal .venv and prior
final-verification environment were not reused.

Environment:

`C:\Users\isari\Cursor\MusicPower\.venv\gesture-v0.2-cr002-final-a6a60354-7ca4-469d-a733-b308c0dbdc84`

Base:

`C:\Users\isari\Cursor\MusicPower\.venv\base-runtime\python\python.exe`

The base reported Python 3.11.16. Standard `python -m venv` created
`include-system-site-packages = false`; initial site-packages contained only
pip 24.0 and setuptools 79.0.1.

From the integration worktree:

`python -m pip install -e ".[dev]"` — **PASS, exit 0**.

Dependencies/pins were unchanged; pip was not upgraded. The new environment's
site-packages provided cv2, the ordinary .venv site-packages was absent from
`sys.path`, and editable MusicPower resolved to integration-worktree source.
PYTHONPATH was removed for clean commands. Full installation output is retained at:

`C:\Users\isari\Cursor\MusicPower\.venv\gesture-v0.2-cr002-evidence-a6a60354-7ca4-469d-a733-b308c0dbdc84\clean-install.log`

| Component | Current environment | New clean environment |
|---|---|---|
| Python | 3.11.16 | 3.11.16 |
| MediaPipe | 0.10.35 | 0.10.35 |
| OpenCV distribution / sole cv2 provider | opencv-contrib-python 4.14.0.94 | opencv-contrib-python 4.14.0.94 |
| cv2 version | 4.14.0 | 4.14.0 |
| NumPy | 2.4.6 | 2.4.6 |
| pytest | 9.1.1 | 9.1.1 |
| pip | 24.0 | 24.0 |

`pip list` and installed distribution file metadata were checked.
There is exactly one cv2 provider: opencv-contrib-python.
No simultaneous opencv-python, opencv-python-headless or other OpenCV wheel.

| Clean verification | Actual result |
|---|---|
| fresh environment / isolation / provider audit | PASS |
| editable dev installation | PASS, exit 0 |
| `python -m pip check` | PASS — `No broken requirements found.` |
| full `python -m pytest -q` | **1019 passed in 11.93s** |
| `python -m compileall src tests` | PASS, exit 0 |
| import smoke | PASS — `clean v0.2 CR-002 integration imports OK` |
| empty-directory evaluator smoke | PASS, exit 0, stderr empty, exact zero report and ordering |

Clean and current suites have the same 1019 passing cases. No camera, real model
inference or GUI acceptance was used. The clean evaluator used another newly
created external empty directory, which was removed without touching user data.

## Contract audit

**PASS A–U.** Current source/tests were compared to the corrected planning
contracts. Green tests were supporting evidence, not replacements for contract
authority.

Source references below are relative to `src/musicpower/`; test references are
relative to `tests/`.

| Item | Result | Evidence |
|---|---|---|
| A — exact gesture labels | PASS | OPEN_PALM, FIST, VICTORY, INDEX_UP, UNKNOWN; `gesture/models.py:9`, `test_gesture_models.py:19`. |
| B — exact finger states | PASS | EXTENDED, CURLED, AMBIGUOUS; `gesture/models.py:17`, `test_gesture_models.py:31`. |
| C — exact recognizer thresholds | PASS | 2.60 / 2.20 / 1e-4; finite values and `0 < curled < extended < pi`; `gesture/models.py:43`, `:48`, `test_gesture_models.py:41`. |
| D — exact degenerate geometry | PASS | Any required segment below threshold gives AMBIGUOUS; equality remains eligible in accepted float32 feature space; `gesture/recognizer.py:36`, `:53`, `test_gesture_recognizer.py:157`, `:173`. |
| E — exact rule mapping | PASS | EEEE / CCCC / EECC / ECCC; thumb excluded; unmatched/ambiguous UNKNOWN; `gesture/recognizer.py:17`, `:24`, `:89`, `test_gesture_recognizer.py:82`, `:97`, `:269`. |
| F — exact score semantics | PASS | Extended/curled margins and clamped half-to-one finger score; minimum required-finger confidence; UNKNOWN score 0; heuristic, not probability; `gesture/recognizer.py:59`, `:67`, `:87`, `test_gesture_recognizer.py:197`, `:203`, `:213`, `:236`; README:23. |
| G — exact stabilizer dwell defaults | PASS | Activation 0.12, release 0.18, known-score minimum 0.50; `gesture/models.py:73`, `test_gesture_stabilizer.py:39`. |
| H — unchanged ENTER/CHANGE/EXIT semantics | PASS | Inclusive boundaries, candidate interruption/cancellation, low-score effective UNKNOWN, raw prediction preservation and at most one event/update; `gesture/stabilizer.py:35`, `:44`, `:53`, `:58`; `test_gesture_stabilizer.py:135`, `:180`, `:194`, `:245`, `:289`. |
| I — finite + non-decreasing timestamps | PASS | Finite check followed by strictly-less-than rejection; `gesture/stabilizer.py:31`; corrected design:549–561 and implementation:374–387. |
| J — equal timestamps accepted | PASS | Exact input timestamp/raw preserved, ordinary and large finite values; `test_gesture_stabilizer.py:393`, `:522`. |
| K — equal timestamps add zero elapsed dwell | PASS | ENTER, EXIT and CHANGE remain pending until camera time advances to their deadlines; large-finite rounding guard; `gesture/stabilizer.py:53`, `test_gesture_stabilizer.py:404`, `:420`, `:437`, `:456`. Zero dwell remains immediate. |
| L — decreasing rejected before mutation | PASS | Validator precedes all writes; pending ENTER/CHANGE/EXIT keep history/stable/candidate/start after rejection; `gesture/stabilizer.py:31`, `test_gesture_stabilizer.py:472`. Non-finite rejection is retained at `:361`, `:372`, `:385`. |
| M — reset clears timestamp history | PASS | Timestamp, candidate/start and stable label reset, no event; earlier/equal observations accepted after reset; `gesture/stabilizer.py:71`, `test_gesture_stabilizer.py:536`, `:551`. |
| N — distinct new sequence with equal timestamp processed | PASS | All five observations in each of four known-gesture regressions reach real geometry/recognizer/stabilizer/rendering; `app.py:77`, `test_gesture_pipeline.py:152`. |
| O — replay/no-new sequence ignored | PASS | Duplicate/older sequences and idle polls do not invoke gesture processing or advance dwell; `app.py:78`, `:127`, `test_gesture_pipeline.py:138`, `:273`, `:287`. |
| P — frame.timestamp_s timebase unchanged | PASS | Direct camera timestamp passed to stabilizer; wall/feature clocks cannot drive dwell; `app.py:100`, `test_gesture_pipeline.py:166`, `:299`. |
| Q — app.py has no synthetic workaround | PASS | Git blob identical to pre-CR002; no timestamp adjustment added. Existing monotonic calls remain for original processing FPS, initial capture time and Space debounce. |
| R — Vision Core unchanged | PASS | All ten Vision Core Git blobs identical to pre-CR002, including tracker/camera, features/motion, contracts and debug view. |
| S — capture/storage unchanged | PASS | Explicit user label, 0.5 s window, exactly-once save, schema 0.1, NPZ-before-JSON hard-link publication and cleanup unchanged; `app.py:102`, `:140`, `vision/stability.py:19`, `vision/storage.py:181`, `:196`, `test_gesture_pipeline.py:309`; existing pipeline 42 PASS. |
| T — evaluator unchanged | PASS | load_sample only; four exact GT labels, UNKNOWN GT invalid, no normalization; sorted direct-child JSON; 4×5 ordering; empty zero report; explicit corruption; `gesture/evaluation.py:15`, `:50`, `:55`, `:60`, `:95`; source/CLI/tests blobs unchanged, 65 PASS and both CLI smokes PASS. |
| U — no added ML/music/personalization/dynamic scope | PASS | No prohibited source additions or dependency changes; recognizer remains geometric and static, one hand, no automatic optimization. Source search and `pyproject.toml`/README comparison passed. |

The prior whole-stack debug checks are also preserved: copied BGR, current
raw/score/stable/four-finger/event fields, no stale skeleton/features on hand
loss, relative non-metric coordinates and processing FPS. Hand loss resets
MotionEstimator and sends UNKNOWN without resetting GestureStabilizer.
`vision/debug_view.py:26`, `:40`, `:58`; `app.py:87`;
`test_gesture_pipeline.py:184`, `:200`, `:221`.

README remains unchanged and consistent with corrected source: it makes no
strict stabilizer timestamp claim, labels the score heuristic, retains the
CLI/Space/storage/NTFS/model/non-metric restrictions and pending acceptance.
Historical pre-freeze SHA/status text in dated planning headers is not treated
as live Git state.

## Hardware status

**RETEST REQUIRED.** No post-CR002 hardware run was performed by this task.

The earlier reported real Windows run failed on strict timestamp validation and
also emitted the camera-thread shutdown error below. CR-002's deterministic
timestamp regressions are green, but do not establish hardware acceptance.
Gesture Engine v0.2 is not marked accepted.

The next required step is a real Windows camera run covering the ten gesture,
UNKNOWN/dwell/event/overlay and v0.1 capture/storage checks, with the actual model
source/version/hash recorded in that hardware protocol.

## Camera cleanup observation

The previous hardware run also showed:

```text
RuntimeError: Camera capture thread did not stop after release
```

Status: **RETEST REQUIRED**.

CR-002 does not claim to fix this. Camera code was not modified.
The unchanged exception path is at `src/musicpower/vision/tracker.py:203`.
Passing fake-resource cleanup tests is not proof that the observed physical
camera/thread shutdown problem is resolved. It must be re-tested on Windows.

## Concerns

The camera capture-thread shutdown observation remains unresolved pending the
required real-camera re-test. No new reintegration/contract defect was found.
Storage still requires a hard-link-capable filesystem; the verified development
target remains NTFS, with no additional portability claim.

This task publishes only the integration branch after its gates pass. Main
remains at the frozen baseline. Old review artifacts stay untouched; new
post-CR002 ZIP/manifest/diff stay untracked. No v0.3 work was started.
