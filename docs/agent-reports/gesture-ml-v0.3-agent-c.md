# Gesture ML v0.3 — Agent C Report

Date: 2026-10-03

## Status

DONE for the Agent C source, deterministic verification and review-package
scope. This is a candidate for coordinator review, not whole-v0.3 acceptance.

## Authority and CR-C01

- V0.3 baseline: `77105c1ebdeb4f239f31c6ff8327c7d30e2addfd`.
- Exact accepted A parent: `214bee39a71cc6cee43127321e91852480a8e5ef`.
- Branch: `agent-c/gesture-ml-model-v0.3`.
- Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-c`.
- Both frozen v0.3 documents were read fully before implementation.
- The accepted A remote was checked after `git fetch origin --prune`.
- The worktree was created directly from accepted A, independently of B.

Initial execution stopped because the task prompt requested
save_artifact() -> Path while the frozen implementation plan specified
-> None. Coordinator ruling preserved the frozen plan; implementation
resumed with -> None.

SAVE_ARTIFACT CONTRACT: PASS — returns None.
INITIAL CONTRACT BLOCKER: RESOLVED by CR-C01.
Neither frozen document was modified.

## Git

Source commit: `0fd0fe245cee9bec17f9bcbb547fcb882d22435d`.

Message: `feat: add Gesture ML training and recognizer`.

HEAD at report preparation: `0fd0fe245cee9bec17f9bcbb547fcb882d22435d`.
The separate report commit and final remote SHA are provided in the final
handoff and packaged full-SHA Git log. This report cannot record its own
eventual commit SHA without changing that SHA.

Main/root remained at `77105c1ebdeb4f239f31c6ff8327c7d30e2addfd`.
The 70 root tracked/non-ignored existing files were raw-hash unchanged.
The isolated worktree retains all 65 protected parent files byte-for-byte.
The old main checkout's ten untracked evidence/document paths were preserved.

## Exact tracked changes

Source commit, exactly ten files:

- `pyproject.toml`
- `src/musicpower/gesture/models.py` — docstring wording only
- `src/musicpower/gesture_ml/__init__.py`
- `src/musicpower/gesture_ml/artifact.py`
- `src/musicpower/gesture_ml/training.py`
- `src/musicpower/gesture_ml/recognizer.py`
- `src/musicpower/train_gesture_ml.py`
- `tests/test_gesture_ml_artifact.py`
- `tests/test_gesture_ml_training.py`
- `tests/test_gesture_ml_recognizer.py`

Separate report commit adds only
`docs/agent-reports/gesture-ml-v0.3-agent-c.md`.

The inherited .gitignore already excludes `data/gesture_ml/`,
`models/*.joblib`, caches and temporary files. Its raw bytes were preserved;
`git check-ignore -v --no-index` confirmed the dataset/model rules.

A's ML models/features/dataset and tests, Vision Core, rules algorithm,
stabilizer, evaluation, runtime, debug view, README and frozen docs are unchanged.

## Dependencies and developer environment

Added exactly two runtime requirements:

- `scikit-learn==1.9.1`
- `joblib==1.6.0`

Existing MediaPipe/NumPy/OpenCV requirements were retained.
The shared developer environment installed these exact packages and their
required transitive dependencies. No editable-package relocation or dependency
upgrade outside the resolver's required additions was performed.

Observed versions:

- Python 3.11.16
- scikit-learn 1.9.1
- joblib 1.6.0
- NumPy 2.4.6
- MediaPipe 0.10.35
- opencv-contrib-python 4.14.0.94
- SciPy 1.17.1
- threadpoolctl 3.7.0

All four OpenCV distribution names were enumerated before and after installation:
opencv-contrib-python remains the sole provider. No pandas, PyTorch, TensorFlow,
Keras or xgboost requirement was added.

This is working-environment verification; no clean-environment claim is made.

## Public API

The package preserves all accepted A exports and adds:

- ARTIFACT_SCHEMA_VERSION
- CLASS_IDS, UNKNOWN_EVAL_ID
- UNKNOWN_THRESHOLD_CANDIDATES
- GestureMlArtifact
- GestureMlTrainingResult
- validate_artifact
- save_artifact
- load_artifact
- train_gesture_ml
- recognize_gesture_ml

Small training helpers load explicit development paths, apply the threshold and
select the threshold. Package/CLI imports perform no fit, model load or save.

`train_gesture_ml(data_dir)` returns an unsaved frozen result with artifact,
selected threshold, validation accuracy/macro-F1 and development record count.
The CLI explicitly invokes `save_artifact(result.artifact, args.output)` and
prints `args.output`; it does not consume a save return value.

## S01-only training and split

Use accepted A `discover_dataset(data_dir, sessions=("S01",))`,
`load_dataset_sample()` and `extract_ml_vector()`.
A's exact 82-D order/dtype/copy semantics are preserved; no storage parser or
alternate feature schema is introduced.

Explicit development paths must be in S01, and loaded metadata must also name
S01. S02 paths fail before loading; S02 metadata misplaced under S01 fails
before feature use. Normal discovery ignores even corrupt S02 records.

Repeated development observation identities
(participant_id, session_id, sample_id) are rejected with the responsible path.
A remains responsible for its file/schema/numeric validation; loader errors
retain metadata-path context and their explicit original cause.

Known targets are int64 IDs 0..3 in frozen KNOWN_LABELS order:
OPEN_PALM, FIST, VICTORY, INDEX_UP. UNKNOWN is eval ID 4 only.

Known S01 records use exactly:

`train_test_split(X_known, y_known, test_size=0.20, stratify=y_known, random_state=42)`.

Both resulting sets must contain every known class. Missing classes, insufficient
stratification, no S01/UNKNOWN, missing/non-directory roots and malformed/nonfinite
records raise actionable errors. There is no test-size/session fallback.

StandardScaler() fits only X_train_known. It transforms train known, validation
known and all S01 UNKNOWN with that fitted scaler.

MLPClassifier fits only scaled known training records:

`hidden_layer_sizes=(64,32), activation="relu", solver="adam", random_state=42, max_iter=500`.

No fifth trained class, early stopping, architecture sweep or automatic tuning.
The fitted class IDs must exactly equal [0,1,2,3].

## UNKNOWN threshold and development metrics

Exact candidates:

`(0.40,0.45,0.50,0.55,0.60,0.65,0.70,0.75,0.80,0.85,0.90)`.

Validation consists of the known validation subset plus all S01 UNKNOWN records.
Four classifier columns map through classifier.classes_.
Scores below the candidate threshold become eval ID 4; equality remains known.

Compare scores as float64, matching the exposed Python float and preserving a
float32 score's actual value without rounding the threshold. For example,
float32(0.65) is 0.6499999761581421, so it is below the float threshold 0.65.

Each candidate uses exactly:

`f1_score(y_true,y_pred,labels=[0,1,2,3,4],average="macro",zero_division=0)`.

Ascending iteration and strict improvement select the lowest tied threshold.
The chosen validation accuracy and macro-F1 are stored with actual counts,
known-class counts and random_state=42. Summary values contain no raw arrays,
frames, HandFeatures or participant images.

These are development metrics; they are not final S02 results and make no
claim that ML is better than the frozen rules.

## Artifact and trusted-local boundary

GestureMlArtifact is a frozen wrapper with the eight specified fields.
Validation checks exact artifact schema 1, A feature schema 1/dimension 82,
exact string label tuple/order, finite threshold in [0,1], estimator types,
sklearn fitted-state utilities, expected feature dimensions and integer class
IDs [0,1,2,3]. Detected learned input/output dimension mismatches reject.

Save validates before any write, requires .joblib, creates parents if needed,
serializes through a temporary direct sibling, flushes/fsyncs/closes, then uses
os.link for no-overwrite publication. Existing files/directories and late
publication collisions are preserved. Serialization/publication failures leave
no partial final artifact; temporary cleanup is best effort without masking
the original failure. Success returns None.

This no-clobber publication requires hard-link support; unsupported filesystems
return the original OSError rather than weakening overwrite protection.

Load requires an existing regular .joblib file, joblib-loads and validates the
result, retaining useful path/cause information for failures.
Help/module/load docstrings explicitly say to load only trusted local Gesture
ML model artifacts. joblib uses pickle semantics and can execute code; no
untrusted-input safety or sandbox claim is made.

## ML recognizer and frozen rules

Recognizer validates the artifact, extracts one exact 82-D row, calls scaler
transform once and predict_proba once, maps through classes_, then applies the
selected strict threshold. The returned score is exactly the maximum MLP output.

The accepted geometric recognizer is called only for diagnostic FingerStates.
Its label and score cannot override the ML label or score. Input arrays are
preserved and repeated inputs/artifacts give identical results.

GesturePrediction's docstring now describes a recognizer-specific [0,1] score
without a calibrated-probability guarantee. Removing docstrings from the old
and new gesture/models.py ASTs produces identical trees: fields, validation,
defaults and formulas are unchanged. All old regression tests remain green.

## CLI

`python -m musicpower.train_gesture_ml --data-dir data/gesture_ml --output models/gesture_mlp.joblib`.

Defaults match the frozen plan. Successful output includes S01 known/UNKNOWN,
train/validation known counts, selected threshold, development validation
accuracy/macro-F1 and requested artifact output path. Success returns 0.

Expected data/model/path failures return 1 with a clear stderr error and no
traceback or partial success report. Existing outputs are checked before fitting;
save independently enforces publication protection.
The module guard and trusted-local help were exercised.

## TDD evidence

All Python commands used
`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`
from the isolated worktree, with process-local
`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-c\src`.

| Phase | Observed RED | Observed GREEN |
| --- | --- | --- |
| Artifact | missing artifact module, 1 collection error in 1.76s | 64 passed in 1.59s |
| Training | missing training module, 1 collection error in 0.25s | 32 passed in 9.45s |
| ML recognizer | missing recognizer module, 1 collection error in 1.87s | 20 passed in 1.24s |
| CLI | 13 failed, 32 deselected in 3.68s; missing CLI | 13 passed, 32 deselected in 5.42s |
| Self-review regressions | 6 failed, 1 passed, 129 deselected in 1.76s | 7 passed, 129 deselected in 1.29s |

An initial training run had one expected-mean assertion failure:
float32 NumPy accumulation differed from StandardScaler's wider arithmetic.
A separate probe verified that difference; expected means now use float64
accumulation with the original tolerance. Training inputs/production code were
not changed for that harness error.

The initial CLI harness had an incorrectly escaped subprocess script.
That syntax error was corrected before the genuine missing-CLI RED run;
it is not counted as valid TDD evidence.

Self-review fixes were tests-first: duplicate observation identities, huge
out-of-range threshold rejection as ValueError, and float32 threshold comparison
consistent with the exposed score. One passing equality case was the regression
control. No post-hoc independent acceptance is claimed.

Tests use synthetic A-format records through actual accepted save/load APIs,
real StandardScaler/MLP fits, real joblib I/O, failure injection and hand-derived
threshold cases. No real participant records or camera were used.
No convergence warning was observed in the final runs.

## Final verification

| Check | Actual result |
| --- | --- |
| Full accepted A before dependency installation | 1311 passed in 10.71s |
| Full accepted A immediately after dependency installation | 1311 passed in 9.96s |
| Focused six ML test files | 421 passed in 15.52s |
| All v0.1/v0.2 tests, excluding the six ML files | 1026 passed in 9.10s |
| Final full suite | 1447 passed in 26.13s |
| pip check | PASS; No broken requirements found. |
| compileall src tests | PASS |
| Required import smoke | PASS; Agent C ML imports OK 1.9.1 1.6.0 |
| Module --help | PASS; expected CLI/security wording |
| Import-origin assertions | PASS; all checked modules resolve under gesture-ml-c/src |
| save_artifact return annotation and runtime result | PASS; None |
| Protected parent/raw root hashes | PASS; 65 / 70 unchanged |
| Source staging / cached diff check | PASS; exactly ten owned files |

Full suite increased from 1311 to 1447 with 136 new C cases.
After focused verification, EOF whitespace was normalized on three newly
created files; ASTs were unchanged and the subsequent full suite passed.

The focused command names models, features, dataset, artifact, training and
recognizer ML tests. The regression command excludes those six files from
bare pytest. Final full command is `-m pytest -q`. Static commands are
`-m pip check`, `-m compileall src tests`, and the task's exact import smoke.

## Contract audit

PASS A–W.

| Gate | Evidence |
| --- | --- |
| A | PASS — 65 protected parent files retain raw hashes; A models/features/dataset/tests unchanged |
| B | PASS — frozen KNOWN_LABELS used; artifact exact OPEN_PALM FIST VICTORY INDEX_UP strings |
| C | PASS — y_known int64 from explicit KNOWN_LABELS index; CLASS_IDS=(0,1,2,3) |
| D | PASS — discover_dataset(data_dir,sessions=('S01',)); development helper requires S01 |
| E | PASS — explicit S02 path rejected before loading; misplaced S02 metadata rejected; corrupt S02 ignored in normal discovery |
| F | PASS — test_size=.20,stratify=y_known,random_state=42; both splits must contain all four classes |
| G | PASS — fit-spy and fitted means prove StandardScaler.fit sees only x_train |
| H | PASS — MLP.fit gets transformed x_train/y_train only, no ID4; all UNKNOWN reserved for validation |
| I | PASS — hidden_layer_sizes=(64,32),relu,adam,42,500; no early_stopping/tuning |
| J | PASS — exact eleven ascending threshold candidates .40 through .90 |
| K | PASS — strict <; score widened to float64 to match exposed Python float without threshold rounding |
| L | PASS — f1_score labels=[0,1,2,3,4],average='macro',zero_division=0 |
| M | PASS — ascending iteration plus strict improvement selects lowest tied threshold |
| N | PASS — artifact schema1, A feature schema1, dimension82 and exact labels validated |
| O | PASS — fitted estimators, class integer dtype/exact IDs, n_features_in_ and learned dimensions validated |
| P | PASS — CLI/help and docstrings explicitly trusted-local only, pickle semantics/untrusted warning |
| Q | PASS — direct-sibling temporary, serialization+fsync before os.link no-overwrite publication; race/error/cleanup tests |
| R | PASS — ML label and score depend only on classifier outputs/threshold |
| S | PASS — rules_prediction.fingers preserved; actual rules finger fixtures cover all five label geometries |
| T | PASS — gesture/models.py AST unchanged after removal of docstrings; all1026 old regression tests pass |
| U | PASS — only allowed training/artifact/ML/CLI paths; no collector/runtime/comparison integration |
| V | PASS — summary/CLI development validation metrics only; no S02 metric claim |
| W | PASS — only sklearn/joblib added directly; no PyTorch/TensorFlow/pandas or other ML framework |

## Review package

Generated after the report commit, uncommitted:

- `docs/agent-reports/gesture-ml-v0.3-agent-c-review.zip`
- `docs/agent-reports/gesture-ml-v0.3-agent-c-review.sha256.txt`
- `docs/agent-reports/gesture-ml-v0.3-agent-c-diff.txt`

The explicit allowlist covers accepted A core/tests, C source/tests, pyproject,
.gitignore, gesture/models.py, frozen docs, A/C reports and accepted-A-to-final-C
diff. Four readonly rules/feature-contract regression context files are included.
CRC, exact membership, duplicate/path safety and archived/source/manifest hashes
are checked after this report commit; the ZIP SHA256 is returned in the handoff.

No JPG/NPZ, .joblib, real dataset, MediaPipe task, secrets, venv/cache or old
review ZIP is included. The worktree and review artifacts remain available.

## Concerns and remaining gates

No unresolved defect or contract blocker within Agent C scope.
No Agent D/E/I was started. Review was the author's scoped self-review, not
independent acceptance.

Real local corpus training, S02 comparison, collector/runtime integration,
hardware demonstration and clean-environment verification remain later v0.3
gates. Synthetic tests establish code behavior, not empirical coursework results.
