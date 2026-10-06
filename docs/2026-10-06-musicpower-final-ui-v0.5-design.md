# MusicPower Final UI / Demo v0.5 — Design Specification

**Date:** 2026-10-06  
**Status:** Draft for user review  
**Project purpose:** coursework demonstration application  
**Authoritative baseline:** `main` / `origin/main` = `820352573a2c9c7be391ca5d8893fb5e11e04e7f`  
**Accepted foundation:** v0.1 Vision Core + v0.2 Gesture Engine + v0.4 Music Engine  
**v0.3 Gesture ML:** CODE COMPLETE / VALIDATION DEFERRED; not required by v0.5  
**Next milestone after v0.5:** v1.0 Coursework Release

---

## 1. Goal

v0.5 turns the already accepted Music Engine v0.4 into a coherent desktop application suitable for a coursework demonstration.

The user should no longer need to manage the musical session through a PowerShell command or a separate OpenCV demo window.

The final v0.5 experience is one PySide6 desktop window containing:

- live camera preview;
- Play / Expression hand visualization;
- session settings;
- start/stop controls;
- current instrument;
- pitch mode;
- note;
- expression/volume;
- hand-detection state;
- playing/silent state;
- clear errors and recovery.

The accepted Vision, Gesture, Music, and FluidSynth algorithms remain authoritative.

---

## 2. Success criteria

v0.5 succeeds when a lecturer can launch MusicPower, configure a session, press **Старт**, play the accepted Air Instrument inside one understandable desktop window, press **Стоп**, change settings, start again, and close the program without stuck camera/audio resources.

The UI must look like a finished engineering application rather than a debug utility.

The user-approved visual direction is:

```text
Light Theme
Soft Modern
large live camera area
right settings sidebar
bottom musical status cards
blue primary accents
green Play role
blue Expression role
rounded surfaces
standard Windows title bar
```

The approved concept mockup is a composition/style reference. Exact pixels, photographic background, decorative props, or generated-person imagery are not product requirements.

---

## 3. Explicit non-goals

v0.5 does **not** implement:

- Gesture ML validation;
- ML model selection/settings;
- Drum Pad;
- Looper;
- polyphony;
- chords;
- DAW/VST integration;
- audio recording;
- multiple simultaneous SoundFonts;
- mixer/equalizer/reverb controls;
- accounts;
- profiles;
- database;
- dark theme;
- animation-heavy transitions;
- custom window chrome;
- bundled fonts;
- executable/installer packaging;
- GitHub Release/tag;
- v1.0 release packaging.

Those remain future or v1.0 work where applicable.

---

# 4. Technology

Desktop UI framework:

```text
PySide6 / Qt 6
```

Dependency target for implementation:

```text
PySide6==6.11.2
```

This version is compatible with the project's Python 3.11 target.

Existing runtime dependencies remain:

```text
Python >=3.11,<3.12
MediaPipe 0.10.35
NumPy
opencv-contrib-python >=4,<5
pyFluidSynth 1.4.0
Pillow >=11,<13
```

Qt must not replace OpenCV, MediaPipe, or FluidSynth. It is the application presentation/event layer.

---

# 5. Runtime architecture

The accepted v0.4 orchestration currently lives directly inside `musicpower.music_app`.

v0.5 extracts that orchestration into a reusable, Qt-independent `MusicSession`.

```text
                     Accepted v0.4 Core
 ┌─────────────────────────────────────────────────────┐
 │ LatestFrameCamera                                   │
 │ TwoHandTracker                                      │
 │ HandRoleRouter                                      │
 │ MotionEstimator                                     │
 │ GestureStabilizer                                   │
 │ AirInstrumentController                             │
 │ FluidSynthAudioEngine                               │
 └────────────────────────┬────────────────────────────┘
                          │
                          ▼
                    MusicSession
               one runtime lifecycle owner
                          │
             ┌────────────┴────────────┐
             ▼                         ▼
 existing OpenCV CLI             PySide6 v0.5 GUI
 musicpower.music_app            musicpower.gui_app
```

There is one musical runtime implementation and two presentation shells.

The GUI must not duplicate camera/gesture/music/audio algorithms.

---

# 6. MusicSession responsibilities

`MusicSession` is a pure Python runtime component and has no PySide6 dependency.

It owns exactly one musical-session lifecycle and the resources required for it:

```text
LatestFrameCamera
TwoHandTracker
HandRoleRouter
MotionEstimator
GestureStabilizer
AirInstrumentController
FluidSynthAudioEngine
```

It also owns the last processed camera sequence.

A `MusicSession` object is terminal after it has stopped.

A new press of **Старт** creates a new `MusicSession`.

---

# 7. MusicSession public contracts

Preferred contracts:

```python
@dataclass(frozen=True)
class MusicSessionConfig:
    model_path: Path
    soundfont_path: Path
    camera_index: int = 0
    hand_mode: HandMode = HandMode.TWO_HAND
    hand_roles: HandRoles = HandRoles.NORMAL
    initial_instrument: InstrumentId = InstrumentId.PIANO
```

