# MusicPower Gesture ML v0.3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a coursework-sized ML gesture backend, reproducible guided local dataset collection, training/evaluation tooling, and a runtime `rules/ml` switch while preserving the accepted v0.2 behavior as the frozen baseline.

**Architecture:** v0.3 introduces a new `musicpower.gesture_ml` package. Local samples are stored as matching JPG + JSON + NPZ triples; ML consumes a frozen 82-D vector derived from accepted `HandFeatures`; `StandardScaler + MLPClassifier` trains only the four known classes, while `UNKNOWN` is produced by a validation-selected rejection threshold. Rules and ML both feed the existing `GesturePrediction → GestureStabilizer` path.

**Tech Stack:** Python `>=3.11,<3.12`, NumPy, OpenCV/MediaPipe already in project, scikit-learn `1.9.1`, joblib `1.6.0`, pytest.

**Spec:** `docs/2026-10-03-musicpower-gesture-ml-v0.3-design.md`

**Accepted starting main:** `f69faf9b1be39800bd6c0295c01cdadffa30ac2a`

## Global Constraints

- v0.1 Vision Core and v0.2 Gesture Engine are accepted baselines; existing rules output, CR-002 timestamps, CR-003 camera lifecycle, capture/storage, and stabilizer behavior must not regress.
- Known ML classes are exactly `OPEN_PALM`, `FIST`, `VICTORY`, `INDEX_UP`.
- `UNKNOWN` is a rejection result, not a trained fifth MLP class.
- Local participant IDs are exactly `P01`, `P02`, `P03`; sessions are exactly `S01`, `S02`.
- Planned local protocol is 30 accepted samples per label/session: four known labels plus `UNKNOWN`, approximately 150/session.
- Local final test is all `S02` data; `S02` must never be used for fitting, scaler fitting, architecture selection, or UNKNOWN-threshold selection.
- The static ML vector is exactly 82 float values: 63 row-major normalized landmark coordinates, 10 joint angles, then 9 finger distances.
- Feature schema: `schema_version=1`, `feature_dim=82`.
- Runtime default remains `rules`.
- ML model loading occurs only when `--recognizer ml` is requested and must fail before camera opening if model validation fails.
- Generated local data under `data/gesture_ml/` and generated `models/*.joblib` are untracked.
- Raw participant frames must never be included in agent review ZIPs.
- No dynamic gestures, music, personalization, online learning, EWC, PyTorch, TensorFlow training, CNN, LSTM/GRU/TCN, or final GUI redesign.
- Public-dataset support is optional and is not a v0.3 acceptance blocker.
- No claim that ML is better than rules until the measured comparison exists.
- The v0.2 `GesturePrediction.score` wording is broadened only semantically to “recognizer-specific score in [0,1], not guaranteed calibrated probability”; the numerical rules score behavior must remain byte/value-equivalent.

## Required New Runtime Dependencies

Add to `pyproject.toml` during Task C:

```text
scikit-learn==1.9.1
joblib==1.6.0
```

Do not add a second ML framework.

## Review Focus

1. **Frame/feature mismatch in collector:** saved JPG, raw landmarks, and `HandFeatures` must all come from the same selected medoid observation, not merely the capture-completion frame.
2. **S02 leakage:** no S02 record may influence scaler/classifier fitting, threshold search, or configuration selection.
3. **Class-column mismatch:** scikit-learn class ordering must never silently redefine MusicPower label order; training uses explicit integer class IDs mapped by the frozen `KNOWN_LABELS` tuple.
4. **Unsafe/incompatible artifact load:** joblib files are trusted-local only, and loader must reject wrong artifact schema, feature schema/dimension, class IDs/order, or invalid threshold before runtime opens the camera.
5. **Privacy/source-control leakage:** `data/gesture_ml/`, raw JPG frames, and generated `.joblib` files must remain out of Git and review packages.

---

# 0. Documentation Freeze and v0.3 Baseline

**Agent:** Agent I / documentation owner.

**Files:**
- Add: `docs/2026-10-03-musicpower-gesture-ml-v0.3-design.md`
- Add: `docs/2026-10-03-musicpower-gesture-ml-v0.3-implementation.md`
- Modify: `docs/2026-10-02-musicpower-roadmap-v1.0.md`

