# Gesture ML v0.3 — Agent D Report

Date: 2026-10-03

## Status

DONE for offline comparison implementation, deterministic verification and
review packaging. Actual private participant S02 scores were not measured;
the comparison tests use synthetic records and trusted temporary artifacts.
This report does not assert whole-v0.3 or hardware acceptance.

## Authority and preflight

- V0.3 baseline: `77105c1ebdeb4f239f31c6ff8327c7d30e2addfd`.
- Accepted A: `214bee39a71cc6cee43127321e91852480a8e5ef`.
- Exact accepted C parent: `44af21e331633ee9a00ac9544a70edf9dec1c039`.
- Branch: `agent-d/gesture-ml-comparison-v0.3`.
- Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-d`.
- Remote: `https://github.com/MamaSita8828/MusicPower.git`.

Both frozen v0.3 documents were read fully. `git fetch origin --prune`
succeeded; remote C matched the accepted SHA, and accepted A was an ancestor
of C. The isolated worktree was created directly from that C commit.
The task, frozen documents and accepted API contracts agreed.

Commands use `C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`
with command-local `PYTHONPATH` pointing to this worktree's `src`.
Import origins were checked. No dependency installation or change occurred.

## Git and exact changes

Source commit: `fd3d1e427994e43e10a2644cf366f63855ead455`.

Source message: `feat: add Rules-vs-ML gesture comparison`.

Source commit adds exactly:

- `src/musicpower/gesture_ml/comparison.py`
- `src/musicpower/compare_gesture_recognizers.py`
- `tests/test_gesture_ml_comparison.py`

The separate `docs: report Gesture ML v0.3 Agent D` commit adds only this report.
Its eventual SHA and the verified remote SHA are provided in the final handoff
and the review diff's full-SHA Git log; a report cannot include its own eventual
commit SHA without changing that SHA.

`gesture_ml/__init__.py` did not need changes: contracts are imported directly
from `musicpower.gesture_ml.comparison`. Agent A/C implementation and tests,
Vision Core, Gesture Engine, runtime, debug UI, dependencies, ignore rules,
and authoritative documents remain unchanged from accepted C.

The primary checkout remains on main at the v0.3 baseline with its ten
pre-existing untracked evidence/document files. No merge, rebase, force push,
main publication or Agent I action is part of this task.

## Public API and data selection

`comparison.py` exposes `LABELS`, frozen `RecognizerMetrics`, frozen
`GestureRecognizerComparison`, `compare_s02(data_dir, artifact)`, and
`compare_samples(samples, artifact)`.

`compare_s02` calls accepted `discover_dataset(data_dir, sessions=("S02",))`.
Its default participant selection is P01/P02/P03. Every discovered record is
loaded by accepted `load_dataset_sample`; loaded metadata must also say S02.
A misplaced S01 record fails with its metadata path. The explicit sample API
rejects every non-S02 sample before either backend predicts, without silently
filtering it. Empty S02 raises an actionable ValueError naming the dataset root
and asking for final S02 collection. Corrupt S01 files do not enter discovery.

For each sample, both accepted `recognize_gesture(features)` and
`recognize_gesture_ml(features, artifact)` receive the same `sample.features`
object. Ground truth comes exclusively from `sample.metadata.label`.
No image decode, camera, inference, geometry recomputation or data rewrite occurs.

The library calls accepted `validate_artifact` before predictions. The CLI
calls accepted `load_artifact`. Model weights, scaler and threshold are neither
fitted nor changed. Accepted ML vector extraction/threshold decisions remain
inside the unchanged Agent C backend.

## Metrics contract

Exact order and evaluation IDs:

`OPEN_PALM=0 FIST=1 VICTORY=2 INDEX_UP=3 UNKNOWN=4`.

Each backend reports total, correct, accuracy, macro_f1, per_class_total,
per_class_correct, per_class_accuracy, unknown_accuracy and confusion_matrix.

- Both confusion matrices use explicit `labels=[0, 1, 2, 3, 4]`, shape `(5, 5)`;
  rows are ground truth and columns are predictions.
