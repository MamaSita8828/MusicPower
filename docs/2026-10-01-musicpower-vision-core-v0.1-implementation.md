# MusicPower Vision Core v0.1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use a task-isolated workflow with TDD. Each worker owns only the files listed in its task and must report tests, changed paths, commit SHA (if Git is initialized), and any concern/blocker. Do not broaden scope.

**Goal:** Build the first runnable Windows vertical slice of MusicPower: webcam -> MediaPipe 21-point hand tracking -> deterministic geometric features and motion -> stable Space-triggered labeled sample capture -> local round-trippable storage -> OpenCV debug UI.

**Architecture:** Use the current MediaPipe Tasks `HandLandmarker` API as the tracking adapter, with one active hand and raw image-relative landmarks retained alongside wrist-relative, scale-normalized landmarks. Keep all downstream code independent of MediaPipe by passing immutable-ish NumPy-backed data contracts. Capture uses an explicit 0.5 s window and deterministic stability checks; no ML classifier, MIDI, EWC, Gemini/Gemma, or Qt is part of v0.1.

**Tech Stack:** Python 3.11; `mediapipe==0.10.35`; OpenCV 4.x; NumPy; pytest. Windows is the first supported runtime.

**Spec:** `docs/superpowers/specs/2026-10-01-musicpower-vision-core-v0.1-design.md`

## Global Constraints

- Target runtime is Python 3.11 on Windows.
- One RGB webcam and one active hand only in v0.1.
- Realtime code must prefer the newest camera frame; do not build an old-frame FIFO.
- Raw global image-relative landmarks and normalized wrist-relative landmarks must both remain available.
- Normalization origin is landmark 0 (wrist); scale is distance `0 -> 9` (wrist -> middle MCP).
- Invalid/near-zero normalization scale must be rejected safely, never divided through.
- MediaPipe-specific objects must not leak past the tracker adapter.
- Core geometry, motion, stability, capture and storage behavior must be deterministic and camera-free unit-testable.
- `Space` starts a static labeled capture window of 0.5 s; one instantaneous frame is never a training sample.
- No accepted sample is written unless the capture window passes stability/validity checks.
- Storage is local JSON metadata + NPZ numeric arrays; no SQLite in v0.1.
- Debug UI is OpenCV only; no Qt/PySide/PyQt in v0.1.
- Non-goals remain: MIDI/FluidSynth, gesture ML classifier, dynamic gesture classifier, personalized ML, EWC, Gemini/Gemma, multiple hands, cloud services.
- All camera/tracker/OpenCV resources must be released on normal exit and application-level exceptions.

## Frozen cross-agent contracts

### `vision/topology.py`

```python
HAND_CONNECTIONS: tuple[tuple[int, int], ...]  # exactly 21 edges
FINGER_TIPS: tuple[int, ...]                  # (4, 8, 12, 16, 20)
PALM_POINTS: tuple[int, ...]                  # (0, 5, 9, 13, 17)
```

`HAND_CONNECTIONS` order:

```text
(0,1), (0,5), (5,9), (9,13), (13,17), (0,17),
(1,2), (2,3), (3,4),
(5,6), (6,7), (7,8),
(9,10), (10,11), (11,12),
(13,14), (14,15), (15,16),
(17,18), (18,19), (19,20)
```

### `vision/models.py`

```python
@dataclass(frozen=True)
class HandFrame:
    timestamp_s: float
    handedness: str | None
    raw_landmarks: np.ndarray          # float32, shape (21, 3)
    normalized_landmarks: np.ndarray   # float32, shape (21, 3)
    wrist_position: np.ndarray         # float32, shape (3,)

@dataclass(frozen=True)
class MotionState:
    timestamp_s: float
    wrist_velocity: np.ndarray         # float32, shape (3,)
    wrist_acceleration: np.ndarray | None  # float32, shape (3,) or None

@dataclass(frozen=True)
class HandFeatures:
    timestamp_s: float
    handedness: str | None
    normalized_landmarks: np.ndarray   # (21,3)
    bone_vectors: np.ndarray           # (21,3), HAND_CONNECTIONS order
    joint_angles_rad: np.ndarray       # (10,)
    finger_distances: np.ndarray       # (9,)
    palm_center: np.ndarray            # (3,)
    palm_normal: np.ndarray            # (3,)
    wrist_position: np.ndarray         # (3,)
    wrist_velocity: np.ndarray         # (3,)
    wrist_acceleration: np.ndarray | None
```