After this implementation plan is approved by the user:

- [ ] Verify local `main` and `origin/main` both equal `f69faf9b1be39800bd6c0295c01cdadffa30ac2a`.
- [ ] Update the roadmap to the coursework scope:

```text
v0.1 Vision Core        ACCEPTED
v0.2 Gesture Engine     ACCEPTED
v0.3 Gesture ML         CURRENT
v0.4 Music Engine       PLANNED
v0.5 Final UI / Demo    PLANNED
v1.0 Coursework Release TARGET
```

- [ ] Move personalization, EWC, continual learning, and broad research milestones into “possible future work”; do not present them as required coursework milestones.
- [ ] Commit only the two approved v0.3 docs plus roadmap update with `docs: define Gesture ML v0.3`.
- [ ] Run the existing full suite and `pip check`.
- [ ] Push `main`.
- [ ] Record resulting commit as `V0_3_BASELINE_SHA`.
- [ ] All v0.3 feature branches start from this SHA or from an explicitly accepted dependency branch.

---

# File / Agent Ownership Map

## Agent A — Dataset contracts, storage, and 82-D feature schema

Creates:
- `src/musicpower/gesture_ml/__init__.py`
- `src/musicpower/gesture_ml/models.py`
- `src/musicpower/gesture_ml/features.py`
- `src/musicpower/gesture_ml/dataset.py`
- `tests/test_gesture_ml_models.py`
- `tests/test_gesture_ml_features.py`
- `tests/test_gesture_ml_dataset.py`

Modifies:
- `.gitignore`

No scikit-learn dependency yet.

## Agent B — Guided automatic collector

Branches from accepted Agent A.

Creates:
- `src/musicpower/gesture_ml/collector.py`
- `src/musicpower/collect_dataset.py`
- `tests/test_gesture_ml_collector.py`

Does not modify Vision Core production code.

## Agent C — ML training, artifact, UNKNOWN threshold, ML recognizer

Branches from accepted Agent A and may run in parallel with Agent B.

Creates:
- `src/musicpower/gesture_ml/artifact.py`
- `src/musicpower/gesture_ml/training.py`
- `src/musicpower/gesture_ml/recognizer.py`
- `src/musicpower/train_gesture_ml.py`
- `tests/test_gesture_ml_artifact.py`
- `tests/test_gesture_ml_training.py`
- `tests/test_gesture_ml_recognizer.py`

Modifies:
- `pyproject.toml`
- `.gitignore`
- `src/musicpower/gesture/models.py` only for backend-neutral score wording/docstring if needed; no field/default/validation change.

## Agent D — Offline Rules-vs-ML comparison

Branches from accepted Agent C.

Creates:
- `src/musicpower/gesture_ml/comparison.py`
- `src/musicpower/compare_gesture_recognizers.py`
- `tests/test_gesture_ml_comparison.py`

No runtime changes.

## Agent E — Realtime ML backend selection and overlay

Branches from accepted Agent C and may run in parallel with Agent D.

Modifies:
- `src/musicpower/app.py`
- `src/musicpower/vision/debug_view.py`
- `tests/test_pipeline.py` only for optional fake-renderer signature compatibility if necessary
- `tests/test_gesture_pipeline.py` only for runtime regression compatibility if necessary

Creates:
- `tests/test_gesture_ml_runtime.py`

No training/evaluation implementation.

## Agent I — Integration, README, clean environment, final review

Starts from accepted Agent E HEAD, merges accepted Agent D and Agent B, reconciles only mechanical overlaps, then performs whole-stack verification.

## Optional public-data work

Not part of the mandatory v0.3 dependency graph.

If time remains after local v0.3 works, create a separate small research/import task for one suitable public dataset. Failure or omission does not block v0.3 acceptance.

---

# Task A: Dataset Core and Frozen 82-D Feature Schema

**Branch:** `agent-a/gesture-ml-data-v0.3` from `V0_3_BASELINE_SHA`

