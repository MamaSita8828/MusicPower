# Agent D — Storage Task 4 Report

Date: 2026-10-02 (Asia/Bishkek)

## Status

RESULT: DONE_WITH_CONCERNS
DECISION: READY_FOR_INTEGRATION

Task 4 is implemented, tested, independently reviewed and published on its stacked branch. There are no open correctness or acceptance blockers. The portability condition is that the target local filesystem must support hard links; the current Windows C: volume is NTFS and real atomic publication tests pass.

Only storage, its tests and this report are changed. No integration/merge or Agent I task was started. No camera, tracking, geometry, motion, stability, capture, UI, CLI, ML, audio/MIDI, DB or cloud implementation was added.

## Parent

d46eecc1e670ccf8bed6d9dd937faa14496239d6

Accepted parent branch: `agent-c/motion-stability-capture`.

Initial `git fetch origin` succeeded. Both local and remote parent refs, and the initial checkout HEAD, exactly matched the accepted SHA. The remote parent was checked again after the source commit and immediately before its push; it still matched.

The design, implementation plan, models, stability and capture contracts were read without modification. CR-001 is the representative/timestamp authority.

## Branch

`agent-d/sample-storage`

Created directly from the accepted parent using the requested detach then new-branch sequence. HEAD was verified before mutation.

Root: `C:\Users\isari\Cursor\MusicPower`
Remote: `https://github.com/MamaSita8828/MusicPower.git`

## Changed paths

- `src/musicpower/vision/storage.py` — source commit only.
- `tests/test_storage.py` — source commit only.
- `docs/agent-reports/agent-d-storage-task4.md` — separate report commit.

UNEXPECTED_CHANGED_PATHS: none.
DB/Prisma/ES/Redis mutations: none.
Shared contract changes: none.
Source publication checkpoint staged/unmerged paths: 0/0.

Six preexisting unrelated untracked files were retained. Their SHA256 values were captured before branching and verified unchanged after implementation/review:

| Path | SHA256 |
| --- | --- |
| `docs/agent-reports/agent-b-task2-diff.txt` | `9271D2DFF3E65FA8E98F4C25A415B6005ABE665D9F10488B35ECAC32D35D4FCD` |
| `docs/agent-reports/agent-b-task2-review.sha256.txt` | `34B2FC73687A08E038D450110BA001E080D5AEA56C3D60C8353396E0C2D6FC03` |
| `docs/agent-reports/agent-c-task3-diff.txt` | `63BA8E4B91A0733B120E0C914D0D81FFD05A6A57DE3D7FA97EE997E1A3C10A7B` |
| `docs/agent-reports/agent-c-task3-review.sha256.txt` | `123A779843BED08D19261EA2227CD7824ED931561018EF21A37147D41C99B8B0` |
| `docs/Коадаптивная_музыкальная_система_описание.docx` | `E4545FFD2C0F500A2D7843C9EDCFFEA0A78E614EB17AA3E78FFFC58C80CE67BD` |
| `docs/Методология_эксперимента_шаблон.docx` | `1E9A39A9E0AF31B42B00F79818D1B60AEEF85793AA16DC8EE952265D5235C78B` |

Tests/compileall use ordinary ignored Python/pytest caches and owned temporary test files. No stored real samples were written to the repository.

## Public API

```python
@dataclass(frozen=True)
class SavedSample:
    metadata_path: Path
    numeric_path: Path

def save_sample(sample: CapturedSample, root: Path) -> SavedSample: ...
def load_sample(metadata_path: Path) -> CapturedSample: ...
```

Implementation dependencies are Python stdlib and NumPy only. Errors use clear ValueError, FileNotFoundError and OSError subclasses.

## JSON schema

Exactly these 13 top-level keys are saved:

| Key | Meaning / validation |
| --- | --- |
| `schema_version` | CapturedSample version; only the string `"0.1"` is supported. |
| `label` | CapturedSample.label verbatim, including Unicode and surrounding whitespace; must be a string. |
| `capture_timestamp_s` | CapturedSample.capture_timestamp_s: capture-window completion time; finite number, never a bool/string. |
| `feature_timestamp_s` | HandFeatures.timestamp_s: selected real pose-medoid observation time; independently preserved finite number. |
| `handedness` | CapturedSample.handedness: string or null, used in both reconstructed handedness fields. |
| `numeric_file` | Matching NPZ basename only: `sample-<32 lowercase hex chars>.npz`. |
| `wrist_acceleration_present` | Strict boolean indicating whether the optional NPZ array exists. |
| `frame_count` | StabilityMetrics.frame_count; integer >= 0, bool explicitly rejected. |
| `valid_fraction` | StabilityMetrics.valid_fraction; finite number in [0, 1]. |
| `duration_s` | StabilityMetrics.duration_s; finite number >= 0. |
| `wrist_radius` | StabilityMetrics.wrist_radius; finite number >= 0. |
| `pose_rms` | StabilityMetrics.pose_rms; finite number >= 0. |
| `is_stable` | StabilityMetrics.is_stable; strict boolean. |