Selected 10 bend angles, in this order:

```text
thumb_mcp (1,2,3), thumb_ip (2,3,4),
index_pip (5,6,7), index_dip (6,7,8),
middle_pip (9,10,11), middle_dip (10,11,12),
ring_pip (13,14,15), ring_dip (14,15,16),
pinky_pip (17,18,19), pinky_dip (18,19,20)
```

Nine distances, in this order, in normalized palm-scale units:

```text
five tip->palm_center distances for tips 4,8,12,16,20,
then adjacent fingertip distances 4-8, 8-12, 12-16, 16-20
```

`palm_center = mean(normalized landmarks [0,5,9,13,17])`.

`palm_normal` is the unit cross product of `(5 - 0)` and `(17 - 0)` in normalized coordinates; if its norm is numerically unsafe, return a zero vector rather than NaN/Inf.

### Initial stability defaults

These are prototype tuning defaults, not scientific constants; keep them configurable in `StabilityConfig`:

```python
window_s = 0.5
min_valid_frames = 10
min_valid_fraction = 0.80
max_wrist_radius = 0.035  # normalized image XY units around median wrist
max_pose_rms = 0.060      # palm-scale-normalized landmark units
```

`pose_rms`: for each valid frame, RMS difference between its `(21,3)` normalized landmarks and the per-coordinate median pose; use the 95th percentile of per-frame RMS values.

`wrist_radius`: maximum XY Euclidean distance of each raw wrist position from the window's median wrist XY.

## Review Focus

1. **Tracking disappears mid-capture:** no crash and no bogus accepted sample; insufficient valid fraction/frames rejects capture.
2. **Timestamp edge cases:** repeated/non-increasing times and long tracking gaps must not create infinite/extreme velocity or acceleration.
3. **Degenerate landmarks:** wrong shape, NaN/Inf, or near-zero `0->9` scale must be rejected without contaminating downstream arrays.
4. **Camera lifecycle failures:** startup open failure must be clear/fatal; transient read failure must not leak resources or create stale-frame FIFO behavior.
5. **Storage/path safety and round trip:** arbitrary label text must not become a filesystem path; JSON+NPZ load must preserve v0.1 values with `allow_pickle=False`.

---

## Task 1 — Agent A: Foundation, contracts, topology, tracking adapter, latest-frame camera

**Ownership / mutation scope:**

- Create/modify only: `pyproject.toml`, `.gitignore`, `src/musicpower/__init__.py`, `src/musicpower/vision/__init__.py`, `src/musicpower/vision/topology.py`, `src/musicpower/vision/models.py`, `src/musicpower/vision/tracker.py`, `tests/test_tracker.py`, `tests/test_models.py`.
- Do not implement features, motion, stability, capture, storage, debug UI, or app integration.

**Interfaces:**

- Consumes: webcam BGR frames and a MediaPipe Hand Landmarker model path.
- Produces:
  - frozen contracts above;
  - `normalize_landmarks(raw: np.ndarray, eps: float = 1e-6) -> np.ndarray`;
  - `HandTracker.process_bgr(frame_bgr: np.ndarray, timestamp_s: float) -> HandFrame | None`;
  - `HandTracker.close() -> None` and context-manager support;
  - `LatestFrameCamera.start()`, `get_latest(after_sequence: int = -1) -> CameraFrame | None`, `close()`;
  - `CameraFrame(sequence: int, timestamp_s: float, bgr: np.ndarray)`.

- [ ] **Step 1: Add failing contract/normalization tests**

Tests must assert: exact shapes/dtypes, raw input not mutated, normalized wrist is zero, `||point9|| ~= 1`, translation and uniform scaling invariance, invalid shape/non-finite/near-zero scale raises a dedicated `InvalidLandmarksError`.

- [ ] **Step 2: Run those tests and observe failure**

Run: `python -m pytest tests/test_models.py -q`
Expected: FAIL because models/normalization are not implemented.

