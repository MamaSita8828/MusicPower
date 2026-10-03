# MusicPower Gesture Engine v0.2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a deterministic, explainable static-gesture layer on top of accepted Vision Core v0.1, recognizing `OPEN_PALM`, `FIST`, `VICTORY`, `INDEX_UP`, and `UNKNOWN`, with temporal stabilization, offline evaluation, and realtime debug integration.

**Architecture:** Keep Vision Core v0.1 contracts intact. A pure gesture package consumes `HandFeatures`; recognition and stabilization remain camera-free and independently testable. Runtime integration calls the recognizer once per newly processed camera frame, while offline evaluation loads accepted v0.1 samples through `load_sample()`.

**Tech Stack:** Python `>=3.11,<3.12`, NumPy, existing OpenCV/MediaPipe runtime, pytest. No new product dependency for v0.2.

**Spec:** `docs/2026-10-02-musicpower-gesture-engine-v0.2-design.md`

**Roadmap:** `docs/2026-10-02-musicpower-roadmap-v1.0.md`

## Global Constraints

- Accepted pre-v0.2 `main` before documentation freeze: `d631496eacb0c5d9f53caaaa37ee89785bc2ba4e`.
- Vision Core v0.1 public behavior and storage schema remain unchanged.
- One active hand only.
- Recognized labels are exactly `OPEN_PALM`, `FIST`, `VICTORY`, `INDEX_UP`; all other valid geometry maps to `UNKNOWN`.
- Thumb is not a required discriminator in v0.2.
- Recognizer defaults: `extended_min_rad=2.60`, `curled_max_rad=2.20`, `min_segment_length=1e-4`.
- Config invariant: `0 < curled_max_rad < extended_min_rad < π`; `min_segment_length > 0`; all config values finite.
- Stabilizer defaults: `activation_dwell_s=0.12`, `release_dwell_s=0.18`, `min_known_score=0.50`.
- Dwell values are finite and `>=0`; score threshold is finite and in `[0,1]`.
- Threshold equality is inclusive: `>= extended_min_rad` is extended; `<= curled_max_rad` is curled.
- Segment length strictly below `min_segment_length` makes that finger `AMBIGUOUS`; equality remains eligible for angle classification.
- `GesturePrediction.score` is heuristic confidence, never described as a calibrated probability.
- No ML classifier, PyTorch, ONNX, dynamic gestures, personalization, EWC, MIDI, FluidSynth, music mapping, multi-hand support, or automatic threshold optimization.
- Gesture core tests must not require camera, `.task` model, MediaPipe inference, or network.
- Existing model binary and captured samples remain untracked.
- No force push, rebase of shared branches, destructive cleanup, or silent changes to accepted v0.1 contracts.

## Review Focus

1. **Degenerate geometry at the exact segment threshold:** a segment `<1e-4` is ambiguous, but exactly `1e-4` must still be classified by angles. Task A pins both sides.
2. **Finite-but-invalid and non-finite configuration values:** `0`, `π`, `NaN`, and infinities must be rejected where the contract requires open bounds/finite values. Tasks A and B pin these cases.
3. **Transient hand loss shorter than release dwell:** stable known gesture must survive without emitting `EXIT`; sustained loss must exit exactly at/after the boundary. Task B pins both.
4. **Unsupported stored labels, including case/whitespace variants:** evaluator must fail explicitly instead of skipping, coercing, or counting them as `UNKNOWN`. Task C pins exact-label handling.
5. **Missing/non-directory evaluation root:** CLI/library evaluation must fail clearly with the responsible path and no traceback from the CLI. Task C pins both.

---

## 0. Documentation Freeze and Baseline Gate

This is a pre-implementation gate, not feature development.

**Files to place in the repository before any feature branch starts:**
- `docs/2026-10-02-musicpower-gesture-engine-v0.2-design.md`
- `docs/2026-10-02-musicpower-roadmap-v1.0.md`
- `docs/2026-10-03-musicpower-gesture-engine-v0.2-implementation.md`

**Agent:** Integration/documentation owner.

