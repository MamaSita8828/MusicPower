# MusicPower Final UI / Demo v0.5 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a single-window PySide6 desktop UI around the accepted v0.4 Air Instrument while preserving one authoritative musical runtime, the legacy OpenCV CLI, and all accepted gesture/audio behavior.

**Architecture:** First add the one backward-compatible core option required by the GUI (`initial_instrument`), then extract v0.4 orchestration into a Qt-independent `MusicSession`. In parallel, build the Qt support foundation (PySide6 dependency, persisted settings, theme, pure preview renderer); integrate those foundations before adding a QThread/QTimer worker and finally the MainWindow/GUI entry point. The GUI receives only display-ready frames and authoritative `MusicState` snapshots and never owns music decisions.

**Tech Stack:** Python `>=3.11,<3.12`; PySide6 `==6.11.2`; Qt 6 `QThread/QTimer/QSettings`; MediaPipe `0.10.35`; OpenCV contrib `>=4,<5`; NumPy; pyFluidSynth `1.4.0`; Pillow `>=11,<13`; pytest.

**Spec:** `docs/2026-10-06-musicpower-final-ui-v0.5-design.md`

## Global Constraints

- Authoritative pre-v0.5 `main` / `origin/main`: `820352573a2c9c7be391ca5d8893fb5e11e04e7f`.
- Accepted baseline suite: `1599 passed`.
- v0.1 Vision Core, v0.2 Gesture Engine, and v0.4 Music Engine remain accepted contracts.
- v0.3 Gesture ML remains `CODE COMPLETE / VALIDATION DEFERRED` and must not become a v0.5 dependency.
- Existing `python -m musicpower.music_app` remains functional with the same five CLI options and default Piano.
- New GUI entry point is `python -m musicpower.gui_app`.
- Add exactly `PySide6==6.11.2`; do not add a second UI/test framework unless a contract blocker is proven.
- Exactly one OpenCV provider remains `opencv-contrib-python>=4,<5`.
- GUI defaults: 1440×900, minimum 1100×700, Light / Soft Modern, standard Windows title bar.
- Session defaults remain TWO_HAND / NORMAL / camera 0 / `soundfonts/default.sf2`; initial instrument default remains Piano.
- A running session locks camera, SoundFont, hand-mode, hand-role, and initial-instrument settings.
- Camera/audio remain inactive until Start; Stop returns immediately to the camera placeholder after cleanup.
- One `MusicSession` object represents one start only; after STOPPED it cannot restart.
- QThread must retain an event loop; normal lifecycle must never use `QThread.terminate()`.
- Qt widgets are main-thread-only. Worker/session code never receives widget references.
- Runtime timing continues to use real `CameraFrame.timestamp_s`; QTimer cadence must not fabricate music timestamps.
- The GUI must not reimplement pitch, gesture, instrument-cycle, expression, or MIDI logic.
- No bundled fonts, `.task`, `.sf2`, FluidSynth DLLs, v0.3 data/model artifacts, installer, release/tag, Drum Pad, or Looper.

## Review Focus

1. **Close/Stop race during STARTING or RUNNING:** the UI must not deadlock, destroy a live QThread, or leave camera/audio active; Task E adds close-during-start and close-during-run tests.
2. **Cross-thread frame lifetime:** emitted NumPy/QImage data must remain valid after the worker processes the next frame; Tasks C/E pin source non-mutation and QImage ownership.
3. **Corrupted persisted settings / removed SoundFont:** invalid enum values fall back safely and a missing saved SF2 returns an actionable READY-state error instead of breaking app startup; Tasks C/E cover both.
4. **Partial MusicSession startup failure:** audio/tracker/controller/camera resources already acquired must be cleaned exactly once and the session becomes terminal; Task B covers each startup cut point.
5. **Legacy CLI drift after extraction:** parser, no-new-frame behavior, Play-only recognition, Q/q/Esc, errors, and safe cleanup must remain accepted v0.4 behavior; Task B reruns and extends the existing runtime regression suite.

---

## Dependency / Agent Flow

