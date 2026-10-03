# MusicPower Gesture Engine v0.2 — Design Specification

**Date:** 2026-10-02  
**Status:** Draft for user review  
**Project baseline:** MusicPower Vision Core v0.1  
**Current accepted main:** `d631496eacb0c5d9f53caaaa37ee89785bc2ba4e`  
**Accepted Vision Core source:** `7d6782b7684b595443058022f57e01e61aba49ec`

---

## 1. Goal

Build the first deterministic gesture-recognition layer on top of the accepted MusicPower Vision Core v0.1.

Gesture Engine v0.2 consumes the existing `HandFeatures` contract and recognizes four static gestures:

- `OPEN_PALM`
- `FIST`
- `VICTORY`
- `INDEX_UP`

All other or ambiguous hand configurations produce:

- `UNKNOWN`

The milestone also adds temporal stabilization, deterministic gesture transition events, debug visualization of raw/stable gesture state, and offline evaluation against explicitly labeled samples recorded by Vision Core.

The purpose of v0.2 is to establish an explainable, reproducible baseline before introducing a trainable classifier.

---

## 2. Baseline and architectural boundary

Vision Core v0.1 is treated as accepted and read-only unless a concrete integration defect is independently proven.

Gesture Engine consumes:

```text
HandFeatures
```

and must not depend directly on:

- MediaPipe objects;
- OpenCV tracking internals;
- camera capture internals;
- JSON/NPZ implementation details except through the accepted `load_sample()` API.

Core flow:

```text
Webcam
  ↓
Vision Core v0.1
  ↓
HandFeatures
  ↓
Finger State Extractor
  ↓
Geometric Gesture Recognizer
  ↓
GesturePrediction
  ↓
Temporal Gesture Stabilizer
  ↓
Stable Gesture + Gesture Event
  ↓
Debug UI / future MusicController
```

Offline evaluation:

```text
JSON + NPZ sample
      ↓
load_sample()
      ↓
HandFeatures
      ↓
Geometric Gesture Recognizer
      ↓
predicted label
      ↓
ground-truth comparison
      ↓
EvaluationReport
```

---

## 3. Non-goals

Explicitly excluded from Gesture Engine v0.2:

- MLP or other trainable gesture classifier;
- PyTorch;
- ONNX Runtime;
- HaGRID training;
- dynamic gestures;
- swipe/circle/rotation recognition;
- personalized training;
- EWC or continual learning;
- Gemma/Gemini;
- MIDI;
- FluidSynth or music synthesis;
- MusicController;
- multiple simultaneous hands;
- metric/anatomical 3D reconstruction;
- automatic threshold optimization from the evaluation set.

Trainable recognition is deferred to **Gesture ML v0.3**.

---

## 4. Package boundary

New gesture-specific code should live outside the accepted `vision` feature-extraction implementation.

Preferred structure:

```text
src/musicpower/
  gesture/
    __init__.py
    models.py
    recognizer.py
    stabilizer.py
    evaluation.py
```

Existing integration files may later consume the new package:

```text
src/musicpower/app.py
src/musicpower/vision/debug_view.py
README.md
```

Vision Core modules such as `features.py`, `motion.py`, `capture.py`, `storage.py`, `tracker.py`, and their public contracts are not to be redesigned for v0.2.

---

## 5. Gesture labels

Public enum:

```python
class GestureLabel(str, Enum):
    OPEN_PALM = "OPEN_PALM"
    FIST = "FIST"
    VICTORY = "VICTORY"
    INDEX_UP = "INDEX_UP"
    UNKNOWN = "UNKNOWN"
```

`UNKNOWN` is a first-class output state.

The recognizer must never be forced to choose one of the four known gestures when the geometry does not satisfy a complete rule.

---

## 6. Finger states

For v0.2, recognition uses four fingers:

- index;
- middle;
- ring;
- pinky.

The thumb is intentionally excluded from the required class rules in v0.2 because its apparent geometry varies more strongly with palm orientation and is unnecessary to distinguish the initial four classes.

Public enum:

```python
class FingerState(str, Enum):
    EXTENDED = "EXTENDED"
    CURLED = "CURLED"
    AMBIGUOUS = "AMBIGUOUS"
```

Public state container:

