# MusicPower Gesture Engine v0.2

Status: **implemented / under final acceptance**. Vision Core v0.1 remains the
accepted foundation; final whole-stack review and v0.2 Windows hardware checks
are still pending.

## Scope

Webcam → MediaPipe Hand Landmarker → HandFeatures → deterministic geometric
recognizer → temporal stabilizer → raw/stable gesture overlay.

The existing geometry/motion pipeline and explicit labeled stable sample capture
remain available, with local JSON metadata and NPZ arrays.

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

## Requirements

- Windows.
- Python 3.11.
- RGB webcam.
- A hard-link-capable local filesystem for sample data; the verified Windows
  target is NTFS.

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

## Run

From the project root, with the environment activated:

```powershell
python -m musicpower.app --model models/hand_landmarker.task --camera 0 --label OPEN_PALM --data-dir data/samples
```

These are also the default option values. `--camera` accepts an integer;
`--label` sets the explicit capture label independently of recognized gestures.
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
It also shows raw gesture, heuristic score, stable gesture, all four finger
states and any current `ENTER`, `CHANGE` or `EXIT` event.
No-hand or invalid-landmark frames clear the active skeleton and motion history.
Their raw gesture is `UNKNOWN` with ambiguous fingers; the stable gesture can
remain known until release dwell completes.

Processing FPS measures elapsed time between processed frames, not a guaranteed
camera rate. Wrist x/y are relative image coordinates; z is relative MediaPipe
depth. Velocity uses those coordinate units per second, not physical m/s.
The normalized pose uses wrist-relative palm-scale coordinates.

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

## Offline evaluation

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

There is no training or automatic threshold optimization. Samples used to tune
thresholds are calibration/development data, not an independent final test set.

## Tests

```powershell
python -m pytest -q
```

Deterministic tests use synthetic camera/tracker inputs and temporary sample
directories. They need no webcam, real model, GUI display or network. The core
storage round trip requires hard-link support on the test filesystem and fails
on an incompatible filesystem.

## Manual v0.2 acceptance check

Manual hardware acceptance: **NOT RUN** for this integration. Perform these checks
on Windows with an official model; record its source, version and SHA256 in the
test protocol.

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

## Limitations

- One hand; static gestures only.
- Relative image-landmark feature space.
- No metric 3D interpretation.
- Current storage publication requires hard-link support.
- No ML classifier, PyTorch or ONNX yet.
- No dynamic gestures or automatic threshold optimization.
- No MIDI/music output yet.
- No personalization or continual learning/EWC.