- [ ] Verify `main` and `origin/main` both equal `d631496eacb0c5d9f53caaaa37ee89785bc2ba4e`.
- [ ] Verify the working tree has no tracked/staged/unmerged changes. Do not delete existing ignored/untracked model, samples, old review packages, or agent branches.
- [ ] Add only the three approved documents above.
- [ ] Commit them as one documentation-only commit: `docs: define Gesture Engine v0.2`.
- [ ] Push `main` normally.
- [ ] Record the resulting commit as `V0_2_BASELINE_SHA`.
- [ ] Verify local `main`, `origin/main`, and `V0_2_BASELINE_SHA` are identical.

All implementation branches below start from this recorded baseline, directly or through the stated dependency branch.

---

## File / Ownership Map

### Agent A — Gesture contracts + geometric recognizer
Creates/owns:
- `src/musicpower/gesture/__init__.py`
- `src/musicpower/gesture/models.py`
- `src/musicpower/gesture/recognizer.py`
- `tests/test_gesture_models.py`
- `tests/test_gesture_recognizer.py`

### Agent B — Temporal stabilizer
Branches from accepted Agent A HEAD.
Creates/owns:
- `src/musicpower/gesture/stabilizer.py`
- `tests/test_gesture_stabilizer.py`

May modify only the shared contract file:
- `src/musicpower/gesture/models.py`
- `src/musicpower/gesture/__init__.py`

### Agent C — Offline evaluation
Branches from accepted Agent A HEAD and may run in parallel with Agent B.
Creates/owns:
- `src/musicpower/gesture/evaluation.py`
- `src/musicpower/gesture_eval.py`
- `tests/test_gesture_evaluation.py`

May modify only:
- `src/musicpower/gesture/__init__.py`

Agent C must not modify stabilizer, app, debug view, README, or Vision Core storage code.

### Agent D — Realtime integration + debug UI
Branches from accepted Agent B HEAD.
Modifies/owns:
- `src/musicpower/app.py`
- `src/musicpower/vision/debug_view.py`
- `tests/test_gesture_pipeline.py`

May modify:
- `src/musicpower/gesture/__init__.py` only if an export required by already accepted A/B contracts is missing.

Agent D must not implement evaluation.

### Agent I — Integration/reconciliation/documentation
Branches from accepted Agent D HEAD and integrates accepted Agent C.
Modifies:
- `README.md`
- integration/review report files only, unless a merge conflict requires mechanical reconciliation.

Agent I must not redesign gesture algorithms or alter frozen thresholds/contracts.

---

# Task A: Gesture Contracts and Geometric Recognizer

**Branch:** `agent-a/gesture-recognizer-v0.2` from `V0_2_BASELINE_SHA`

**Files:**
- Create: `src/musicpower/gesture/__init__.py`
- Create: `src/musicpower/gesture/models.py`
- Create: `src/musicpower/gesture/recognizer.py`
- Create: `tests/test_gesture_models.py`
- Create: `tests/test_gesture_recognizer.py`

**Interfaces:**
- Consumes: `musicpower.vision.models.HandFeatures`
- Produces:
  - `GestureLabel`
  - `FingerState`
  - `FingerStates`
  - `GestureRecognizerConfig`
  - `GesturePrediction`
  - `recognize_gesture(features: HandFeatures, config: GestureRecognizerConfig = GestureRecognizerConfig()) -> GesturePrediction`
  - `unknown_prediction() -> GesturePrediction`

### Frozen public contracts

```python
class GestureLabel(str, Enum):
    OPEN_PALM = "OPEN_PALM"
    FIST = "FIST"
    VICTORY = "VICTORY"
    INDEX_UP = "INDEX_UP"
    UNKNOWN = "UNKNOWN"

class FingerState(str, Enum):
    EXTENDED = "EXTENDED"
    CURLED = "CURLED"
    AMBIGUOUS = "AMBIGUOUS"

@dataclass(frozen=True)
class FingerStates:
    index: FingerState
    middle: FingerState
    ring: FingerState
    pinky: FingerState

@dataclass(frozen=True)
class GestureRecognizerConfig:
    extended_min_rad: float = 2.60
    curled_max_rad: float = 2.20
    min_segment_length: float = 1e-4

@dataclass(frozen=True)
class GesturePrediction:
    label: GestureLabel
    score: float
    fingers: FingerStates
```