```python
@dataclass(frozen=True)
class FingerStates:
    index: FingerState
    middle: FingerState
    ring: FingerState
    pinky: FingerState
```

---

## 7. Input features used by the baseline

The recognizer uses the accepted `HandFeatures` fields:

- `joint_angles_rad`;
- `normalized_landmarks`.

The angle order is inherited unchanged from Vision Core:

```text
0  thumb_mcp
1  thumb_ip
2  index_pip
3  index_dip
4  middle_pip
5  middle_dip
6  ring_pip
7  ring_dip
8  pinky_pip
9  pinky_dip
```

Gesture Engine v0.2 must not reinterpret these values as exact anatomical 3D angles.

They are deterministic geometric features in the accepted normalized image-landmark feature space.

---

## 8. Finger-state extraction

### 8.1 Prototype thresholds

Initial baseline thresholds:

```python
extended_min_rad = 2.60
curled_max_rad = 2.20
min_segment_length = 1e-4
```

These are prototype tuning defaults, not scientific constants.

They must be configurable through an immutable configuration object rather than scattered magic numbers.

Suggested contract:

```python
@dataclass(frozen=True)
class GestureRecognizerConfig:
    extended_min_rad: float = 2.60
    curled_max_rad: float = 2.20
    min_segment_length: float = 1e-4
```

Validation:

```text
0 < curled_max_rad < extended_min_rad < π
min_segment_length > 0 and finite
```

Invalid configuration raises `ValueError`.

### 8.2 Degenerate geometry guard

A zero fallback angle from Vision Core must not be automatically interpreted as a legitimate curled finger when the underlying geometry is degenerate.

For each finger, the recognizer checks the three consecutive normalized landmark segment lengths:

```text
MCP → PIP
PIP → DIP
DIP → TIP
```

If any required segment length is below `min_segment_length`, the finger state is:

```text
AMBIGUOUS
```

This guard uses `normalized_landmarks` and does not modify Vision Core.

### 8.3 Bend value

For each of the four fingers:

```text
bend_angle = min(PIP angle, DIP angle)
```

Classification:

```text
bend_angle >= extended_min_rad
→ EXTENDED

bend_angle <= curled_max_rad
→ CURLED

otherwise
→ AMBIGUOUS
```

This means a finger is considered extended only when both monitored joints are sufficiently straight, while a clearly bent monitored joint is enough to mark the finger as curled.

---

## 9. Initial gesture rules

Frozen v0.2 rule table:

| Gesture | Index | Middle | Ring | Pinky |
|---|---|---|---|---|
| `OPEN_PALM` | EXTENDED | EXTENDED | EXTENDED | EXTENDED |
| `FIST` | CURLED | CURLED | CURLED | CURLED |
| `VICTORY` | EXTENDED | EXTENDED | CURLED | CURLED |
| `INDEX_UP` | EXTENDED | CURLED | CURLED | CURLED |

Any state tuple not matching exactly one row returns:

```text
UNKNOWN
```

Examples that must remain `UNKNOWN`:

- only middle finger extended;
- index and ring extended;
- three fingers extended;
- any required finger `AMBIGUOUS`;
- partially bent pose between configured thresholds.

No class priority is required because the four rule rows are mutually exclusive.

---

## 10. Gesture prediction contract

Public prediction:

```python
@dataclass(frozen=True)
class GesturePrediction:
    label: GestureLabel
    score: float
    fingers: FingerStates
```

Requirements:

- `score` is finite;
- `0.0 <= score <= 1.0`;
- it is a heuristic geometry confidence, **not a calibrated probability**.

### 10.1 Known-gesture score

For a finger classified `EXTENDED`:

```text
confidence =
0.5 + 0.5 × clamp(
    (bend_angle - extended_min_rad) /
    (π - extended_min_rad),
    0,
    1
)
```

For a finger classified `CURLED`:

```text
confidence =
0.5 + 0.5 × clamp(
    (curled_max_rad - bend_angle) /
    curled_max_rad,
    0,
    1
)
```

For a recognized known gesture:

```text
gesture score = minimum confidence of the four required finger states
```

Therefore a known rule match has a heuristic score in `[0.5, 1.0]`.

### 10.2 UNKNOWN score

`UNKNOWN` uses:

```text
score = 0.0
```

v0.2 does not attempt to estimate a probabilistic confidence for unknown poses.

