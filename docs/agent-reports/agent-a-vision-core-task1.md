# Agent A — Vision Core Task 1 Report

## Status

DONE_WITH_CONCERNS

Task 1 is implemented and verified. The existing system Python 3.11.0 has a
broken `_ssl` extension; all successful installation and validation commands
used the isolated, working Python 3.11.16 environment under `.venv` instead.

## Changed paths

- `.gitignore`
- `pyproject.toml`
- `src/musicpower/__init__.py`
- `src/musicpower/vision/__init__.py`
- `src/musicpower/vision/topology.py`
- `src/musicpower/vision/models.py`
- `src/musicpower/vision/tracker.py`
- `tests/test_models.py`
- `tests/test_tracker.py`
- `docs/agent-reports/agent-a-vision-core-task1.md`

Runtime-only artifacts: `.venv/`, `.pytest_cache/`, and Python `__pycache__/`
directories. These are covered by `.gitignore`. No `.task` model was downloaded.

## Public interfaces

`musicpower.vision.topology`:

- `HAND_CONNECTIONS: tuple[tuple[int, int], ...]`: exactly the 21 frozen edges,
  in the specified order.
- `FINGER_TIPS: tuple[int, ...] = (4, 8, 12, 16, 20)`.
- `PALM_POINTS: tuple[int, ...] = (0, 5, 9, 13, 17)`.

`musicpower.vision.models`:

- `InvalidLandmarksError(ValueError)`.
- `normalize_landmarks(raw: np.ndarray, eps: float = 1e-6) -> np.ndarray`.
- `HandFrame(timestamp_s, handedness, raw_landmarks, normalized_landmarks, wrist_position)`.
- `MotionState(timestamp_s, wrist_velocity, wrist_acceleration)`.
- `HandFeatures(timestamp_s, handedness, normalized_landmarks, bone_vectors, joint_angles_rad, finger_distances, palm_center, palm_normal, wrist_position, wrist_velocity, wrist_acceleration)`.
- `CameraFrame(sequence: int, timestamp_s: float, bgr: np.ndarray)`.

All four models are frozen dataclasses. Numeric contract arrays are copied to
float32, validated for shape and finite values, and remain writable NumPy arrays.
Optional acceleration remains `None` when absent. Landmark fields reject unsafe
0-to-9 palm scale and complex input. Normalization preserves the input, centers
at wrist 0, and scales by the Euclidean 0-to-9 distance; intermediate float64
arithmetic prevents avoidable float32 norm overflow. Unrepresentable float32
input/output is rejected rather than replaced with zeros.

| Contract field | Shape |
| --- | --- |
| HandFrame raw_landmarks, normalized_landmarks | `(21, 3)` |
| HandFrame wrist_position | `(3,)` |
| MotionState wrist_velocity | `(3,)` |
| MotionState wrist_acceleration | `None` or `(3,)` |
| HandFeatures normalized_landmarks, bone_vectors | `(21, 3)` |
| HandFeatures joint_angles_rad | `(10,)` |
| HandFeatures finger_distances | `(9,)` |
| HandFeatures palm_center, palm_normal, wrist_position, wrist_velocity | `(3,)` |
| HandFeatures wrist_acceleration | `None` or `(3,)` |

CameraFrame keeps an independent copy of the supplied BGR array. Models and
topology have no MediaPipe imports. `musicpower.vision` re-exports these models,
the normalization API, and the topology constants.

`musicpower.vision.tracker`:

- `HandTracker(model_path: str | os.PathLike[str])`.
- `HandTracker.process_bgr(frame_bgr: np.ndarray, timestamp_s: float) -> HandFrame | None`.
- `HandTracker.close() -> None` and context-manager methods.
- `LatestFrameCamera(camera_index: int = 0)`.
- `LatestFrameCamera.start() -> None`.
- `LatestFrameCamera.get_latest(after_sequence: int = -1) -> CameraFrame | None`.
- `LatestFrameCamera.close() -> None` and context-manager methods.