JSON is UTF-8 with `ensure_ascii=False`, `allow_nan=False`, indentation and a trailing newline. Numeric NumPy scalars are converted to ordinary Python int/float/bool. Scalar metadata is type/range/finite-validated before filesystem mutation. Arrays are never encoded as JSON lists.

Loading rejects malformed/non-object/non-UTF-8 JSON, missing required metadata, unknown schema versions and wrong field types/ranges. String numbers are not coerced; unsupported versions are not migrated.

## NPZ schema

| Required array | Shape |
| --- | --- |
| `normalized_landmarks` | (21, 3) |
| `bone_vectors` | (21, 3) |
| `joint_angles_rad` | (10,) |
| `finger_distances` | (9,) |
| `palm_center` | (3,) |
| `palm_normal` | (3,) |
| `wrist_position` | (3,) |
| `wrist_velocity` | (3,) |

Conditional array: `wrist_acceleration`, shape (3,).

- None acceleration: metadata false, acceleration array omitted, loaded value None.
- Present acceleration: metadata true, acceleration array required and preserved.

Accepted float32 arrays are snapshotted using the existing HandFeatures constructor and written with `np.savez_compressed`. No features are recomputed, renormalized or rounded. Tests check float32 dtype and exact bytes, including signed zero.

The loader enforces the exact key set, rejecting missing/extra/duplicate keys and acceleration mismatches. All loading uses `np.load(..., allow_pickle=False)`; object arrays/pickle requirements are rejected. HandFeatures remains the final shape, conversion, finite-value and safe 0->9-scale validator.

## Path safety

Generated final names are `sample-<uuid.uuid4().hex>.json` and `sample-<uuid.uuid4().hex>.npz`, both directly under the supplied root. Labels, handedness and user text never enter filenames or directory names. No per-label directories are created.

The root accepts Path-compatible values, creates missing parents and rejects an existing non-directory without deleting it.

Untrusted JSON `numeric_file` must fullmatch `sample-[0-9a-f]{32}\.npz`. Traversal, absolute POSIX/Windows, UNC, nested, URI, uppercase/wrong-length and alternate-stream names are rejected without sanitization. NPZ symlinks are rejected; its resolved path must remain a direct sibling of the resolved metadata JSON. Missing NPZ raises FileNotFoundError and triggers no directory search.

## Atomic write order

1. Create a unique same-root numeric temporary file.
2. Write the complete compressed NPZ; flush, fsync and close it.
3. Check both final paths are absent and atomically publish NPZ with `os.link(temp, final)`.
4. Create a unique same-root JSON temporary file.
5. Write validated UTF-8 metadata; flush, fsync and close it.
6. Atomically publish JSON with `os.link(temp, final)` LAST.
7. Remove owned temporary names.

JSON is the complete-record commit marker. The task permits equivalent same-filesystem atomic publication in place of os.replace. Hard-link publication was deliberately chosen because it atomically refuses an existing target, including a collision arriving after the absence check. Both selection-time and publication-time collisions retry another UUID without overwrite.

## Failure cleanup

A finally block attempts to remove this invocation's temporary files after success, failure or collision retry. If NPZ was published but JSON was not, it first attempts orphan cleanup. Numeric ownership is checked with `samefile` against the still-owned temporary inode, so another writer's replacement is preserved.

Cleanup catches OSError without masking the original write/publication exception. Preexisting and unrelated files are never deleted. Where permissions prevent cleanup, the original exception remains visible. A process/OS crash may leave an orphan NPZ, as allowed by the task; the normal publication sequence never commits JSON before a complete NPZ.

## Round-trip behavior

- Labels retain exact text, including Unicode and path-looking text.
- Capture completion timestamp and selected source feature timestamp are preserved separately (the fixture uses 40.5 and 40.125).
- Resolved window handedness is used unchanged in CapturedSample and HandFeatures.
- All six StabilityMetrics fields are reconstructed directly from JSON, without representative-frame recomputation.
- Every accepted float32 feature array round-trips byte-exactly.
- Loaded arrays do not share memory with originals; mutating a loaded array changes neither the source arrays nor stored/reloaded values.
- Optional acceleration preserves None/present semantics.
- CR-001 real representative features are retained without recomputing capture, geometry or stability.

## TDD

All required A-J tests were written before storage.py existed.

Genuine RED:

```text
.\.venv\Scripts\python.exe -m pytest tests/test_storage.py -q
exit 1
ImportError: cannot import name 'storage' from 'musicpower.vision'
1 error in 1.58s
```

The failure was an expected collection/import error caused by the absent storage API.