---

## 11. Geometric recognizer API

Preferred pure API:

```python
def recognize_gesture(
    features: HandFeatures,
    config: GestureRecognizerConfig = GestureRecognizerConfig(),
) -> GesturePrediction:
    ...
```

Properties:

- deterministic;
- no mutable global state;
- no camera dependency;
- no MediaPipe dependency;
- no OpenCV dependency;
- does not mutate `HandFeatures`;
- identical input/config gives identical output.

---

## 12. Temporal stabilization

Raw frame-by-frame gesture labels are not used directly as stable application state.

A separate temporal stabilizer suppresses one-frame or short-lived misclassifications.

### 12.1 Configuration

```python
@dataclass(frozen=True)
class GestureStabilizerConfig:
    activation_dwell_s: float = 0.12
    release_dwell_s: float = 0.18
    min_known_score: float = 0.50
```

Validation:

- dwell values finite and `>= 0`;
- `0 <= min_known_score <= 1`.

These are prototype defaults, not universal perceptual constants.

### 12.2 Effective raw label

A known prediction is eligible only when:

```text
prediction.score >= min_known_score
```

Otherwise it is treated by the stabilizer as:

```text
UNKNOWN
```

A prediction already labeled `UNKNOWN` remains `UNKNOWN`.

---

## 13. Stable-state semantics

Initial stable state:

```text
UNKNOWN
```

Candidate state stores:

- candidate label;
- time at which the current uninterrupted candidate began.

### 13.1 ENTER

When stable state is `UNKNOWN` and the same eligible known label remains continuously observed for at least:

```text
activation_dwell_s
```

stable state becomes that label.

Event:

```text
ENTER
```

### 13.2 Maintain

When effective raw label equals current stable known label:

- stable state remains unchanged;
- any competing candidate is cleared;
- no event is emitted.

### 13.3 CHANGE

When stable state is known gesture A and a different eligible known gesture B remains continuously observed for at least:

```text
activation_dwell_s
```

stable state becomes B.

Event:

```text
CHANGE
```

from A to B.

### 13.4 EXIT

When stable state is a known gesture and `UNKNOWN` remains continuously observed for at least:

```text
release_dwell_s
```

stable state becomes:

```text
UNKNOWN
```

Event:

```text
EXIT
```

### 13.5 Candidate interruption

If the effective raw label changes before the applicable dwell time expires:

- the previous candidate is discarded;
- a new candidate interval starts for the new effective raw label.

Thus a brief `UNKNOWN` between otherwise stable observations does not immediately force `EXIT`.

---

## 14. Stabilizer time contract

Public update timestamps are in seconds and must be finite and non-decreasing.

After the first update, `timestamp[n] >= timestamp[n-1]` is required. Equal consecutive timestamps are valid and contribute zero elapsed dwell time. Dwell remains measured from the first uninterrupted candidate observation; duplicate timestamps cannot accelerate a transition.

A non-finite or decreasing timestamp is rejected before any state mutation and raises:

```text
ValueError
```

The stabilizer must not fabricate elapsed time or silently repair invalid timestamps.

**CR-002:** Manual Windows acceptance exposed duplicate adjacent `CameraFrame.timestamp_s` values. The stabilizer contract is aligned with Vision Core: monotonic feature timestamps need not be strictly distinct. Runtime continues to pass the original `frame.timestamp_s` without synthesizing unique timestamps.

Suggested API:

```python
class GestureStabilizer:
    def __init__(
        self,
        config: GestureStabilizerConfig = GestureStabilizerConfig(),
    ):
        ...

    def update(
        self,
        prediction: GesturePrediction,
        timestamp_s: float,
    ) -> GestureUpdate:
        ...

    def reset(self) -> None:
        ...
```

`reset()` returns internal state to initial `UNKNOWN` without emitting an event.

Application hand loss should normally be represented by raw `UNKNOWN` predictions on each new camera observation so release dwell semantics remain observable, rather than resetting the stabilizer on every missing hand frame.

---

## 15. Event contracts

```python
class GestureEventType(str, Enum):
    ENTER = "ENTER"
    CHANGE = "CHANGE"
    EXIT = "EXIT"
```

```python
@dataclass(frozen=True)
class GestureEvent:
    type: GestureEventType
    timestamp_s: float
    previous: GestureLabel
    current: GestureLabel
```

