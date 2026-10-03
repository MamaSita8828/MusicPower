# Gesture ML v0.3 — Agent A Report

## Status

DONE.

Initial execution stopped on a prompt/document handedness conflict.
Coordinator ruling confirmed frozen contract `str | None`; implementation
resumed without changing the design.

CR-A01: None and every Python str (including empty strings, whitespace and
non-English strings) are valid and preserved verbatim. Non-str/non-None values
raise ValueError. Save rejects differing HandFrame/HandFeatures handedness.

## Baseline

77105c1ebdeb4f239f31c6ff8327c7d30e2addfd

Initial `git fetch origin --prune` succeeded. Local main and origin/main matched
this baseline before worktree creation and on resume. The existing Agent A
worktree was reused on resume; HEAD was still the baseline, with only the owned
untracked blocker report. Design, Implementation Plan and roadmap were read
fully before changes; no frozen document was modified.

Origin: https://github.com/MamaSita8828/MusicPower.git

## Branch

agent-a/gesture-ml-data-v0.3

Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-a`.

The primary checkout and other agent worktrees were not edited.

## Source commit

e89b826fc65b90fda830f81e29abcc1bf4d9b7ed

Message: `feat: add Gesture ML dataset core`.

Implementation, tests and .gitignore only; this report is a separate commit.
Review diff, ZIP and SHA256 manifest are generated after the report commit and
remain untracked (ZIP is covered by the existing ignore rule).

## Dataset contract

- Dataset schema version 1; feature schema version 1; feature dimension 82.
- Participants: P01, P02, P03. Sessions: S01, S02.
- Known label order: OPEN_PALM, FIST, VICTORY, INDEX_UP.
- Dataset labels add UNKNOWN at the end; no training/classifier is implemented.
- Known conditions: NEAR_FRONT, MID_FRONT, FAR_FRONT, MID_LEFT, MID_RIGHT.
- UNKNOWN conditions: THREE_FINGERS, MIDDLE_ONLY, OTHER_UNSUPPORTED.
- Frozen metadata has exactly the 18 task fields. Types, finite timestamps,
  metric ranges, consent True, label/condition compatibility, generated identity
  and direct sibling basenames are validated with ValueError on invalid values.
- `GestureMlSample(metadata, hand_frame, features, image_path)` retains the
  accepted HandFrame and HandFeatures contracts. Ordinary loading does not decode
  JPG, infer handedness or recompute features.

Public exports: DATASET_SCHEMA_VERSION, FEATURE_SCHEMA_VERSION, FEATURE_DIM,
PARTICIPANT_IDS, SESSION_IDS, KNOWN_LABELS, DATASET_LABELS, KNOWN_CONDITIONS,
UNKNOWN_CONDITIONS, GestureMlMetadata, GestureMlSample, extract_ml_vector,
save_dataset_sample, load_dataset_sample, discover_dataset.

## Feature contract

`extract_ml_vector(features)` returns an owning finite float32 array of shape
(82,), in exactly this order:

- 0–62: normalized_landmarks flattened row-major.
- 63–72: joint_angles_rad.
- 73–81: finger_distances.

No scaler/normalization or feature recomputation. Bone vectors, palm data,
global wrist, velocity, acceleration, timestamp and handedness are excluded.
Tests pin all positions, deterministic output, copy ownership, input
preservation and invariance to changes in the excluded fields.

## Storage

Layout: `root/Pxx/Sxx/sample-<uuidhex>.jpg/.npz/.json`.

Full supplied uint8 BGR (H,W,3), with positive dimensions, is copied and JPG
encoded without cropping. Required NPZ arrays are raw_landmarks,
normalized_landmarks, bone_vectors, joint_angles_rad, finger_distances,
palm_center, palm_normal, wrist_position and wrist_velocity. wrist_acceleration
exists exactly when metadata.wrist_acceleration_present is True.

Accepted constructors copy/revalidate numeric snapshots before writing and
after loading. HandFrame and HandFeatures must agree in timestamp_s,
handedness, normalized_landmarks and wrist_position: schema 1 stores one shared
value for each, so mismatches are rejected instead of losing one input during
round-trip. capture_timestamp_s remains independent of feature_timestamp_s.

Publication:

1. Write/flush/fsync/close direct-sibling JPG temp.
2. Write/flush/fsync/close direct-sibling compressed NPZ temp.
3. Write/flush/fsync/close deterministic UTF-8 JSON temp.
4. Publish JPG, then NPZ, then JSON last.

All target final paths are checked, including orphan files. UUID collision
selects another basename. Publication checks the target again before rename;
existing files are preserved. No os.link/hard-link requirement or v0.1 storage
reuse. On failure, cleanup removes only this attempt's temporary/published
paths, best effort; cleanup errors do not mask the original error.

This is a single-writer format. There is no cross-process/multi-writer
exclusion guarantee for the check/rename sequence.

Load checks regular files, direct sibling resolution, exact metadata/NPZ keys,
NPZ format, numeric types, acceleration flag and accepted dataclass validation.
NPZ is opened only with allow_pickle=False. Symlink files/outside-parent sibling
resolution are rejected. Images are returned as paths rather than decoded.

Discovery only lists regular direct `root/Pxx/Sxx/*.json` files for frozen IDs,
sorted by relative path. Explicit filters must be frozen-ID subsets. Orphan
JPG/NPZ, nested JSON and unrelated files are ignored. Missing/non-directory root
errors include the path.

Privacy: no real-name/email/phone/consent-text fields. Saved labels are not in
filenames. Added `data/gesture_ml/` and `models/*.joblib` while preserving all
previous .gitignore entries. `git check-ignore -v --no-index` confirmed both rules.
No real participant data or model files were created.

## Tests

Interpreter for every command:
`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`.

Python 3.11.16; base prefix:
`C:\Users\isari\Cursor\MusicPower\.venv\base-runtime\python`.
Observed NumPy 2.4.6, pytest 9.1.1, MediaPipe 0.10.35 and
opencv-contrib-python 4.14.0.94. No dependency installation/removal or
pyproject.toml change.

All tests ran in the isolated worktree with process-local PYTHONPATH set to
`C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-a\src`.
For readable commands below, `$py` denotes the exact executable above.

Observed TDD evidence (commands are `& $py ...`):

| Command | Actual result |
| --- | --- |
| `-m pytest -q` before implementation | 1026 passed in 13.04s; exit 0 |
| `-m pytest tests/test_gesture_ml_models.py -q` RED | Missing musicpower.gesture_ml; 1 collection error in 0.44s; exit 1 |
| Same models command GREEN | 160 passed, 2 pytest parametrization warnings in 0.24s; exit 0 |
| `-m pytest tests/test_gesture_ml_features.py -q` RED | Missing musicpower.gesture_ml.features; 1 collection error in 0.19s; exit 1 |
| `-m pytest tests/test_gesture_ml_models.py tests/test_gesture_ml_features.py -q` GREEN | 175 passed in 0.26s; exit 0 |
| `-m pytest tests/test_gesture_ml_dataset.py -q` RED | Missing dataset module; 1 collection error in 0.64s; exit 1 |
| Same dataset command GREEN | 108 passed in 2.16s; exit 0 |
| `-m pytest tests/test_gesture_ml_models.py tests/test_gesture_ml_features.py tests/test_gesture_ml_dataset.py -q` intermediate | 283 passed in 1.65s; exit 0 |
| `-m pytest tests/test_gesture_ml_dataset.py -q -k numeric_sibling_must_be_an_npz_archive` RED | NPY disguised as NPZ raised TypeError instead of ValueError; 1 failed, 1 passed, 108 deselected in 0.34s; exit 1 |
| Same NPZ-format command GREEN | 2 passed, 108 deselected in 0.24s; exit 0 |

The initial pytest iterator warnings were resolved by using concrete tuples in
parametrization; no skips/xfails or warning filters were introduced.

Final verification:

```powershell
$env:PYTHONPATH = 'C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-a\src'
$py = 'C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe'

& $py -m pytest tests/test_gesture_ml_models.py tests/test_gesture_ml_features.py tests/test_gesture_ml_dataset.py -q
# 285 passed in 1.47s; exit 0

& $py -m pytest tests/test_models.py tests/test_features.py tests/test_storage.py tests/test_tracker.py tests/test_pipeline.py tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py tests/test_gesture_evaluation.py tests/test_gesture_pipeline.py -q
# 859 passed in 10.99s; exit 0

& $py -m pytest -q
# 1311 passed in 9.87s; exit 0

& $py -m pip check
# No broken requirements found.; exit 0

& $py -m compileall src tests
# PASS; exit 0

& $py -c "import musicpower; import musicpower.gesture_ml; from musicpower.gesture_ml import FEATURE_DIM, extract_ml_vector, save_dataset_sample, load_dataset_sample; print('Agent A v0.3 imports OK', FEATURE_DIM); print(musicpower.__file__); print(musicpower.gesture_ml.__file__)"
# Agent A v0.3 imports OK 82; exit 0
# Both module paths resolve inside the isolated worktree/src.
```

Dataset tests use synthetic observations/images in pytest temporary directories,
actual JPG/NPZ/JSON I/O and deterministic UUID/failure injection. CR-A01 tests
cover None, Left, Right, empty/non-normalized strings, invalid types, exact
round-trips and handedness mismatches (including None vs Right and Left vs Right).
Existing accepted test files were run without editing or weakening them.

These results validate deterministic contracts/storage/regressions. Camera,
real MediaPipe inference, training/accuracy and clean-install verification were
not performed or claimed.

## Files changed

Exactly nine tracked paths across source and report commits:

- .gitignore
- src/musicpower/gesture_ml/__init__.py
- src/musicpower/gesture_ml/models.py
- src/musicpower/gesture_ml/features.py
- src/musicpower/gesture_ml/dataset.py
- tests/test_gesture_ml_models.py
- tests/test_gesture_ml_features.py
- tests/test_gesture_ml_dataset.py
- docs/agent-reports/gesture-ml-v0.3-agent-a.md

The 59 other baseline tracked files were SHA256-identical to the pre-edit
worktree snapshot. All old .gitignore lines were preserved in order; the diff
only adds the two requested patterns and their comment. `git diff --check` and
`git diff --cached --check` passed before the source commit.

## Contract audit

PASS A–X.

| Item | Verified contract |
| --- | --- |
| A | DATASET_SCHEMA_VERSION = 1 |
| B | FEATURE_SCHEMA_VERSION = 1 |
| C | FEATURE_DIM = 82 |
| D | P01/P02/P03 only |
| E | S01/S02 only |
| F | OPEN_PALM, FIST, VICTORY, INDEX_UP order |
| G | UNKNOWN is a dataset label; no trained-class logic |
| H | Exact known/UNKNOWN condition blocks and compatibility |
| I | No real-name fields or generated path components |
| J | consent_confirmed accepts only boolean True |
| K | Row-major landmarks, then angles, then distances |
| L | Global/motion/palm/bone fields absent from ML vector |
| M | Frozen participant/session save layout |
| N | Shared UUID basename for JPG/NPZ/JSON |
| O | JSON last, as the discovery marker |
| P | No hard-link filesystem dependency |
| Q | Existing final paths preserved; forced UUID collisions tested |
| R | allow_pickle=False only |
| S | No load-time feature recomputation |
| T | Direct planned-layout discovery with lexical ordering |
| U | data/gesture_ml/ ignored |
| V | models/*.joblib ignored |
| W | Accepted v0.1/v0.2 sources and tests unchanged |
| X | No sklearn/joblib dependency, training or runtime integration |

Handedness audit: PASS — str | None, preserved verbatim; mismatches rejected.
Initial contract blocker: RESOLVED by CR-A01; frozen documents unchanged.

## Concerns

No unresolved implementation or contract blocker.

The documented single-writer limitation is intentional for coursework v0.3.
JPG is lossy; tests check decoded dimensions/content sanity rather than byte
identity. Actual participant collection, hardware/inference acceptance, training
and clean-install integration remain outside this task.

No Agent B/C or other agent was launched. No collector, P01 data collection,
ML training, main integration, merge, force or rebase was performed.