- [ ] **Step 3: Implement package foundation, topology, data contracts and normalization**

Use NumPy `float32`; validate array shapes at construction boundaries. No MediaPipe imports in `models.py` or `topology.py`.

- [ ] **Step 4: Run model tests**

Run: `python -m pytest tests/test_models.py -q`
Expected: PASS.

- [ ] **Step 5: Add failing tracker/camera adapter tests using fakes/mocks**

Tests must cover: `num_hands=1`; no-hand result -> `None`; first hand converted to `HandFrame`; handedness extraction; BGR->RGB conversion path; timestamps passed to MediaPipe are monotonically increasing milliseconds; camera open failure; a transient failed camera read does not permanently kill capture; latest-frame buffer overwrites old frame instead of queueing it; close/release is idempotent.

- [ ] **Step 6: Run tracker tests and observe failure**

Run: `python -m pytest tests/test_tracker.py -q`
Expected: FAIL because tracker/camera adapter is not implemented.

- [ ] **Step 7: Implement tracker and one-slot latest-frame camera**

Use the current MediaPipe Tasks `mp.tasks.vision.HandLandmarker` API. Configure `num_hands=1`. Tracker must accept a model path; do not embed/download a model inside library code. Camera capture thread may overwrite exactly one latest frame under a lock; no list/deque FIFO.

CR-003 camera lifecycle correction, triggered by repeated Windows hardware shutdown failures on normal `Esc` exit: signal stop, then join the worker gracefully for 0.5 s before releasing capture. On the normal path, the stopped worker leaves release to `close()` so release follows worker termination. If the worker is still blocked, release capture and join again for 2.0 s; retain `RuntimeError` if it remains alive. Keep release-once/idempotency and unexpected worker-exit cleanup. Add event-controlled tests for normal release order, forced unblocking, and a stubborn worker; patch test timeouts rather than waiting real multi-second delays.

- [ ] **Step 8: Run Task 1 tests**

Run: `python -m pytest tests/test_models.py tests/test_tracker.py -q`
Expected: PASS.

- [ ] **Step 9: Commit/report**

Report: changed paths, test command/result, public interfaces, commit SHA if Git exists, and any MediaPipe/Windows concern.

---

## Task 2 — Agent B: Deterministic geometry feature extractor

**Ownership / mutation scope:**

- Create/modify only: `src/musicpower/vision/features.py`, `tests/test_features.py`.
- Treat Task 1 contracts/topology as read-only.

**Interfaces:**

- Consumes: `HandFrame`, `MotionState`, `HAND_CONNECTIONS`, `FINGER_TIPS`, `PALM_POINTS`.
- Produces: `extract_features(frame: HandFrame, motion: MotionState) -> HandFeatures` plus small private pure helpers.

- [ ] **Step 1: Add failing geometry tests with synthetic landmarks**

Tests must assert: bone vectors follow exact 21-edge order; a simple collinear 3-point joint angle is `pi`; a right-angle synthetic joint is `pi/2`; all 10 angles finite; 9 distances use the frozen order; palm center is correct; palm normal is unit length for nondegenerate palm and zero for degenerate cross-product; output shapes/dtypes exact; no input arrays mutated.

- [ ] **Step 2: Run tests and observe failure**

Run: `python -m pytest tests/test_features.py -q`
Expected: FAIL because feature extractor does not exist.

- [ ] **Step 3: Implement minimal pure feature extraction**

Angle calculation must clamp cosine to `[-1,1]` and return a finite deterministic fallback for zero-length vectors (zero radians). No global mutable state.

- [ ] **Step 4: Run Task 2 tests**

Run: `python -m pytest tests/test_features.py -q`
Expected: PASS.

- [ ] **Step 5: Commit/report**

Report: changed paths, tests, commit SHA if available, exact produced feature shapes/order, concerns.

---

## Task 3 — Agent C: Motion, stability and explicit 0.5 s capture controller

**Ownership / mutation scope:**