```text
Docs freeze / V0_5_BASELINE
            ↓
       Agent A
 initial instrument
            ↓
       Agent B
 MusicSession + CLI
            │
            │           Agent C
            │      Qt foundation
            │   settings/theme/preview
            └───────┬───────────
                    ↓
             Agent I-F
          foundation integration
                    ↓
                Agent D
          QThread/QTimer worker
                    ↓
                Agent E
        MainWindow + gui_app
                    ↓
              Final Agent I
          clean/code acceptance
                    ↓
                H3 GUI
         real manual acceptance
                    ↓
          Publication Agent I
             v0.5 → main
```

Agent C may run in parallel with the Agent A→B chain because its tracked scope is disjoint. Agent B starts only after independent acceptance of Agent A.

---

### Task 0: Documentation Freeze / v0.5 Baseline

**Owner:** Agent I

**Files:**
- Add: `docs/2026-10-06-musicpower-final-ui-v0.5-design.md`
- Add: `docs/2026-10-06-musicpower-final-ui-v0.5-implementation.md`
- Modify: `docs/2026-10-02-musicpower-roadmap-v1.0.md`

**Interfaces:**
- Consumes: accepted `main` at `820352573a2c9c7be391ca5d8893fb5e11e04e7f`.
- Produces: immutable `V0_5_BASELINE_SHA` from which Agents A and C branch.

- [ ] **Step 1: Verify authoritative main before staging docs**

Run:
```powershell
git fetch origin --prune
git rev-parse main
git rev-parse origin/main
```

Expected: both equal `820352573a2c9c7be391ca5d8893fb5e11e04e7f`; otherwise stop without reset/rebase/merge.

- [ ] **Step 2: Add the approved design and implementation-plan files**

Expected paths are exactly the two docs above; do not alter frozen product decisions.

- [ ] **Step 3: Update roadmap status**

Required status:
```text
v0.1 Vision Core        ACCEPTED
v0.2 Gesture Engine     ACCEPTED
v0.3 Gesture ML         CODE COMPLETE / VALIDATION DEFERRED
v0.4 Music Engine       ACCEPTED
v0.5 Final UI / Demo    CURRENT
v1.0 Coursework Release PLANNED
```

- [ ] **Step 4: Verify documentation-only scope**

Run:
```powershell
git diff --name-only
```

Expected: exactly the three documentation paths.

- [ ] **Step 5: Run accepted baseline regression**

Run:
```powershell
python -m pytest -q
python -m pip check
python -m compileall src tests
```

Expected: `1599 passed`, pip/compile PASS.

- [ ] **Step 6: Commit and publish baseline**

Commit:
```text
docs: define Final UI v0.5
```

Push `main` only after a final remote-race check. Record new HEAD as `V0_5_BASELINE_SHA`.

---

### Task A: Backward-Compatible Initial Instrument

**Owner:** Agent A  
**Branch:** `agent-a/final-ui-v0.5-initial-instrument` from `V0_5_BASELINE_SHA`.

**Files:**
- Modify: `src/musicpower/music/models.py`
- Modify: `src/musicpower/music/controller.py`
- Modify: `tests/test_music_models.py`
- Modify: `tests/test_music_controller.py`
- Create: `docs/agent-reports/final-ui-v0.5-agent-a.md`

**Interfaces:**
- Consumes: `InstrumentId`, `INSTRUMENT_PROFILES`, `MusicControllerConfig`, `AirInstrumentController`.
- Produces:
  ```python
  @dataclass(frozen=True)
  class MusicControllerConfig:
      ...
      initial_instrument: InstrumentId = InstrumentId.PIANO
  ```
  Existing public constructor calls remain valid.

- [ ] **Step 1: Write failing model tests**

Add tests asserting:
```python
assert MusicControllerConfig().initial_instrument is InstrumentId.PIANO
for instrument in InstrumentId:
    assert MusicControllerConfig(initial_instrument=instrument).initial_instrument is instrument
with pytest.raises(ValueError):
    MusicControllerConfig(initial_instrument="PIANO")
```

- [ ] **Step 2: Run RED model tests**

Run focused test names. Expected: failure because `initial_instrument` does not exist.

- [ ] **Step 3: Add `initial_instrument` to `MusicControllerConfig`**