**Interfaces:**
- Consumes: accepted `HandFeatures`, `HandFrame`, `StabilityMetrics`
- Produces:
  - frozen dataset constants/enums;
  - `GestureMlSample`;
  - `extract_ml_vector(features) -> np.ndarray`;
  - dataset save/load/discovery functions.

## A1. Frozen constants

In `gesture_ml/models.py`:

```python
DATASET_SCHEMA_VERSION = 1
FEATURE_SCHEMA_VERSION = 1
FEATURE_DIM = 82

PARTICIPANT_IDS = ("P01", "P02", "P03")
SESSION_IDS = ("S01", "S02")

KNOWN_LABELS = (
    GestureLabel.OPEN_PALM,
    GestureLabel.FIST,
    GestureLabel.VICTORY,
    GestureLabel.INDEX_UP,
)

DATASET_LABELS = KNOWN_LABELS + (GestureLabel.UNKNOWN,)
```

Known collection conditions:

```text
NEAR_FRONT
MID_FRONT
FAR_FRONT
MID_LEFT
MID_RIGHT
```

UNKNOWN conditions:

```text
THREE_FINGERS
MIDDLE_ONLY
OTHER_UNSUPPORTED
```

## A2. Dataset path layout

Per participant/session:

```text
data/gesture_ml/
  P01/
    S01/
      sample-<uuid>.json
      sample-<uuid>.npz
      sample-<uuid>.jpg
```

No real names and no label in filenames.

Each JSON references only direct sibling NPZ/JPG filenames.

## A3. Metadata contract

Immutable metadata includes:

```python
schema_version: int
sample_id: str
participant_id: str
session_id: str
consent_confirmed: bool
label: GestureLabel
condition: str
capture_timestamp_s: float
feature_timestamp_s: float
handedness: str | None
image_file: str
numeric_file: str
frame_count: int
valid_fraction: float
duration_s: float
wrist_radius: float
pose_rms: float
```

Validation:
- exact participant/session sets;
- consent must be `True`;
- finite timestamps/metrics where applicable;
- known label uses one of five dataset labels;
- condition must be compatible with known-vs-UNKNOWN block;
- sibling filenames are plain basenames with expected extension and no traversal.

## A4. Numeric contract

NPZ stores at minimum:

```text
raw_landmarks
normalized_landmarks
bone_vectors
joint_angles_rad
finger_distances
palm_center
palm_normal
wrist_position
wrist_velocity
wrist_acceleration (optional with explicit metadata flag or presence rule)
```

All numeric arrays are non-object arrays; load with `allow_pickle=False`.

The reconstructed `HandFeatures` must pass the accepted dataclass validation.

## A5. ML vector

```python
def extract_ml_vector(features: HandFeatures) -> np.ndarray:
    ...
```

Exact order:
1. `normalized_landmarks.reshape(-1)` → 63;
2. `joint_angles_rad` → 10;
3. `finger_distances` → 9.

Requirements:
- shape `(82,)`;
- dtype `float32`;
- finite;
- copy/no alias to source arrays;
- deterministic;
- input not mutated.

## A6. Sample object

Preferred:

```python
@dataclass(frozen=True)
class GestureMlSample:
    metadata: GestureMlMetadata
    features: HandFeatures
    raw_landmarks: np.ndarray
    image_path: Path
```

Training/evaluation loaders do not decode JPG unless explicitly requested.

## A7. Save API

```python
def save_dataset_sample(
    *,
    root: Path,
    participant_id: str,
    session_id: str,
    label: GestureLabel,
    condition: str,
    capture_timestamp_s: float,
    hand_frame: HandFrame,
    features: HandFeatures,
    stability: StabilityMetrics,
    bgr: np.ndarray,
) -> Path:
    ...
```

Returns metadata path.

Requirements:
- generate collision-resistant `sample-<uuidhex>` basename;
- BGR image must be finite uint8 3-channel frame;
- save JPEG from exactly supplied `bgr`;
- write JPG and NPZ before publishing JSON metadata last;
- temp files remain direct siblings and are cleaned best-effort on failure;
- do not overwrite existing final files;
- do not depend on hard links.

JPEG quality can use OpenCV default unless tests require deterministic decode dimensions rather than byte identity.

## A8. Load/discovery API

