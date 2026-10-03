# Vision Core — CR-003 Camera Shutdown

## Status

DONE — correction implemented, deterministically verified, and prepared for review.
Manual hardware: **RETEST REQUIRED**. Gesture Engine v0.2: **NOT ACCEPTED**.

## Baseline / ownership

- Parent: `400d6cd689bad3fff0320216ecb65e7e6b79601b`.
- Branch: `cr-003/camera-shutdown-lifecycle`.
- Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\vision-cr003`.
- Source commit: `8489393220329995043a37b391f8b86db8183fe8`.
- Frozen local/remote main: `97bb70e3154984cfcf63d242862af508c2793a6c`.
- `git fetch origin --prune` succeeded before worktree creation.
  The integration and main refs matched the required SHAs; a fresh
  `git ls-remote` check before the source commit confirmed both remote refs.
- No changes to the primary checkout or other agents' worktrees. No delegation,
  reintegration, merge, main update, dependency installation, or v0.3 work.

## Trigger

User-provided post-CR002 Windows hardware evidence: two consecutive normal
`Esc` exits raised:

```text
RuntimeError: Camera capture thread did not stop after release
```

The application could reopen the camera after each process exited. That does
not establish successful thread shutdown. The CR-002 timestamp crash did not
recur; **CR-002 hardware smoke = PASS according to the user's evidence**.
This correction did not perform that hardware run.

## Root cause

Source inspection at the parent proved that `LatestFrameCamera.close()`
signaled stop, immediately called `_release_capture()`, then joined the worker
for 2.0 s. The capture loop could concurrently be blocked in `capture.read()`.
There was no initial graceful wait. The old `ControlledCapture.release()`
explicitly puts an unblock response in its queue, so its passing cleanup tests
did not exclude this concurrent release/read scenario.

The new regression demonstrated the ordering defect: with a worker already
inside a read that can return naturally during join, pre-fix close called
release while that read was active. It failed on
`assert not capture.release_while_reading`.

The exact native Windows/OpenCV backend mechanism behind the observed
non-termination remains a hypothesis. These source/tests prove premature
release and the corrected lifecycle order, not a driver-level diagnosis or
hardware resolution.

Current implementation: `src/musicpower/vision/tracker.py:201`.
Normal ordering regression: `tests/test_tracker.py:300`.

## Decision

Two-phase shutdown, with private constants only:

- `_CAMERA_GRACEFUL_CLOSE_TIMEOUT_S = 0.5`.
- `_CAMERA_FORCED_CLOSE_TIMEOUT_S = 2.0`.

There is no public API or CLI change. Existing startup checks, thread creation,
read retry/backoff, latest slot, sequence, camera timestamps, tracker/model
handling, frame copies and release guard are preserved.

The stop-driven capture-loop `finally` now leaves release to `close()`, so
the normal-path release follows actual worker termination. If the worker exits
unexpectedly before stop, its existing `finally` cleanup still releases capture.
See `src/musicpower/vision/tracker.py:180`.

## Normal path

stop → graceful join → release.

Close waits for an active worker before releasing capture. An event-controlled
read is allowed to return only when the join hook observes stop. A worker-target
wrapper records its completed exit. The exact log is:

```text
read_enter → stop_seen → read_exit → worker_exit → release
```

The test exercises successful read, failed read, and `cv2.error` during stop;
all three exit without overlap or RuntimeError. Repeated close performs no
additional join/release or thread creation.

## Forced fallback

stop → graceful join timeout → release → forced join.

A separate fake read can finish only when release signals its return event.
The test uses a zero graceful timeout and a bounded 1.0 s forced timeout;
the event immediately unblocks the real worker. Release occurs after the first
join and before the second. Concurrent release/read is retained only for this
fallback. See `tests/test_tracker.py:337`.

The previous queue-driven fixture also uses a patched zero graceful timeout,
so existing camera tests remain fast and retain all original assertions.

## Hard failure

Worker remains alive after forced release → the original RuntimeError.

The stubborn-read test keeps its escape event unset through both joins and
release. Both timeouts are patched to zero; the join hook records the passed
timeouts and also performs a real zero-time join so pre-fix RED cannot wait the
old hardcoded 2.0 s. The worker is still alive when close raises. A final
test-controlled escape event and bounded join terminate it even if an assertion
fails. After it exits, close remains release-once.
See `tests/test_tracker.py:370`.

Already-exited workers are tested both after a stop request and after an
unexpected backend error. No unnecessary join or unsafe concurrent release
occurs. Never-started, open failure, thread-start failure, transient read errors,
context-manager cleanup and processing-exception tests remain intact.

## Files changed

Tracked correction files, relative to the parent:

- `src/musicpower/vision/tracker.py`.
- `tests/test_tracker.py`.
- `docs/2026-10-01-musicpower-vision-core-v0.1-design.md`.
- `docs/2026-10-01-musicpower-vision-core-v0.1-implementation.md`.
- `docs/agent-reports/vision-core-cr-003-camera-shutdown.md` (this report).

The two v0.1 documents already specified camera cleanup; only one CR-003
paragraph was added to each. README and both pipeline test files are unchanged.

Untracked review outputs:

- `docs/agent-reports/vision-core-cr-003-camera-shutdown-review.zip`.
- `docs/agent-reports/vision-core-cr-003-camera-shutdown-review.sha256.txt`.
- `docs/agent-reports/vision-core-cr-003-camera-shutdown-diff.txt`.

The existing ignore rule covers ZIP files; none of these artifacts is staged
or committed.

## Tests

All commands ran in the correction worktree. The table uses `$python` as a
readability abbreviation for the actual executable:

`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`.

Every Python command had command-local
`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\vision-cr003\src`.
The imported tracker path was verified to resolve inside that worktree.
No system Python, new environment, dependency changes, camera, model inference
or UI was used.

| Actual command | Actual result |
| --- | --- |
| `$python -m pytest -q` at the untouched parent | 1019 passed in 10.81 s; exit 0 |
| `$python -m pytest tests/test_tracker.py::test_camera_normal_close_joins_before_release_without_read_overlap -q` before implementation, before parametrization | RED: 1 failed in 0.80 s; exit 1; release while read was active |
| `$python -m pytest tests/test_tracker.py -q -k 'normal_close or forced_close or stubborn_worker or already_exited' --tb=short` before implementation | RED: 7 failed, 40 deselected in 0.81 s; exit 1 |
| `$python -m pytest tests/test_tracker.py -q` after implementation | GREEN: 47 passed in 0.79 s; exit 0 |
| `$python -m pytest tests/test_tracker.py -q -k 'normal_close or forced_close or stubborn_worker or already_exited'` | GREEN: 7 passed, 40 deselected in 0.67 s; exit 0 |
| `$python -m pytest tests/test_pipeline.py -q` | 42 passed in 1.68 s; exit 0 |
| `$python -m pytest tests/test_gesture_pipeline.py -q` | 48 passed in 1.28 s; exit 0 |
| `$python -m pytest tests/test_gesture_stabilizer.py tests/test_gesture_pipeline.py -q -k timestamp` | 55 passed, 132 deselected in 0.82 s; exit 0 |
| `$python -m pytest -q` after implementation | 1026 passed in 8.02 s; exit 0 |
| `$python -m pip check` | No broken requirements found; exit 0 |
| `$python -m compileall src tests` | PASS; exit 0 |
| `$python -c "import musicpower; import musicpower.app; import musicpower.vision.tracker; import musicpower.gesture; print('CR-003 imports OK')"` | CR-003 imports OK; exit 0 |
| `git diff --check` and `git diff --cached --check` | PASS; no whitespace errors |

CR-002 coverage explicitly includes distinct new camera sequences sharing a
timestamp for all four known gestures, unchanged camera timebase, duplicate
timestamps contributing zero dwell, and non-finite/decreasing time rejection.
No skip/xfail or weakened existing assertions were introduced.

Deterministic tests exercise fake native boundaries. They are not physical
camera tests, real inference tests, measured musical latency, clean-install
verification or independent acceptance.

## Environment

- Windows.
- Python: 3.11.16.
- Executable: `C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`.
- Base runtime: `C:\Users\isari\Cursor\MusicPower\.venv\base-runtime\python`.
- MediaPipe distribution: 0.10.35.
- OpenCV provider: opencv-contrib-python 4.14.0.94.
- NumPy: 2.4.6.
- pytest: 9.1.1.

## Contract audit

**PASS A–S.**

| Item | Evidence |
| --- | --- |
| A — latest-frame architecture | Capture-loop publication body unchanged; one locked latest slot |
| B — sequence semantics | Same sequence increment and get_latest logic |
| C — timestamps | Same time.monotonic publication; HandTracker unchanged |
| D — stop first | close sets stop before both joins/release |
| E — wait before release | Graceful join precedes normal release |
| F — no normal overlap | Three event-controlled normal read outcomes; exact exit/release log |
| G — forced release | Release-only unblock fake stops successfully |
| H — second join | Fallback test records both joins around release |
| I — stubborn worker error | Original RuntimeError asserted while worker is alive |
| J — no suppression | Production shutdown error is raised directly |
| K — idempotency | Existing and new repeated-close assertions; release guard unchanged |
| L — app unchanged | Empty diff and raw checkout SHA256 unchanged from parent checkout |
| M — Gesture Engine unchanged | All gesture source/tests unchanged |
| N — CR-002 unchanged | Stabilizer, timestamp tests and v0.2 documents unchanged; 55 time cases pass |
| O — capture/storage unchanged | Byte hashes unchanged |
| P — dependencies unchanged | pyproject.toml unchanged; no installation or new dependency |
| Q — no timeout-inflation-only fix | Order changed; existing 2.0 s forced timeout preserved |
| R — no sleep workaround | No added production sleep; existing read backoff unchanged |
| S — main unchanged | Local/main and origin/main remain frozen; only correction branch publication |

An AST audit verified the complete HandTracker class, camera construction/start,
get_latest, release guard and context methods are unchanged. The capture-loop
try body is unchanged. All 24 existing tracker test functions (40 parameterized
cases) and ControlledCapture are unchanged. The old fixture only receives the
test-time graceful-timeout override.

Raw checkout SHA256 comparison against the 55-file parent worktree snapshot
found only the four intended source/test/document changes before this report.
app.py SHA256 remains
`ae14588ada497ab43ddf37f6f376e3b547d918f1c42dd97825bc1b0f67063006`.

## Hardware

**RETEST REQUIRED** on the same Windows webcam/model setup.

After independent review and separately authorized integration, re-run normal
Esc exits repeatedly and confirm no camera-thread RuntimeError, clean resource
release and successful subsequent startup. CR-002 timestamps and the remaining
v0.2 manual gesture/capture checks must remain valid.

This task did not open a physical camera or download a model. It does not mark
Gesture Engine v0.2 accepted and does not start reintegration.

## Concerns

- Native Windows camera shutdown behavior is not proven resolved by these
  deterministic tests; hardware retest remains required.
- A backend that still cannot stop after forced release continues to raise the
  original RuntimeError. The forced fallback cannot guarantee every native
  driver will unblock; that is deliberately visible rather than suppressed.
