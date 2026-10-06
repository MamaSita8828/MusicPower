# Agent D — Final UI / Demo v0.5 Worker Report

## Status and authority

DONE for Task D source and deterministic Qt worker verification.

- Accepted parent foundation: `eaf45ab0e07b115135ac3467875e166fe20b2587`.
- Accepted remote parent: `origin/agent-i/final-ui-v0.5-foundation`.
- Branch: `agent-d/final-ui-v0.5-worker`.
- Isolated managed worktree: `C:\Users\isari\.codex\worktrees\final-ui-v05-d\MusicPower`.
- Validated source HEAD / source commit: `d5cceb1e31b4be6b005e6da7e8fca15a449c4397`.
- Source commit message: `feat: add Qt MusicSession worker`.
- This report is committed separately. Final report HEAD, remote branch SHA and ancestry are recorded in the untracked review evidence after publication.

The complete accepted v0.5 design and implementation plan were read before mutation.
The exact accepted MusicSession, preview, music models and hand-control APIs, and the session/preview tests were inspected. Their contracts remain unchanged.

## Changed paths

Exactly these three tracked additions:

1. `src/musicpower/gui/worker.py`
2. `tests/test_gui_worker.py`
3. `docs/agent-reports/final-ui-v0.5-agent-d.md`

No MainWindow, gui_app, settings, theme, preview, MusicSession, Music Core, Gesture, Vision or Audio changes.
No dependency, authoritative-document, README or .gitignore changes.

## Public API

`MusicSessionWorker(QObject)` accepts `MusicSessionConfig` and keyword-only `session_factory=MusicSession`.

Signals:

- `frame_ready(object)`
- `state_changed(object)`
- `session_started(object)`
- `session_stopped()`
- `session_error(str)`
- `finished()`

Registered zero-argument Qt slots:

- `start_session()`
- `poll()`
- `stop_session()`

The session and timer remain private. External code owns QThread construction, moveToThread, queued slot delivery, thread startup and thread shutdown.

## Thread affinity and 10 ms timer

The constructor creates no session, timer or native resources.

After session.start succeeds, start_session creates `QTimer(self)` in the worker's current thread, sets its interval to 10 ms and connects timeout to poll. Its parent is the worker. The selected order is:

1. Construct the single session with the exact config object.
2. session.start returns the authoritative initial state after RUNNING.
3. Create the worker-owned timer and connect polling.
4. Emit session_started(initial_state) while the timer is inactive.
5. Start the timer unless a direct started subscriber already stopped the worker.

The production worker creates no QThread. Lifecycle slots must be delivered in the worker's thread using queued connections.

## Start and one-use lifecycle

The start guard is set before the factory call. Duplicate or reentrant starts are ignored.
Startup failure from either the factory or session.start is caught, with no exception escaping through the Qt slot. If a session exists, stop is attempted even if failed start already terminalized it.

A stopped or failed worker is terminal: later start, poll and stop calls are no-ops. A future MainWindow must create a fresh worker for another session.

## Poll and display frame ownership

Each timer timeout processes at most one session.process_latest call.

- Before successful startup, during stopping, or after finish, poll returns.
- A None update emits no frame or state.
- An update passes the exact frame and routed-hands objects to the accepted render_role_preview.
- The owned BGR ndarray is emitted first through frame_ready.
- The exact authoritative update.state object is then emitted through state_changed.
- A direct frame subscriber that stops the worker suppresses a later state signal after terminal signals.

The worker retains no display buffer and performs no musical decisions, timestamp construction, role routing, smoothing, QImage conversion or preview recomputation.
The accepted renderer owns the independent copy. Tests mutate the original update and later reused session buffers, and also verify ownership across real queued delivery to the main thread.

## Stop, timer teardown and errors

One completion path marks stopping, stops the timer before session.stop, schedules timer deletion and clears the timer reference. Session stop is attempted once; session ownership is then cleared. Finished is recorded before final signals, making reentrant final-signal subscribers harmless.

| Outcome | Final signal sequence |
| --- | --- |
| Normal stop, including no-session stop | session_stopped -> finished |
| Factory/start failure | session_error -> session_stopped -> finished |
| process_latest/preview failure | session_error -> session_stopped -> finished |
| Cleanup-only failure | session_error -> session_stopped -> finished |

Runtime failures stop polling immediately and attempt cleanup. A cleanup exception cannot replace a primary startup or processing failure. Error payloads are plain str(primary), falling back to the exception class name when empty. Python traceback text and localization are not generated.

BaseException boundaries also handle an interrupted session operation without leaking it through Qt. Late timer callbacks and repeated lifecycle requests emit no duplicate terminal signals.

## Real QThread and event-loop evidence

Eight real-thread test cases run fake external sessions with the actual PySide6 event loop:

- Correct session factory/start/poll/stop thread.
- Worker and timer affinity equal the externally owned QThread.
- Timer parent is the worker, interval is 10, and inactive during started emission.
- Timer actively polls a None-producing session.
- A stop slot queued while polling is delivered, emits stopped then finished, and lets the external owner quit the thread.
- Stop and duplicate start queued during startup finish without a second session.
- Independent frame payload survives queued delivery and the next poll's buffer mutation.
- Factory, start, process, preview and cleanup failure cutpoints finish cleanly in the real thread.