```python
def load_dataset_sample(metadata_path: Path) -> GestureMlSample:
    ...

def discover_dataset(
    root: Path,
    *,
    participants: Sequence[str] | None = None,
    sessions: Sequence[str] | None = None,
) -> tuple[Path, ...]:
    ...
```

Discovery:
- only expected `Pxx/Sxx/*.json` paths;
- deterministic lexical order;
- explicit error on missing/non-directory root;
- ignore orphan JPG/NPZ;
- no recursive arbitrary directory traversal outside participant/session layout.

## A9. Git privacy

Modify `.gitignore`:

```text
data/gesture_ml/
models/*.joblib
```

Do not remove existing ignores.

## A10. Tests first

Write failing tests for:
- constants and metadata validation;
- participant/session rejection;
- consent false rejection;
- 82-D exact vector order/dtype/copy;
- save/load round trip;
- raw landmarks and complete `HandFeatures` preservation;
- JPG dimensions/content sanity;
- metadata-last publication behavior under injected write failure;
- no-overwrite;
- traversal/sibling filename rejection;
- deterministic discovery;
- ignored orphan files;
- `.gitignore` entries.

Run RED, implement minimal code, then GREEN.

## A11. Regression

Run:
- all new A tests;
- full existing suite;
- `pip check`;
- `compileall`;
- import smoke.

Commit source/tests, then report.

---

# Task B: Guided Automatic Dataset Collector

**Branch:** `agent-b/gesture-ml-collector-v0.3` from accepted Agent A HEAD

**Files:**
- Create: `src/musicpower/gesture_ml/collector.py`
- Create: `src/musicpower/collect_dataset.py`
- Create: `tests/test_gesture_ml_collector.py`

**Interfaces:**
- Consumes Agent A dataset API.
- Consumes accepted camera/tracker/feature/stability code.
- Produces guided automatic sample collection only.

## B1. Block plan

Frozen sequence:

For each known label in order:

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
```

conditions:

```text
NEAR_FRONT  6
MID_FRONT   6
FAR_FRONT   6
MID_LEFT    6
MID_RIGHT   6
```

Then UNKNOWN:

```text
THREE_FINGERS       10
MIDDLE_ONLY         10
OTHER_UNSUPPORTED   10
```

Total target = 150/session.

Represent block as an immutable dataclass:

```python
CollectionBlock(label, condition, target_count)
```

## B2. CLI

```text
python -m musicpower.collect_dataset \
  --participant P01 \
  --session S01 \
  --data-dir data/gesture_ml \
  --model models/hand_landmarker.task \
  --camera 0