- Accuracy is correct / total.
- Macro F1 uses `f1_score(..., labels=[0, 1, 2, 3, 4], average="macro",
  zero_division=0)`, including absent classes.
- Per-class accuracy is diagonal count / row total, or 0.0 for an absent class.
- UNKNOWN accuracy is the ground-truth UNKNOWN per-class accuracy, or 0.0 when absent.
- Returned mappings use MappingProxyType; matrices have immutable bytes backing.
  Rules and ML matrices do not share memory.
- The comparison contains only `rules` and `ml` metrics; it selects no method.

The hand-derived seven-record test verifies Rules correct=4, accuracy=4/7,
macro F1=8/15 and UNKNOWN accuracy=1/2; ML correct=6, accuracy=6/7,
macro F1=11/15 and UNKNOWN accuracy=1. These are synthetic test expectations.

## CLI and error handling

`build_parser()` and `main(argv=None) -> int` are public. Defaults:

```text
--data-dir data/gesture_ml
--session S02
--gesture-model models/gesture_mlp.joblib
```

Session choices contain only S02. The help retains the trusted local .joblib
boundary and explains pickle deserialization and unsafe untrusted artifacts.
Import and `--help` perform no data/model load, camera operation or fitting.

Success prints Method / Accuracy / Macro-F1 / UNKNOWN accuracy, numerical Rules
and ML rows to four decimals, the exact labels, and five integer rows for each
named matrix. The output makes no recommendation.

Expected input/model errors produce nonzero status, clear stderr and no
traceback or partial success table. At the accepted dataset loader boundary,
ordinary decoder failures are wrapped as ValueError with the metadata path,
decoder message and `from cause`. BaseException cancellation propagates.
This covers JSON, missing arrays/files, malformed archives and damaged compressed
NPZ payloads without changing the accepted loader.

## TDD evidence

Initial tests were written before either production module existed.

```text
python -m pytest tests/test_gesture_ml_comparison.py -q
RED: exit 1; 1 error during collection in 2.73s.
ImportError: cannot import name 'compare_gesture_recognizers' from 'musicpower'.
Initial GREEN: 41 passed in 6.17s.
```

Self-review identified an uncovered decoder error: a damaged DEFLATE block
raises `zlib.error: Error -3 while decompressing data: invalid block type`.
Two real on-disk library/CLI regressions were added before the correction.

```text
python -m pytest tests/test_gesture_ml_comparison.py -q -k "compressed_payload or corrupt_npz_payload"
Regression RED: 2 failed, 41 deselected in 1.66s.
python -m pytest tests/test_gesture_ml_comparison.py -q
Final GREEN: 43 passed in 5.68s.
```

Tests cover real temporary accepted JPG/NPZ/JSON triplets, all participants,
S02 selection and explicit S01 rejection, loader path/cause context, same-object
features, exact synthetic metrics, absent classes, immutable reports, both
numerical method-order cases, validated artifacts, CLI defaults/help/errors,
inert imports, and unchanged data/features/scaler/weights/threshold. Accepted
artifact test fixtures provide synthetic fitted models; comparison production
code performs no training.

## Fresh verification

Accepted-C baseline full suite: **1447 passed in 49.82s**.

Final verification after the decoder correction:

```text
python -m pytest tests/test_gesture_ml_models.py tests/test_gesture_ml_features.py tests/test_gesture_ml_dataset.py tests/test_gesture_ml_artifact.py tests/test_gesture_ml_training.py tests/test_gesture_ml_recognizer.py tests/test_gesture_ml_comparison.py -q
464 passed in 22.24s

python -m pytest -q
1490 passed in 34.21s

python -m pip check
No broken requirements found.

python -m compileall src tests
exit 0

python -c "import musicpower.compare_gesture_recognizers; from musicpower.gesture_ml.comparison import compare_s02; print('Agent D comparison imports OK')"
Agent D comparison imports OK
```

Final count increased by exactly 43. Staged source `git diff --check` passed.

## Independent review

A read-only Agent E review returned PASS / READY_FOR_SOURCE_PUBLICATION,
no actionable findings, and PASS A–T. It independently observed 43 comparison
tests and 464 focused tests passing, and parsed all three candidate files.
It did not repeat the full suite or judge private participant scores.
Reviewed SHA256 bytes were rechecked immediately before source staging:

```text
c8dfe37b007f990bd72540aff47c4d8360b3ce6ed79bc7a9d2e9d1a5066b5e21  src/musicpower/gesture_ml/comparison.py
87346fbc973791febb4fb700a790551f7f4c96e37ad6c1dd19dd86fd2bcf1d19  src/musicpower/compare_gesture_recognizers.py
344cf079d220c5d340bc4996957bf2ff80ba6578f037e9c10d30bc7bcd00109a  tests/test_gesture_ml_comparison.py
```

## Contract audit A–T

Line references below refer to the final D source, relative to project root.

| Check | Result and production/test evidence |
| --- | --- |
| A. Only S02 final data | PASS — comparison.py:114 accepted discovery; comparison.py:48 metadata guard; all-participant selection test. |
| B. Explicit S01 rejected | PASS — comparison.py:96 checks every explicit sample before predictions; CLI:22 limits choices to S02. |
| C. No camera | PASS — only stored dataset APIs/backends; guarded real-backend and import tests. |
| D. No MediaPipe inference | PASS — no new inference call; import guard covers HandLandmarker construction. |
| E. Same features | PASS — comparison.py:101–103 passes the same object; identity spies and numeric snapshots. |
| F. Exact five-label order | PASS — comparison.py:19–25; both report mappings and CLI use LABELS. |
| G. UNKNOWN ground truth | PASS — comparison.py:97 uses metadata labels; exact-metrics and UNKNOWN-only tests. |
| H. Both matrices 5x5 | PASS — comparison.py:56 explicit IDs and comparison.py:66 fixed shape; exact matrix tests. |
| I. Accuracy exact | PASS — comparison.py:63–70; hand-derived correct/total assertions. |
| J. Macro F1 exact | PASS — comparison.py:71–73 explicit five IDs, macro and zero_division=0; absent-class tests. |
| K. Per-class accuracy exact | PASS — comparison.py:57–61; zero denominator gives 0.0. |
| L. UNKNOWN accuracy exact | PASS — comparison.py:77; ground-truth UNKNOWN row, including absent UNKNOWN. |
| M. Accepted Rules reused | PASS — comparison.py:13 and comparison.py:102; no copied algorithm. |
| N. Accepted ML reused | PASS — comparison.py:16 and comparison.py:103; no duplicate threshold logic. |
| O. Artifact validated | PASS — comparison.py:90 before both predictions; CLI:35 accepted loading; invalid-artifact tests. |
| P. No training/refit | PASS — no production fitting/write call; guarded estimators and unchanged-model snapshots. |
| Q. No winner/recommendation | PASS — metrics-only contracts and output; tests for either method having higher numerical metrics. |
| R. No code outside D scope | PASS — source commit contains exactly three authorized new files; report commit is separate. |
| S. No S02 training leakage | PASS — no training code changed/called; accepted S01-only training regressions remain green. |
| T. No public-data requirement | PASS — accepted private dataset API and synthetic local test records; no importer/network/download. |

## Review artifacts and publication boundary

After the report commit, the review diff spans exact accepted C to final D HEAD.
The uncommitted review ZIP contains an explicit allowlist of accepted C ML
source/tests, A dataset contracts/tests, D files, frozen rules/required Vision
contracts, frozen v0.3 documents, A/C/D reports, diff and pyproject.toml.
The separate SHA256 manifest names every entry. ZIP verification checks exact
allowlist/count, no absolute/traversing/duplicate paths, CRC and archived/source
SHA256 equality. Participant data, JPG/NPZ, joblib/model binaries, caches and
environments are excluded. The ZIP, diff and manifest are not committed.

Only `agent-d/gesture-ml-comparison-v0.3` is authorized for normal branch push.
Final remote SHA, ZIP hash and tracked/staged/unmerged postflight are recorded
in the final handoff after publication and package verification.

## Concerns

None within the authorized comparison source and deterministic test scope.
Real private S02 measurement and whole-v0.3/runtime acceptance remain separate.