`GesturePrediction` validates finite `score` in `[0,1]`.

`unknown_prediction()` returns label `UNKNOWN`, score `0.0`, and all four finger states `AMBIGUOUS`.

### Joint/landmark mapping

| Finger | Joint-angle indices | Landmark chain |
|---|---|---|
| index | `(2,3)` | `5→6→7→8` |
| middle | `(4,5)` | `9→10→11→12` |
| ring | `(6,7)` | `13→14→15→16` |
| pinky | `(8,9)` | `17→18→19→20` |

For each finger:
1. Compute three normalized-landmark segment lengths.
2. Any segment `< min_segment_length` → `AMBIGUOUS`.
3. Else `bend_angle = min(PIP angle, DIP angle)`.
4. `bend_angle >= extended_min_rad` → `EXTENDED`.
5. `bend_angle <= curled_max_rad` → `CURLED`.
6. Else → `AMBIGUOUS`.

### Rule table

```text
OPEN_PALM = E E E E
FIST      = C C C C
VICTORY   = E E C C
INDEX_UP  = E C C C
otherwise = UNKNOWN
```

### Score

For `EXTENDED`:
```text
0.5 + 0.5 * clamp((bend_angle - extended_min_rad) /
                  (π - extended_min_rad), 0, 1)
```

For `CURLED`:
```text
0.5 + 0.5 * clamp((curled_max_rad - bend_angle) /
                  curled_max_rad, 0, 1)
```

Known-gesture score = minimum of the four required finger confidences.  
`UNKNOWN` score = `0.0`.

- [ ] **Step A1: Write model/config validation tests**
  - enum values are exact;
  - default config is exactly `2.60 / 2.20 / 1e-4`;
  - reject `curled_max_rad <= 0`;
  - reject `extended_min_rad >= π`;
  - reject `curled_max_rad >= extended_min_rad`;
  - reject non-finite thresholds and non-positive/non-finite segment threshold;
  - reject prediction score outside `[0,1]` or non-finite.

- [ ] **Step A2: Run model tests RED**

Run:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_gesture_models.py -q
```

Expected: fail because gesture contracts do not yet exist.

- [ ] **Step A3: Implement `gesture/models.py` and package exports**

Keep validation local to immutable data contracts. No MediaPipe/OpenCV imports.

- [ ] **Step A4: Run model tests GREEN**

- [ ] **Step A5: Write recognizer tests**
  Required tests:
  - exact known rule for all 4 labels;
  - unmatched valid tuples → `UNKNOWN`;
  - any required ambiguous finger → `UNKNOWN`;
  - equality at `2.60` is extended;
  - equality at `2.20` is curled;
  - value strictly between thresholds is ambiguous;
  - segment `<1e-4` is ambiguous even if angle would look curled;
  - segment exactly `1e-4` remains eligible for angle classification;
  - score at known-class threshold is `0.5`;
  - stronger known geometry raises/maintains score and remains `<=1`;
  - unknown score is exactly `0.0`;
  - same input/config produces byte/value-identical logical output;
  - input `HandFeatures` arrays are not mutated;
  - `unknown_prediction()` returns all-ambiguous `UNKNOWN`.

- [ ] **Step A6: Run recognizer tests RED**

- [ ] **Step A7: Implement pure recognizer**
  Signature:
  ```python
  def recognize_gesture(
      features: HandFeatures,
      config: GestureRecognizerConfig = GestureRecognizerConfig(),
  ) -> GesturePrediction:
      ...
  ```

  Private helpers may extract a single finger state and confidence, but no stateful recognizer class is needed.

- [ ] **Step A8: Run Agent A tests GREEN**

Run:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py -q
```