Required semantics:

```text
ENTER:
previous = UNKNOWN
current = new known gesture

CHANGE:
previous = old known gesture
current = new known gesture

EXIT:
previous = old known gesture
current = UNKNOWN
```

Per update, at most one event may be emitted.

---

## 16. Stabilizer output

Suggested contract:

```python
@dataclass(frozen=True)
class GestureUpdate:
    timestamp_s: float
    raw: GesturePrediction
    stable_label: GestureLabel
    event: GestureEvent | None
```

This separates:

- what the geometric recognizer sees now;
- what the application considers stable;
- whether a transition occurred.

This contract is intentionally suitable for a future `MusicController`.

---

## 17. Hand-loss integration

For every newly processed camera frame:

### Valid hand

```text
HandFeatures
→ recognize_gesture()
→ stabilizer.update()
```

### No valid hand

Application constructs an `UNKNOWN` raw prediction for the processed observation and feeds it to the stabilizer.

Old hand geometry must not remain displayed as current.

Vision Core's `MotionEstimator` hand-loss behavior remains unchanged.

---

## 18. Debug interface extension

The existing debug window remains OpenCV-based.

Add a compact gesture block:

```text
Raw gesture: VICTORY
Score: 0.87
Stable gesture: VICTORY

Index:  EXTENDED
Middle: EXTENDED
Ring:   CURLED
Pinky:  CURLED
```

If a transition occurs, an optional short status line may show:

```text
Gesture event: ENTER VICTORY
```

or:

```text
Gesture event: VICTORY → INDEX_UP
```

Requirements:

- no probability wording for heuristic score;
- no metric 3D wording;
- `UNKNOWN` must be visible rather than hidden;
- hand-loss state must not show stale known raw geometry.

---

## 19. Offline evaluation

Evaluation operates on labeled samples already stored by Vision Core.

The evaluator uses:

```python
load_sample()
```

and must not duplicate JSON/NPZ parsing logic.

### 19.1 Ground-truth labels

Supported ground-truth labels are exactly:

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
```

An unsupported stored label is an explicit evaluation error in v0.2.

It must not silently become `UNKNOWN`, be skipped, or be counted as a known class.

### 19.2 Evaluation mode

Each stored accepted sample is an independent static sample.

Offline static evaluation uses the raw geometric recognizer only.

The temporal stabilizer is not applied to isolated sample records because they do not contain the original time sequence.

---

## 20. Evaluation report

Suggested immutable report:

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

Confusion-matrix row order:

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
```

