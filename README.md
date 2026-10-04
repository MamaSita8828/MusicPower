# MusicPower Gesture ML v0.3

Gesture ML v0.3 code status: **implemented / under final code acceptance**.
Vision Core v0.1 and Gesture Engine v0.2 are accepted foundations. Real local
data collection, coursework model training, final S02 measurements and ML
hardware acceptance have **NOT RUN** for this integration.

## Scope

Webcam → MediaPipe Hand Landmarker → HandFeatures → explicit rules or ML backend
→ existing temporal stabilizer → raw/stable gesture overlay.

The existing geometry/motion pipeline and explicit labeled stable sample capture
remain available, with local JSON metadata and NPZ arrays.
Rules remain the default and the frozen comparison baseline. ML does not replace
rules automatically, and no claim that ML is better is made before measurement.

## Static gesture baseline

One hand is supported. Four known static gestures are recognized: `OPEN_PALM`,
`FIST`, `VICTORY` and `INDEX_UP`. Unsupported or ambiguous geometry produces
`UNKNOWN`. Recognition uses index, middle, ring and pinky finger states
(`EXTENDED`, `CURLED`, `AMBIGUOUS`); the thumb is not a required discriminator
in v0.2.

The geometric score is heuristic confidence, **not a probability**. A known rule
match has a score in `[0.5, 1.0]`; `UNKNOWN` has score `0.0`.

Default stabilizer configuration:

| Setting | Default |
|---|---|
| Activation dwell | 0.12 s |
| Release dwell | 0.18 s |
| Minimum known score | 0.50 |

An eligible known candidate held for the activation dwell produces `ENTER` or
`CHANGE`. Sustained effective `UNKNOWN` produces `EXIT` after release dwell.
Short interruptions can change the raw label while the stable label remains.
Missing-hand observations feed `UNKNOWN` through release dwell; they reset
Vision Core motion history without resetting the gesture stabilizer.
CR-002 preserves finite, non-decreasing observation timestamps: equal timestamps
on new sequences are accepted and contribute zero elapsed dwell. CR-003 retains
two-phase camera shutdown: stop, graceful join, then release; a timed-out worker
is released and joined again, and a stubborn worker still raises an error.

## Requirements

- Windows.
- Python 3.11.
- RGB webcam.
- A hard-link-capable local filesystem for v0.1 sample and joblib artifact
  publication; the verified Windows development target is NTFS.

## Setup

Install Python 3.11, then run from the project root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

If activation is unavailable, use `.\.venv\Scripts\python.exe` in place of
`python` for installation and subsequent commands.

## MediaPipe model

Obtain the official Hand Landmarker model bundle from the **Models** section of
the [MediaPipe Hand Landmarker documentation](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker).
Create the `models` directory and place the bundle at
`models/hand_landmarker.task`, or provide its regular-file path with `--model`.
The model is external: it is not committed or downloaded automatically.
A missing path or directory produces an actionable startup error.

## Dataset collection

Интерфейс сборщика — русский, с пошаговыми подсказками. Перед записью участников
см. [инструкцию по записи жестов](docs/gesture-ml-data-collection-guide-ru.md).

```powershell
python -m musicpower.collect_dataset `
  --participant P01 `
  --session S01 `
  --data-dir data/gesture_ml `
  --model models/hand_landmarker.task `
  --camera 0