- [ ] **Step A9: Run complete existing suite**

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
```

Existing v0.1 behavior must remain green.

- [ ] **Step A10: Commit**

```text
feat: add deterministic gesture recognizer
```

---

# Task B: Temporal Gesture Stabilizer

**Branch:** `agent-b/gesture-stabilizer-v0.2` from accepted Agent A HEAD

**Files:**
- Modify: `src/musicpower/gesture/models.py`
- Modify: `src/musicpower/gesture/__init__.py`
- Create: `src/musicpower/gesture/stabilizer.py`
- Create: `tests/test_gesture_stabilizer.py`

**Interfaces:**
- Consumes: `GesturePrediction`, `GestureLabel`
- Produces:
  - `GestureStabilizerConfig`
  - `GestureEventType`
  - `GestureEvent`
  - `GestureUpdate`
  - `GestureStabilizer`

### Frozen contracts

```python
@dataclass(frozen=True)
class GestureStabilizerConfig:
    activation_dwell_s: float = 0.12
    release_dwell_s: float = 0.18
    min_known_score: float = 0.50

class GestureEventType(str, Enum):
    ENTER = "ENTER"
    CHANGE = "CHANGE"
    EXIT = "EXIT"

@dataclass(frozen=True)
class GestureEvent:
    type: GestureEventType
    timestamp_s: float
    previous: GestureLabel
    current: GestureLabel

@dataclass(frozen=True)
class GestureUpdate:
    timestamp_s: float
    raw: GesturePrediction
    stable_label: GestureLabel
    event: GestureEvent | None
```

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

### Effective-label rule

Known raw label with `score < min_known_score` is treated internally as `UNKNOWN`.  
`GestureUpdate.raw` must still preserve the original raw prediction.

### Timing

- Initial stable state = `UNKNOWN`.
- Candidate dwell begins on the first uninterrupted observation of that candidate.
- Equality at dwell boundary triggers the transition.
- `activation_dwell_s=0` permits immediate ENTER/CHANGE on that observation.
- `release_dwell_s=0` permits immediate EXIT on an UNKNOWN observation.
- Every post-reset timestamp must be finite.
- Subsequent timestamps must be non-decreasing (`timestamp[n] >= timestamp[n-1]`).
- Equal timestamps are valid and contribute zero elapsed dwell; dwell remains based on time since the first uninterrupted candidate observation.
- Non-finite or decreasing timestamps raise `ValueError` before any state mutation.
- `reset()` clears stable state, candidate state, and timestamp history; it emits nothing.

**CR-002 correction:** Manual Windows acceptance exposed equal timestamps on adjacent new camera observations. Align the stabilizer with Vision Core's monotonic feature time; preserve the original `frame.timestamp_s`, candidate timing, dwell defaults, and inclusive boundaries. Do not generate unique timestamps.

- [ ] **Step B1: Write config/model tests**
  Validate defaults and reject negative/non-finite dwell, non-finite/out-of-range score threshold.

- [ ] **Step B2: Write stabilizer behavior tests**
  Required:
  - ENTER only at/after `0.12`;
  - no ENTER just before boundary;
  - maintain same stable label with no duplicate event;
  - CHANGE at/after `0.12`;
  - EXIT at/after `0.18`;
  - brief UNKNOWN shorter than release dwell preserves stable gesture;
  - returning to the stable gesture cancels pending exit;
  - competing candidate change restarts activation dwell;
  - low-score known raw prediction acts as effective UNKNOWN but remains visible in `update.raw`;
  - zero dwell transitions immediately;
  - one update emits at most one event;
  - non-finite timestamp rejected;
  - equal timestamps accepted without advancing ENTER/CHANGE/EXIT dwell;
  - decreasing timestamp rejected without changing timestamp history, stable state, candidate, or candidate start;
  - reset allows a fresh timestamp sequence and returns stable state to UNKNOWN.

- [ ] **Step B3: Run tests RED**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_gesture_stabilizer.py -q
```

- [ ] **Step B4: Implement stabilizer with one candidate label + candidate-start timestamp**

Do not use frame counts for dwell.

- [ ] **Step B5: Run stabilizer tests GREEN**