HandTracker uses the installed MediaPipe Tasks HandLandmarker API in VIDEO mode
with `num_hands=1`. It accepts nonempty uint8 BGR images, converts to RGB, rounds
seconds to integer milliseconds, and increases a repeated/decreasing millisecond
timestamp to at least the previous value plus one. It guards the MediaPipe signed
int64 microsecond range. HandFrame retains the original caller timestamp. The
first tracked hand and its first handedness category are used; missing handedness
is `None`. Wrist position is an independent copy of raw point 0. Missing hands
return `None`; invalid landmarks raise `InvalidLandmarksError`.

LatestFrameCamera opens only on start and publishes one latest-frame slot under
a lock; there is no production queue, deque, or frame backlog. Sequence starts at
0 and increases only for successful publications. Timestamps use
`time.monotonic()`. Reads returning failure/None or raising `cv2.error` retry
after a stop-aware 10 ms backoff. Consumers receive copied pixels and can skip
frames using `after_sequence`. Repeated start is safe while active; close is
terminal. Close signals stop, releases once to unblock a pending read, joins the
worker, and clears the slot. If the native backend still leaves the worker alive
after two seconds, close raises a clear RuntimeError rather than silently claiming
successful shutdown.

## Tests

Commands were run in `C:\Users\isari\Cursor\MusicPower` with `.venv\Scripts`
prepended to the command-local PATH. MediaPipe imports used
`MPLCONFIGDIR=.venv\matplotlib-cache` so its matplotlib runtime cache stayed
inside the virtual environment.

| Command, in execution order | Actual result |
| --- | --- |
| `python -m pytest tests/test_models.py -q` | RED: exit 1, collection error `ModuleNotFoundError: No module named 'musicpower'`; package was not implemented yet |
| `python -m pytest tests/test_models.py -q` | GREEN: 119 passed in 0.19 s, exit 0 |
| `python -m pytest tests/test_tracker.py -q` | RED: exit 1, collection error importing the absent `musicpower.vision.tracker` adapter |
| `python -m pytest tests/test_models.py tests/test_tracker.py -q` | GREEN: 158 passed in 2.95 s, exit 0 |
| `python -m pytest tests/test_models.py -q -k complex --tb=short` | Self-review regression RED: 7 failed, 119 deselected, 7 ComplexWarnings in 0.15 s, exit 1; complex values were silently cast to real |
| `python -m pytest tests/test_tracker.py -q -k unsafe_timestamps --tb=short` | Self-review regression RED: 1 failed, 5 passed, 34 deselected in 0.68 s, exit 1; timestamp `1e308` caused OverflowError |
| `python -m pytest tests/test_models.py -q -k complex --tb=short` | GREEN after fix: 7 passed, 119 deselected in 0.09 s, exit 0 |
| `python -m pytest tests/test_tracker.py -q -k unsafe_timestamps --tb=short` | GREEN after fix: 6 passed, 34 deselected in 0.61 s, exit 0 |
| `python -m pytest tests/test_models.py tests/test_tracker.py -q` | Final GREEN: 166 passed in 0.73 s, exit 0 |
| `python -m pytest -q` | Final GREEN: 166 passed in 0.83 s, exit 0 |
| `python -m compileall src` | Exit 0 |
| `python -c "import musicpower; import musicpower.vision"` | Exit 0 |
| `python -m pip check` | `No broken requirements found.`, exit 0 |

Final suite: 126 model/topology/normalization cases and 40 tracker/camera cases.
No warnings or failures in the final runs. Inference/model loading and physical
camera opening are replaced at their external boundaries; real MediaPipe option
objects, Image objects, and OpenCV color conversion are exercised. Camera tests
use controlled reads and synchronization, with no arbitrary test sleeps.

Self-review was performed by Agent A without delegation, as explicitly required.
Both identified validation defects received failing regression tests before the
fixes and then passed. No independent-review or hardware-inference claim is made;
those later integration gates are outside Task 1.

## Environment

- OS: Windows, x86-64.
- Verification executable: `.venv\Scripts\python.exe`.
- Python: **3.11.16**.
- MediaPipe: **0.10.35**.
- OpenCV runtime (`cv2.__version__`): **4.14.0**.
- `opencv-python` and `opencv-contrib-python` distributions: **4.14.0.94**.
- NumPy: **2.4.6**.
- pytest: **9.1.1**.
- Package: MusicPower **0.1.0**, editable installation.