Waits use a bounded 5-second test deadline, not production sleeps or polling loops. Thread fixtures wire finished to externally owned thread.quit and thread.finished to worker.deleteLater, wait for clean shutdown, and assert no Qt lifecycle warnings. Real-thread failure tests also assert no stderr traceback.

This proves deterministic event-loop architecture with fake IO; it does not measure native inference/audio latency or camera performance.

## Widget isolation and imports

worker.py imports only QObject, QTimer, Signal and Slot from QtCore.
AST checks reject QtWidgets imports, QThread/QApplication/QImage/QPixmap construction, while loops, sleep calls and terminate calls.

Fresh import smoke covers:

- musicpower
- musicpower.app
- musicpower.music_app
- musicpower.music.session
- musicpower.gui
- musicpower.gui.worker

No QApplication, timer, camera, audio backend or tracker is started. The import regression test guards resource constructors and native camera/window/audio operations.

The accepted tracker module imports MediaPipe at module load. An initial new test incorrectly treated that inherited import as tracker startup. A read-only probe reproduced the same import before worker import; the test was corrected to check resource construction instead. No foundation source was changed.

## TDD evidence

Commands used the shared project-local Python 3.11.16 interpreter with the isolated worktree src on PYTHONPATH and QT_QPA_PLATFORM=offscreen.

| Stage | Actual result |
| --- | --- |
| Startup RED before worker.py existed | ModuleNotFoundError: musicpower.gui.worker; 1 collection error in 0.49s, exit 1 |
| Startup GREEN | 15 passed in 1.31s |
| Polling RED with no-op poll | 7 failed, 16 passed in 1.01s |
| Polling GREEN | 23 passed in 0.87s |
| Runtime-error RED before exception boundary | 4 failed, 23 passed in 1.61s; injected KeyboardInterrupt escaped and interrupted the run, exit 1 |
| Error boundary plus import-harness diagnosis | 1 failed, 37 passed in 2.15s; inherited MediaPipe import assumption was the remaining test-only failure |
| Corrected import guard GREEN | 38 passed in 1.87s |
| Final focused worker verification | 43 passed in 8.19s |

Raw RED/GREEN outputs are retained in the untracked review evidence. The import-harness correction changes only this task's tests.

## Fresh validation

| Check | Actual result |
| --- | --- |
| Accepted foundation baseline, pytest -q | 1830 passed in 21.80s |
| Accepted foundation pip check | No broken requirements found |
| Worker, tests/test_gui_worker.py | 43 passed in 8.19s |
| Session + settings + preview + worker + music runtime regression | 294 passed in 10.15s |
| Full offscreen suite, pytest -q | 1873 passed in 23.15s |
| pip check | No broken requirements found |
| compileall src tests | Exit 0 |
| Six-module import smoke | PASS, exit 0 |
| Staged source diff --check | PASS, exit 0 |
| Parent remote/branch/ancestry gate before source commit | PASS |

Final regression command:

```text
python -m pytest -q tests/test_music_session.py tests/test_gui_settings.py tests/test_gui_preview.py tests/test_gui_worker.py tests/test_music_runtime.py
```

Runtime: Python 3.11.16; PySide6/shiboken6 6.11.2; MediaPipe 0.10.35; NumPy 2.4.6; one cv2 provider, opencv-contrib-python 4.14.0.94; pyFluidSynth 1.4.0; Pillow 12.3.0; pytest 9.1.1. No install or dependency mutation occurred.

## Scope and self-review

Raw-byte comparison before source commit confirmed all 100 foundation files unchanged. Primary checkout HEAD, raw status and all 98 baseline files were also unchanged.

The full staged source/test diff was reviewed. Review covered lazy affinity-safe timer creation, exact config/state/hands forwarding, owned frames, single-use guards, timer-before-session shutdown, primary error preservation, signal order, late callbacks, queued stop, widget isolation and import inactivity.

Self-review found no remaining source defect within the required queued-slot contract. Independent Agent E acceptance was not run: the user explicitly forbids starting Agent E for this task.

## Review package and publication evidence

Untracked review artifacts live under docs/agent-reports:

- final-ui-v0.5-agent-d-review.zip
- final-ui-v0.5-agent-d-review.sha256.txt
- final-ui-v0.5-agent-d-diff.txt
- final-ui-v0.5-agent-d-evidence/

The archive includes this task's three files, explicitly selected accepted foundation context and relevant tests, frozen v0.5 docs, and verification/Git evidence. SHA256 covers exact source bytes; archive validation checks safe unique relative paths, CRC and archived-byte hashes.

Final HEAD, exact remote SHA, ancestry, final scope and clean tracked/staged/unmerged status are recorded in the review evidence after the branch-only fast-forward publication. Review artifacts are not committed.

## Execution rulings

The supplied human-approved design/plan was executed directly; no new design approval or extra design document was requested. The explicit three-path mutation allowlist took precedence over optional skill workspace/ledger files; evidence stays in this report and the authorized untracked review package. The explicit prohibition on starting Agent E took precedence over a skill's independent-review workflow; source self-review and a review package are provided instead.

## Known limitations and boundaries

No remaining Task D source or deterministic-test concern.

No MainWindow or gui_app was created. No settings/theme/preview algorithm or accepted foundation file was modified. No camera, native audio, SoundFont, physical demo or real widget acceptance was run. Whole-v0.5 GUI/native acceptance remains a separate later boundary.

Agent E was not started. Main was not merged. Publication is limited to agent-d/final-ui-v0.5-worker.