- [ ] **Step B6: Run A+B gesture tests and full suite**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py -q
.\.venv\Scripts\python.exe -m pytest -q
```

- [ ] **Step B7: Commit**

```text
feat: add temporal gesture stabilizer
```

---

# Task C: Offline Evaluation and CLI

**Branch:** `agent-c/gesture-evaluation-v0.2` from accepted Agent A HEAD  
**May run in parallel with Agent B.**

**Files:**
- Create: `src/musicpower/gesture/evaluation.py`
- Create: `src/musicpower/gesture_eval.py`
- Modify: `src/musicpower/gesture/__init__.py`
- Create: `tests/test_gesture_evaluation.py`

**Interfaces:**
- Consumes:
  - `musicpower.vision.storage.load_sample(metadata_path: Path) -> CapturedSample`
  - `CapturedSample.label`
  - `CapturedSample.features`
  - `recognize_gesture()`
- Produces:
  - `EvaluationReport`
  - `evaluate_samples(...)`
  - `evaluate_directory(...)`
  - CLI `python -m musicpower.gesture_eval --data-dir ...`

### Exact class order

Ground-truth rows:
```python
(
    GestureLabel.OPEN_PALM,
    GestureLabel.FIST,
    GestureLabel.VICTORY,
    GestureLabel.INDEX_UP,
)
```

Prediction columns:
```python
(
    GestureLabel.OPEN_PALM,
    GestureLabel.FIST,
    GestureLabel.VICTORY,
    GestureLabel.INDEX_UP,
    GestureLabel.UNKNOWN,
)
```

Confusion matrix shape is exactly `(4, 5)`.

### Preferred library API

```python
@dataclass(frozen=True)
class EvaluationReport:
    total: int
    correct: int
    accuracy: float
    unknown_predictions: int
    unknown_rate: float
    per_class_total: Mapping[GestureLabel, int]
    per_class_correct: Mapping[GestureLabel, int]
    per_class_accuracy: Mapping[GestureLabel, float]
    confusion_matrix: np.ndarray
```

```python
def evaluate_samples(
    metadata_paths: Sequence[Path],
    config: GestureRecognizerConfig = GestureRecognizerConfig(),
) -> EvaluationReport:
    ...
```

```python
def evaluate_directory(
    data_dir: Path,
    config: GestureRecognizerConfig = GestureRecognizerConfig(),
) -> EvaluationReport:
    ...
```

### Directory semantics

- `data_dir` must exist and be a directory.
- Only direct-child `*.json` entries.
- Sort by filename before loading.
- Use `load_sample()` for every record.
- Missing root → `FileNotFoundError` naming path.
- Existing non-directory root → `ValueError` naming path.
- Empty directory → zero-valued deterministic report.
- Stored labels must match the four supported strings exactly.
- `"open_palm"`, `" OPEN_PALM "`, `"UNKNOWN"`, custom labels, etc. are evaluator errors.

- [ ] **Step C1: Write report/evaluation tests**
  Required:
  - all-correct set;
  - deliberate wrong prediction;
  - deliberate `UNKNOWN` prediction;
  - total/correct/accuracy;
  - unknown count/rate;
  - per-class totals/correct/accuracy;
  - exact `(4,5)` ordering;
  - class absent from dataset → class accuracy `0.0`;
  - empty directory → total 0, accuracy 0, unknown rate 0;
  - direct-child sorted load order;
  - nested JSON ignored;
  - unsupported exact/case/whitespace labels fail and identify sample;
  - corrupt JSON/NPZ failure from `load_sample()` propagates with responsible path context;
  - missing root and non-directory root fail explicitly.

Use real temporary v0.1 sample pairs produced through `save_sample()` where practical; do not hand-roll a second storage parser.

- [ ] **Step C2: Run library tests RED**

- [ ] **Step C3: Implement `EvaluationReport`, `evaluate_samples`, `evaluate_directory`**

Do not apply temporal stabilization to isolated stored samples.

- [ ] **Step C4: Run library tests GREEN**

- [ ] **Step C5: Write CLI tests**
  Required:
  - `--data-dir` default is `data/samples`;
  - successful empty/non-empty report returns 0 and prints totals, accuracy, unknown rate, per-class accuracy, column order and matrix;
  - missing/non-directory/corrupt input returns nonzero, prints a clear error to stderr, and does not print a traceback.

- [ ] **Step C6: Implement `src/musicpower/gesture_eval.py`**

Suggested public functions:
```python
def build_parser() -> argparse.ArgumentParser: ...
def main(argv: Sequence[str] | None = None) -> int: ...
```

- [ ] **Step C7: Run C tests and full suite**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_gesture_evaluation.py -q
.\.venv\Scripts\python.exe -m pytest -q
```

