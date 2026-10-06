# Final UI / Demo v0.5 — Agent B Report

## Status and authority

DONE — Task B, reusable MusicSession and legacy CLI extraction. This is an automated runtime code gate, not acceptance of the full v0.5 GUI or hardware milestone.

Accepted Agent A parent: `41a878f3f0b7e0c760ddb8394a9046169467697d`.

Branch: `agent-b/final-ui-v0.5-session`.

Worktree: `C:\Users\isari\.codex\worktrees\final-ui-v05-b\MusicPower`.

HEAD: `agent-b/final-ui-v0.5-session^{commit}`. This report is included in the feature commit. Its full final local/remote SHA is recorded after committing in the review ZIP's `evidence/git-head-and-remote.txt`, the external SHA256 manifest header and the final handoff, avoiding a circular self-reference in this report.

Preflight fetched origin with prune and confirmed the exact accepted A remote. The managed isolated worktree was created at that SHA before creating the requested branch. Parent ancestry passed. Before product/test mutation the parent reproduced with **1639 passed in 17.56s**, and pip check returned **No broken requirements found**.

Both complete v0.5 documents were read before edits, along with the accepted music_app, Music models/controller/audio/hand-control/HUD, Gesture contracts/recognizer/stabilizer, Vision models/features/motion/camera/two-hand tracker and accepted runtime tests. The older 1599 count in the design describes pre-A history; current accepted A has 1639 tests.

## Public API

Defined only in `musicpower.music.session`:

```python
class MusicSessionError(RuntimeError): ...

@dataclass(frozen=True)
class MusicSessionConfig:
    model_path: Path
    soundfont_path: Path
    camera_index: int = 0
    hand_mode: HandMode = HandMode.TWO_HAND
    hand_roles: HandRoles = HandRoles.NORMAL
    initial_instrument: InstrumentId = InstrumentId.PIANO

class SessionLifecycle(str, Enum):
    NEW = "NEW"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"

@dataclass(frozen=True)
class MusicSessionUpdate:
    frame_bgr: np.ndarray
    routed_hands: RoutedHands
    state: MusicState

class MusicSession:
    def __init__(self, config: MusicSessionConfig) -> None: ...
    @property
    def lifecycle(self) -> SessionLifecycle: ...
    def start(self) -> MusicState: ...
    def process_latest(self) -> MusicSessionUpdate | None: ...
    def stop(self) -> None: ...
```

Config validates a nonnegative integer camera index (excluding bool) and exact public enums; invalid values raise ValueError. Paths normalize to Path without existence checks. Config and session constructors neither inspect files nor construct runtime resources.

The runtime is sequential and owns one launch. Successful lifecycle is NEW → STARTING → RUNNING → STOPPING → STOPPED. Failed startup cleans acquired resources and ends STOPPED. A stopped object cannot restart or process frames; callers create a fresh object for another launch.

## Startup and initial instrument

Exact order:

1. Require NEW; enter STARTING.
2. Validate both existing regular files, case-insensitive `.task` / `.sf2`, before any resource. Files are external and never downloaded.
3. Construct/start FluidSynthAudioEngine with the configured SoundFont.
4. Construct TwoHandTracker with the configured model.
5. Construct HandRoleRouter, MotionEstimator and GestureStabilizer.
6. Construct the accepted AirInstrumentController with MusicControllerConfig forwarding hand_mode, hand_roles and initial_instrument.
7. Call controller.bootstrap once and execute that exact command tuple through the accepted executor.
8. Construct/start LatestFrameCamera, set last sequence to -1, enter RUNNING and return the authoritative bootstrap state.

No manual PROGRAM_CHANGE is added. All five profiles are tested using the real accepted controller: Piano/SCALE/0, Violin/CONTINUOUS/40, Acoustic Guitar/SCALE/25, Flute/CONTINUOUS/73, Cello/CONTINUOUS/42. ONE_HAND expression remains 100. Legacy CLI remains Piano by default.

### Partial startup failure matrix