```

Participant/session choices are exact planned IDs.

Preflight model/data arguments before camera start where possible.

## B3. Guided UX

OpenCV only.

Before every block:

```text
Gesture: VICTORY
Condition: MID_LEFT
Target: 6
Press ENTER when ready
Q/Esc: exit
```

Once started, the block captures automatically.

No `Space` per sample.

When target is reached:
- pause;
- advance to next block;
- require one ENTER before automatic collection resumes.

This gives the participant time to reposition between conditions.

## B4. Automatic capture window

Default:

```text
window_s = accepted StabilityConfig.window_s (0.5)
min_accept_interval_s = 0.8
```

Collector processes each new camera sequence once.

For every active window store observation tuples corresponding to each new frame:

```text
timestamp
BGR copy
HandFrame | None
HandFeatures | None
```

At window completion:
- use `assess_stability()` with the same valid-feature semantics as v0.1;
- insufficient/no-hand or unstable window → reject without saving;
- stable → choose the real medoid observation using the same median-pose RMS and earliest-tie rule as v0.1 CR-001;
- save the BGR, raw landmarks, and `HandFeatures` from that exact selected observation.

Do not call the gesture recognizer to decide ground truth.

## B5. Medoid parity

Collector may implement a local pure medoid-index helper, but tests must prove parity with accepted v0.1 capture representative semantics for:
- ordinary window;
- tie → earliest;
- handedness does not affect pose-medoid index.

Do not modify Vision Core production code solely for collector convenience.

## B6. Cooldown

After accepted sample at timestamp `T`:

```text
next automatic window may not start before T + 0.8
```

Rejected windows do not consume a sample count.

Use observation timestamps; no sleeping to “create” diversity.

## B7. Overlay

During active block show:
- participant/session;
- requested gesture;
- condition;
- accepted count / target;
- stable/collecting/rejected status;
- countdown/cooldown indication;
- total session progress.

Do not show the v0.2 recognized label as ground truth.

## B8. Tests

Camera-free deterministic tests:
- exact 23-block plan / total 150;
- ENTER starts one block;
- automatic collection without Space;
- new frame processed once;
- stable window accepts;
- unstable/no-hand rejects;
- accepted sample uses exact medoid frame + exact medoid features;
- 0.8s cooldown prevents rapid duplicate save;
- equal timestamps on new sequence do not fabricate elapsed time;
- rejected window does not increment target count;
- target completion pauses and advances;
- Q/Esc cleanup;
- CR-003 camera lifecycle unaffected;
- no recognizer call used for labeling.

Run focused + full regression, commit, report/review package.

---

# Task C: ML Training, Artifact, Threshold, and ML Recognizer

**Branch:** `agent-c/gesture-ml-model-v0.3` from accepted Agent A HEAD  
**May run in parallel with Agent B.**

**Files:**
- Create: `src/musicpower/gesture_ml/artifact.py`
- Create: `src/musicpower/gesture_ml/training.py`
- Create: `src/musicpower/gesture_ml/recognizer.py`
- Create: `src/musicpower/train_gesture_ml.py`
- Create tests listed in ownership map.
- Modify: `pyproject.toml`, `.gitignore`
- Optionally modify only score wording/docstring in `src/musicpower/gesture/models.py`.

## C1. Dependency gate

Add exact runtime dependencies:

```text
scikit-learn==1.9.1
joblib==1.6.0
```

Install in the working environment and immediately run existing tests before feature implementation.

No second ML framework.

## C2. Explicit class IDs

Freeze:

```python
KNOWN_LABELS = (
    GestureLabel.OPEN_PALM,
    GestureLabel.FIST,
    GestureLabel.VICTORY,
    GestureLabel.INDEX_UP,
)
```

Training target IDs:

```text
OPEN_PALM -> 0
FIST      -> 1
VICTORY   -> 2
INDEX_UP  -> 3
```

Do not train on label strings and then assume sklearn alphabetical class order.

Classifier `classes_` after fit must be exactly `[0,1,2,3]`.

## C3. Development dataset construction

From discovered records:
- include `S01` only;
- known labels → model-development corpus;
- UNKNOWN → threshold-development corpus;
- ignore `S02` completely in training module.

Known development split:

```python
train_test_split(
    ...,
    test_size=0.20,
    stratify=y,
    random_state=42,
)
```

Fit `StandardScaler` only on known training subset.

Fit `MLPClassifier` only on scaled known training subset.

## C4. Classifier config

Exact initial configuration:

```python
MLPClassifier(
    hidden_layer_sizes=(64, 32),
    activation="relu",
    solver="adam",
    random_state=42,
    max_iter=500,
)
```

No hyperparameter sweep in v0.3.

If convergence warning occurs, record it; do not silently inflate architecture. A deterministic test dataset must converge or tests should verify behavior without relying on a perfect score.

## C5. UNKNOWN threshold candidates

Exact tuple:

```python
(
    0.40, 0.45, 0.50, 0.55, 0.60, 0.65,
    0.70, 0.75, 0.80, 0.85, 0.90,
)
```

Validation corpus = known validation subset + all S01 UNKNOWN samples.

For each candidate:
- predict four-class probabilities;
- convert max score below threshold to UNKNOWN;
- compute macro-F1 across explicit five-label order.

Select highest macro-F1.

Tie → lowest threshold.

Never use S02.

## C6. Artifact

Preferred immutable wrapper:

```python
@dataclass(frozen=True)
class GestureMlArtifact:
    artifact_schema_version: int
    feature_schema_version: int
    feature_dim: int
    known_labels: tuple[str, ...]
    unknown_threshold: float
    scaler: StandardScaler
    classifier: MLPClassifier
    training_summary: Mapping[str, object]