- [ ] **Step C8: Commit**

```text
feat: add offline gesture evaluation
```

---

# Task D: Realtime Integration and Debug UI

**Branch:** `agent-d/gesture-runtime-v0.2` from accepted Agent B HEAD

**Files:**
- Modify: `src/musicpower/app.py`
- Modify: `src/musicpower/vision/debug_view.py`
- Create: `tests/test_gesture_pipeline.py`

**Interfaces:**
- Consumes:
  - `recognize_gesture()`
  - `unknown_prediction()`
  - `GestureStabilizer`
  - `GestureUpdate`
- Preserves:
  - v0.1 camera/latest-frame behavior;
  - `MotionEstimator`;
  - `CaptureController`;
  - sample save semantics;
  - Space debounce;
  - Q/q/Esc exit;
  - model preflight and cleanup.

### Runtime flow per newly processed camera sequence

Valid hand:
```text
tracker
→ HandFrame
→ MotionEstimator
→ HandFeatures
→ recognize_gesture(features)
→ stabilizer.update(prediction, frame.timestamp_s)
```

No hand or invalid landmark observation:
```text
motion_estimator.reset()
capture_controller.update(None, frame.timestamp_s)
unknown_prediction()
→ stabilizer.update(..., frame.timestamp_s)
```

A missing hand does **not** reset the gesture stabilizer.

There must be exactly one stabilizer update per processed new camera observation and none while replaying/no-new-frame polling.

**CR-002 runtime regression:** Distinct new `CameraFrame.sequence` values may have equal `timestamp_s`. Both observations must be processed through the application harness and stabilizer without advancing dwell time for the duplicate timestamp. Repeated/older sequences and no-new-frame polling remain ignored.

### Debug API extension

Preserve existing positional call compatibility by adding the new value as a final optional argument:

```python
def render_debug_frame(
    bgr: np.ndarray,
    hand_frame: HandFrame | None,
    features: HandFeatures | None,
    capture_state: CaptureState,
    active_label: str,
    fps: float,
    message: str | None = None,
    gesture_update: GestureUpdate | None = None,
) -> np.ndarray:
    ...
```

When `gesture_update` is present, render:

```text
Raw gesture: <label>
Score: <heuristic numeric value>
Stable gesture: <label>
Index: <state>
Middle: <state>
Ring: <state>
Pinky: <state>
```

If `event` is present, also show a compact event line.

Do not use the word `probability`.

When no hand exists, runtime supplies an UNKNOWN prediction with all finger states ambiguous; no stale known raw gesture/finger geometry may remain.

- [ ] **Step D1: Write camera-free runtime tests**
  Required:
  - recognizer/stabilizer invoked once per new valid camera sequence;
  - no invocation for repeated/no-new camera sequence;
  - CR-002: distinct new sequences with equal `frame.timestamp_s` both reach the recognizer/stabilizer, preserve the camera timebase, do not accelerate dwell, and clean up normally;
  - no-hand frame feeds UNKNOWN and does not call recognizer on stale features;
  - invalid-landmark path behaves as no hand;
  - sustained no hand permits EXIT through normal release dwell rather than reset;
  - v0.1 capture still receives `None` on no hand and real features on valid hand;
  - accepted sample still saves exactly once;
  - Space behavior remains independent of gesture state;
  - resource cleanup remains intact.

- [ ] **Step D2: Run runtime tests RED**

- [ ] **Step D3: Integrate recognizer/stabilizer into `app.py`**

