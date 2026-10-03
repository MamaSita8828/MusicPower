# MusicPower Vision Core v0.1 — Design Specification

Date: 2026-10-01
Status: Draft for user review

## 1. Goal

Build the first runnable vertical slice of MusicPower on Windows: capture one hand from a webcam, extract MediaPipe hand landmarks, derive stable geometric features, and let the user explicitly capture labeled static-gesture samples with a keyboard key.

This milestone deliberately does **not** include the final musical engine, personalized ML training, EWC, Gemma/Gemini, or a full GUI. Its purpose is to make the vision/data layer reliable before later subsystems depend on it.

## 2. Target environment

- OS: Windows first.
- Project root on the user's machine: `C:\Users\isari\Cursor\MusicPower`.
- Runtime: Python 3.11.
- Camera: one RGB webcam.
- Hand count: one active hand in v0.1.
- Primary libraries: OpenCV + MediaPipe + NumPy.
- Tests: pytest for deterministic geometry and capture logic.

## 3. Core data flow

```text
Webcam
  -> latest frame
  -> MediaPipe Hand Landmarker
  -> 21 landmarks (x, y, z)
  -> HandFrame
  -> FeatureExtractor
  -> HandFeatures
  -> StabilityFilter
  -> Debug UI / Capture Controller
```

The realtime path always prefers the newest frame. It must not accumulate an old-frame FIFO that increases interaction latency.

## 4. Data contracts

### 4.1 `HandFrame`

Represents one tracked hand at one timestamp.

Required fields:

- `timestamp_s: float`
- `handedness: str | None`
- `raw_landmarks: ndarray(shape=(21, 3))`
- `normalized_landmarks: ndarray(shape=(21, 3))`
- `wrist_position: ndarray(shape=(3,))`

`raw_landmarks` retain global image-relative position so motion and continuous musical control can later use it.

`normalized_landmarks` are wrist-relative and scale-normalized so pose classification is less sensitive to image position and hand size.

### 4.2 `HandFeatures`

Derived from `HandFrame` without changing the tracker.

Required feature groups:

- normalized 21-point landmarks;
- bone vectors for the fixed MediaPipe hand skeleton;
- selected joint bend angles;
- fingertip-to-palm / fingertip-to-fingertip distances;
- palm center;
- coarse palm orientation representation;
- wrist velocity from consecutive frames;
- optional acceleration when enough history exists.

The feature extractor must be deterministic and independently unit-testable with synthetic landmarks.

## 5. Landmark topology

Use MediaPipe's fixed 21-point topology:

- 0: wrist
- 1–4: thumb
- 5–8: index finger
- 9–12: middle finger
- 13–16: ring finger
- 17–20: pinky

Bone connections are declared once as constants and reused by visualization and feature extraction.

## 6. Normalization

Do not discard global position.

For the pose-local representation:

1. Translate landmarks so wrist point 0 becomes the origin.
2. Scale by a stable palm reference length. Preferred v0.1 reference: distance from wrist (0) to middle-finger MCP (9).
3. Reject or mark invalid samples when the scale is too small to be numerically safe.

The raw/global representation remains available in parallel.

## 7. Motion state

For each valid tracked frame, maintain a small timestamped history of wrist positions.

Compute velocity using actual elapsed time rather than assuming exactly 30 FPS:

```text
velocity = (position_now - position_previous) / delta_time
```

Motion history is for future dynamic gestures and continuous control. v0.1 exposes it in debug information but does not yet classify dynamic gestures.

## 8. Explicit sample capture

Static training samples are captured only through an explicit user action to avoid self-labeling errors.

### 8.1 Static gesture capture

- User selects/provides a label.
- `Space` requests a capture.
- The system collects a short window of approximately 0.5 seconds of valid feature frames.
- The window is accepted only if the hand remains sufficiently stable.
- Calculate the coordinate-wise median normalized pose as a robust center, then choose the actual valid `HandFeatures` frame nearest to that center by RMS over all 63 normalized landmark coordinates. This pose medoid is the representative sample; ties select the earliest frame in capture order.
- If stability is insufficient, the capture is rejected and nothing is written.

The system must not save one arbitrary instantaneous frame merely because the key was pressed.

Coordinator Ruling CR-001: a synthetic component-wise median may violate the `HandFeatures` normalization invariant even when every source frame is valid. The median pose is therefore only a selection reference; the representative copies the selected real frame's numeric features and retains its feature timestamp. The capture timestamp records window completion, and handedness remains window-level majority metadata.

### 8.2 Storage