```

Freeze:

```text
artifact_schema_version = 1
feature_schema_version = 1
feature_dim = 82
known_labels = exact four-label order
```

`training_summary` contains counts and validation metrics only, never raw participant frames.

## C7. Joblib safety/load validation

```python
def save_artifact(artifact: GestureMlArtifact, path: Path) -> None: ...
def load_artifact(path: Path) -> GestureMlArtifact: ...
```

Loader must reject:
- missing/non-file path;
- wrong wrapper/type;
- wrong artifact schema;
- wrong feature schema/dim;
- wrong known-label order;
- invalid/non-finite threshold;
- wrong scaler/classifier types;
- classifier class IDs not `[0,1,2,3]`;
- unfitted estimator.

Documentation/CLI must warn: load only trusted local `.joblib` files.

## C8. ML recognizer

```python
def recognize_gesture_ml(
    features: HandFeatures,
    artifact: GestureMlArtifact,
) -> GesturePrediction:
    ...
```

Algorithm:
1. 82-D vector;
2. scaler transform;
3. classifier `predict_proba`;
4. find explicit class-ID max;
5. if max score `< threshold` → `UNKNOWN`; else mapped known label;
6. obtain `FingerStates` from frozen rules recognizer result for diagnostic display only;
7. return existing `GesturePrediction`.

Rules label/score must not influence ML label decision.

Input not mutated.

## C9. Score wording

If current docstring/model wording says the field can only be a geometric heuristic, minimally broaden it to:

```text
recognizer-specific score in [0,1]; not guaranteed to be a calibrated probability
```

Do not change dataclass fields, validation, or v0.2 rules score formulas.

## C10. Training CLI

```text
python -m musicpower.train_gesture_ml \
  --data-dir data/gesture_ml \
  --output models/gesture_mlp.joblib
```

Required output:
- S01 known/UNKNOWN counts;
- train/validation counts;
- selected threshold;
- validation accuracy;
- validation macro-F1;
- output artifact path.

Must refuse training if:
- required known class missing;
- too few known records for stratified split;
- no S01 UNKNOWN records for threshold selection;
- any S02 record is accidentally routed into development selection.

## C11. Tests

TDD coverage:
- dependency/package smoke;
- explicit class IDs/order;
- deterministic 82-D input use;
- S01-only development selection;
- S02 leakage guard;
- scaler fit only on training known subset;
- exact MLP config;
- candidate threshold set and lowest-tie rule;
- UNKNOWN not trained as class 4;
- deterministic training with random_state=42 on synthetic separable dataset;
- artifact round trip;
- incompatible artifact rejection;
- trusted-local warning in CLI/help/docs;
- ML known prediction;
- ML UNKNOWN rejection;
- diagnostic finger states preserved from rules geometry;
- rules output behavior unchanged.

Run focused/full suite, commit, report/review package.

---

# Task D: Offline Rules-vs-ML Comparison

**Branch:** `agent-d/gesture-ml-comparison-v0.3` from accepted Agent C HEAD

**Files:**
- Create: `src/musicpower/gesture_ml/comparison.py`
- Create: `src/musicpower/compare_gesture_recognizers.py`
- Create: `tests/test_gesture_ml_comparison.py`

## D1. Test-set contract

Final comparison accepts `S02` records only.

Default CLI:

```text
python -m musicpower.compare_gesture_recognizers \
  --data-dir data/gesture_ml \
  --session S02 \
  --gesture-model models/gesture_mlp.joblib
```

For coursework v0.3, reject `--session S01` in final-comparison mode rather than making it easy to report development results as final test.

## D2. Five-label order

Exact:

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
UNKNOWN
```

Confusion matrix shape exactly `(5,5)` for both methods.

## D3. Methods

For every S02 stored `HandFeatures`:
- Rules: accepted `recognize_gesture()`;
- ML: `recognize_gesture_ml()` using validated artifact.

Both receive exactly the same features.

Do not run camera/MediaPipe during offline comparison.

## D4. Metrics

Per method:
- total;
- accuracy;
- macro-F1 with explicit five labels and `zero_division=0`;
- per-class total/correct/accuracy;
- UNKNOWN accuracy;
- `(5,5)` confusion matrix.