Instantiate one `GestureStabilizer` for the runtime session. Do not add new CLI flags in v0.2.

- [ ] **Step D4: Write debug-view tests**
  Required:
  - all required gesture fields displayed;
  - score text is not labeled probability;
  - known raw/stable state displayed;
  - UNKNOWN/all-ambiguous displayed on no hand;
  - event line for ENTER/CHANGE/EXIT;
  - existing landmark drawing and no-stale-feature behavior remain unchanged;
  - input frame/features/update are not mutated.

- [ ] **Step D5: Extend `render_debug_frame()`**

Keep the existing OpenCV debug UI; no Qt/PySide migration.

- [ ] **Step D6: Run D tests GREEN**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_gesture_pipeline.py -q
```

- [ ] **Step D7: Run complete suite**

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall src tests
```

- [ ] **Step D8: Commit**

```text
feat: integrate realtime gesture engine
```

---

# Task I: Integration, Reconciliation, Documentation, Final Automated Gate

**Branch:** `agent-i/gesture-v0.2-integration` from accepted Agent D HEAD

**Inputs:**
- accepted Agent D HEAD, containing A+B+D lineage;
- accepted Agent C HEAD, branched from A.

**Files:**
- Integrate C's evaluation/CLI files and tests.
- Modify: `README.md`
- Create: `docs/agent-reports/gesture-engine-v0.2-integration.md`
- Generate untracked final review ZIP/manifest/diff.

## I1. Merge topology

- [ ] Verify Agent D contains accepted A and B commits.
- [ ] Verify Agent C descends from the exact accepted A commit.
- [ ] Verify expected changed-path intersection between C and D is limited to `src/musicpower/gesture/__init__.py`.
- [ ] Merge Agent C into integration branch without rebasing shared branches or force pushing.
- [ ] Resolve `__init__.py` export reconciliation only; any semantic conflict elsewhere is `BLOCKED_CONTRACT_DRIFT`.

## I2. Integrated tests

- [ ] Run focused gesture suite:
```powershell
.\.venv\Scripts\python.exe -m pytest `
  tests/test_gesture_models.py `
  tests/test_gesture_recognizer.py `
  tests/test_gesture_stabilizer.py `
  tests/test_gesture_evaluation.py `
  tests/test_gesture_pipeline.py -q
```

- [ ] Run complete suite:
```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall src tests
```

- [ ] Import smoke:
```powershell
.\.venv\Scripts\python.exe -c "import musicpower; import musicpower.app; import musicpower.gesture; import musicpower.gesture_eval; print('gesture v0.2 imports OK')"
```

## I3. README

Document:
- v0.2 gesture vocabulary;
- `UNKNOWN`;
- heuristic score is not probability;
- 120 ms activation / 180 ms release defaults;
- realtime launch remains the existing app command;
- evaluation command:
  ```text
  python -m musicpower.gesture_eval --data-dir data/samples
  ```
- supported evaluator ground-truth labels are exact;
- v0.1 capture remains available;
- no ML/music/personalization yet;
- relative/non-metric landmark coordinate limitation;
- model file remains external/untracked;
- hard-link filesystem limitation for captured sample storage remains.

No unmeasured accuracy or latency claim.

## I4. Clean-environment verification

Create a fresh isolated Python 3.11 environment from the known working runtime, install:

```text
-e ".[dev]"
```

Then run:
- `pip check`;
- complete pytest suite;
- `compileall`;
- import smoke;
- audit exactly one OpenCV provider;
- record Python, MediaPipe, OpenCV provider/cv2, NumPy, pytest versions.

Do not reuse the normal `.venv` as proof of clean installation.

## I5. Contract audit

Read source + design + implementation + README and explicitly audit:

A. Gesture labels  
B. Finger state thresholds/equalities  
C. Degenerate geometry  
D. Score semantics  
E. Stabilizer dwell semantics  
F. Timestamp/reset behavior  
G. Hand-loss integration  
H. Evaluator class/matrix ordering  
I. Runtime no-stale/no-replay behavior  
J. v0.1 capture/storage preservation  
K. Non-goals / absence of accidental ML/music scope

Any contradiction is a blocker, not a documentation footnote.

## I6. Final review package

Create a final read-only review package containing at least:
- `pyproject.toml`
- `README.md`
- approved v0.2 design and implementation docs;
- roadmap;
- gesture package;
- `gesture_eval.py`;
- modified app/debug files;
- all v0.2 tests;
- relevant unchanged v0.1 contracts (`vision/models.py`, `capture.py`, `storage.py`);
- A/B/C/D/I reports;
- whole-stack diff from `V0_2_BASELINE_SHA` to integration HEAD.

Generate:
- `docs/agent-reports/gesture-engine-v0.2-final-review.zip`
- `docs/agent-reports/gesture-engine-v0.2-final-review.sha256.txt`
- `docs/agent-reports/gesture-engine-v0.2-final-diff.txt`

ZIP and manifest remain uncommitted. Verify:
- exact allowlist;
- no duplicate names;
- no absolute paths or `..`;
- CRC;
- archived SHA256 matches current files;
- HEAD unchanged by packaging.

---

# Review / Dependency Gates

The coordinator must not blindly advance dependencies.

```text
Documentation freeze
      ↓