For v0.1, accepted captures are written as local structured records under a project data directory. The record must include:

- schema version;
- gesture label;
- capture timestamp;
- handedness;
- representative features;
- minimal capture-quality metadata.

Use a human-inspectable metadata format plus NumPy-compatible numeric storage; do not introduce SQLite until it provides a concrete benefit.

## 9. Debug interface

Use an OpenCV window for this milestone instead of a full Qt GUI.

Overlay:

- hand skeleton and points;
- handedness;
- FPS;
- tracking state;
- wrist position;
- wrist velocity;
- capture state (`READY`, `CAPTURING`, `ACCEPTED`, `REJECTED_UNSTABLE`);
- active gesture label when capture mode is used.

Controls:

- `Esc` or `Q`: exit cleanly;
- `Space`: capture a static training sample;
- label selection may initially be provided by a startup CLI argument/config rather than an in-window editor.

## 10. Error handling

The application must remain running when:

- no hand is present;
- MediaPipe temporarily loses the hand;
- a capture is requested while no valid hand is tracked;
- a capture window is unstable;
- the camera frame read fails transiently.

It must terminate with a clear error when the camera cannot be opened at startup.

Camera and OpenCV resources must always be released on normal exit and exceptions handled by the application boundary.

**CR-003:** Repeated Windows hardware runs reported a camera-thread shutdown error on normal `Esc` exit. `LatestFrameCamera.close()` signals stop and first joins the worker gracefully for 0.5 s without releasing capture concurrently with an active read. If the worker stops naturally, capture is released after that join. If it remains blocked, capture is released as an unblock fallback and the worker is joined again for 2.0 s. A worker still alive after the forced phase raises `RuntimeError`; shutdown failures are not suppressed. Cleanup remains release-once and idempotent.

## 11. Testing strategy

### Unit tests

Test without a physical camera:

- landmark normalization preserves shape and sets wrist to zero;
- normalization preserves global raw landmarks separately;
- bone vectors are computed from the declared topology;
- angle calculations return expected values for simple synthetic poses;
- velocity uses timestamps correctly;
- zero/near-zero normalization scale is rejected safely;
- stable capture windows are accepted;
- moving/unstable windows are rejected;
- representative pose-medoid selection and independent feature copies are deterministic;
- serialization round-trips without silently changing values.

### Manual integration check

On the user's Windows machine:

1. Webcam opens.
2. Skeleton follows one hand.
3. Debug overlay updates.
4. Pressing `Space` while holding a stable pose creates one sample.
5. Moving the hand during capture rejects the sample.
6. Exiting releases the webcam cleanly.

## 12. Project structure for v0.1

```text
MusicPower/
  pyproject.toml
  README.md
  src/
    musicpower/
      __init__.py
      app.py
      vision/
        __init__.py
        topology.py
        models.py
        tracker.py
        features.py
        motion.py
        stability.py
        capture.py
        storage.py
        debug_view.py
  tests/
    test_features.py
    test_motion.py
    test_stability.py
    test_capture.py
    test_storage.py
  data/
    samples/
  docs/
    superpowers/
      specs/
        2026-10-01-musicpower-vision-core-v0.1-design.md
```

## 13. Non-goals for this milestone

Explicitly excluded from v0.1:

- FluidSynth / MIDI output;
- static ML classifier;
- dynamic gesture classifier;
- personalized MLP training;
- EWC / continual learning;
- Gemma/Gemini integration;
- full PySide6/PyQt GUI;
- multiple simultaneous hands;
- cloud services.

These are follow-up milestones after the vision/data contract is proven.

## 14. Acceptance criteria

Vision Core v0.1 is accepted when:

1. The project installs in a clean Python 3.11 virtual environment on Windows.
2. All deterministic unit tests pass.
3. One webcam hand is tracked and rendered with 21 landmarks.
4. Raw global and normalized local coordinates are both exposed.
5. Derived geometry and wrist velocity are produced continuously when tracking is valid.
6. `Space` captures a stable labeled static gesture window and rejects unstable/no-hand captures.
7. Captured records can be loaded back without data loss relevant to v0.1.
8. Closing the app reliably releases camera resources.

## 15. Next milestone after acceptance

MusicPower Gesture Engine v0.2:

- start with 4 static gestures: `OPEN_PALM`, `FIST`, `VICTORY`, `INDEX_UP`;
- add a deterministic geometric baseline first;
- then add a small classifier on the same `HandFeatures` contract;
- keep gesture recognition separate from future `MusicController` state transitions.