No confidence interval/statistical significance requirement.

## D5. Output

Compact table:

```text
Method   Accuracy   Macro-F1   UNKNOWN accuracy
Rules    ...
ML       ...
```

Then one labeled confusion matrix per method.

Do not print “ML wins” or select a preferred method automatically. Report measured numbers only.

## D6. Tests

- S02-only discovery;
- S01 rejection;
- both backends use identical sample list/features;
- exact 5x5 order;
- known/UNKNOWN confusion cases;
- absent class → per-class 0;
- macro-F1 exact against known synthetic case;
- no hard-coded “better” result;
- invalid model fails cleanly;
- CLI nonzero/no traceback for expected input errors.

Run focused/full, commit, report.

---

# Task E: Realtime Rules/ML Backend Selection

**Branch:** `agent-e/gesture-ml-runtime-v0.3` from accepted Agent C HEAD  
**May run in parallel with Agent D.**

**Files:**
- Modify: `src/musicpower/app.py`
- Modify: `src/musicpower/vision/debug_view.py`
- Create: `tests/test_gesture_ml_runtime.py`
- Mechanically modify existing fake-renderer signatures only if required.

## E1. CLI

Add:

```text
--recognizer {rules,ml}
default: rules

--gesture-model PATH
```

Rules mode:
- `--gesture-model` optional/ignored or rejected with clear documentation; choose one behavior and test it. Preferred: accept but ignore with no side effect only if parser simplicity is valuable.

ML mode:
- requires `--gesture-model`;
- artifact must exist and validate before camera construction/start.

## E2. Backend startup

Load/validate ML artifact in `main()` or another pre-camera preflight path.

Do not joblib-load inside frame loop.

Do not open camera if artifact is missing/incompatible.

Rules mode must not import/instantiate sklearn model artifact unnecessarily at runtime beyond ordinary module imports.

## E3. Runtime prediction

Valid hand:

```text
rules mode → recognize_gesture(features)
ml mode    → recognize_gesture_ml(features, artifact)
```

Then unchanged:

```text
GesturePrediction
→ GestureStabilizer.update(...)
```

No hand:
- existing `unknown_prediction()`;
- backend does not matter.

One prediction/update per new camera observation remains unchanged.

## E4. Overlay

Extend renderer with final optional parameter such as:

```python
recognizer_mode: str | None = None
```

Display:

```text
Recognizer: RULES
```

or:

```text
Recognizer: ML
```

Preserve all v0.2 overlay fields and transient event behavior.

## E5. Regression

Tests:
- parser/default rules;
- rules mode byte/logic-equivalent prediction path;
- ML missing model fails before camera;
- incompatible artifact fails before camera;
- valid artifact loaded once;
- no per-frame joblib load;
- ML backend called once/new valid frame;
- no hand still goes to unknown without ML call;
- stabilizer unchanged;
- duplicate timestamps CR-002 preserved;
- CR-003 exit/reopen lifecycle unaffected;
- v0.1 Space capture independent;
- optional renderer arg preserves old callers;
- overlay shows RULES/ML.

Run focused/full suite, commit, report.

---

# Task I: Final v0.3 Integration, Documentation, Clean Verification

**Branch:** `agent-i/gesture-ml-v0.3-integration`

Start from accepted Agent E HEAD.

Merge:
1. accepted Agent D;
2. accepted Agent B.

Expected source overlap should be minimal. Any algorithmic conflict is a blocker, not an invitation to redesign.

## I1. Integrated API audit

Verify:
- A dataset schema unchanged;
- B collector uses A save format;
- C artifact/training uses A 82-D format;
- D comparison uses C ML backend and frozen rules;
- E runtime uses C artifact/backend;
- no S02 training leakage;
- no raw frames in Git.

## I2. README

Update README with:
- v0.3 status “implemented / under final acceptance”;
- local collector command;
- P01–P03 / S01–S02 protocol;
- private `data/gesture_ml/`;
- training command;
- trusted-local joblib warning;
- runtime `--recognizer rules|ml`;
- comparison command;
- no claim ML is better until measured;
- public dataset is optional/not required;
- accepted v0.1/v0.2 behavior remains.

## I3. Current-env verification