Validation includes:

- model path exists, is a regular `.task`;
- SoundFont path exists, is a regular `.sf2`;
- camera index is an integer and not a bool;
- public enums use accepted enum types.

Runtime lifecycle:

```python
class SessionLifecycle(str, Enum):
    NEW = "NEW"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
```

Per-new-frame result:

```python
@dataclass(frozen=True)
class MusicSessionUpdate:
    frame_bgr: np.ndarray
    routed_hands: RoutedHands
    state: MusicState
```

Primary API:

```python
class MusicSession:
    def __init__(self, config: MusicSessionConfig) -> None: ...
    @property
    def lifecycle(self) -> SessionLifecycle: ...
    def start(self) -> MusicState: ...
    def process_latest(self) -> MusicSessionUpdate | None: ...
    def stop(self) -> None: ...
```

Exact factory-injection hooks may be private/internal for testing.

---

# 8. MusicSession startup

`start()` follows the already accepted v0.4 safety order:

```text
static path validation
→ FluidSynthAudioEngine
→ audio.start(soundfont)
→ TwoHandTracker(model)
→ HandRoleRouter
→ MotionEstimator
→ GestureStabilizer
→ AirInstrumentController
→ controller.bootstrap()
→ execute bootstrap MIDI
→ LatestFrameCamera
→ camera.start()
→ RUNNING
```

The camera must not open if model/SoundFont/audio/tracker initialization fails.

If any startup step fails:

- best-effort cleanup of already-owned resources;
- no partially running session remains;
- lifecycle ends in `STOPPED`;
- the error remains actionable to the presentation layer.

The same `MusicSession` is not retried after failed startup.

---

# 9. MusicSession frame processing

`process_latest()` is called only when the session is `RUNNING`.

It requests a camera frame newer than the session's last processed sequence.

If there is no new frame:

```text
return None
```

It does not:

- fabricate timestamps;
- advance GestureStabilizer;
- advance expression loss/fade;
- call MediaPipe;
- call Music Controller.

For a new frame:

```text
LatestFrameCamera
→ TwoHandTracker
→ InvalidLandmarksError => zero-hand observation
→ HandRoleRouter
→ Play Hand only: MotionEstimator + features + deterministic gesture recognizer
→ GestureStabilizer
→ AirInstrumentController
→ execute MusicCommands
→ MusicSessionUpdate
```

The Expression Hand is never gesture-recognized.

The accepted v0.4 semantics remain unchanged.

---

# 10. MusicSession stop

`stop()` uses the accepted musical safety sequence.

Best-effort order:

```text
controller.shutdown()
→ execute shutdown commands
→ FluidSynthAudioEngine.close()
→ TwoHandTracker.close()
→ LatestFrameCamera.close()
```

The session does not own Qt windows and never calls Qt APIs.

`stop()` is idempotent.

Cleanup attempts continue even if an earlier cleanup operation fails.

A primary runtime exception must not be silently replaced by a secondary cleanup exception.

After completion:

```text
SessionLifecycle.STOPPED
```

The object cannot be started again.

---

# 11. Initial instrument extension

v0.5 introduces one deliberately small backward-compatible Music Core extension.

`MusicControllerConfig` gains:

```python
initial_instrument: InstrumentId = InstrumentId.PIANO
```

Default remains exactly:

```text
PIANO
```

Therefore all existing v0.4 callers preserve their behavior.

`AirInstrumentController` initializes its profile index, state, default PitchMode, and bootstrap PROGRAM_CHANGE from `initial_instrument`.

Exact profiles remain:

| Instrument | MIDI program | Default mode |
|---|---:|---|
| Piano | 0 | SCALE |
| Violin | 40 | CONTINUOUS |
| Acoustic Guitar — Steel | 25 | SCALE |
| Flute | 73 | CONTINUOUS |
| Cello | 42 | CONTINUOUS |

After startup, `VICTORY` cycles from the selected initial instrument to the next profile in the existing cyclic order.

No GUI-specific instrument-selection logic is added to the controller.

---

# 12. Existing CLI compatibility

The accepted entry point remains:

```text
python -m musicpower.music_app
```

Its CLI contract remains:

```text
--model
--soundfont
--camera
--hand-mode
--hand-roles
```

No initial-instrument CLI flag is required in v0.5.

The CLI uses `MusicSession` internally but retains:

- the OpenCV window;
- existing Russian OpenCV HUD;
- Q/q/Esc behavior;
- default Piano;
- deterministic v0.4 gesture behavior;
- existing startup/error semantics as closely as practical.

All accepted v0.4 CLI regression tests remain mandatory.

---

# 13. New GUI entry point

New entry point:

```text
python -m musicpower.gui_app
```

Importing `musicpower.gui_app` must not:

- open a camera;
- start FluidSynth;
- load a SoundFont;
- create a tracker;
- write settings;
- start a musical session.

`main()` creates the `QApplication`, sets organization/application identity, creates the window, and starts the Qt event loop.

Production QSettings identity:

```text
Organization: MusicPower
Application: MusicPower
```

---

# 14. Main window

Window title:

```text
MusicPower — Управление музыкой жестами
```

Use the standard operating-system title bar.

Default size:

```text
1440 × 900
```

Minimum size:

```text
1100 × 700
```

Window is resizable.

The major layout is:

```text
┌─────────────────────────────────────────────────────────────────────┐
│ ♪ MusicPower          Управление музыкой жестами                    │
├──────────────────────────────────────────────┬──────────────────────┤
│                                              │ Сеанс                │
│                                              │ Камера               │
│                                              │ SoundFont            │
│          CAMERA / PLACEHOLDER                │                      │
│                                              │ Режим рук            │
│          PLAY / EXPRESSION                   │ Две / Одна           │
│          role visualization                  │                      │
│                                              │ Роли рук             │
│                                              │ Обычный / Swap       │
│                                              │                      │
│                                              │ Начальный инструмент │
│                                              │                      │
│                                              │ Старт / Стоп         │
├──────────────────────────────────────────────┴──────────────────────┤
│ Instrument │ Mode │ Note │ Volume │ State │ Play │ Expression      │
├─────────────────────────────────────────────────────────────────────┤
│ Gesture help                                      Q / Esc — выход   │
└─────────────────────────────────────────────────────────────────────┘
```

---

# 15. Approved visual system

Theme:

```text
Light / Soft Modern
```

Core palette:

```text
Application background   #F4F7FB
Surface                  #FFFFFF
Border                   #E2E8F0
Primary                  #2563EB
Primary hover            #1D4ED8
Primary pressed          #1E40AF
Text                     #0F172A
Muted text               #64748B
Success                  #16A34A
Error                    #DC2626
Play role                #22C55E
Expression role          #3B82F6
```

Suggested radii:

```text
major panels    16–20 px
cards           12–16 px
buttons         12 px
inputs          10 px
```

Right sidebar target width:

```text
300–340 px
```

No dark theme in v0.5.

No custom title bar.

No bundled graphics are required for the first v0.5 implementation. Qt standard icons and restrained Unicode symbols are sufficient.

---

# 16. Header

Header contains:

```text
♪ MusicPower
Управление музыкой жестами
```

A small secondary phrase may show:

```text
Музыка в твоих руках
```

It must remain visually subordinate.

The header contains no session-critical controls.

---

# 17. Camera placeholder

Before a session:

```text
♪ MusicPower

Камера пока не запущена

Настройте сеанс
и нажмите «Старт»
```

During startup:

```text
Подготовка музыкальной сессии...
```

During stop:

```text
Остановка музыкальной сессии...
```

After full stop, immediately return to the pre-start placeholder.

The last camera frame is **not** frozen on screen after stop.

This provides a visible guarantee that the camera session is no longer active.

---

# 18. Camera preview

During a running session, the preview shows:

- real live camera frame;
- Play-hand landmarks/skeleton;
- Expression-hand landmarks/skeleton;
- `PLAY` role tag;
- `EXPRESSION` role tag.

Colors:

```text
PLAY        green #22C55E
EXPRESSION  blue  #3B82F6
```

The preview does **not** repeat the full musical HUD.

Instrument/mode/note/volume/state belong to Qt status cards.

The camera image keeps aspect ratio and is letterboxed rather than stretched.

The user-approved composition treats a 16:9 preview as preferred, but the runtime must accept actual camera dimensions.

---

# 19. Preview rendering boundary

The Qt widgets never receive MediaPipe result objects or internal backend objects.

A pure v0.5 preview renderer creates a display-ready BGR copy:

```python
render_role_preview(
    frame_bgr: np.ndarray,
    routed_hands: RoutedHands,
) -> np.ndarray
```

Requirements:

- source frame is not mutated;
- output has the same width/height as camera frame;
- raw hand coordinates are clamped before pixel conversion;
- existing `HAND_CONNECTIONS` are reused;
- Play and Expression are visually distinct;
- only Latin `PLAY` / `EXPRESSION` labels are painted into the video.

The GUI converts the display BGR frame to `QImage/QPixmap`.

The conversion takes an owned/copy-backed image so NumPy memory cannot be mutated underneath Qt after emission.

---

# 20. Settings sidebar — Session

Camera control uses a numeric camera index.

Default:

```text
0
```

v0.5 does not enumerate friendly camera-device names.

SoundFont control contains:

- read-only path field;
- `Обзор...` button;
- `.sf2` file picker filter.

Default path:

```text
soundfonts/default.sf2
```

If the user chooses a file:

- cancellation leaves the previous value unchanged;
- an existing `.sf2` path becomes the new value;
- its persisted value is updated;
- the field shows a concise path/basename while full path remains available by tooltip if needed.

