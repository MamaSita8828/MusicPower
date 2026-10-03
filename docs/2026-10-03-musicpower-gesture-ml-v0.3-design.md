# MusicPower Gesture ML v0.3 — Design Specification

**Date:** 2026-10-03  
**Status:** Draft for user review  
**Project purpose:** coursework prototype and demonstration  
**Current accepted milestone:** Gesture Engine v0.2  
**Current accepted main:** `f69faf9b1be39800bd6c0295c01cdadffa30ac2a`

---

## 1. Goal

Gesture ML v0.3 adds a small trainable static-gesture classifier on top of the already accepted MusicPower `HandFeatures` representation.

The milestone answers one practical coursework question:

> Does a small ML classifier recognize the four MusicPower static gestures better or more robustly than the frozen deterministic rules from v0.2?

The existing v0.2 geometric recognizer remains intact and becomes the comparison baseline.

v0.3 does not attempt to solve personalization, continual learning, dynamic gestures, or music generation.

---

## 2. Coursework scope

MusicPower is being completed as a coursework project rather than developed as a long-term research platform.

The practical remaining roadmap is therefore:

```text
v0.1 Vision Core        ACCEPTED
v0.2 Gesture Engine     ACCEPTED
v0.3 Gesture ML         CURRENT DESIGN
v0.4 Music Engine
v0.5 Final UI / Demo
v1.0 Coursework Release
```

Personalization, EWC, continual learning, and broader co-adaptive research are not required implementation milestones for the coursework release. They may be mentioned later as possible future work.

---

## 3. Frozen v0.2 baseline

The following v0.2 behavior remains frozen:

- `OPEN_PALM`
- `FIST`
- `VICTORY`
- `INDEX_UP`
- `UNKNOWN`
- deterministic geometric rules;
- `FingerStates`;
- temporal `ENTER / CHANGE / EXIT`;
- default dwell behavior;
- Vision Core tracking/features;
- capture/storage behavior;
- CR-002 non-decreasing timestamps;
- CR-003 camera shutdown lifecycle.

The ML subsystem must not require changing v0.2 rule semantics.

---

## 4. High-level architecture

Training:

```text
Local guided dataset
        +
optional public dataset
        ↓
same MediaPipe / Vision Core feature pipeline
        ↓
82-dimensional static feature vector
        ↓
StandardScaler
        ↓
MLPClassifier
        ↓
4 known gesture classes
        ↓
UNKNOWN rejection threshold
        ↓
saved ML model artifact
```

Runtime:

```text
HandFeatures
     ↓
rules backend  OR  ML backend
     ↓
GesturePrediction
     ↓
existing temporal stabilizer
     ↓
Stable Gesture / Gesture Event
```

Evaluation:

```text
Local Session 2 test data
      ↓
Frozen Rules v0.2
        VS
ML v0.3
      ↓
Accuracy
Macro-F1
Confusion Matrix
UNKNOWN behavior
```

---

## 5. Recognized classes

The known ML classes are exactly:

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
```

`UNKNOWN` is not a fifth trained class in v0.3.

Instead:

```text
max known-class score < unknown_threshold
→ UNKNOWN
```

This keeps the model small and the rejection mechanism easy to explain in a coursework defense.

---

## 6. Local participants

Local collection uses three anonymous participant IDs:

```text
P01
P02
P03
```

No real participant names are stored in the MusicPower repository or dataset metadata.

Each participant completes:

```text
S01
S02
```

for a total of:

```text
3 participants × 2 sessions = 6 sessions
```

The participants have agreed to image recording for the project.

Metadata stores only:

```text
consent_confirmed: true
```

No signature, real name, phone number, email address, or other identity information is required.

---

## 7. Session duration and target size

Each session may take approximately:

```text
20–30 minutes maximum available time
```

The collector targets approximately:

```text
OPEN_PALM    30 accepted samples
FIST         30 accepted samples
VICTORY      30 accepted samples
INDEX_UP     30 accepted samples
UNKNOWN      30 accepted samples
```

Target:

```text
150 accepted samples / session
```

Approximate local corpus:

```text
3 × 2 × 150 = 900 accepted samples
```

The exact final count may be slightly lower if a session is stopped early. Training/evaluation reports must use actual counts rather than assuming 900.

---

## 8. Guided collection protocol

Dataset collection is automatic and guided.

Target command:

```text
python -m musicpower.collect_dataset \
  --participant P01 \
  --session S01 \
  --data-dir data/gesture_ml