GREEN after implementation:

```text
.\.venv\Scripts\python.exe -m pytest tests/test_storage.py -q
146 passed in 2.08s
exit 0
```

Required test coverage:

| Group | Task checks | Coverage |
| --- | --- | --- |
| A | 1-11 | Frozen SavedSample, two direct files, generated names, exact schema/Unicode, handedness, separate timestamps, stability. |
| B | 12-21 | All arrays including acceleration, exact float32 bytes and no aliases. |
| C | 22-25 | None/present acceleration, metadata and exact archive key sets. |
| D | 26-34 | Hostile labels and traversal/absolute/nested/wrong-pattern numeric filenames. |
| E | 35-45 | Version, malformed/missing metadata, missing NPZ/arrays, extras/mismatches, bad shape/nonfinite/degenerate arrays. |
| F | 46-57 | Strict scalar types, finite timestamps, bool-as-int rejection, ranges and handedness. |
| G | 58-63 | Real publication order, file fsync, partial write/publication faults, owned cleanup and unrelated-file preservation. |
| H | 64-67 | Deterministic JSON/NPZ/both collisions, second UUID and late publication races. |
| I | 68-71 | Missing/nested/Path-compatible roots, file rejection and root confinement. |
| J | 72 | Actual NumPy load call uses allow_pickle=False while real loading/validation continues. |

Additional tests cover non-UTF-8 JSON, non-object JSON, object arrays, wrong NPY-versus-NPZ format, required fields/arrays individually, zero metrics/false stability, NumPy metadata scalars, save-time nonfinite scalar rejection and original-exception preservation when cleanup fails.

No camera, MediaPipe or network is needed by these tests.

## Full suite

```text
.\.venv\Scripts\python.exe -m pytest -q
539 passed in 6.45s
exit 0
```

Accepted parent reported 393 tests; the current run includes those plus 146 storage tests. No failures or skips were reported.

## Static checks

- `.\.venv\Scripts\python.exe -m compileall src tests`: exit 0.
- Requested public API import command: exit 0, printed `storage import OK`.
- `git diff --cached --check` before the source commit: exit 0.
- Committed parent-to-source `git diff ... --check`: exit 0.
- Self-review inspected full no-index additions before staging and the committed scope afterward. The requested parent...HEAD diff was empty before the first source commit because the files were new/untracked; the actual additions were reviewed using `git diff --no-index -- NUL <path>`.
- Git's ordinary LF-to-CRLF advisory was observed; no whitespace errors were reported.
- TypeScript / ESLint: not applicable to this Python-only task.

Independent Agent E acceptance:

RESULT: PASS
DECISION: READY_FOR_SOURCE_PUBLICATION

- Fresh storage run: 146 passed in 2.20s.
- Fresh full run: 539 passed in 3.67s.
- Five independent real-file probes passed: unsupported numeric hard-link publication; unsupported JSON publication/orphan cleanup; JSON fsync failure; preservation of a concurrent numeric-path replacement; duplicate NPZ-member rejection.
- No Critical/Important finding. Frozen source/test hashes matched before and after review.
- Declined review areas were the explicitly excluded camera/MediaPipe/browser/ML/audio/UI/DB/global acceptance tasks; these remain outside Task 4.

Frozen reviewed file SHA256:

- `src/musicpower/vision/storage.py`: `9B0832BE876CB2407D5F4C233042B6015A68349AF2B8915E944E7802D6A9EFC4`.
- `tests/test_storage.py`: `802982897B110BD69C50151B373290D40BD17A7E1B24F8D5E64453C349B37D4B`.

## Git

Source commit: `ed8d9ee4f7ba95f880d0c9bc2ec6731a6cd593a0`
Source commit message: `feat(vision): add safe sample storage`.

Source commit contains exactly storage.py and test_storage.py. Its first parent is the accepted C HEAD.

Normal `git push -u origin agent-d/sample-storage` succeeded without force.

Remote branch SHA verified by `git ls-remote origin refs/heads/agent-d/sample-storage` at the source-publication checkpoint: `ed8d9ee4f7ba95f880d0c9bc2ec6731a6cd593a0`.

This report is committed separately with `docs: record storage task`. Immediately before the report push, the remote task branch must still equal SOURCE_SHA; only a normal fast-forward push is authorized. The report commit becomes the final remote branch tip; its SHA is provided in the final handoff rather than self-embedded in this file.

No merge, rebase, reset, amend, cherry-pick, PR or Agent I invocation was performed.

## Concerns

- Portability condition: atomic no-clobber publication requires hard-link support. Current C: is verified NTFS and real Windows publication succeeds. On unsupported filesystems an OSError is preserved and cleanup prevents an incomplete committed record.
- No open correctness blockers. Crash-orphan NPZ behavior is the explicitly accepted v0.1 boundary.
