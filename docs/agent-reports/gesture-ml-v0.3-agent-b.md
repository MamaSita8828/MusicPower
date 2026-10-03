# Gesture ML v0.3 — Agent B

## Status

DONE — guided automatic collector implemented and deterministically verified.
No participant data was collected. This report does not mark v0.3 accepted.

## Authority and Git

- Documentation baseline: 77105c1ebdeb4f239f31c6ff8327c7d30e2addfd.
- Accepted Agent A parent: 214bee39a71cc6cee43127321e91852480a8e5ef.
- Accepted Agent A source: e89b826fc65b90fda830f81e29abcc1bf4d9b7ed.
- Branch: agent-b/gesture-ml-collector-v0.3.
- Worktree: C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-b.
- Source commit: 9e97b0f63e2fb8f022fb639988735abdfeaad703 (`feat: add guided Gesture ML dataset collector`).
- The report is a separate `docs: report Gesture ML v0.3 Agent B` commit.
- Publication is limited to this Agent B branch; no main integration, merge,
  force, rebase or Agent I task.

Preflight fetched origin with prune, checked the exact accepted A remote SHA,
and proved the documentation baseline is its ancestor. Both design and
implementation documents were read completely before edits; no mandatory
contract conflict was found.

## Files changed

Exactly four tracked paths across the source and report commits:

- src/musicpower/gesture_ml/collector.py
- src/musicpower/collect_dataset.py
- tests/test_gesture_ml_collector.py
- docs/agent-reports/gesture-ml-v0.3-agent-b.md

All 68 accepted A tracked files, including its package exports, dataset
models/storage/82-D schema, Vision Core, gesture engine, app, dependencies and
.gitignore, remained SHA256-identical to the pre-edit worktree snapshot.
The primary checkout remained on main at 77105c1ebdeb4f239f31c6ff8327c7d30e2addfd;
its 70 tracked/nonignored file hashes, original untracked paths, and status
were also preserved. No ignored model or participant data was accessed for
collection.

## Public API

In musicpower.gesture_ml.collector:

```python
@dataclass(frozen=True)
class CollectionBlock:
    label: GestureLabel
    condition: str
    target_count: int

@dataclass(frozen=True)
class CollectorConfig:
    stability: StabilityConfig = StabilityConfig()
    min_accept_interval_s: float = 0.8

def default_collection_plan() -> tuple[CollectionBlock, ...]: ...

class CollectorController:
    def __init__(
        self,
        plan: Sequence[CollectionBlock] | None = None,
        config: CollectorConfig = CollectorConfig(),
    ): ...
    def start_block(self) -> None: ...
    def update(
        self,
        camera: CameraFrame,
        hand_frame: HandFrame | None,
        features: HandFeatures | None,
    ) -> CollectionCapture | None: ...
```

Controller exposes read-only state, current_block, accepted_count, block_counts,
total_accepted, total_target and last_stability properties. CollectionCapture
contains the requested block, completion timestamp, one selected observation
and accepted StabilityMetrics. Its private observation contains sequence,
observation timestamp, full BGR snapshot, HandFrame and HandFeatures.

In musicpower.collect_dataset:

```python
def build_parser() -> argparse.ArgumentParser: ...
def main(argv: Sequence[str] | None = None) -> int: ...
```

## Collection protocol

The immutable default plan has exactly 23 blocks and 150 accepted samples:

| Gesture | Conditions in order | Target per condition | Total |
| --- | --- | --- | --- |
| OPEN_PALM | NEAR_FRONT, MID_FRONT, FAR_FRONT, MID_LEFT, MID_RIGHT | 6 | 30 |
| FIST | NEAR_FRONT, MID_FRONT, FAR_FRONT, MID_LEFT, MID_RIGHT | 6 | 30 |
| VICTORY | NEAR_FRONT, MID_FRONT, FAR_FRONT, MID_LEFT, MID_RIGHT | 6 | 30 |
| INDEX_UP | NEAR_FRONT, MID_FRONT, FAR_FRONT, MID_LEFT, MID_RIGHT | 6 | 30 |
| UNKNOWN | THREE_FINGERS, MIDDLE_ONLY, OTHER_UNSUPPORTED | 10 | 30 |

Block validation uses frozen Agent A enums/condition constants and rejects
incompatible conditions, noninteger/bool targets and targets below one.
CollectorConfig preserves accepted StabilityConfig defaults; cooldown must
be a finite real number >= 0.

ENTER starts each paused block; repeated ENTER while active is inert.
The first new observation after ENTER starts the first automatic window.
It can be a no-hand observation. Every new observation within that window
counts in total_observations; only valid current HandFeatures enter stability
geometry and medoid selection.

Each independent window completes when observation time minus its first
timestamp reaches the accepted 0.5 s default. It calls accepted
assess_stability(valid_features, total_observations, duration_s, config.stability).
Insufficient hand and unstable windows are rejected without saving/incrementing.
The next new observation starts a fresh window, without accepted cooldown.