Initial `python -m venv .venv` succeeded with system Python 3.11.0, but the
subsequent `.venv\Scripts\python.exe -m pip install --disable-pip-version-check numpy pytest`
failed because that interpreter could not import `_ssl`. The same import failure
was reproduced in the system interpreter; adding its DLL directory did not solve
it. System files were not modified.

A clean CPython 3.11.16 standalone runtime was downloaded from the
[Astral python-build-standalone release](https://github.com/astral-sh/python-build-standalone/releases/tag/20260929)
into `.venv/base-runtime`. Archive SHA256 was checked against the release asset:
`fe8c767e9d9b19f6780b8a843fe68f6c52c4e9771b1d4db3b4af4d8883d49530`.
It recreated the task's `.venv` without clearing user files, and SSL import
then succeeded (OpenSSL 3.5.9).

Successful setup commands:

```powershell
.\.venv\base-runtime\python\python.exe -m venv --without-pip .venv
.\.venv\Scripts\python.exe -m pip install --disable-pip-version-check --no-cache-dir numpy pytest
.\.venv\Scripts\python.exe -m pip install --disable-pip-version-check --no-cache-dir -e '.[dev]'
```

The first editable install succeeded but MediaPipe's unbounded transitive
`opencv-contrib-python` dependency selected 5.0.0.93, and actual `cv2` imported as
5.0.0. To satisfy the required OpenCV 4.x runtime on subsequent clean installs,
`pyproject.toml` bounds that existing transitive provider to `>=4,<5` as well as
the requested `opencv-python` dependency. Repeating the same editable-install
command succeeded and produced the verified 4.14.0 runtime. This is a dependency
compatibility bound; no additional feature subsystem was introduced.

MediaPipe API usage was checked against the installed 0.10.35 signatures and the
[official Hand Landmarker Python guide](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python).

To repeat validation while the system interpreter remains broken, use
`.\.venv\Scripts\python.exe` explicitly or prepend `.venv\Scripts` to PATH.

## Git

Git not initialized.

- Branch: N/A.
- Commit SHA: NONE.
- Preflight `git status`, root discovery, and log all reported that the project
  is not a Git repository.
- Postflight `git status --short --branch` confirmed the same state: exit 1,
  `fatal: not a git repository (or any of the parent directories): .git`.
- No Git initialization, staging, commit, push, PR, or destructive operation.

## Concerns

- Existing system Python 3.11.0 still cannot load `_ssl`. Use the verified
  project `.venv` (Python 3.11.16) for installation and tests; repairing the
  system interpreter is outside the allowed mutation scope.

## Scope confirmation

Only the nine permitted configuration/source/test files and this report were
created. The only persistent project artifacts beyond that list are the explicitly
allowed virtual environment and caches. No features, motion estimator, stability,
capture controller, storage, gesture recognition, ML, MIDI/audio, GUI, or app
integration module was implemented. No other agent was started or delegated.

The final Python filesystem/hash postflight exited 0: exactly 10 allowed created
files, no unexpected paths, all four original document hashes unchanged, and
required virtual-environment/cache ignore rules present.

All four original documents were inspected recursively and preserved. The flat
Design and Implementation filenames supplied by the task were the authority;
the older architecture's FIFO and broader stack were not adopted. Original
document SHA256 values, confirmed unchanged after implementation:

| Original document | SHA256 |
| --- | --- |
| `docs/2026-10-01-musicpower-vision-core-v0.1-design.md` | `09d19c7fa63183897102717aa7f5559cc9f97b1ee031bdf1c8ac5cdb1b8d6d5a` |
| `docs/2026-10-01-musicpower-vision-core-v0.1-implementation.md` | `de5ebacbd3e4b880e8a49df153469e003ea56a3c2a9c4e5f2c62aded34cf22be` |
| `docs/Коадаптивная_музыкальная_система_описание.docx` | `e4545ffd2c0f500a2d7843c9edcffea0a78e614eb17aa3e78fffc58c80ce67bd` |
| `docs/Методология_эксперимента_шаблон.docx` | `1e9a39a9e0af31b42b00f79818d1b60aeef85793aa16dc8ee952265d5235c78b` |