- Create/modify only: `src/musicpower/vision/motion.py`, `src/musicpower/vision/stability.py`, `src/musicpower/vision/capture.py`, `tests/test_motion.py`, `tests/test_stability.py`, `tests/test_capture.py`.
- Coordinator Ruling CR-001 additionally authorizes the focused representative-contract edits in `docs/2026-10-01-musicpower-vision-core-v0.1-design.md` and this implementation plan, plus the task report `docs/agent-reports/agent-c-motion-capture-task3.md`.
- Task 1/2 files are read-only.

**Interfaces:**

- Consumes: `HandFrame`, `HandFeatures`; Task 2 feature arrays.
- Produces:
  - `MotionEstimator(max_gap_s: float = 0.25)` with `update(frame: HandFrame) -> MotionState` and `reset()`;
  - `StabilityConfig` with frozen defaults above;
  - `StabilityMetrics` with `frame_count`, `valid_fraction`, `duration_s`, `wrist_radius`, `pose_rms`, `is_stable`;
  - `assess_stability(valid_frames: Sequence[HandFeatures], total_observations: int, duration_s: float, config: StabilityConfig) -> StabilityMetrics`;
  - `CaptureState` enum: `READY`, `CAPTURING`, `ACCEPTED`, `REJECTED_UNSTABLE`, `REJECTED_NO_HAND`;
  - `CapturedSample` containing `schema_version="0.1"`, `label`, `capture_timestamp_s` (completion time), `handedness`, `features` (representative `HandFeatures` retaining the selected source timestamp), and `stability` metrics;
  - `CaptureController.state: CaptureState`;
  - `CaptureController.request(label: str, timestamp_s: float)`;
  - `CaptureController.update(features: HandFeatures | None, timestamp_s: float) -> CapturedSample | None`.

- [ ] **Step 1: Add failing motion tests**

Assert velocity uses actual `dt`; acceleration uses consecutive velocities; first frame yields zero velocity and `None` acceleration; non-increasing timestamps do not divide by zero and reset safely; a gap `>0.25 s` resets motion so the next state does not report a huge jump.

- [ ] **Step 2: Run motion tests and observe failure**