Validate `isinstance(initial_instrument, InstrumentId)` in `__post_init__`; do not change other defaults.

- [ ] **Step 4: Write failing controller tests for every initial profile**

Assertions per profile:
- initial `MusicState.instrument` equals selected `InstrumentId`;
- initial `MusicState.pitch_mode` equals that profile's `default_pitch_mode`;
- `bootstrap()` first command is PROGRAM_CHANGE with that profile's MIDI program;
- first VICTORY advances to the next item in the existing cyclic profile order.

- [ ] **Step 5: Run RED controller tests**

Expected: non-Piano cases fail because controller currently hardcodes profile index 0.

- [ ] **Step 6: Initialize `AirInstrumentController` from the selected profile**

Set `_profile_index` from `config.initial_instrument`, initialize `MusicState` from that profile, and make `bootstrap()` use the selected profile's program. Do not change VICTORY cycle semantics.

- [ ] **Step 7: Run focused and full regression**

Run:
```powershell
python -m pytest -q tests/test_music_models.py tests/test_music_controller.py
python -m pytest -q
python -m pip check
python -m compileall src tests
```

Expected: all PASS; old Piano-default tests remain unchanged/green.

- [ ] **Step 8: Commit and prepare independent review**

Commit:
```text
feat: support initial Air Instrument selection
```

Push branch; create untracked review ZIP + SHA manifest containing modified files, tests, report, spec/plan, diff/evidence. Do not merge main.

---

### Task B: Reusable MusicSession + Legacy CLI Refactor

**Owner:** Agent B  
**Parent:** accepted Agent A HEAD.  
**Branch:** `agent-b/final-ui-v0.5-session`.

**Files:**
- Create: `src/musicpower/music/session.py`
- Modify: `src/musicpower/music_app.py`
- Create: `tests/test_music_session.py`
- Modify: `tests/test_music_runtime.py` only where extraction requires fixture adaptation while preserving behavior
- Create: `docs/agent-reports/final-ui-v0.5-agent-b.md`