Acceptance emits at most one CollectionCapture, increments the current block
once, clears that window, and starts cooldown from completion time T.
The next window cannot start before T + 0.8 by default. Cooldown also applies
when ENTER starts the next block early. No previous-window observation is
reused. Target completion advances and pauses; another ENTER is required.
The final target enters SESSION_COMPLETE without looping. Q/q/Esc exits;
Space has no collection action.

New sequence with equal timestamp is processed once and contributes zero
elapsed window/cooldown time. Replay/older sequence and no-new-frame polling
never contribute observations. New timestamps must be finite and
non-decreasing; timestamp/coherence validation precedes state mutation.
There is no wall clock, sleep, frame-based timing or artificial timestamp.

## Medoid and save coherence

The selector filters to valid observations, stacks normalized poses as
float64, computes their coordinate-wise median, then computes for each pose:

```text
sqrt(mean((pose - median_pose) ** 2)) over all 63 coordinates
```

argmin chooses the earliest valid observation on ties. The median is only
a selection reference. It never constructs aggregate HandFeatures or applies
window-majority handedness.

BGR is copied when an observation enters the controller, and accepted
dataclass constructors copy/revalidate HandFrame and HandFeatures arrays.
Later camera-buffer or caller-array mutation cannot rewrite window history.

A save passes the selected observation's entire BGR, HandFrame and
HandFeatures to accepted save_dataset_sample unchanged in value and handedness.
It uses the requested block label/condition and the window's completion
capture_timestamp_s. The selected feature_timestamp_s may be earlier.
Tests prove the selected image and numeric contracts differ from the completion
frame when the medoid is earlier, including a real synthetic JPG/NPZ/JSON
round trip through Agent A storage.

Features remain in the accepted normalized image-landmark feature space;
condition names are human protocol instructions, without metric distance or
angle claims.

## CLI and resource ownership

```powershell
python -m musicpower.collect_dataset --participant P01 --session S01 `
  --data-dir data/gesture_ml --model models/hand_landmarker.task --camera 0
```

participant/session are required frozen choices. Defaults are data/gesture_ml,
models/hand_landmarker.task and camera 0; there is no real-name argument.
Plan/config, regular .task model and data-directory creation/temporary-file
usability are validated before constructing a camera. Imports create no
camera, tracker or GUI resources.

Every new CameraFrame flows through accepted HandTracker, MotionEstimator and
extract_features. Hand loss or InvalidLandmarksError resets motion and becomes
a no-hand observation. Labels come exclusively from the requested protocol,
without rules/ML recognizer calls.

The OpenCV overlay shows participant/session, requested gesture/condition,
target, accepted/target, status, total progress, ENTER readiness and exit keys.
ExitStack owns accepted tracker.close()/camera.close(); destroyAllWindows()
runs on exit. Expected startup/save failures produce CLI errors; unrelated
processing exceptions propagate after resource cleanup.

Existing Pxx/Sxx records are appended to and never deleted. Each fresh run
starts block counts at zero; it does not resume-by-count from existing files.
A test seeds an actual synthetic dataset record and proves a new run saves
another record while preserving the original triplet byte-for-byte.

## TDD evidence

Every command used the existing interpreter
C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe from this
worktree. Its command-local PYTHONPATH was this worktree's src and restored
after each invocation. No dependency was added or installed.

For commands below, $py denotes that exact executable.

| Command | Actual result |
| --- | --- |
| `& $py -m pytest -q` before implementation | 1311 passed in 14.16s; exit 0 |
| `& $py -m pytest tests/test_gesture_ml_collector.py -q` initial RED | ModuleNotFoundError: No module named 'musicpower.gesture_ml.collector'; 1 collection error in 0.42s; exit 2 |
| Same collector command, plan/config GREEN | 26 passed in 0.19s; exit 0 |
| `& $py -m pytest tests/test_gesture_ml_collector.py -q -k medoid` medoid RED | CollectorController absent; AttributeError; 6 failed, 59 deselected in 0.27s; exit 1 |
| Same collector command, first controller run | 60 passed / 5 failed because a test reference omitted the required assess_stability config argument; test harness corrected, production unchanged |
| Same collector command, controller GREEN | 65 passed in 0.40s; exit 0 |
| `& $py -m pytest tests/test_gesture_ml_collector.py -q -k parser_required` CLI RED | ModuleNotFoundError: No module named 'musicpower.collect_dataset'; 1 failed, 87 deselected in 0.35s; exit 1 |
| Same collector command, final GREEN | 88 passed in 1.34s; exit 0 |

Coverage includes the exact plan/config, medoid formula and ties, no-hand
denominator, inclusive stability thresholds, unstable/insufficient rejection,
independent windows, cooldown boundary/duplicates, sequence replay, invalid
timestamp/coherence calls without state mutation, ENTER/target/final state,
save correspondence, parser/pre-camera errors, import resource isolation,
runtime no-hand/invalid landmarks, exits/exceptions, and append without resume.
All observations/images are synthetic and all runtime external resources are
fakes. No physical camera, real model, network dataset or participant data
was used in tests.

## Final verification

```powershell
$py = 'C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe'
$env:PYTHONPATH = 'C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-b\src'