Agent A
      ↓ independent review / ACCEPT
      ├───────────────┐
      ↓               ↓
Agent B             Agent C
      ↓ review         ↓ review
Agent D               │
      ↓ review         │
      └───────┬────────┘
              ↓
           Agent I
              ↓
     independent whole-stack review
              ↓
       manual Windows acceptance
              ↓
        merge to main
```

- Agent B and Agent C may run in parallel only after Agent A is accepted.
- Agent D waits for accepted B.
- Agent I waits for accepted C and D.
- If any agent discovers a shared-contract defect, stop dependent branches and issue a centrally approved contract revision before continuing.
- One worktree has one mutation owner.

---

# Per-Agent Review Artifact Rule

After A/B/C/D, each agent must:
1. commit implementation/tests;
2. run its focused tests and full suite;
3. create a concise tracked report under `docs/agent-reports/`;
4. prepare an untracked review ZIP containing changed source/tests, relevant contracts, report, and diff against its baseline;
5. provide ZIP SHA256 and exact branch/HEAD;
6. leave review ZIP/manifest uncommitted.

Do not merge a task merely because its own agent reports PASS; coordinator review is a separate gate.

---

# Manual Windows Acceptance After Independent Whole-Stack Review

Use the same official MediaPipe model already accepted for v0.1 unless deliberately changed:

```text
models/hand_landmarker.task
SHA256:
FBC2A30080C3C557093B5DDFC334698132EB341044CCEE322CCF8BCF3607CDE1
```

Run the normal application and verify:

1. `OPEN_PALM` reaches stable `OPEN_PALM`.
2. `FIST` reaches stable `FIST`.
3. `VICTORY` reaches stable `VICTORY`.
4. `INDEX_UP` reaches stable `INDEX_UP`.
5. An unsupported/ambiguous pose displays raw/stable `UNKNOWN` as appropriate.
6. A brief disturbance shorter than dwell does not immediately change stable state.
7. Holding a different valid gesture long enough produces deterministic `CHANGE`.
8. Removing the hand long enough produces `EXIT` and stable `UNKNOWN`.
9. Overlay displays raw gesture, heuristic score, stable gesture, and all four finger states.
10. Existing v0.1 Space capture/storage still creates exactly one JSON+NPZ pair for stable capture and rejects unstable capture.

Any threshold change discovered during manual acceptance requires:
- code/config change;
- regression test;
- renewed automated review;
- repeat of affected manual checks.

Do not tune values silently during acceptance.

---

# Final Acceptance and Publication

After:
- all agent gates pass;
- final review ZIP is independently inspected;
- no Critical/Important findings remain;
- manual Windows checks are 10/10 PASS;

then create the v0.2 acceptance record and fast-forward/merge the accepted integration branch to `main` using a separate publication prompt.

Do not tag a release unless separately requested.

Do not start Gesture ML v0.3 until Gesture Engine v0.2 is accepted.