**Interfaces:**
- Consumes: accepted Agent A `MusicControllerConfig(initial_instrument=...)`; existing v0.4 Camera/Tracker/Gesture/Music/Audio APIs.
- Produces:
  ```python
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

- [ ] **Step 1: Write RED config/lifecycle tests**

Pin:
- exact defaults;
- bool rejected for `camera_index`;
- invalid enum types rejected;
- constructor performs no camera/audio/tracker creation;
- lifecycle initially NEW.

- [ ] **Step 2: Implement immutable config and lifecycle contracts**

Path existence is validated by `start()`, not constructor, so object construction remains side-effect free.

- [ ] **Step 3: Write RED startup-order and partial-failure tests**

Using monkeypatched project constructors, assert exact order:
```text
file validation
audio construct/start
tracker construct
router/motion/stabilizer/controller
bootstrap + execute
camera construct/start
RUNNING
```
Add one test for each failure cut point proving acquired resources close and lifecycle ends STOPPED.

- [ ] **Step 4: Implement `MusicSession.start()`**

Use existing accepted implementations and error semantics. Pass `initial_instrument` into `MusicControllerConfig`. Return bootstrap `MusicState`.

- [ ] **Step 5: Write RED `process_latest()` tests**

Pin:
- no new frame -> `None` and no pipeline advancement;
- repeated/older sequence ignored;
- equal timestamp with newer sequence processed;
- `InvalidLandmarksError` -> zero hands;
- only routed Play Hand enters motion/features/recognizer;
- returned frame is independent from camera-owned memory;
- returned RoutedHands/State are the authoritative values;
- controller command order is preserved.

- [ ] **Step 6: Implement `process_latest()`**

Reuse exactly the v0.4 processing order from `music_app.py`; no Qt/PySide6 imports.

- [ ] **Step 7: Write RED stop/terminal tests**

Pin:
- shutdown MIDI before backend/resource close;
- cleanup continues after individual errors;
- stop is idempotent;
- stopped session cannot `start()` or process frames;
- primary exception can retain cleanup notes without replacement.

- [ ] **Step 8: Implement terminal `stop()`**

No `cv2.destroyAllWindows()` inside session; presentation shells own their windows.

- [ ] **Step 9: Refactor `musicpower.music_app` to use `MusicSession`**

Keep parser options/defaults exactly:
```text
--model --soundfont --camera --hand-mode --hand-roles
```
Keep OpenCV/Pillow HUD and Q/q/Esc. Default initial instrument remains Piano. CLI rendering uses `MusicSessionUpdate`.

- [ ] **Step 10: Prove legacy CLI parity**

Run existing `tests/test_music_runtime.py` plus session tests. Add/retain tests for:
- actionable missing-file error;
- no-new-frame sleep/poll;
- TWO/ONE/NORMAL/SWAPPED;
- Play-only gesture path;
- Q/q/Esc;
- runtime exception cleanup;
- import side-effect freedom.

- [ ] **Step 11: Full verification and commit**

Run:
```powershell
python -m pytest -q tests/test_music_session.py tests/test_music_runtime.py
python -m pytest -q
python -m pip check
python -m compileall src tests
```

Commit:
```text
refactor: extract reusable MusicSession
```

Push, report, untracked review ZIP + SHA. Do not merge main.

---

### Task C: Qt Support Foundation — Dependency, Settings, Theme, Preview

**Owner:** Agent C  
**Branch:** `agent-c/final-ui-v0.5-qt-foundation` from `V0_5_BASELINE_SHA`.  
**May run in parallel with Agent A→B.**

**Files:**
- Modify: `pyproject.toml`
- Create: `src/musicpower/gui/__init__.py`
- Create: `src/musicpower/gui/settings.py`
- Create: `src/musicpower/gui/theme.py`
- Create: `src/musicpower/gui/preview.py`
- Create: `tests/test_gui_settings.py`
- Create: `tests/test_gui_preview.py`
- Modify: `tests/test_packaging.py`
- Create: `docs/agent-reports/final-ui-v0.5-agent-c.md`

**Interfaces:**
- Consumes existing `HandMode`, `HandRoles`, `InstrumentId`, `RoutedHands`, `HAND_CONNECTIONS`.
- Produces:
  ```python
  @dataclass(frozen=True)
  class UiPreferences:
      camera_index: int = 0
      hand_mode: HandMode = HandMode.TWO_HAND
      hand_roles: HandRoles = HandRoles.NORMAL
      initial_instrument: InstrumentId = InstrumentId.PIANO
      soundfont_path: Path = Path("soundfonts/default.sf2")

  class SettingsStore:
      def __init__(self, settings: QSettings | None = None) -> None: ...
      def load_preferences(self) -> UiPreferences: ...
      def save_camera_index(self, value: int) -> None: ...
      def save_hand_mode(self, value: HandMode) -> None: ...
      def save_hand_roles(self, value: HandRoles) -> None: ...
      def save_initial_instrument(self, value: InstrumentId) -> None: ...
      def save_soundfont_path(self, value: Path) -> None: ...
      def load_geometry(self) -> QByteArray | None: ...
      def save_geometry(self, value: QByteArray) -> None: ...

  def render_role_preview(frame_bgr: np.ndarray, routed_hands: RoutedHands) -> np.ndarray: ...
  APP_STYLESHEET: str
  ```

- [ ] **Step 1: Add PySide6 dependency test and RED packaging check**

Assert project dependency contains exact `PySide6==6.11.2` and still exactly one OpenCV provider.

- [ ] **Step 2: Add `PySide6==6.11.2` to project dependencies**

Install/update environment using project workflow; run `pip check`.

- [ ] **Step 3: Write RED settings tests with isolated INI-backed QSettings**

Pin defaults, each save/restore field, enum `.value` persistence, corrupted enum fallback, geometry round-trip, and no runtime-state keys.

- [ ] **Step 4: Implement `UiPreferences` and `SettingsStore`**

Production default `QSettings` uses Organization/Application `MusicPower`; tests inject an isolated `QSettings` object.

`save_soundfont_path()` accepts only an existing regular `.sf2`; cancellation/no selection is handled by the caller and never overwrites a valid stored path.

- [ ] **Step 5: Write RED preview tests**

Pin:
- input BGR unchanged;
- same shape/dtype;
- no-hands copy;
- green Play / blue Expression distinctions;
- one/two hands;
- role tags;
- out-of-frame coordinates clamped;
- no `MusicState`/music calculations.

- [ ] **Step 6: Implement pure `render_role_preview()`**

Reuse `HAND_CONNECTIONS`; paint only skeletons/points and Latin `PLAY` / `EXPRESSION` tags.

- [ ] **Step 7: Implement approved QSS constants**

`theme.py` contains approved palette/radii and `APP_STYLESHEET`; no custom graphics framework or font file.

- [ ] **Step 8: Focused/full verification and commit**

Run with offscreen Qt where relevant:
```powershell
$env:QT_QPA_PLATFORM="offscreen"
python -m pytest -q tests/test_gui_settings.py tests/test_gui_preview.py tests/test_packaging.py
python -m pytest -q
python -m pip check
python -m compileall src tests
```

Commit:
```text
feat: add Qt settings and preview foundation
```

Push, report, untracked review ZIP + SHA. Do not merge main.

---

### Task I-F: v0.5 Foundation Integration

**Owner:** Agent I-F

**Inputs:**
- accepted Agent B HEAD (already contains A);
- accepted Agent C HEAD.

**Branch:** `agent-i/final-ui-v0.5-foundation`.

**Files:**
- Create: `docs/agent-reports/final-ui-v0.5-agent-i-foundation.md`
- No algorithm edits.

**Interfaces:**
- Produces one reviewed branch containing accepted MusicSession/CLI + accepted Qt support foundation.

- [ ] **Step 1: Verify ancestry and disjoint scope**

B must contain A. Compare B-vs-baseline and C-vs-baseline changed paths; unexpected overlap is a blocker.

- [ ] **Step 2: Start foundation from accepted B and merge accepted C with `--no-ff`**

Any product conflict is a blocker; do not resolve algorithmically.

- [ ] **Step 3: Verify accepted source integrity**

Compare accepted A/B/C product bytes against integrated versions.

- [ ] **Step 4: Run combined focused tests**

Run Music Core, MusicSession/CLI, settings/preview/packaging tests.

- [ ] **Step 5: Run full gate**

```powershell
$env:QT_QPA_PLATFORM="offscreen"
python -m pytest -q
python -m pip check
python -m compileall src tests
```

- [ ] **Step 6: Record/push foundation**

Create report, commit only report, push branch, create untracked review ZIP + SHA for independent acceptance.

---

### Task D: QThread/QTimer MusicSession Worker

**Owner:** Agent D  
**Parent:** accepted Agent I-F foundation.  
**Branch:** `agent-d/final-ui-v0.5-worker`.

**Files:**
- Create: `src/musicpower/gui/worker.py`
- Create: `tests/test_gui_worker.py`
- Create: `docs/agent-reports/final-ui-v0.5-agent-d.md`

**Interfaces:**
- Consumes `MusicSession`, `MusicSessionConfig`, `MusicSessionUpdate`, `render_role_preview`.
- Produces:
  ```python
  class MusicSessionWorker(QObject):
      frame_ready = Signal(object)
      state_changed = Signal(object)
      session_started = Signal(object)
      session_stopped = Signal()
      session_error = Signal(str)
      finished = Signal()

      def __init__(self, config: MusicSessionConfig, *, session_factory=MusicSession) -> None: ...

      @Slot()
      def start_session(self) -> None: ...

      @Slot()
      def poll(self) -> None: ...

      @Slot()
      def stop_session(self) -> None: ...
  ```
  Worker-owned QTimer polling interval: `10 ms`.

- [ ] **Step 1: Write RED signal/start tests**

Using a fake session + `QCoreApplication`/`QSignalSpy`, prove one session is created, `start()` is called once, `session_started(initial_state)` emitted, and timer becomes active only after successful startup.

- [ ] **Step 2: Implement worker startup**

Create QTimer inside/after worker thread affinity is established; timer parent is worker. Never block the QThread event loop.

- [ ] **Step 3: Write RED polling tests**

Pin:
- `None` update -> no frame/state signal;
- real update -> `render_role_preview` called once, then `frame_ready(copy)` and `state_changed(state)`;
- emitted frame remains unchanged if fake session later mutates its own buffer.

- [ ] **Step 4: Implement polling**

No fabricated timestamps; QTimer only calls `session.process_latest()`.

- [ ] **Step 5: Write RED stop/error tests**

Prove timer stops before `session.stop()`, stop is de-duplicated, errors attempt stop, primary error text is emitted, and `session_stopped`/`finished` allow thread teardown.

- [ ] **Step 6: Implement stop/error lifecycle**

No widget access and no `QThread.terminate()`.

- [ ] **Step 7: Verification and commit**

Run:
```powershell
$env:QT_QPA_PLATFORM="offscreen"
python -m pytest -q tests/test_gui_worker.py
python -m pytest -q
python -m pip check
python -m compileall src tests
```

Commit:
```text
feat: add Qt MusicSession worker
```

Push, report, review ZIP + SHA.

---

### Task E: MainWindow + GUI Entry Point

**Owner:** Agent E  
**Parent:** accepted Agent D HEAD.  
**Branch:** `agent-e/final-ui-v0.5-main-window`.

**Files:**
- Create: `src/musicpower/gui/main_window.py`
- Create: `src/musicpower/gui_app.py`
- Create: `tests/test_gui_main_window.py`
- Create: `tests/test_gui_app.py`
- Create: `docs/agent-reports/final-ui-v0.5-agent-e.md`

**Interfaces:**
- Consumes accepted `SettingsStore`, `APP_STYLESHEET`, `MusicSessionWorker`, domain enums/profiles/states.
- Produces:
  ```python
  class SessionUiState(str, Enum):
      READY = "READY"
      STARTING = "STARTING"
      RUNNING = "RUNNING"
      STOPPING = "STOPPING"

  class MainWindow(QMainWindow):
      def __init__(
          self,
          *,
          settings_store: SettingsStore | None = None,
          worker_factory=MusicSessionWorker,
          parent: QWidget | None = None,
      ) -> None: ...

  def main(argv: Sequence[str] | None = None) -> int: ...
  ```

- [ ] **Step 1: Write RED READY/layout/default tests**

Pin window title, default/minimum size, placeholder, settings controls, five instrument options, READY cards, Start enabled/Stop disabled, and restored persisted preferences.

- [ ] **Step 2: Implement static window/layout/theme**

Use standard Qt widgets/layouts, standard title bar, segmented controls via exclusive checkable QPushButtons, 300–340 px sidebar target, seven bottom status cards, gesture help strip.

- [ ] **Step 3: Write RED persistence/browse tests**

Pin immediate persistence in READY, valid `.sf2` selection, cancel leaves previous value, helper role text NORMAL/SWAPPED, corrupted settings already safely loaded by store.

- [ ] **Step 4: Implement settings interaction**

Changing initial instrument updates READY Instrument/Mode cards from `INSTRUMENT_PROFILES`. Do not start a session.

- [ ] **Step 5: Write RED Start/transition tests**

Pin exact state table:
```text
READY     settings on,  Start on,  Stop off
STARTING  settings off, Start off, Stop off
RUNNING   settings off, Start off, Stop on
STOPPING  settings off, Start off, Stop off
```
Repeated Start cannot create another thread/worker.

- [ ] **Step 6: Implement worker/QThread ownership**

Each Start creates fresh `QThread` + worker + immutable `MusicSessionConfig`; connect queued worker signals; clear references only after thread completion.

- [ ] **Step 7: Write RED running data/frame tests**

Pin:
- `MusicState` drives all seven cards;
- SCALE/CONTINUOUS labels;
- note/cents exact;
- expression percent exact;
- ONE_HAND fixed label;
- NORMAL/SWAPPED hand text and detected markers;
- frame conversion owns QImage memory and keeps aspect ratio.

- [ ] **Step 8: Implement frame/state slots**

Do not recalculate pitch/instrument/expression. Keep the last display pixmap only while RUNNING for resize re-scaling.

- [ ] **Step 9: Write RED Stop/error/recovery tests**

Pin Stop -> STOPPING, worker stop request, placeholder only after completed stop, READY values cleared of runtime state, settings unlock, and next Start creates a new worker/session.

Inject startup/runtime error: dialog/status, READY restoration, no GUI process exit.

- [ ] **Step 10: Implement Stop/error/recovery**

Do not parse known stderr diagnostics; react only to actual worker/session exceptions.

- [ ] **Step 11: Write RED close-race tests**

Cover READY close, close during STARTING, close during RUNNING, Q, Esc, and window ×. First active close is ignored while safe stop occurs; final close happens only after worker/thread completion. Assert `QThread.terminate()` is never invoked.

- [ ] **Step 12: Implement safe close + geometry persistence**

Use `close_pending`; save geometry on final close. On Stop, discard the last camera pixmap and restore placeholder.

- [ ] **Step 13: Implement `musicpower.gui_app`**

`main()` creates `QApplication`, sets Organization/Application to `MusicPower`, applies `APP_STYLESHEET`, constructs MainWindow, shows it, and runs the event loop. Import itself creates no QApplication/resource.

- [ ] **Step 14: Run focused and whole-stack tests**

```powershell
$env:QT_QPA_PLATFORM="offscreen"
python -m pytest -q tests/test_gui_main_window.py tests/test_gui_app.py
python -m pytest -q
python -m pip check
python -m compileall src tests
python -m musicpower.gui_app --help
```

`--help` is not a required GUI custom interface; if Qt consumes/ignores it differently, do not invent application CLI. The required smoke is import + offscreen launch/close, not custom argument parsing.

- [ ] **Step 15: Commit and review**

Commit:
```text
feat: add MusicPower Final UI
```

Push branch, report, untracked review ZIP + SHA. No merge main.

---

### Task I: Final v0.5 Code Integration / Clean Gate

**Owner:** Final Agent I  
**Parent:** accepted Agent E HEAD.  
**Branch:** `agent-i/final-ui-v0.5-integration`.

**Files:**
- Modify: `README.md`
- Create: `docs/agent-reports/final-ui-v0.5-agent-i-final.md`
- No source/config/test edits unless coordinator opens a correction task.

**Interfaces:**
- Produces code-gated release candidate for real GUI acceptance.

- [ ] **Step 1: Verify full accepted ancestry and source integrity**

A→B, C, I-F, D, E all present as planned. Accepted source bytes unchanged from each approved feature head.

- [ ] **Step 2: Update README accurately**

Document:
- `python -m musicpower.gui_app`;
- GUI settings and Start/Stop flow;
- legacy `musicpower.music_app` retained;
- QSettings persistence;
- `v0.5 CODE COMPLETE / MANUAL GUI ACCEPTANCE PENDING`;
- v0.3 still deferred.

- [ ] **Step 3: Current environment gate**

Set `QT_QPA_PLATFORM=offscreen` for automated GUI tests. Run full pytest, pip check, compileall, imports, `musicpower.gui_app` offscreen create/show/close smoke.

- [ ] **Step 4: Clean Python 3.11.16 install/gate**

Fresh external venv:
```powershell
python -m pip install -e ".[dev]"
python -m pip check
python -m pytest -q
python -m compileall src tests
```

Record exact Python, PySide6, MediaPipe, NumPy, OpenCV, pyFluidSynth, Pillow, pytest. Exactly one OpenCV provider.

- [ ] **Step 5: Contract audit**

Verify all spec constants, GUI states, one-session lifecycle, QSettings keys, initial instrument, no v0.3 dependency, no widget access in worker/session, no `terminate()`, CLI parity, no music decisions in GUI.

- [ ] **Step 6: Build final review package**

Include source/tests/spec/plan/reports/evidence. Exclude `.sf2`, `.task`, native DLLs, fonts, data, venv, previous ZIPs. Generate SHA manifest.

- [ ] **Step 7: Commit docs only and push integration branch**

Commit:
```text
docs: prepare Final UI v0.5 manual acceptance
```

Do not merge main and do not mark v0.5 ACCEPTED.

Expected status:
```text
FINAL UI CODE: PASS
MANUAL GUI ACCEPTANCE: NOT RUN
```

---

### Task H3: Real Windows GUI Acceptance

**Owner:** Agent H3 / user-confirmed hardware acceptance  
**Parent:** independently accepted Final Agent I release-candidate HEAD.  
**Mutation:** none.

**Interfaces:**
- Produces real user confirmation for v0.5 acceptance.

- [ ] **Step 1: Launch real GUI**

Run:
```powershell
python -m musicpower.gui_app
```

Verify one coherent Qt window, restored settings, placeholder, camera/audio inactive.

- [ ] **Step 2: Perform the full 22-item manual acceptance matrix**

Required PASS:
1. GUI opens.
2. saved settings restore.
3. camera/audio inactive before Start.
4. placeholder before Start.
5. Start launches real v0.4 session.
6. live camera embedded in Qt window.
7. Play/Expression overlays correct.
8. status cards update correctly.
9. all accepted v0.4 gesture/music behavior remains functional.
10. settings locked during active session.
11. Stop gives clean silence and releases camera/audio.
12. placeholder returns; no frozen last frame.
13. settings unlock.
14. ONE_HAND works.
15. SWAPPED works.
16. selected initial instrument/default mode works.
17. QSettings survive full app restart.
18. recoverable startup error returns to READY.
19. window × during active sound safely shuts down.
20. Q/Esc uses safe shutdown.
21. Start → Stop → Start works in one GUI process.
22. no stuck note, traceback, frozen UI, or locked camera.

Each PASS must be actually observed/user-confirmed.

- [ ] **Step 3: Post-manual regression**

After all sessions close:
```powershell
$env:QT_QPA_PLATFORM="offscreen"
python -m pytest -q
python -m pip check
```

Tracked worktree remains clean.

Expected status:
```text
v0.5 HARDWARE/GUI ACCEPTANCE: PASS
```

No merge/tag.

---

### Task P: v0.5 Acceptance Publication

**Owner:** Publication Agent I  
**Parent:** accepted v0.5 release-candidate + H3 PASS.

**Files:**
- Modify: `README.md`
- Modify: `docs/2026-10-02-musicpower-roadmap-v1.0.md`
- Create: `docs/agent-reports/final-ui-v0.5-acceptance.md`

- [ ] **Step 1: Record accepted status**

Roadmap:
```text
v0.5 Final UI / Demo    ACCEPTED
v1.0 Coursework Release NEXT
```

README changes `MANUAL GUI ACCEPTANCE PENDING` to `ACCEPTED`.

- [ ] **Step 2: Create acceptance report**

Record automated current+clean gates, exact dependency versions, independent code review, and 22/22 real GUI acceptance. Do not commit external SoundFont/model/native assets.

- [ ] **Step 3: Verify publication-only scope and rerun full tests**

No `src/`, `tests/`, `pyproject.toml`, or `.gitignore` mutation after accepted code head.

- [ ] **Step 4: Commit acceptance docs**

Commit:
```text
docs: accept Final UI v0.5
```

- [ ] **Step 5: Publish to main via fast-forward only**

Remote-race check immediately before:
```powershell
git merge --ff-only <V0_5_ACCEPTED_HEAD>
git push origin main
```

No force, rebase, normal merge, or tag.

- [ ] **Step 6: Final main verification**

Full tests, pip check, imports, clean tracked/staged/unmerged state. Preserve all user/external files.

Final roadmap proceeds to v1.0 Coursework Release.

---

## Self-Review Result

- **Spec coverage:** all 75 design sections map to Tasks A–E, Final I, H3, or Publication.
- **Dependency graph:** Agent B explicitly depends on accepted A; Agent C is independent and can run in parallel; D starts only after B+C integration; E starts only after D.
- **Type consistency:** `MusicSessionConfig`, `SessionLifecycle`, `MusicSessionUpdate`, `MusicSession`, `UiPreferences`, `SettingsStore`, `MusicSessionWorker`, `SessionUiState`, and `MainWindow` have one authoritative definition each.
- **Review Focus:** close/start race, cross-thread frame ownership, corrupted settings, partial startup failure, and CLI drift each have a named owning test task.
- **Scope:** Drum Pad, Looper, v0.3 ML, packaging/installer, dark theme, and unrelated feature work remain excluded.