Run: `python -m pytest tests/test_motion.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement `MotionEstimator` and run tests**

Run: `python -m pytest tests/test_motion.py -q`
Expected: PASS.

- [ ] **Step 4: Add failing stability tests**

Use synthetic `HandFeatures` windows. Cover stable pose accepted, wrist translation beyond `0.035` rejected, normalized pose jitter beyond `0.060` rejected, `<10` valid frames rejected, valid fraction `<0.80` rejected, metrics finite/deterministic.

- [ ] **Step 5: Run stability tests and observe failure**

Run: `python -m pytest tests/test_stability.py -q`
Expected: FAIL.

- [ ] **Step 6: Implement stability metrics and run tests**

Run: `python -m pytest tests/test_stability.py -q`
Expected: PASS.

- [ ] **Step 7: Add failing capture-controller tests**

Cover: `Space` equivalent request enters `CAPTURING`; no immediate single-frame acceptance; finish only when elapsed time reaches 0.5 s; no-hand/insufficient-valid window -> `REJECTED_NO_HAND`; unstable -> `REJECTED_UNSTABLE`; stable -> exactly one `CapturedSample` and `ACCEPTED`; deterministic pose-medoid selection and source-array copies; selected source feature timestamp versus completion capture timestamp; handedness chosen by majority of non-None frames; requesting while already capturing does not start a second overlapping capture.

CR-001 regression: build a stability-accepted window with valid unit-normalized source poses but a synthetic median with zero/unsafe 0->9 scale, using the legal `max_pose_rms=0.2`. It must return a valid real medoid, enter `ACCEPTED`, emit once, preserve independent copies and allow a later request. Add this failing regression before correcting an existing median implementation.

- [ ] **Step 8: Run capture tests and observe failure**

Run: `python -m pytest tests/test_capture.py -q`
Expected: FAIL.

- [ ] **Step 9: Implement capture controller and representative pose medoid (CR-001)**

For an accepted window, keep valid `HandFeatures` in original capture order and:

1. Compute the coordinate-wise median of their `(21,3)` `normalized_landmarks`. This synthetic pose is only the selection reference and is never returned as representative landmarks.
2. For each source frame compute `sqrt(mean((frame.normalized_landmarks - median_pose) ** 2))` across all 63 XYZ coordinates.
3. Select the actual source frame with minimum score; an exact tie selects the earliest frame in capture order (NumPy `argmin` first-occurrence semantics).
4. Construct a new `HandFeatures` with independent copies of that selected real frame's `normalized_landmarks`, `bone_vectors`, `joint_angles_rad`, `finger_distances`, `palm_center`, `palm_normal`, `wrist_position`, `wrist_velocity` and `wrist_acceleration`. Preserve `None` acceleration when the selected frame has `None`; otherwise copy its array. Preserve the selected palm normal exactly. Do not median-aggregate numerical features, re-normalize the selected normal or recompute Agent B features.
5. Preserve the selected source frame's `HandFeatures.timestamp_s`. Set `CapturedSample.capture_timestamp_s` to capture completion time. Resolve window-level handedness by majority of non-`None` labels, breaking ties with the first encountered tied winning label; all `None` yields `None`. Use this resolved handedness in both the new `HandFeatures` and `CapturedSample`, even if it overrides the selected frame's handedness metadata.

A synthetic component-wise median is not closed under the `HandFeatures` normalization invariant: valid source poses can yield a median with zero/unsafe 0->9 scale. Selecting a real pose medoid preserves source validity and coherent numeric features. Keep Agent A/B contracts and normalization unchanged, and keep all stability formulas and inclusive thresholds unchanged. In particular, configurable `max_pose_rms=0.2` remains legal; no undocumented upper bound or post-stability rejection is added.

- [ ] **Step 10: Run Task 3 tests**

Run: `python -m pytest tests/test_motion.py tests/test_stability.py tests/test_capture.py -q`
Expected: PASS.

- [ ] **Step 11: Commit/report**

Report changed paths, tests, commit SHA if available, capture state behavior and any threshold concern.

---

## Task 4 — Agent D: Safe JSON + NPZ sample storage and round trip

**Ownership / mutation scope:**

- Create/modify only: `src/musicpower/vision/storage.py`, `tests/test_storage.py`.
- Task 1-3 files are read-only.

**Interfaces:**

- Consumes: `CapturedSample`, `HandFeatures`, `StabilityMetrics`.
- Produces:
  - `SavedSample(metadata_path: Path, numeric_path: Path)`;
  - `save_sample(sample: CapturedSample, root: Path) -> SavedSample`;
  - `load_sample(metadata_path: Path) -> CapturedSample`.

Storage contract:

- Each capture gets a generated timestamp/UUID-like basename independent of label text.
- JSON contains: schema version, label, capture timestamp, handedness, numeric filename, frame count, valid fraction, duration, wrist radius, pose RMS.
- NPZ contains all numeric arrays from representative `HandFeatures`.
- `np.load(..., allow_pickle=False)` only.
- Write via temporary files then atomic replace where practical so a crash does not leave a JSON record pointing to a half-written NPZ.

- [ ] **Step 1: Add failing round-trip/storage-safety tests**

Cover exact array/value round trip; `wrist_acceleration=None`; Unicode label; malicious-looking label such as `../../x` does not alter output directory; unknown schema version rejected; missing NPZ gives clear exception; no pickle loading.

- [ ] **Step 2: Run tests and observe failure**

Run: `python -m pytest tests/test_storage.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement storage and load validation**

Do not encode arrays as giant JSON lists; arrays belong in NPZ. JSON stays human-inspectable metadata.

- [ ] **Step 4: Run Task 4 tests**

Run: `python -m pytest tests/test_storage.py -q`
Expected: PASS.

- [ ] **Step 5: Commit/report**

Report paths, tests, commit SHA if available, exact JSON/NPZ schema and concerns.

---

## Task 5 — Agent I: Integration, debug view, CLI app, README and end-to-end deterministic test

**Ownership / mutation scope:**

- Create/modify: `src/musicpower/app.py`, `src/musicpower/vision/debug_view.py`, `tests/test_pipeline.py`, `README.md`, and only if required for packaging entry-point/dependency correction, `pyproject.toml`.
- Treat all A/B/C/D implementation files as read-only unless a concrete integration defect is proven. Any required cross-owner change must be reported before editing that owner's file.

**Interfaces:**

- Consumes all frozen contracts and task outputs.
- Produces runnable CLI entry point and integrated manual-debug application.