| Cut point | Primary error contract | Already acquired cleanup |
|---|---|---|
| Missing/directory/wrong-suffix model or SoundFont; asset inspection OSError | Actionable MusicSessionError with path/cause | No resource creation |
| Audio constructor | Wrapped MusicSessionError, original cause retained | No tracker/camera |
| Audio start | Wrapped MusicSessionError, original cause retained | Audio close; no tracker/camera |
| Tracker constructor | Wrapped MusicSessionError, original cause retained | Audio close |
| Router/motion/stabilizer/controller constructor | Original domain error unchanged | Acquired audio/tracker close; no camera |
| Controller bootstrap or bootstrap execution | Original error unchanged | Controller shutdown/MIDI attempted, audio/tracker close; no camera |
| Camera constructor | Wrapped MusicSessionError, original cause retained | Musical shutdown, audio/tracker close |
| Camera start | Wrapped MusicSessionError, original cause retained | Musical shutdown, audio/tracker/camera close |
| Interrupted startup | Original KeyboardInterrupt unchanged | All acquired cleanup attempted |

Cleanup failures become notes on the primary startup error. Tests inject several simultaneous partial-cleanup failures and verify primary identity/cause, acquired-resource attempts and terminal lifecycle.

## New-frame processing and frame ownership

process_latest is valid only in RUNNING. It requests camera.get_latest(after_sequence=last_sequence). None, replayed and older sequences return None without advancing tracker, router, motion, gesture, music or MIDI. Distinct new sequences with equal observation timestamps are processed; accepted CR-002 dwell/time semantics remain authoritative.

For a new sequence: advance sequence, tracker.process_bgr with the exact camera BGR/time, route hands with configured mode/roles, then process **only the routed Play hand** through accepted motion/features/recognizer. Missing Play resets motion and produces unknown_prediction. Accepted InvalidLandmarksError from tracking produces zero hands for that observation; unexpected errors propagate unchanged.

Gesture stabilization and controller.update both use frame.timestamp_s. The exact controller command tuple is executed in original order, including duplicate commands. Expression hands never enter motion/features/recognition.

The returned frozen update contains the exact RoutedHands and MusicState objects plus an undrawn independent copy of the original camera pixels. Tests verify shape/dtype, original pixel content, shares_memory false, mutation independence in both directions and no HUD/window calls by session.

RUNNING processing exceptions remain primary and leave cleanup to the caller. No new session, fallback algorithm or fabricated time is introduced.

## Stop and terminal safety

stop attempts, in order: controller.shutdown, returned shutdown MIDI, audio.close, tracker.close, camera.close. Every applicable cleanup step is attempted even after an error or interruption. Owned references are cleared and lifecycle becomes STOPPED before one combined cleanup-only MusicSessionError is raised.

Active-note tests verify NOTE_OFF → ALL_NOTES_OFF → centered PITCH_BEND before resource closes. Repeated stop is a no-op with no duplicate MIDI or close. NEW stop performs no resource operation. Session owns no windows and never destroys presentation resources.

Accepted camera CR-003 graceful/forced-close implementation and native audio cleanup are reused unchanged. Fake-based tests establish invocation/error contracts; they do not establish hardware shutdown acceptance.

## Legacy CLI parity and test adaptation

music_app is now the OpenCV presentation shell. Parser defaults, five public options, `_require_file` behavior/messages and main error reporting are unchanged. CLI still performs model/SoundFont and Windows-font preflight before constructing MusicSession; session independently revalidates the assets on start.

The loop calls session.process_latest, sleeps 0.01 on None, otherwise passes update.frame_bgr/routed_hands/state to the accepted render_music_frame and imshow, then polls Q/q/Esc. Cleanup stops the session before destroying windows. Primary exceptions survive cleanup failures through notes; cleanup-only failures produce actionable CLI diagnostics and return 1. Normal exit returns 0.

The only change in tests/test_music_runtime.py is importing session and moving eleven pipeline monkeypatch targets from app to session. Fonts/HUD/windows/poll/sleep targets stay on app. All accepted real algorithms remain in use. AST comparison confirmed all **25 accepted test function bodies plus assert_cleanup unchanged**; no case/assertion was deleted, weakened, skipped or converted to xfail. Parser, static preflight and main ASTs are also unchanged.

## TDD and fresh verification

Interpreter: `C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`. Every Python command used this worktree as cwd and process-local PYTHONPATH pointing at its src. No dependency installation or clean-environment claim.

Commands below are arguments to that executable; captured commands/stdout/exit codes are in the review ZIP.