A read-only audio line may show:

```text
Аудио: FluidSynth
```

No audio backend selector exists.

---

# 21. Hand mode control

Use a segmented-control visual:

```text
[ Две руки ] [ Одна рука ]
```

Internal mapping:

```text
Две руки  -> HandMode.TWO_HAND
Одна рука -> HandMode.ONE_HAND
```

Default:

```text
Две руки
```

---

# 22. Hand-role control

Use:

```text
[ Обычный ] [ Swap ]
```

Mapping:

```text
NORMAL:
Play = Right
Expression = Left

SWAPPED:
Play = Left
Expression = Right
```

A muted helper line updates immediately:

NORMAL:

```text
Play — правая · Expression — левая
```

SWAPPED:

```text
Play — левая · Expression — правая
```

In ONE_HAND the role choice still determines which physical hand is Play.

---

# 23. Initial instrument control

Dropdown values:

```text
Фортепиано
Скрипка
Акустическая гитара
Флейта
Виолончель
```

Mappings use `InstrumentId`, never translated strings as domain identifiers.

Default:

```text
Фортепиано
```

The pitch mode is not separately configurable.

The selected instrument uses its existing profile's default PitchMode:

```text
Piano            -> ГАММА
Violin           -> ПЛАВНЫЙ
Acoustic Guitar  -> ГАММА
Flute            -> ПЛАВНЫЙ
Cello            -> ПЛАВНЫЙ
```

After session start, gestures own instrument/mode changes.

---

# 24. Start / Stop controls

Primary button:

```text
▶ Старт
```

Stop button:

```text
■ Стоп
```

UI-state behavior:

| UI state | Settings | Start | Stop |
|---|---|---|---|
| READY | enabled | enabled | disabled |
| STARTING | disabled | disabled | disabled |
| RUNNING | disabled | disabled | enabled |
| STOPPING | disabled | disabled | disabled |

This prevents double-start/double-stop races.

---

# 25. GUI state model

The MainWindow owns this presentation state:

```python
class SessionUiState(str, Enum):
    READY = "READY"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
```

Separately:

```text
last_error: str | None
```

Errors do not become a permanent fifth lifecycle state.

After safe cleanup:

```text
READY
```

with the error available for dialog/status presentation.

---

# 26. READY status cards

Before a session, and after a completed stop, cards show a neutral preview.

Example with Piano selected:

```text
Инструмент: ФОРТЕПИАНО
Режим: ГАММА
Нота: —
Громкость: —
Состояние: ГОТОВ
Play: —
Expression: —
```

Changing the initial-instrument dropdown in READY immediately updates:

```text
Инструмент
Режим
```

to the selected profile/default mode.

No musical session is started by changing UI controls.

---

# 27. RUNNING status cards

Seven compact cards span the lower area:

```text
Инструмент
Режим
Нота
Громкость
Состояние
Play
Expression
```

Values come from the authoritative `MusicState`.

Translations:

```text
PitchMode.SCALE       -> ГАММА
PitchMode.CONTINUOUS  -> ПЛАВНЫЙ

is_playing=True       -> ИГРАЕТ
is_playing=False      -> ТИШИНА
```

Instrument names come from `INSTRUMENT_PROFILES.display_name_ru`.

Do not duplicate music calculations in the GUI.

---

# 28. Note and cents display

SCALE:

```text
E4
```

CONTINUOUS:

```text
G4 +23
G4 -18
```

Use `MusicState.display_note` and `MusicState.cents_offset`.

If there is no current note:

```text
—
```

The GUI does not recalculate pitch from landmarks.

---

# 29. Expression/volume display

Runtime value:

```text
MusicState.expression_value
0..127
```

GUI percentage:

```text
round(value * 100 / 127)
```

clamped to `0..100`.

In ONE_HAND while RUNNING:

```text
79% (фиксированная)
```

for the accepted default `100/127`.

This is display-only conversion.

---

# 30. Hand cards

During TWO_HAND:

```text
Play
Правая ✓
```

or:

```text
Play
Левая ✓
```

according to configured role and detection.

Expression similarly uses the opposite configured role.

If the expected role is not currently detected:

```text
Правая —
Левая —
```

During ONE_HAND:

```text
Expression
Не используется
```

The Play card still reports configured hand and detection.

---

# 31. State-card colors

Use restrained semantic emphasis:

```text
ИГРАЕТ    green/success
ТИШИНА    neutral
ГОТОВ     neutral
ЗАПУСК... blue/primary
ОСТАНОВКА... muted
```

Errors use red only in status/error presentation.

The entire interface must not become multicolored based on live state.

---

# 32. Gesture help

Bottom help strip:

```text
OPEN_PALM — играть
FIST — остановить
VICTORY — сменить инструмент
INDEX_UP — сменить режим
```

Right side:

```text
Q / Esc — выход
```

This is static help copy.

---