```

The participant is not expected to press `Space` for every sample.

The collector presents the current requested gesture and condition and automatically saves stable samples.

Known-gesture conditions:

```text
NEAR_FRONT
MID_FRONT
FAR_FRONT
MID_LEFT
MID_RIGHT
```

Target:

```text
6 accepted samples per condition
× 5 conditions
= 30 samples per known gesture
```

The distances are guided user instructions, not measured physical distances.

For `UNKNOWN`, the collector uses simple prompts such as:

```text
THREE_FINGERS
MIDDLE_ONLY
OTHER_UNSUPPORTED
```

All of these are stored with:

```text
label = UNKNOWN
```

Their prompt/condition is stored separately for diagnostics.

---

## 9. Automatic sample acceptance

The collector reuses the accepted Vision Core concepts:

- current hand only;
- normalized landmarks;
- geometry features;
- stability window;
- stable sample acceptance;
- medoid representative pose.

The collector must not use the v0.2 gesture recognizer to decide the ground-truth label.

Ground truth is determined by the guided protocol:

```text
current requested block = stored label
```

This prevents the model/rules from labeling their own training data.

After each accepted sample, the collector enforces a configurable minimum spacing between accepted samples so that consecutive saved records are not simply adjacent frames from the same instant.

Default target:

```text
min_accept_interval_s = 0.8
```

This is a collection-diversity heuristic, not a scientific constant.

---

## 10. Collector UI

The collector remains OpenCV-based for v0.3.

Required overlay:

```text
Participant: P01
Session: S01

Gesture: VICTORY
Condition: MID_LEFT

Accepted: 14 / 30
Stable: YES / NO
```

Controls:

```text
Q / Esc → exit safely
```

Optional block navigation controls may be added if useful, but automatic collection is the normal workflow.

No Qt/PySide migration is required in v0.3.

---

## 11. Dataset contents

For every accepted local sample, save:

1. full original BGR camera frame as an image;
2. `HandFeatures`;
3. raw/normalized landmark data needed for reproducibility;
4. metadata.

The full frame must correspond to the same representative observation used for the stored feature sample.

A raw frame from a different point in the capture window is not acceptable.

---

## 12. Dataset privacy and Git policy

The local dataset is private project data.

The complete collection root must be excluded from Git:

```text
data/gesture_ml/
```

Raw frames must not appear in:

- Git history;
- agent review ZIPs;
- normal source-control commits;
- public coursework source archives unless explicitly chosen later.

Model training/evaluation code must work from the local dataset path.

---

## 13. Local sample metadata

Each local sample stores at least:

```text
schema_version
sample_id
participant_id
session_id
consent_confirmed
label
condition
capture_timestamp_s
feature_timestamp_s
image_file
numeric_file
```

Useful optional diagnostics may include accepted stability metrics already available from Vision Core.

Required participant/session values for the planned coursework dataset:

```text
participant_id ∈ {P01, P02, P03}
session_id ∈ {S01, S02}
```

The schema must not contain real names.

---

## 14. Numeric sample contents

The numeric artifact stores enough accepted Vision Core information to reconstruct the ML input without re-running the camera.

At minimum:

```text
normalized_landmarks
joint_angles_rad
finger_distances
```

It may also preserve the complete accepted `HandFeatures` arrays for easier diagnostics.

No pickle/object arrays are allowed in NPZ.

---

## 15. ML feature vector

The frozen v0.3 static feature vector is:

```text
normalized_landmarks : 21 × 3 = 63
joint_angles_rad     : 10
finger_distances     :  9
--------------------------------
total                : 82
```

Flattening order:

```text
normalized_landmarks row-major
then joint_angles_rad
then finger_distances
```

The vector must be finite and deterministic.

Not used for static ML classification:

```text
wrist_position
wrist_velocity
wrist_acceleration
```

These describe global position/motion rather than the static pose class.

---

## 16. Feature schema contract

Define an explicit ML feature schema:

```text
schema_version = 1
feature_dim = 82
```

Saved model artifacts must record the feature schema version and feature dimension.

Runtime loading must reject a model artifact whose schema is incompatible with the current extractor rather than silently using the wrong vector order.

---

## 17. Public dataset policy

v0.3 may use one public multi-user gesture dataset if an appropriate dataset can be integrated without disproportionate work.

Public data is optional, not a release blocker.

If used:

```text
public image
   ↓
