# MusicPower Vision Core v0.1

## Scope

One RGB camera → 21 hand landmarks → geometry and motion → explicit stable
sample capture → local JSON metadata and NPZ arrays.

Gesture classification, music synthesis and personalization are not included yet.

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
`--label` sets the explicit capture label. Startup/model/camera errors and
storage failures print to stderr and return a nonzero exit code.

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
No-hand or invalid-landmark frames clear the active skeleton and motion history.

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

## Tests

```powershell
python -m pytest -q
```

Deterministic tests use synthetic camera/tracker inputs and temporary sample
directories. They need no webcam, real model, GUI display or network. The core
storage round trip requires hard-link support on the test filesystem and fails
on an incompatible filesystem.

## Manual acceptance check

These hardware checks have **not been run** for this integration. Perform them
on Windows with an official model; record its source, version and SHA256 in the
test protocol.

1. Camera opens.
2. Skeleton follows one hand.
3. Debug overlay updates.
4. Stable Space capture creates one sample.
5. Moving/unstable capture is rejected.
6. Exit releases the camera and it can be reopened.

## Limitations

- One hand.
- Relative image-landmark feature space.
- No metric 3D interpretation.
- Current storage publication requires hard-link support.
- No gesture recognition or music yet.