# 33. QSettings persistence

Production storage uses Qt `QSettings`.

Identity:

```text
Organization = MusicPower
Application  = MusicPower
```

Persisted settings:

```text
session/camera_index
session/hand_mode
session/hand_roles
session/initial_instrument
session/soundfont_path
window/geometry
```

Domain values are stored using enum `.value`, not localized strings.

Invalid/corrupted enum values fall back safely to defaults.

---

# 34. Persistence timing

Save immediately when changed in READY:

- camera index;
- hand mode;
- hand roles;
- initial instrument.

SoundFont is persisted after an existing `.sf2` has been selected.

Window geometry is persisted on application close.

Do not persist:

- current runtime instrument after gesture switching;
- current note;
- current pitch mode after gesture switching;
- current volume/expression;
- playing/silent state;
- hand detection;
- previous-session errors.

---

# 35. Restoring settings

Opening the GUI restores saved controls and window geometry.

Restoration never auto-starts the camera or audio.

Initial app state always remains:

```text
READY
```

If the saved SoundFont no longer exists:

- the stored path may remain visible;
- the session does not start;
- the user receives an actionable error;
- the user can choose another `.sf2` and retry without restarting the GUI.

Tests use isolated temporary QSettings storage and must not mutate the developer's real settings.

---

# 36. Qt threading model

Official v0.5 model:

```text
Qt main thread
│
├── QApplication
├── MainWindow
├── widgets
├── QSettings
├── file dialog
└── QImage/QPixmap display
        ▲
        │ Qt signals
        │
QThread event loop
└── MusicSessionWorker
    ├── MusicSession
    └── QTimer polling
```

Do not run the musical processing loop directly on the Qt main thread.

Do not use `QThread.terminate()` for normal lifecycle.

---

# 37. Why QTimer is required in the worker thread

The worker must preserve the QThread event loop so stop/error signals can be processed.

Therefore the worker must **not** enter an endless blocking `while True` slot.

Preferred structure:

```text
QThread starts
→ worker.start_session()
→ MusicSession.start()
→ worker-owned QTimer starts (~10 ms polling)
→ each timeout calls MusicSession.process_latest()
→ queued stop requests remain processable
```

The accepted camera itself already owns its own one-slot capture thread.

The QTimer is only the orchestration poll driver.

A 10 ms timer is a polling cadence, not a fabricated music timestamp.

Music timing continues to use actual `CameraFrame.timestamp_s`.

---

# 38. Worker signals

Preferred worker signals:

```text
frame_ready(object)
state_changed(object)
session_started(object)
session_stopped()
session_error(str)
finished()
```

`object` payloads may carry NumPy arrays / immutable dataclasses.

The worker never receives or mutates Qt widgets.

---

# 39. Worker start

On Start:

```text
MainWindow
→ UI = STARTING
→ settings disabled
→ construct new QThread
→ construct new MusicSessionWorker(config)
→ move worker to thread
→ start thread
→ invoke worker.start_session()
```

Worker:

```text
construct MusicSession
→ session.start()
→ emit session_started(initial MusicState)
→ start polling QTimer
```

Main window then enters:

```text
RUNNING
```

---

# 40. Worker polling

On every QTimer timeout:

```text
update = session.process_latest()
```

If `None`:

```text
no signals required
```

For an update:

```text
render_role_preview(update.frame_bgr, update.routed_hands)
→ emit frame_ready(display_frame)
→ emit state_changed(update.state)
```

A preview frame is an owned/copy-safe NumPy array.

Qt receives no mutable camera-owned buffer.

---

# 41. Worker stop

Stop request is a queued Qt signal/slot.

Worker:

```text
stop polling timer
→ session.stop()
→ emit session_stopped()
→ emit finished()
```

Thread then quits and is deleted through normal Qt lifecycle.

The MainWindow clears worker/thread references only after thread completion.

---

# 42. Closing the application

If user closes the window, presses Q, or presses Esc while READY:

```text
save settings
→ close
```

If STARTING/RUNNING:

```text
mark close_pending
→ request safe stop
→ ignore first close event
→ STOPPING
→ wait for worker/thread completion
→ save settings
→ close window
```

No `thread.terminate()`.

No process exit while an active MusicSession still owns audio/camera resources.

---

# 43. Runtime error

If a processing/startup operation fails:

```text
worker captures primary error
→ stops QTimer if active
→ best-effort session.stop()
→ emit session_error(actionable message)
→ emit session_stopped / finished
```

MainWindow:

```text
records last_error
→ waits for thread cleanup
→ returns to READY
→ placeholder restored
→ settings enabled
→ presents error dialog/status
```

The GUI process remains alive.

A second Start creates a new MusicSession.

---

# 44. Error presentation

Use a normal Qt error dialog rather than console traceback as the primary UX.

Example:

```text
Не удалось запустить MusicPower

SoundFont не найден:
C:\...\default.sf2

Выберите существующий файл .sf2.

[ OK ]
```