CLI contract:

```text
python -m musicpower.app \
  --model models/hand_landmarker.task \
  --camera 0 \
  --label OPEN_PALM \
  --data-dir data/samples
```

Default values: camera `0`, label `OPEN_PALM`, data dir `data/samples`; model path may default to `models/hand_landmarker.task` but startup must fail clearly if absent.

- [ ] **Step 1: Add failing camera-free pipeline test**

Synthetic `HandFrame` sequence -> `MotionEstimator` -> `extract_features` -> `CaptureController` -> accepted `CapturedSample` -> `save_sample` -> `load_sample`. Assert stable 0.5 s sequence produces one round-tripped sample; unstable sequence produces no file.

- [ ] **Step 2: Run pipeline test and observe failure**

Run: `python -m pytest tests/test_pipeline.py -q`
Expected: FAIL until orchestration exists or integration defects are exposed.

- [ ] **Step 3: Implement `debug_view.py`**

Expose a rendering function/class that draws all 21 points and `HAND_CONNECTIONS` using raw image-relative coordinates and overlays: handedness, FPS, tracking state, wrist XYZ, velocity XYZ, capture state, active label. Rendering must tolerate `HandFrame=None`/`HandFeatures=None`.

- [ ] **Step 4: Implement `app.py` integration loop**

Use `LatestFrameCamera`; process only new sequence numbers; track one hand; reset motion after loss; call capture controller every processed frame (`None` when no hand); `Space` requests capture; accepted sample saves once; rejected capture writes nothing; `Q/q/Esc` exits. Wrap runtime in `try/finally` to close tracker/camera and call `cv2.destroyAllWindows()`.

- [ ] **Step 5: Add/adjust application-boundary tests**

Mock camera/tracker/UI as needed to assert model-missing error is clear, camera-open error is clear, transient no-hand does not crash, accepted sample saves once, and cleanup occurs on exception.

- [ ] **Step 6: Run integration tests**

Run: `python -m pytest tests/test_pipeline.py -q`
Expected: PASS.

- [ ] **Step 7: Write Windows README setup/run/manual-check instructions**

Document Python 3.11 venv creation, install command, where to place the official MediaPipe Hand Landmarker model bundle, CLI example, controls (`Space`, `Q/Esc`), capture files, and six manual acceptance checks from the spec. Do not claim latency/accuracy numbers not measured in this repo.

- [ ] **Step 8: Run full deterministic suite**

Run: `python -m pytest -q`
Expected: PASS, zero camera hardware required.

- [ ] **Step 9: Static import smoke check**

Run: `python -c "import musicpower; import musicpower.app"`
Expected: exits 0 without opening a camera or loading a model during import.

- [ ] **Step 10: Commit/report**

Report all changed paths, full-suite result, import smoke result, commit SHA if available, and exact manual Windows commands for the user.

---

## Agent execution order and coordination

Use fresh agents per owned task, in this order:

```text
A (foundation + contracts + tracker)
        ↓
B (features)
        ↓
C (motion + stability + capture)
        ↓
D (storage)
        ↓
I (integration)
```

Do not run B/C/D against guessed contracts before A's result is accepted. After A, B can start while the coordinator prepares C, but C must consume the accepted A/B contracts; D must consume accepted C contracts. This favors compatibility over maximum parallelism for the first milestone.

For every agent response, the coordinator verifies before advancing:

1. scope discipline / changed paths;
2. required interfaces exactly match this plan;
3. tests were actually run and their result is reported;
4. no non-goal was introduced;
5. any changed shared contract is explicitly surfaced rather than silently invented.

If an agent reports a blocker or proposes a contract change, stop that dependency chain, adjudicate against the design spec, then issue a corrected follow-up prompt. Do not let downstream agents compensate for an upstream contract mismatch independently.

## Final acceptance gate

After Agent I reports a green suite, perform one independent final review against:

- the design spec;
- this plan;
- the complete changed-path list/diff;
- the reports from A/B/C/D/I.

No claim of Vision Core v0.1 completion until:

- deterministic suite is green;
- import smoke is green;
- user performs the six Windows webcam manual checks;
- any Critical/Important review findings are resolved.