```

The protocol uses anonymous participant IDs **P01/P02/P03** and sessions
**S01/S02**. It targets 150 accepted samples per session: 30 for each of the four
known gestures and 30 unsupported poses labeled `UNKNOWN`. Condition names are
guidance, not measured physical distances or angles.

Press **Enter** when ready for each guided block. Stable 0.5 s windows are saved
automatically; **no Space press is required per sample**. Accepted windows use
the same real pose medoid for the full-frame JPG, raw landmarks and HandFeatures.
The default cooldown is 0.8 s after acceptance. Q/q/Esc exits safely.

Each run starts block counts at zero and appends new records; it does not resume
counts from existing files. Real participant names are not stored.

## Dataset privacy

`data/gesture_ml/` is private local data, ignored by Git, **not committed** and
**not included in review packages**. Records under `P01/S01`, for example, contain
matching JPG + NPZ + JSON files; the complete JPG/NPZ are published before the
JSON record marker. Numeric loading uses `allow_pickle=False`.

The guided block supplies ground truth; the recognizer does not label its own
training data. Generated `models/*.joblib` files are also ignored and excluded
from review packages.

## Training

```powershell
python -m musicpower.train_gesture_ml `
  --data-dir data/gesture_ml `
  --output models/gesture_mlp.joblib
```

**S01 is development data; S02 is final local test data only.** S02 never
influences scaler fitting, classifier fitting, architecture selection or UNKNOWN
threshold selection. Known S01 records receive a stratified 80/20 train/validation
split with `random_state=42`; S01 UNKNOWN records join threshold validation.

The schema-1 input has exactly 82 values: 63 row-major normalized landmark
coordinates, then 10 joint angles, then 9 finger distances. StandardScaler is
fitted only on known training records, followed by MLPClassifier with hidden
layers `(64, 32)`, ReLU, Adam, `random_state=42` and `max_iter=500`.

Only `OPEN_PALM`, `FIST`, `VICTORY` and `INDEX_UP` are trained classes.
**UNKNOWN is rejection, not a trained fifth MLP class**: the maximum model score
below the selected threshold produces UNKNOWN. Candidates are 0.40 through 0.90
in 0.05 steps; highest validation macro-F1 wins, with the lowest threshold
winning ties. Scores from `predict_proba` are not guaranteed calibrated
real-world probabilities.

**Load only trusted local joblib files.** Joblib uses pickle deserialization,
which can execute code; schema validation does not make an untrusted file safe.
Artifact publication uses same-directory hard links and refuses overwrite.
It requires hard-link support; NTFS is the verified development target, and an
unsupported filesystem fails explicitly without an unsafe fallback. Use a new
output filename when training another artifact.

## Realtime runtime

From the project root, with the environment activated:

Rules are the default:

```powershell
python -m musicpower.app --model models/hand_landmarker.task
```

ML mode explicitly requires a trained, validated local artifact:

```powershell
python -m musicpower.app `
  --model models/hand_landmarker.task `
  --recognizer ml `
  --gesture-model models/gesture_mlp.joblib
```

The artifact is loaded once and validated before the camera opens. Rules mode
does not load an artifact; any `--gesture-model` value is ignored in rules mode.
Both backends feed the same unchanged temporal stabilizer, including its 0.50
minimum known score, and use the same no-hand UNKNOWN path.

Existing options remain: `--camera 0` (integer), `--label OPEN_PALM` and
`--data-dir data/samples`. `--label` sets the explicit Space-capture label
independently of recognized gestures. The model defaults to
`models/hand_landmarker.task`; `--recognizer` defaults to `rules`.
Startup/model/camera errors and storage failures print to stderr and return a
nonzero exit code.

## Controls

- **Space** begins a 0.5 s stability window; it does not instantly record one
  frame. Unstable or insufficient/no-hand windows are rejected without saving.
- Space events are debounced using 0.30 s of quiet time since the last observed
  Space event; ignored repeats extend that interval.
- **Q**, **q** or **Esc** exits and releases the camera, tracker and OpenCV windows.

Focus the OpenCV window to send keys. The capture window uses camera-frame
timestamps, starting at the currently displayed frame. Only new frames are
processed; the application keeps no camera-frame backlog.

## Debug overlay

The window shows the current hand skeleton, handedness, tracking state,
processing FPS, wrist x/y/z, wrist velocity, capture state, label and last status.
It also shows `Recognizer: RULES` or `Recognizer: ML`, raw gesture, recognizer
score, stable gesture, all four finger states and any current `ENTER`, `CHANGE`
or `EXIT` event. Rules scores retain their geometric heuristic semantics; ML
scores are model scores, not guaranteed calibrated probabilities. ML finger
states remain geometric diagnostics and do not decide the ML label.
No-hand or invalid-landmark frames clear the active skeleton and motion history.
Their raw gesture is `UNKNOWN` with ambiguous fingers; the stable gesture can
remain known until release dwell completes.

Processing FPS measures elapsed time between processed frames, not a guaranteed
camera rate. Wrist x/y are relative image coordinates; z is relative MediaPipe
depth. Velocity uses those coordinate units per second, not physical m/s.
The normalized pose uses wrist-relative palm-scale coordinates.
Event text exists only on the transition observation and is intentionally
transient; there is no held-event history in the renderer.

## Saved data

Each accepted capture produces `sample-<uuid>.json` metadata and a matching
`sample-<uuid>.npz` containing representative feature arrays. The representative
is a real frame nearest to the window's median normalized pose; its feature
timestamp and the capture completion timestamp are retained separately.

The complete NPZ is published first, then JSON as the complete-record marker.
Current v0.1 storage uses same-directory hard links for atomic publication
without overwriting existing files. The sample directory **must support hard
links**; the verified Windows target is **NTFS**. Unsupported filesystems cause
a storage `OSError` and a clear fatal application error, with no unsafe fallback
or successful-save message. FAT/exFAT, network and cloud filesystems have not
been verified. A process/OS crash can leave an orphan NPZ.

## Rules-vs-ML comparison

```powershell
python -m musicpower.compare_gesture_recognizers `
  --data-dir data/gesture_ml `
  --session S02 `
  --gesture-model models/gesture_mlp.joblib
```

Final comparison accepts **S02 only**, including ground truth for the four known
classes and `UNKNOWN`. Both methods consume the same stored HandFeatures without
camera inference or temporal stabilization. It reports accuracy, macro-F1,
per-class accuracy, UNKNOWN accuracy and two **5×5 confusion matrices**, ordered
`OPEN_PALM FIST VICTORY INDEX_UP UNKNOWN`. It reports measured values without
selecting a winner or automatically changing the runtime backend.

Synthetic verification results are not coursework results. Real S02 metrics
remain **NOT MEASURED** until the local data and coursework artifact exist.

## Public dataset

A public dataset is optional and is not required for coursework v0.3 acceptance.
If used later, only clearly mapped known classes enter development data through
the same feature pipeline, with source/license provenance; S02 remains local
final test data.

## Legacy v0.2 offline evaluation

```powershell
python -m musicpower.gesture_eval --data-dir data/samples
```

Evaluation loads direct-child JSON records in sorted filename order through
Vision Core `load_sample()`, including each record's matching NPZ. It applies
the raw geometric recognizer to independent static samples; temporal
stabilization is not applied to isolated records.

Supported stored ground-truth labels are exactly `OPEN_PALM`, `FIST`, `VICTORY`
and `INDEX_UP`. `UNKNOWN` is a prediction output, **not valid evaluator ground
truth**. Case/whitespace variants and other stored labels are explicit errors;
labels are not normalized or silently skipped.

Output includes totals, correct predictions, accuracy, unknown count/rate,
per-class results, prediction column order and a 4×5 confusion matrix. Row order
is `OPEN_PALM FIST VICTORY INDEX_UP`; columns use that order followed by `UNKNOWN`.
An empty directory succeeds with zero-valued metrics. Missing/non-directory
roots and corrupt records produce a clear error and nonzero exit code.

This legacy evaluator performs no training or threshold optimization. Samples
used to tune thresholds are development data, not an independent final test set.

## Tests

```powershell
python -m pytest -q
```

Deterministic tests use synthetic camera/tracker inputs and temporary sample
directories. They need no webcam, real model, GUI display or network. The core
storage round trip requires hard-link support on the test filesystem and fails
on an incompatible filesystem.

## Manual acceptance status

V0.2 Windows acceptance, including CR-002/CR-003, was recorded in the
[v0.2 acceptance report](docs/agent-reports/gesture-engine-v0.2-acceptance.md).
The existing regression checks remain:

1. `OPEN_PALM` reaches stable `OPEN_PALM`.
2. `FIST` reaches stable `FIST`.
3. `VICTORY` reaches stable `VICTORY`.
4. `INDEX_UP` reaches stable `INDEX_UP`.
5. An unsupported pose produces `UNKNOWN`.
6. A brief disturbance is suppressed by dwell filtering.
7. A sustained different known gesture produces `CHANGE`.
8. Sustained hand removal produces `EXIT` / stable `UNKNOWN`.
9. The overlay shows raw label, heuristic score, stable label and four finger states.
10. v0.1 Space capture/storage still saves one JSON+NPZ pair for stable capture and rejects unstable capture.

V0.3 ML hardware acceptance: **NOT RUN**. Guided participant collection, real
coursework training and final S02 comparison are separate later gates; passing
synthetic tests does not complete them. Record the external MediaPipe model's
source, version and SHA256 in any real hardware test protocol.

## Limitations

- One hand; static gestures only.
- Relative image-landmark feature space.
- No metric 3D interpretation.
- V0.1 sample and joblib artifact publication require hard-link support.
- Real local data is not collected; coursework training and final S02 metrics
  are pending, and ML hardware acceptance has not run.
- No PyTorch, TensorFlow training, CNN/LSTM/GRU/TCN or ONNX runtime.
- No dynamic gestures or automatic tuning beyond the fixed S01 validation
  UNKNOWN-threshold search.
- No MIDI/music output yet.
- No personalization or continual learning/EWC.