| Check | Actual command | Actual result |
|---|---|---|
| Parent before edits | -m pytest -q | 1639 passed in 17.56s; exit 0 |
| Parent dependencies | -m pip check | No broken requirements found; exit 0 |
| Initial RED before session production code | -m pytest -q tests/test_music_session.py | Collection ImportError: cannot import name session from musicpower.music; 1 error in 0.33s; exit 1 |
| Session GREEN | -m pytest -q tests/test_music_session.py | 81 passed in 2.38s; exit 0 |
| CLI extraction RED before music_app edit | -m pytest -q tests/test_music_session.py::test_legacy_cli_uses_real_session_after_file_and_font_preflight | 1 failed in 1.08s; direct-audio guard proved CLI still owned audio instead of calling session |
| Final focused GREEN | -m pytest -q tests/test_music_session.py tests/test_music_runtime.py | 146 passed in 3.27s; exit 0 |
| Music regression | -m pytest -q tests/test_music_models.py tests/test_music_hand_control.py tests/test_music_pitch.py tests/test_music_controller.py tests/test_music_audio.py tests/test_music_hud.py tests/test_music_session.py tests/test_music_runtime.py | 636 passed in 4.73s; exit 0 |
| Full regression | -m pytest -q | 1724 passed in 14.57s; exit 0 |
| Dependencies | -m pip check | No broken requirements found; exit 0 |
| Compilation | -m compileall src tests | PASS; exit 0 |
| Guarded imports | Import musicpower, musicpower.app, musicpower.music, musicpower.music.session, musicpower.music_app | PASS; exact worktree src; resource factories/window APIs forbidden; Qt/GUI/ML imports forbidden |

85 new cases cover config, inert constructor/imports, startup order/failures/instruments, NEW-frame semantics, Play-only routing, exact command identity/order, pixel ownership, primary runtime errors, terminal cleanup and real-session CLI delegation/preflight.

## Changed tracked files

- src/musicpower/music/session.py
- src/musicpower/music_app.py
- tests/test_music_session.py
- tests/test_music_runtime.py
- docs/agent-reports/final-ui-v0.5-agent-b.md

## Contract/scope audit and review

PASS — author self-review against task/spec/API boundaries. No blocking source defect found.

- Constructor/config inert; exact API/lifecycle; all required startup cut points tested.
- Accepted initial-instrument config/state/bootstrap forwarded without extra MIDI.
- No-new/replay/old observations ignored; equal-time new observations accepted.
- Play-only motion/features/recognition; exact commands and authoritative state/hands.
- Independently owned undrawn frames; stop safety/idempotency/terminal behavior.
- Legacy five-option parser, HUD, preflight, Q/q/Esc, idle polling and diagnostic/cleanup behavior preserved.
- All 87 original tracked paths outside music_app.py and test_music_runtime.py remain byte-for-byte unchanged in this worktree; new files are within the allowlist.
- No changes to Agent A source/tests, Vision, Gesture, audio, hand-control, pitch or HUD.
- No dependency/pyproject/README/gitignore change, Qt/PySide6, GUI, v0.3, new algorithm, model/SoundFont/native/font assets or participant data.
- git diff --check and accepted-A ancestry pass; only this branch is committed/pushed; no main merge.

Execution followed executing-plans and TDD inline. Scope ruling: the task's five-path allowlist replaces generic skill scratch-workspace scripts. Review ruling: the user explicitly forbids starting Agent D/E, so the final review is self-review only; no reviewer/subagent was launched. This is weaker than independent acceptance and does not replace the next review gate.

## Git and review package

Commit message: `refactor: extract reusable MusicSession`.

Untracked review artifacts in this worktree: final-ui-v0.5-agent-b-review.zip and final-ui-v0.5-agent-b-review.sha256.txt. Source/spec/report entries and virtual evidence entries use an explicit allowlist. Verification checks exact names, no duplicates, no absolute/traversal paths, CRC and SHA256 equality to current source/evidence bytes. Final SHA, remote/ancestry/status, full parent-to-HEAD diff and git show --stat are included.

No .task, .sf2, DLL, font files, data, venv, caches, older ZIPs or v0.3 artifacts are included or committed.

## Known limitations

No blocking concern for Task B. Independent review is not performed here. Physical camera/audio, clean installation, Qt workers/window and complete v0.5 manual demo acceptance are not run and are not claimed. Future shells must call the sequential session from its owning runtime thread; cross-thread GUI orchestration belongs to later tasks.
