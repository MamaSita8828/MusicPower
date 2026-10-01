# Agent A — Task 1 / Correction 1

STATUS: DONE

Project root: `C:\Users\isari\Cursor\MusicPower`.

The OpenCV provider conflict is corrected in project configuration and the
working environment. A separate clean environment successfully installed the
project and passed its full suite before the working environment was repaired.
This report and the accompanying ZIP provide the source state for independent
review; they do not represent independent acceptance of Task 1 or of Vision Core.

## Cause and observed state

Live preflight matched the previous report: both `opencv-python` and
`opencv-contrib-python` were installed at **4.14.0.94**. Their identical versions
did not make them independent providers: both distributions install the `cv2`
namespace. The previous configuration declared both of them directly.

Installed **mediapipe 0.10.35** metadata contains exactly this OpenCV requirement:

```text
Requires-Dist: opencv-contrib-python
```

It has no OpenCV version bound or headless requirement. Thus the dependency
chain is now `MusicPower -> opencv-contrib-python>=4,<5`, with MediaPipe's
requirement satisfied by the same distribution. The
[official OpenCV package documentation](https://pypi.org/project/opencv-python/)
instructs users to select one of the four distributions and, after a multiple
installation, uninstall the overlapping distributions before installing one.
It identifies contrib as a desktop package containing the main and extra modules.

| Distribution / check | Working before | Clean verification | Working after |
| --- | --- | --- | --- |
| opencv-python | 4.14.0.94 | absent | absent |
| opencv-contrib-python | 4.14.0.94 | 4.14.0.94 | 4.14.0.94 |
| opencv-python-headless | absent | absent | absent |
| opencv-contrib-python-headless | absent | absent | absent |
| Provider count across all four names | **2** | **1** | **1** |
| Exactly one provider | **FAIL** | **PASS** | **PASS** |
| cv2.__version__ | 4.14.0 | 4.14.0 | 4.14.0 |
| GUI build information | WIN32UI | WIN32UI | WIN32UI |
| MediaPipe OpenCV Requires-Dist | opencv-contrib-python | opencv-contrib-python | opencv-contrib-python |

The provider-count assertion was performed separately using
`importlib.metadata.distribution()` for all four names. `pip check` was an
additional dependency check, not the provider-count evidence.

## Exact configuration change and regression

In `pyproject.toml`, removed `opencv-python>=4,<5`; retained
`opencv-contrib-python>=4,<5`, `mediapipe==0.10.35`, and `numpy`. The adjacent
comment now describes the single GUI provider. Python bounds, package version,
build backend, pytest configuration, and dev extra were preserved.

Added `tests/test_packaging.py` with one regression test. It parses actual
project dependencies and optional extras, recognizes all four provider names,
asserts exactly one declared provider, and checks the chosen GUI contrib package
and its `>=4,<5` bound. Installed distributions are audited outside this test.

| Actual command | Result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest tests/test_packaging.py -q` before configuration fix | **RED**, exit 1: `1 failed in 0.21s`; assertion reported both opencv-contrib-python and opencv-python |
| Same command after configuration fix | **GREEN**, exit 0: `1 passed in 0.02s` |

No existing Task 1 test was changed, deleted, skipped, or marked xfail.

## Actual interpreters and environment paths

Working executable, abbreviated **W** in command tables:

```text
C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe
```

Clean verification executable, abbreviated **V**:

```text
C:\Users\isari\Cursor\MusicPower\.venv\verification-correction1-dd6930361b1249308173b3cc5992e2bd\Scripts\python.exe
```

Both reported:

```text
sys.version = 3.11.16 (main, Sep 29 2026, 14:58:48) [MSC v.1944 64 bit (AMD64)]
sys.base_prefix = C:\Users\isari\Cursor\MusicPower\.venv\base-runtime\python
ssl.OPENSSL_VERSION = OpenSSL 3.5.9 29 Sep 2026
```

`sys.executable` was explicitly checked against W or V. Working `sys.prefix`
was the project `.venv`; clean `sys.prefix` was the unique verification directory.
Python version and the existing base runtime were preserved.

Working cv2 location before and after:

```text
C:\Users\isari\Cursor\MusicPower\.venv\Lib\site-packages\cv2\__init__.py
```

Clean cv2 location:

```text
C:\Users\isari\Cursor\MusicPower\.venv\verification-correction1-dd6930361b1249308173b3cc5992e2bd\Lib\site-packages\cv2\__init__.py
```

The import path was asserted to be inside each interpreter's own
`Lib/site-packages`. MediaPipe also imported from that environment's own
site-packages. `musicpower` and `musicpower.vision` imported from the project
`src` tree through editable installation.

Both environments use MediaPipe **0.10.35**, NumPy **2.4.6**, pytest **9.1.1**,
and cv2 **4.14.0**. Comparing installed working distributions before and after
confirmed **all non-OpenCV package versions unchanged**. MusicPower's version
remained 0.1.0; its editable dependency metadata was refreshed.

## Clean installation gate

The verification directory did not exist before creation. The existing, working
base interpreter created it with normal pip bootstrap:

```powershell
.\.venv\base-runtime\python\python.exe -m venv .venv\verification-correction1-dd6930361b1249308173b3cc5992e2bd
```

Result: exit 0. `pyvenv.cfg` was checked for
`include-system-site-packages = false`. No site-packages were copied. Bootstrap
`V -m pip --version` succeeded and reported pip 24.0 inside the new environment.

The actual installation was:

```powershell
.\.venv\verification-correction1-dd6930361b1249308173b3cc5992e2bd\Scripts\python.exe -m pip install -e ".[dev]"
```

Result: exit 0, editable MusicPower 0.1.0 installed with ordinary dependency
resolution, selecting only `opencv-contrib-python==4.14.0.94` among the four
OpenCV providers.

| Verification command / check | Actual result |
| --- | --- |
| All-four-provider metadata audit and import-path assertion | one GUI contrib provider, cv2 4.x, own-environment import: **PASS** |
| `V -m pip check` | exit 0, `No broken requirements found.` |
| `V -c "import cv2, mediapipe, musicpower, musicpower.vision; print(cv2.__file__); print(cv2.__version__); print(mediapipe.__version__)"` | exit 0, clean cv2 path above, 4.14.0, 0.10.35 |
| `V -m pytest -q` | exit 0, **167 passed in 3.01s** |

All clean checks completed successfully before any working OpenCV package was
removed.

## Working environment repair and verification

Immediately before removal, metadata for the two installed OpenCV distributions,
their versions, MediaPipe Requires-Dist, and old MusicPower Requires-Dist was
saved. Both OpenCV distributions resided in the project's working site-packages.
For Python 3.11 their NumPy requirement was `numpy>=2`; installed NumPy 2.4.6
already satisfied it.

| Actual repair command | Result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pip uninstall -y opencv-python opencv-contrib-python` | exit 0; both detected distributions removed; all-four-provider audit then found none |
| `.\.venv\Scripts\python.exe -m pip install opencv-contrib-python==4.14.0.94` | exit 0; exact prior contrib version reinstalled; NumPy already satisfied |
| `.\.venv\Scripts\python.exe -m pip install -e ".[dev]"` | exit 0; MusicPower editable metadata refreshed; other installed dependency versions preserved |

The middle command temporarily warned that the old installed MusicPower metadata
still required opencv-python. Refreshing editable metadata in the final command
removed that stale requirement. Final MusicPower Requires-Dist is:

```text
mediapipe==0.10.35
numpy
opencv-contrib-python<5,>=4
pytest; extra == 'dev'
```

| Actual final working command / check | Result |
| --- | --- |
| All-four-provider audit, MediaPipe metadata, own-environment cv2 import, GUI build information | one opencv-contrib-python 4.14.0.94, Requires-Dist opencv-contrib-python, cv2 4.14.0, WIN32UI: **PASS** |
| `.\.venv\Scripts\python.exe -m pytest -q` | exit 0, **167 passed in 2.58s** |
| `.\.venv\Scripts\python.exe -m pip check` | exit 0, `No broken requirements found.` |
| `.\.venv\Scripts\python.exe -m compileall src` | exit 0 |
| `.\.venv\Scripts\python.exe -c "import ssl, cv2, mediapipe; import musicpower.vision.tracker; print(ssl.OPENSSL_VERSION); print(cv2.__version__); print(cv2.__file__)"` | exit 0; OpenSSL 3.5.9 29 Sep 2026, cv2 4.14.0, working cv2 path above |
| Comparison of all non-OpenCV installed versions against preflight | **PASS**, unchanged |

The original 166 Task 1 cases remain; the new packaging test brings the total
to 167. Final suites reported no warnings or failures.

Command-local cache/temp settings kept runtime artifacts under
`.venv/correction1-4a5676ae93e944ecb0a6b61f1d0f1ad7`: `PYTHONPYCACHEPREFIX`,
`MPLCONFIGDIR`, `TEMP`, `TMP`, `PIP_CACHE_DIR`, and pytest cache/basetemp overrides.
PATH and system settings were not changed. The working `.venv` and
`.venv/base-runtime` were not deleted or recreated.

Raw audit JSON, pre-uninstall METADATA, install logs, and verification command
records are retained in:

```text
C:\Users\isari\Cursor\MusicPower\.venv\correction1-4a5676ae93e944ecb0a6b61f1d0f1ad7\logs
```

## Coordinate representation: source facts only

Geometry, tracking code, public contracts, and existing tests were read-only.
The following describes the existing implementation; it is not a coordinate
contract redesign. MediaPipe's image-coordinate semantics are documented in the
[official Hand Landmarker Python guide](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker/python).

| Question | Implemented behavior and source reference |
| --- | --- |
| What is raw_landmarks? | The first `result.hand_landmarks` hand's `(x,y,z)` values copied into a float32 `(21,3)` array. These are MediaPipe image landmarks: x relative to image width, y relative to image height, z depth relative to the wrist, with a scale roughly comparable to x. See [tracker.py:69](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/tracker.py:69). |
| Which data goes into normalize_landmarks? | That raw image-landmark array is passed directly to the normalizer, with no pixel-space conversion. See [tracker.py:73](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/tracker.py:73). The normalizer subtracts point 0 and divides by the Euclidean 0-to-9 distance in those supplied coordinates. See [models.py:39](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/models.py:39) and [models.py:48](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/models.py:48). |
| Does normalization account for frame width/height? | No. Its inputs are only raw landmarks and eps; there is no width/height multiplication or aspect-ratio compensation. Frame dimensions are checked only for a nonempty BGR input. See [models.py:48](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/models.py:48) and [tracker.py:40](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/tracker.py:40). |
| Is image size stored in HandFrame? | No. Its fields are timestamp_s, handedness, raw_landmarks, normalized_landmarks, wrist_position. See [models.py:85](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/models.py:85). |
| What is wrist_position[2]? | Exactly the third component of the copied raw point 0: MediaPipe's wrist-relative depth value for the wrist itself. The adapter does not force it to zero and does not infer absolute distance to the camera. See [tracker.py:83](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/tracker.py:83). |
| Are world_landmarks used? | No. The adapter extracts only `result.hand_landmarks`; it does not consume hand_world_landmarks or expose metric world coordinates. See [tracker.py:65](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/tracker.py:65) and [tracker.py:69](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/tracker.py:69). |
| What happens to the original timestamp? | Only the integer milliseconds sent to MediaPipe are corrected upward when necessary. `HandFrame.timestamp_s` receives the caller's original seconds, including when milliseconds were adjusted. See [tracker.py:53](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/tracker.py:53), [tracker.py:65](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/tracker.py:65), and [tracker.py:79](C:/Users/isari/Cursor/MusicPower/src/musicpower/vision/tracker.py:79). |

The current normalized arrays therefore express wrist-relative, palm-scaled
coordinates derived from image-normalized x/y and relative depth. They do not
provide calibrated metric 3D accuracy. These facts are supplied for the
coordinator's coordinate-contract decision before Agent B; no geometry change
was made in this correction.

## Changed paths, integrity, and review package

Changed/created in Correction 1 only:

- `pyproject.toml`
- `tests/test_packaging.py`
- `docs/agent-reports/agent-a-task1-correction1.md`
- `docs/agent-reports/agent-a-task1-review.zip`

All 13 protected preflight files, including every existing source/test file,
`.gitignore`, the original Agent A report, Design, Implementation Plan, and both
DOCX documents, retained identical SHA256 values. No new source defect outside
the correction scope was established by these packaging checks.

Review ZIP: `docs/agent-reports/agent-a-task1-review.zip`. Its explicit manifest
is the eleven entries in the hash table below plus this correction report: twelve
files total, with project-relative paths. No recursive directory packing is used.
The frozen candidate hashes were checked after final tests. The report's own hash
is intentionally omitted from this report.

| Included file | SHA256 of final checked bytes |
| --- | --- |
| `.gitignore` | `2e700e295f4fb98e431fabdf07e022a795ce38ab96e287787547346a9fe74cd4` |
| `pyproject.toml` | `4c15724396a99b08f35fea3a8ba9d77093afc2e787a916c1054c4484ccfa5548` |
| `src/musicpower/__init__.py` | `e7d11aa61ac956a9433898d1d65e737dbcc93009f545aaee4c642a86812b10f1` |
| `src/musicpower/vision/__init__.py` | `25624b45d9df62be9cf9e971b5ef61fe0711540df9301543fd7aa541ee74dfa0` |
| `src/musicpower/vision/topology.py` | `ebb0cfc2f12402b55f97e3dd337a38426242dac0205be9c118fbadff4cde37ee` |
| `src/musicpower/vision/models.py` | `ebb6b1ee3aa56ccc8825d1f9e951540f315988f9d69c8f2128fefb4571e9f7d5` |
| `src/musicpower/vision/tracker.py` | `da29807ff9f96c476ae2f9ab68cab18f937b8b4d7d688c71b4edb097328cd1cd` |
| `tests/test_models.py` | `1c4bf71c24c27d0d7681feb2cc145444cb7f02294e12267b6d7e28de24d86266` |
| `tests/test_tracker.py` | `8c62faf1afb17ef6bc93252cc7613c98ff30622322b0afde412fe48cb80cd2c2` |
| `tests/test_packaging.py` | `f3d7fe1068c7ee4f05357aa9f69e1f7ba7b2295987669a74ba29875474d1d9ec` |
| `docs/agent-reports/agent-a-vision-core-task1.md` | `fda529427ab072a59db3159833cd5de432a5b9c55ff08149dfd581704b7cc0cf` |

## Git

Both preflight and postflight `git status --short --branch` reported:

```text
fatal: not a git repository (or any of the parent directories): .git
```

Git not initialized. Branch: N/A. Commit SHA: NONE. No Git mutation performed.

## Remaining limitations

- Validation covers installation, dependency metadata, imports, configuration,
  compilation, and deterministic unit tests. No physical camera was opened, no
  `.task` model was downloaded or loaded for inference, and no musical latency
  was measured.
- GUI support was checked via the selected desktop wheel and its WIN32UI build
  metadata; no actual OpenCV window was opened.
- The coordinate representation described above remains subject to the
  coordinator's decision. Metric 3D accuracy and absolute wrist distance are not
  claims of the current implementation.
- System Python was not used for the task or repaired. No other agent was
  started, and work did not proceed to Task 2.

No remaining blocker was found for Correction 1. The unique verification
environment and runtime evidence have been retained under `.venv`.