Column order:

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
UNKNOWN
```

Shape:

```text
(4, 5)
```

When `total == 0`:

```text
accuracy = 0.0
unknown_rate = 0.0
```

For a class with no ground-truth samples:

```text
per_class_accuracy = 0.0
```

The report must remain deterministic.

---

## 21. Evaluation dataset discovery

Given a sample directory:

- inspect direct-child `*.json` sample metadata files;
- process them in sorted filename order;
- load each through accepted Vision Core `load_sample()`.

Do not recursively crawl arbitrary directories in v0.2.

Malformed/corrupt samples propagate as explicit evaluation failures with the responsible path identified.

---

## 22. Evaluation CLI

A small dedicated entry point is preferred instead of overloading the realtime application.

Target invocation:

```text
python -m musicpower.gesture_eval --data-dir data/samples
```

Output should include at minimum:

- total;
- correct;
- accuracy;
- unknown rate;
- per-class accuracy;
- confusion matrix.

No training occurs.

No thresholds are automatically changed based on these results.

---

## 23. Calibration versus evaluation

Changing geometric thresholds after inspecting labeled samples makes those samples calibration/development data.

Therefore:

- v0.2 may use explicitly recorded samples to debug and calibrate initial thresholds;
- samples used to choose thresholds must not later be described as an independent final test set;
- a future comparative study must reserve a separate evaluation set.

The software does not need a train/validation framework in v0.2, but documentation must preserve this distinction.

---

## 24. Error handling

Gesture Engine must remain predictable for:

- ambiguous finger configurations;
- degenerate finger geometry;
- hand loss;
- low heuristic score;
- unsupported evaluator ground-truth label;
- empty evaluation directory;
- corrupt sample record;
- invalid stabilizer timestamps;
- invalid configuration values.

`UNKNOWN` is used for valid-but-unrecognized geometry.

Exceptions are used for malformed contracts/configuration/data rather than disguising corruption as `UNKNOWN`.

---

## 25. Deterministic testing strategy

All gesture unit tests must work without:

- webcam;
- MediaPipe runtime inference;
- `.task` model;
- network.

### Recognizer tests

Synthetic `HandFeatures` must cover:

- all four known rule rows;
- ambiguous configurations;
- degenerate finger segments;
- threshold equality;
- just-above / just-below thresholds;
- deterministic scores;
- no input mutation.

### Stabilizer tests

Use synthetic predictions and controlled timestamps:

- ENTER after dwell;
- no ENTER before dwell;
- CHANGE after dwell;
- EXIT after release dwell;
- transient unknown does not exit;
- candidate interruption resets dwell;
- low score behaves as unknown;
- exactly-on-boundary dwell behavior;
- equal timestamps accepted without advancing activation/change/release dwell;
- decreasing or non-finite timestamp rejected before state mutation;
- reset behavior;
- no duplicate events.

### Evaluation tests

Use temporary real v0.1 JSON+NPZ samples:

- correct predictions;
- wrong predictions;
- `UNKNOWN` predictions;
- confusion-matrix ordering;
- per-class metrics;
- deterministic file ordering;
- empty directory;
- unsupported ground-truth label;
- corrupt sample propagation.

Existing Vision Core tests must remain green.

---

## 26. Runtime integration testing

Camera-free integration tests must verify:

```text
HandFeatures
→ recognizer
→ stabilizer
→ debug state
```

For hand-loss observations:

```text
None
→ UNKNOWN prediction
→ release dwell
→ EXIT
```

The runtime must continue to process each camera sequence at most once, preserving the accepted v0.1 latest-frame architecture.

---

## 27. Manual acceptance procedure

After automated and independent review, verify on the same Windows target:

1. `OPEN_PALM` reaches stable `OPEN_PALM`.
2. `FIST` reaches stable `FIST`.
3. `VICTORY` reaches stable `VICTORY`.
4. `INDEX_UP` reaches stable `INDEX_UP`.
5. An intentionally unsupported/ambiguous finger configuration remains `UNKNOWN`.
6. A brief one-frame/short disturbance does not immediately change the stable label.
7. Holding a different valid gesture long enough produces a deterministic `CHANGE`.
8. Removing the hand long enough produces `EXIT` / stable `UNKNOWN`.
9. Debug overlay shows raw label, heuristic score, stable label, and four finger states.
10. Existing v0.1 capture/storage functionality still works.

Threshold tuning discovered during these checks must be recorded as a code/config change with regression tests rather than silently adjusted during the acceptance run.

---

## 28. Acceptance criteria

Gesture Engine v0.2 is accepted when:

1. all four known gestures have deterministic geometric rules;
2. unrecognized or ambiguous configurations return `UNKNOWN`;
3. degenerate finger geometry cannot masquerade as a valid curled state;
4. same `HandFeatures` + same config always produces the same prediction;
5. heuristic score is finite, bounded, and not presented as a probability;
6. temporal stabilizer suppresses short raw-label disturbances;
7. `ENTER`, `CHANGE`, and `EXIT` follow the frozen dwell semantics;
8. debug UI exposes raw/stable gesture state and finger states;
9. evaluator can load v0.1 samples without duplicating storage parsing;
10. evaluation reports accuracy, per-class results, unknown rate, and a `(4,5)` confusion matrix;
11. Vision Core v0.1 contracts remain unchanged;
12. the full previous test suite remains green;
13. new deterministic tests are green in a clean Python environment;
14. independent whole-stack review has no unresolved Critical/Important findings;
15. the manual v0.2 acceptance procedure passes on the target Windows machine.

---

## 29. Next milestone

After v0.2 acceptance:

### MusicPower Gesture ML v0.3

Use the same conceptual output contract:

```text
HandFeatures
→ trainable classifier
→ GesturePrediction
```

Then compare the trainable model against the frozen v0.2 geometric baseline on a separated evaluation dataset.

Only after that comparison should the project decide whether the ML recognizer should replace, complement, or fall back to the deterministic baseline.

Music synthesis and personalized continual learning remain later milestones.