Camera example:

```text
Не удалось открыть камеру 0.

Проверьте, не используется ли она другим приложением.
```

Audio example:

```text
Не удалось запустить аудио.

Проверьте установку FluidSynth.
```

A concise status line at the bottom may additionally show:

```text
Готово
Сессия запущена
Сессия остановлена
Ошибка камеры
Ошибка аудио
```

There is no embedded developer console in v0.5.

---

# 45. Known non-blocking diagnostics

Previously accepted real hardware testing observed:

- FluidSynth diagnostic about missing external MIDI input device `"default"`;
- MediaPipe clearcut `FAILED_PRECONDITION` diagnostic messages.

These are not presented as fatal GUI errors when the session continues to operate successfully.

The GUI should react to actual exceptions/session failure, not parse stderr text looking for those strings.

Do not suppress arbitrary runtime exceptions based on message text.

---

# 46. Main-thread safety

Only the Qt main thread may:

- mutate widgets;
- set QLabel pixmaps/text;
- open QMessageBox;
- open QFileDialog;
- update button/control enabled states;
- read/write window geometry.

The worker may emit data only through Qt signals.

No widget reference is passed into MusicSession or MusicSessionWorker.

---

# 47. Frame-to-Qt conversion

The main-thread frame slot:

1. validates `uint8 H×W×3 BGR`;
2. converts BGR to RGB;
3. creates `QImage`;
4. immediately takes an owning copy where necessary;
5. creates `QPixmap`;
6. scales with `Qt.KeepAspectRatio` and smooth transformation;
7. updates the preview label.

Resizing the window re-scales the last display pixmap only while RUNNING; after STOP there is no frozen camera image and the placeholder is shown.

---

# 48. GUI fonts

The Qt UI uses the normal Qt/Windows font stack.

Preferred Windows family:

```text
Segoe UI
```

Qt fallback is allowed.

No font file is copied or committed.

The existing Pillow/System-TTF font preflight remains part of the legacy OpenCV CLI HUD only.

The PySide6 GUI must render Russian Cyrillic through Qt.

---

# 49. Application style implementation

Use Qt Style Sheets / normal widgets rather than a custom graphics framework.

Preferred components:

```text
QMainWindow
QWidget
QFrame
QLabel
QPushButton
QComboBox
QSpinBox
QLineEdit
QFileDialog
QMessageBox
QStatusBar or compact status label
QButtonGroup / checkable buttons for segmented controls
QGridLayout / QHBoxLayout / QVBoxLayout
QThread
QTimer
QSettings
```

Do not introduce a second UI framework.

---

# 50. Segmented controls

Hand mode and hand roles use two checkable `QPushButton` controls in exclusive `QButtonGroup`s.

This provides:

- native keyboard focus;
- deterministic state;
- styling through QSS;
- no third-party widget dependency.

The buttons have rounded outer corners and clear selected state.

---

# 51. Status cards layout

The bottom cards span the full window width.

Target order:

```text
Instrument
Mode
Note
Volume
State
Play
Expression
```

At the default 1440 px width, cards appear in one row.

At the minimum 1100 px width they may compress, but labels and values must remain legible.

No mobile/tablet responsive layout is required.

---

# 52. Start behavior from GUI

Pressing Start reads the currently displayed controls and creates an immutable `MusicSessionConfig`.

Settings are then locked for the entire STARTING/RUNNING/STOPPING period.

Changing QSettings during an active session does not alter that already-running session.

The selected initial instrument becomes authoritative only for that session's startup.

---

# 53. Stop behavior from GUI

Pressing Stop:

```text
RUNNING
→ STOPPING
```

Stop button becomes disabled immediately.

After worker completion:

- preview becomes placeholder;
- state cards return to READY values;
- settings unlock;
- Start becomes enabled;
- Stop becomes disabled.

The selected user settings remain unchanged.

---

# 54. Session-state reset

After stop/error, runtime-derived UI values are cleared.

Do not retain:

```text
last played note
runtime-switched instrument
runtime-switched PitchMode
runtime expression
playing state
hand detection state
```

READY cards reflect the configured **initial instrument** and its default mode.

This visually distinguishes configuration from the state of the previous session.

---

# 55. Keyboard shortcuts

When the MainWindow is active:

```text
Q
Esc
```

request application close.

If a modal Qt dialog is active, standard modal behavior takes precedence.

The window close button `×` uses the same safe close path.

---

# 56. Dependency isolation

Core/runtime modules:

```text
musicpower.music.session
musicpower.music.*
musicpower.vision.*
musicpower.gesture.*
```

must not import PySide6.

Only GUI modules import PySide6.

This allows Music Core/session/CLI tests to remain independent of Qt event-loop details where appropriate.

---

# 57. Suggested module boundaries

The exact implementation plan may refine filenames, but responsibilities are frozen as:

```text
src/musicpower/music/session.py
    MusicSessionConfig
    SessionLifecycle
    MusicSessionUpdate
    MusicSession

src/musicpower/gui/__init__.py
    package marker / small exports only

src/musicpower/gui/settings.py
    QSettings wrapper and persisted-key conversion

src/musicpower/gui/preview.py
    pure role-skeleton preview renderer
    BGR -> role-overlay BGR

src/musicpower/gui/worker.py
    QObject/QThread worker integration
    QTimer session polling
    worker signals

src/musicpower/gui/main_window.py
    widgets/layout/state transitions
    settings interaction
    frame/state slots
    safe close behavior

src/musicpower/gui/theme.py
    QSS/constants for approved visual system

src/musicpower/gui_app.py
    QApplication entry point
```

The accepted `musicpower.music_app` is modified only enough to consume `MusicSession` while preserving its CLI behavior.

---

# 58. Testing philosophy

All original accepted tests remain required.

Current accepted baseline:

```text
1599 passed
```

v0.5 adds tests; the final total is not hard-coded.

No old tests may be removed, skipped, weakened, or converted to xfail to make v0.5 pass.

Most new tests must run without:

- webcam;
- real `.task`;
- real `.sf2`;
- native FluidSynth;
- audio device;
- visible desktop.

Qt tests use:

```text
QT_QPA_PLATFORM=offscreen
```

where a visual display is not required.

No `pytest-qt` dependency is required; Qt's own event processing / `QSignalSpy` may be used.

---

# 59. Music Core regression tests

New tests for `initial_instrument` prove:

- default remains Piano;
- every InstrumentId is accepted;
- invalid instrument rejected;
- initial MusicState instrument exact;
- initial default PitchMode exact;
- bootstrap PROGRAM_CHANGE exact;
- first VICTORY advances to the next cyclic profile;
- old MusicControllerConfig construction remains valid.

All existing v0.4 Music Controller tests must pass unchanged.

---

# 60. MusicSession unit tests

Fake camera/tracker/audio dependencies prove:

- constructor has no hardware side effects;
- exact startup order;
- static file validation before camera;
- startup failure cleans previous resources;
- controller bootstrap executed once;
- no-new-frame returns `None`;
- repeated sequence not reprocessed;
- equal timestamp/new sequence remains processable;
- InvalidLandmarksError becomes zero hands;
- only Play Hand is gesture-recognized;
- commands execute in controller order;
- update returns original camera frame copy + RoutedHands + MusicState;
- stop sends safe musical cleanup;
- stop idempotent;
- session terminal after stop;
- session cannot be restarted;
- primary error preserved through cleanup failures.

---

# 61. CLI regression tests

`musicpower.music_app` must preserve:

- parser options/defaults;
- missing-file error boundary;
- OpenCV runtime behavior with fakes;
- Q/q/Esc;
- existing HUD;
- v0.4 cleanup contracts;
- no PySide6 requirement at runtime logic level.

The refactor must prove behavior, not only imports.

---

# 62. Settings tests

With isolated temporary QSettings storage:

- defaults;
- save/restore camera;
- save/restore hand mode;
- save/restore hand roles;
- save/restore initial instrument;
- save/restore SoundFont path;
- geometry save/restore;
- corrupted enum fallback;
- cancel SoundFont picker leaves setting unchanged;
- selected valid `.sf2` persists;
- runtime musical state is not persisted.

Tests never write to the developer's production MusicPower settings.

---

# 63. Preview tests

Pure tests prove:

- source BGR not mutated;
- output same dimensions/dtype;
- Play skeleton green;
- Expression skeleton blue;
- role labels;
- one hand;
- two hands;
- no hands;
- out-of-frame points clamped;
- `HAND_CONNECTIONS` reused;
- no MusicState/pitch/audio decisions.

---

# 64. Worker/QThread tests

Using fake MusicSession:

- start creates one session;
- start emits started;
- QTimer polling calls `process_latest`;
- no update emits no fake state/frame;
- update emits display frame and state;
- stop stops timer before session.stop;
- stopped/finished emitted;
- runtime error performs stop;
- error preserves primary message;
- worker never touches widgets;
- second run requires a new worker/session.

No real camera/audio.

---

# 65. MainWindow state tests

Offscreen Qt tests prove exact state table:

READY:

```text
settings enabled
Start enabled
Stop disabled
placeholder visible
```

STARTING:

```text
settings disabled
Start disabled
Stop disabled
startup placeholder
```

RUNNING:

```text
settings disabled
Start disabled
Stop enabled
live preview
```

STOPPING:

```text
settings disabled
Start disabled
Stop disabled
stopping placeholder
```

After stopped/error:

```text
READY
placeholder
settings enabled
```

---

# 66. MainWindow data tests

Prove:

- selected initial instrument updates READY cards;
- MusicState updates running cards;
- GUI uses state note/cents rather than recomputation;
- volume percentage exact;
- ONE_HAND fixed label;
- NORMAL role copy;
- SWAPPED role copy;
- detected/not-detected presentation;
- expression not used in ONE_HAND;
- no stale runtime state after stop.