same MediaPipe Hand Landmarker
   ↓
same Vision Core FeatureExtractor
   ↓
same 82-D vector
```

Only public labels that can be mapped unambiguously to the four MusicPower known classes are admitted.

Required provenance for imported records:

```text
source_dataset
source_sample_id
original_label
mapped_label
```

The implementation must respect the source dataset license.

If no simple suitable public corpus is found, v0.3 proceeds with the local corpus only.

No generic multi-dataset ingestion framework is required.

---

## 18. Train / validation / test split

The coursework split is intentionally simple.

Local data:

```text
S01 → development data
S02 → final local test data
```

For all three participants:

```text
P01/S01
P02/S01
P03/S01
→ development

P01/S02
P02/S02
P03/S02
→ final test
```

If public data is used, it joins the development/training corpus only.

`S02` must never be used for:

- model fitting;
- scaler fitting;
- threshold selection;
- architecture selection;
- hyperparameter tuning.

This keeps the final comparison understandable and avoids obvious test leakage.

---

## 19. Development split

From development known-class samples:

```text
80% train
20% validation
```

Use:

```text
stratified split
random_state = 42
```

UNKNOWN development samples are used for rejection-threshold validation, not as a trained fifth class.

The final S02 test set remains untouched until evaluation.

---

## 20. ML implementation

Use:

```text
scikit-learn
```

Required pipeline:

```text
StandardScaler
→
MLPClassifier
```

Default network:

```text
82 inputs
→ 64 hidden units
→ 32 hidden units
→ 4 known-class outputs
```

Initial classifier configuration:

```text
hidden_layer_sizes = (64, 32)
activation = "relu"
solver = "adam"
random_state = 42
max_iter = 500
```

No GPU dependency is required.

No PyTorch or TensorFlow training stack is required for v0.3.

---

## 21. Training labels

The classifier trains only on:

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
```

Known-class label order must be explicit and stored with the model artifact.

Do not rely on accidental alphabetical order.

---

## 22. UNKNOWN rejection

The MLP returns a score for each known class.

Let:

```text
best_score = max(class_scores)
```

Then:

```text
best_score >= unknown_threshold
→ predicted known class

best_score < unknown_threshold
→ UNKNOWN
```

The score is an ML model score from `predict_proba`, but it must not be described as a calibrated real-world probability.

---

## 23. UNKNOWN threshold selection

Select the threshold using only development validation data.

Use candidate thresholds:

```text
0.40
0.45
0.50
...
0.90
```

Evaluate the five output labels:

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
UNKNOWN
```

Choose the threshold producing the highest validation macro-F1.

Tie-break:

```text
choose the lowest threshold among tied best values
```

This process is deterministic.

No threshold selection uses S02.

---

## 24. Model artifact

Target path:

```text
models/gesture_mlp.joblib
```

The artifact stores at minimum:

```text
artifact_schema_version
feature_schema_version
feature_dim
known_labels
unknown_threshold
scaler
classifier
training_summary
```

The artifact is a trusted local model file.

Because `joblib` uses pickle-based serialization, do not load arbitrary/untrusted model files.

The generated model artifact does not need to be committed to Git.

---

## 25. Training CLI

Target:

```text
python -m musicpower.train_gesture_ml \
  --data-dir data/gesture_ml \
  --output models/gesture_mlp.joblib
```

Output includes:

```text
development sample counts
train/validation counts
selected UNKNOWN threshold
validation accuracy
validation macro-F1
artifact path
```

No final S02 metrics are used during training output except through a separate explicit evaluation command.

---

## 26. ML recognizer backend

Provide an ML recognizer that consumes:

```text
HandFeatures
```

and returns the existing:

```text
GesturePrediction
```

The runtime conceptual contract therefore remains:

```text
HandFeatures
→ GesturePrediction
→ GestureStabilizer
```

This keeps the v0.2 stabilizer unchanged.

---

## 27. Finger-state diagnostics in ML mode

`GesturePrediction.fingers` remains required by the accepted v0.2 debug interface.

In ML mode, obtain diagnostic `FingerStates` using the frozen geometric recognizer's existing result for the same `HandFeatures`.

Only the ML backend decides the prediction `label` and ML `score`.

The geometric result is used only to preserve explanatory finger-state diagnostics.

Do not change the v0.2 rule result based on the ML result.

---

## 28. Runtime backend selection

Add CLI option:

```text
--recognizer rules
--recognizer ml
```

Default:

```text
rules
```

This preserves accepted v0.2 behavior when no ML model is available.

ML mode requires:

```text
--gesture-model PATH
```

Example:

```text
python -m musicpower.app \
  --model models/hand_landmarker.task \
  --recognizer ml \
  --gesture-model models/gesture_mlp.joblib