& $py -m pytest tests/test_gesture_ml_models.py tests/test_gesture_ml_features.py tests/test_gesture_ml_dataset.py tests/test_gesture_ml_collector.py -q
# 373 passed in 2.38s; exit 0

& $py -m pytest tests/test_models.py tests/test_features.py tests/test_motion.py tests/test_stability.py tests/test_capture.py tests/test_storage.py tests/test_tracker.py tests/test_pipeline.py tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py tests/test_gesture_evaluation.py tests/test_gesture_pipeline.py -q
# 1025 passed in 8.41s; exit 0

& $py -m pytest -q
# 1399 passed in 10.34s; exit 0

& $py -m pip check
# No broken requirements found.; exit 0

& $py -m compileall src tests
# PASS; exit 0

& $py -c "import musicpower; import musicpower.collect_dataset; from musicpower.gesture_ml.collector import default_collection_plan; print('Agent B collector imports OK', sum(b.target_count for b in default_collection_plan())); print(musicpower.__file__); print(musicpower.collect_dataset.__file__)"
# Agent B collector imports OK 150; exit 0
# Both printed module paths are inside gesture-ml-b/src.
```

git diff --check and git diff --cached --check passed before the source commit.

## Contract audit

PASS A–V.

| Item | Evidence / contract |
| --- | --- |
| A | Agent A schema, storage, 82-D features and exports unchanged; protected hashes and A tests pass |
| B | Exact ordered 23-block tuple pinned |
| C | Exact total 150 pinned |
| D | Five known conditions from frozen constants, each target 6 |
| E | Three UNKNOWN prompts from frozen constants, each target 10 |
| F | Requested block supplies labels; runtime recognizer guards exercised |
| G | Controller and runtime process each new sequence once |
| H | No-hand observations count in stability denominator, including at window start |
| I | Existing assess_stability/config used; inclusive equality and rejection tests |
| J | Float64 median-pose RMS over all 63 coordinates matches pinned CR-001 reference |
| K | Earliest valid medoid tie, with no handedness majority override |
| L | Medoid full BGR, HandFrame and HandFeatures saved together; spy and real round-trip tests |
| M | Default 0.8 s cooldown, inclusive deadline and cross-block gate |
| N | Equal timestamps valid, zero elapsed time and no fabricated time |
| O | Replay/older sequences and idle polling ignored |
| P | Only accepted counts increment; targets pause; no count exceeds target |
| Q | ENTER required per block; repeated active ENTER inert; final session terminal |
| R | Q/q/Esc plus processing/save exceptions close camera/tracker and GUI |
| S | CR-002 stabilizer and its duplicate-time pipeline regressions unchanged and green |
| T | CR-003 two-phase camera shutdown source/tests unchanged and green; collector calls accepted close |
| U | All Vision Core files unchanged |
| V | No sklearn/joblib/training/model/backend/importer/music implementation or dependency change |

The regression suite includes existing duplicate-timestamp gesture pipeline
tests and CR-003 normal graceful close, forced unblock and stubborn-worker
shutdown tests. Passing fake-backed checks is not a hardware reopen claim.

## Independent source review

A fresh-context Agent E performed a read-only review of the frozen staged
three-file patch against accepted A, and reran the 88 collector tests.
Result: PASS / ready for source commit; no Critical, Important or Minor findings.
Index boundary, HEAD, unstaged diff and diff check remained unchanged.

Review boundaries/rulings:

- Hardware/webcam/inference, actual frame rate, live overlay usability and
  immediate reopen remain later manual checks; camera-free work cannot prove them.
- Real participant collection and downstream ML quality remain outside Agent B scope.
- Report/package were intentionally pending at review; the executor supplies
  them after the source commit and verifies their integrity separately.

No unresolved contract deviation or deferred minor.

## Review package

The untracked ZIP, manifest and diff use the exact review allowlist: six
Gesture ML/CLI sources, six read-only Vision sources, four Gesture ML tests,
both authoritative documents, Agent A/B reports and the accepted-A-to-final-B
diff. No data directory, participant JPG/NPZ, model .task/.joblib, venv/cache or
previous archive is included. The manifest hashes each source entry; ZIP
SHA256 is reported separately in the final handoff.

Required integrity checks: exact allowlist, 21 entries, no duplicate names,
no absolute/drive/traversal paths, CRC success, and archived SHA256 equal to
current source bytes. Coordination artifacts remain untracked/ignored and
are excluded from both commits.

## Hardware / environment status

Real webcam/model inference and participant collection: NOT RUN, outside task.
Clean-install verification: NOT RUN; only the requested existing environment
was checked. No downstream training, model artifact or accuracy claim.

## Concerns

None in the implemented Agent B scope. Manual collector/hardware acceptance,
real local data and whole-stack/clean-environment acceptance remain subsequent
v0.3 gates; this branch does not claim those gates passed.