Run:
- all v0.3 focused tests;
- v0.1/v0.2 regression suites;
- full pytest;
- pip check;
- compileall;
- imports.

## I4. New clean environment

Create a new isolated Python 3.11 environment.

Install:

```text
-e ".[dev]"
```

Record:
- Python;
- MediaPipe;
- OpenCV provider/cv2;
- NumPy;
- scikit-learn;
- joblib;
- pytest.

Require exactly one OpenCV provider.

Run full suite, pip check, compileall, imports.

## I5. Whole-stack contract audit

Explicitly audit:
- dataset privacy/path/schema;
- JPG/NPZ/JSON correspondence;
- 82-D exact order;
- S01 vs S02 separation;
- explicit class order;
- threshold selection/tie-break;
- artifact validation;
- rules default;
- ML preflight-before-camera;
- stabilizer unchanged;
- CR-002 unchanged;
- CR-003 unchanged;
- comparison 5x5 metrics;
- no public-data requirement;
- no scope creep.

## I6. Final review package

Include source/tests/docs/reports needed for v0.1–v0.3 review, but explicitly exclude:
- `data/gesture_ml/`;
- JPG/NPZ participant data;
- `.joblib` model;
- MediaPipe `.task`;
- venv/cache;
- previous ZIPs.

Generate final diff + SHA manifest; package remains untracked.

Manual hardware remains NOT RUN at this stage.

---

# Required Review / Dependency Gates

```text
Docs freeze
    ↓
Agent A dataset core
    ↓ independent review
    ├────────────────────┐
    ↓                    ↓
Agent B collector      Agent C ML core
    ↓ review             ↓ review
                         ├──────────────┐
                         ↓              ↓
                       Agent D        Agent E
                       comparison     runtime
                         ↓ review       ↓ review
    └──────────────────────┬────────────┘
                           ↓
                        Agent I
                           ↓
                 independent whole-stack review
                           ↓
                 local data collection S01/S02
                           ↓
                      train model
                           ↓
                offline Rules-vs-ML metrics
                           ↓
                 manual Windows acceptance
                           ↓
                        main
```

Important: local participant data collection happens only after collector code has passed its code/review gate.

Training/evaluation acceptance requires real local records; synthetic test data proves code correctness but not coursework results.

---

# Manual v0.3 Acceptance

After whole-stack code review and after collecting/training local data:

1. Collector starts for `P01/S01` with correct guided block.
2. Automatic stable collection increments count without Space.
3. Saved JPG/NPZ/JSON correspond to one representative observation.
4. `P01/P02/P03 × S01/S02` collection directories validate.
5. Training command completes using development data only.
6. Artifact reports selected threshold and expected schema.
7. Rules runtime still works by default.
8. ML runtime starts with valid artifact and recognizes the four gestures in a basic live demonstration.
9. Missing/invalid ML artifact fails before camera opening.
10. Rules-vs-ML comparison on S02 prints measured accuracy, macro-F1, UNKNOWN accuracy, and two 5x5 confusion matrices.
11. Vision Core Space capture still works.
12. Clean Esc exit / immediate camera reopen still works.

No minimum accuracy is invented in advance. If ML performs worse than rules, that is a valid coursework result and must be reported honestly.

---

# Acceptance Record

v0.3 is accepted only after:
- all required agents accepted;
- final clean environment green;
- real local dataset collected sufficiently to train/evaluate;
- training artifact successfully produced;
- Rules-vs-ML S02 comparison recorded;
- manual v0.3 checks pass;
- no unresolved Critical/Important findings.

The acceptance report must include actual local sample counts and actual measured metrics.

Do not start v0.4 Music Engine until v0.3 acceptance is recorded.

---

# Optional Public Dataset Task

This is deliberately outside the mandatory implementation chain.

If time remains:
1. research one suitable public dataset with clear licensing;
2. map only unambiguous versions of the four known labels;
3. run those images through the same MediaPipe/Vision Core pipeline;
4. add resulting records only to development/training data;
5. record `source_dataset`, `source_sample_id`, `original_label`, `mapped_label`.

If the public dataset is inconvenient, skip it. Local v0.3 remains valid for the coursework.