```

If ML mode is requested and the artifact is missing/invalid, fail before opening the camera with a clear message.

---

## 29. Runtime overlay

Add one diagnostic line:

```text
Recognizer: RULES
```

or:

```text
Recognizer: ML
```

All existing v0.2 overlay fields remain:

- raw gesture;
- score;
- stable gesture;
- finger states;
- transition event.

No GUI redesign is required.

---

## 30. Evaluation protocol

The final v0.3 evaluation uses the same S02 local records for both methods.

Methods:

```text
A. Frozen Rules v0.2
B. ML v0.3
```

Ground-truth labels:

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
UNKNOWN
```

Required final metrics:

```text
overall accuracy
macro-F1
5 × 5 confusion matrix
per-class accuracy
UNKNOWN accuracy
```

Both recognizers must receive the same stored `HandFeatures`.

No camera variability is introduced during this offline comparison.

---

## 31. Evaluation CLI

Target:

```text
python -m musicpower.compare_gesture_recognizers \
  --data-dir data/gesture_ml \
  --session S02 \
  --gesture-model models/gesture_mlp.joblib
```

Output includes a compact comparison table:

```text
Method       Accuracy    Macro-F1    UNKNOWN accuracy
Rules        actual      actual      actual
ML           actual      actual      actual
```

and one confusion matrix per method.

No metric values are hard-coded in documentation before measurement.

---

## 32. Acceptance criteria

Gesture ML v0.3 is accepted when:

1. guided collector can create local samples automatically;
2. collector stores matching full frame + features + metadata;
3. local data is excluded from Git;
4. P01/P02/P03 and S01/S02 metadata work;
5. the 82-D feature vector is deterministic and schema-versioned;
6. training uses S01/development only;
7. S02 remains excluded from fitting/threshold selection;
8. StandardScaler + MLP training is reproducible with `random_state=42`;
9. UNKNOWN threshold is selected only from validation data;
10. model artifact validates schema and labels on load;
11. runtime defaults to frozen rules;
12. `--recognizer ml` can use the saved model;
13. both backends return `GesturePrediction`;
14. existing temporal stabilizer remains unchanged;
15. offline Rules-vs-ML evaluation works on the same S02 samples;
16. accuracy, macro-F1, per-class accuracy, UNKNOWN accuracy, and confusion matrices are reported;
17. all existing v0.1/v0.2 regression tests remain green;
18. new v0.3 tests are green in a clean environment;
19. manual Windows test verifies both RULES and ML runtime modes;
20. no unmeasured claim that ML is better than rules is made.

---

## 33. Manual demonstration target

For coursework defense, the intended demonstration is:

```text
Recognizer: RULES
→ show four gestures

switch application mode

Recognizer: ML
→ show the same four gestures
```

Then show the offline comparison report.

The purpose is not to prove broad population-level generalization. It is to demonstrate:

- a working deterministic baseline;
- a working trainable classifier;
- reproducible local data collection;
- a measured comparison between the two approaches.

---

## 34. Non-goals

Explicitly excluded from v0.3:

```text
dynamic gestures
GRU
LSTM
TCN
CNN image classifier
personal model per user
online training during runtime
continual learning
EWC
automatic self-labeling
MIDI
FluidSynth
music generation
final GUI redesign
large-scale statistical study
multi-dataset research framework
```

---

## 35. Next milestones

After v0.3:

```text
v0.4 Music Engine
→ map accepted gesture/continuous control state to sound

v0.5 Final UI / Demo
→ coursework-facing interface and polish

v1.0 Coursework Release
→ final tests, documentation, packaging, defense-ready build
```

No additional research milestone is required unless demanded by the coursework supervisor.