---

# 67. Start/stop race tests

Prove:

- repeated Start clicks cannot create multiple sessions;
- Stop disabled during STARTING;
- repeated Stop cannot duplicate cleanup;
- worker/thread references are released after finish;
- a new Start after a completed stop creates a fresh session.

---

# 68. Close tests

Offscreen tests prove:

READY close:

```text
settings saved
window closes
```

RUNNING close:

```text
first close ignored
close_pending set
safe stop requested
window closes only after thread/session finish
```

Same safe path for:

```text
Q
Esc
window ×
```

No `QThread.terminate()`.

---

# 69. Error/recovery tests

Inject:

- missing model;
- missing SoundFont;
- audio startup error;
- tracker startup error;
- camera startup error;
- runtime tracker error;
- controller/audio execution error.

Prove:

- no leaked thread/session;
- GUI returns READY;
- placeholder returns;
- settings unlock;
- error message is actionable;
- a fresh Start works afterward with a new session.

---

# 70. Import and resource smoke tests

Importing:

```text
musicpower
musicpower.music.session
musicpower.music_app
musicpower.gui
musicpower.gui_app
```

must not start:

- camera;
- MediaPipe model;
- FluidSynth;
- musical session.

GUI-app import should not create `QApplication`; `main()` owns application creation.

---

# 71. Clean-environment gate

Final v0.5 code gate uses a clean Python 3.11.16 environment:

```text
pip install -e ".[dev]"
pip check
pytest
compileall
imports
```

Record exact:

- Python;
- PySide6;
- MediaPipe;
- NumPy;
- OpenCV provider/runtime;
- pyFluidSynth;
- Pillow;
- pytest.

Exactly one OpenCV provider remains.

---

# 72. Manual GUI acceptance

After automated code acceptance, perform real Windows acceptance.

Required checks:

1. `python -m musicpower.gui_app` opens one coherent window.
2. Saved UI settings restore.
3. Camera/audio are inactive before Start.
4. Placeholder is shown before Start.
5. Start launches the real v0.4 musical session.
6. Live camera preview is embedded in the Qt window.
7. Play / Expression overlays are correct.
8. Bottom cards update instrument/mode/note/volume/state/hands.
9. Existing v0.4 gestures/music remain functional.
10. Settings are locked while session is active.
11. Stop produces clean silence and releases camera/audio.
12. Placeholder returns after Stop; no frozen frame.
13. Settings unlock after Stop.
14. ONE_HAND works from GUI selection.
15. SWAPPED works from GUI selection.
16. Selected initial instrument and its default mode are used.
17. QSettings survive a full application restart.
18. A recoverable startup error returns to READY without killing the GUI.
19. Window `×` during active sound performs safe shutdown.
20. Q/Esc uses the same safe shutdown path.
21. Application can Start → Stop → Start again in one GUI process.
22. No stuck note, traceback, frozen GUI, or locked camera resource occurs.

The originally discussed 18-item acceptance set is retained conceptually; the written specification expands it to 22 explicit checks so Q/Esc/window-close/restart behavior cannot be conflated.

---

# 73. v0.5 acceptance criteria

v0.5 is ACCEPTED only when:

1. PySide6 single-window UI matches the approved composition and Soft Modern visual direction.
2. `MusicSession` is the single reusable musical runtime.
3. Existing CLI still works.
4. Existing 1599 baseline tests remain green.
5. New v0.5 tests are green.
6. Clean Python 3.11.16 install/gate passes.
7. `initial_instrument` is backward compatible.
8. GUI settings persist through QSettings.
9. Session settings are locked while active.
10. Camera is inactive before Start and released after Stop.
11. QThread event loop remains responsive; no normal `terminate()`.
12. Worker never mutates widgets.
13. GUI receives display-ready frame and authoritative MusicState.
14. No duplicated music/pitch/gesture decisions exist in GUI.
15. Errors return safely to READY when recoverable.
16. Real Windows GUI acceptance passes all required checks.
17. No v0.3 dependency is introduced.
18. No Drum Pad/Looper or unrelated scope is added.

---

# 74. v1.0 boundary

After v0.5 acceptance, v1.0 remains primarily release/presentation work:

```text
final regression
clean installation
demo script
launch convenience
README/instructions
final screenshots
coursework documentation
release/tag
```

Packaging as an `.exe`, installer, shortcut, or polished distribution is intentionally deferred to the v1.0 release design.

---

# 75. Final architectural invariant

The final v0.5 system must preserve this rule:

```text
Vision / Gesture / Music / Audio decisions
                live below the GUI
                         │
                         ▼
                    MusicSession
                         │
                         ▼
               immutable/safe updates
                         │
                         ▼
                    PySide6 UI
```

The UI presents and configures MusicPower.

It does not become the music engine.
