# Agent C — Final UI / Demo v0.5 Qt Foundation Report

## Status

DONE. The Qt foundation passes the focused and full regression gates after
coordinator ruling CR-C01 resolved the stale legacy dependency assertion.
No MainWindow, runtime integration, or hardware acceptance is claimed.

## Baseline, branch, and worktree

- Frozen baseline: 64df873de47dad3b7907f51ff995c4eb76a86d10.
- origin/main matched that SHA after git fetch origin --prune.
- Branch: agent-c/final-ui-v0.5-qt-foundation.
- Final HEAD: the single commit `feat: add Qt settings and preview foundation`
  containing this report. Its full immutable SHA and matching remote branch SHA
  are recorded in the review package's evidence/git-head.txt and
  evidence/remote-sha.txt, and in the final handoff. A report cannot embed the
  hash of the commit containing its own bytes.
- Worktree: C:\Users\isari\.codex\worktrees\final-ui-v05-c\MusicPower.
- Both v0.5 documents were read completely; all declared contracts were inspected.
- Task 0 of the implementation plan produces the frozen documentation baseline
  from the historical 8203525 pre-v0.5 head. That explains the older SHA in the
  design/plan headers; the task's 64df873 baseline is authoritative.

## CR-C01 — resolved stale test contract

Initial full result: **1 failed, 1704 passed in 39.39s**. Execution stopped because
the original allowlist excluded the failing legacy metadata assertion:

tests/test_music_runtime.py::test_pillow_is_direct_and_foundation_dependencies_are_preserved

CR-C01 explicitly authorizes adding only the approved sixth dependency to that
strict expected list. The test name and equality assertion are unchanged:

    mediapipe==0.10.35
    numpy
    opencv-contrib-python>=4,<5
    pyFluidSynth==1.4.0
    Pillow>=11,<13
    PySide6==6.11.2

Only one expected-list line changed in tests/test_music_runtime.py. No production
behavior changed for CR-C01, no other runtime test changed, and no assertion was
weakened, skipped, or removed. Existing dependency order and bounds remain exact;
PySide6 is the only newly accepted direct dependency.

First verification after correction ran only that test: **1 passed in 0.88s**.
Fresh focused: **107 passed in 3.69s**. Fresh full: **1705 passed in 15.08s**.

## Changed files

- pyproject.toml
- tests/test_packaging.py
- src/musicpower/gui/__init__.py
- src/musicpower/gui/settings.py
- src/musicpower/gui/theme.py
- src/musicpower/gui/preview.py
- tests/test_gui_settings.py
- tests/test_gui_preview.py
- tests/test_music_runtime.py
- docs/agent-reports/final-ui-v0.5-agent-c.md

tests/test_packaging.py already owns dependency/provider assertions. Its original
OpenCV assertion is preserved; one exact direct PySide6 assertion was added.

## Dependency and environment

Interpreter: C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe.

- Python: 3.11.16.
- PySide6: 6.11.2.
- Qt qVersion(): 6.11.2.
- Install command: python -m pip install -e ".[dev]" from the C worktree.
- Installation succeeded, including matching Addons/Essentials/shiboken6 wheels.
- Downloading the large Qt wheels took several minutes; no alternate version
  or dependency was substituted.
- Editable musicpower metadata/source now points to this isolated C worktree.
- Tests/smokes also explicitly set process-local PYTHONPATH to its src directory.
- Exactly one installed cv2 provider: opencv-contrib-python 4.14.0.94.
- cv2 runtime: 4.14.0.
- cv2 file: C:\Users\isari\Cursor\MusicPower\.venv\Lib\site-packages\cv2\__init__.py.
- Original dependency entries and bounds are unchanged; PySide6 is the only
  additional direct dependency.
- No pytest-qt, PyQt, customtkinter, tkinter package, qdarktheme, or qtawesome.
- This is the working developer environment gate, not a clean-environment claim.

## UiPreferences and SettingsStore

UiPreferences is a frozen dataclass with exact defaults:

    camera_index = 0
    hand_mode = HandMode.TWO_HAND
    hand_roles = HandRoles.NORMAL
    initial_instrument = InstrumentId.PIANO
    soundfont_path = Path("soundfonts/default.sf2")

It validates integer/non-bool camera values, accepted enum types, and Path type.
Camera values use Integral, matching the existing project's integer convention;
no extra camera numeric bounds were invented.

SettingsStore accepts an injected QSettings. With None, it creates:

    QSettings("MusicPower", "MusicPower")

Public API:

    load_preferences() -> UiPreferences
    save_camera_index(value: int) -> None
    save_hand_mode(value: HandMode) -> None
    save_hand_roles(value: HandRoles) -> None
    save_initial_instrument(value: InstrumentId) -> None
    save_soundfont_path(value: Path) -> None
    load_geometry() -> QByteArray | None
    save_geometry(value: QByteArray) -> None

Exact persisted keys:

    session/camera_index
    session/hand_mode
    session/hand_roles
    session/initial_instrument
    session/soundfont_path
    window/geometry

Enums persist .value without localized labels. Saves sync immediately.
No note, current runtime instrument/mode/expression, playing state, detection,
or last-error keys are written.

Unknown/corrupt enums fall back independently to their field defaults.
Camera integer text from INI is parsed; bools, floats, fractional/non-integer
text, and other malformed types fall back to zero. Loading does not rewrite
corrupt stored values or reset unrelated valid preferences.

## SoundFont and geometry persistence

Saving a SoundFont requires Path, an existing file, and case-insensitive .sf2.
Invalid saves raise ValueError and preserve the prior value.

Preference restoration does not check path existence; a file removed after
saving remains the saved preference. Runtime Start/file-dialog cancellation are
outside this foundation's scope.

Geometry accepts QByteArray only, persists a copy/value, and returns a copy/value.
Absent or malformed geometry returns None. Caller/result QByteArray mutation
does not alter the stored value.

Settings tests use only temporary INI QSettings with fallbacks disabled. The
production identity test replaces the constructor with an isolated INI factory.
No test accesses or writes the user's production MusicPower settings.
A fresh-process test proves persisted camera/hand-mode restoration.

## Theme

Approved Light / Soft Modern constants:

    APP_BACKGROUND = "#F4F7FB"
    SURFACE = "#FFFFFF"
    BORDER = "#E2E8F0"
    PRIMARY = "#2563EB"
    PRIMARY_HOVER = "#1D4ED8"
    PRIMARY_PRESSED = "#1E40AF"
    TEXT = "#0F172A"
    MUTED_TEXT = "#64748B"
    SUCCESS = "#16A34A"
    ERROR = "#DC2626"
    PLAY_ROLE = "#22C55E"
    EXPRESSION_ROLE = "#3B82F6"

Radii in pixels: panel 18, card 14, button 12, input 10.

APP_STYLESHEET covers base widgets/main-window, panels/cards, inputs, normal/
primary/stop/segmented buttons, checked/focus/hover/pressed/disabled states, and
semantic label colors. Styling hooks for later UI integration:

    panel/card=true
    variant=primary|stop|segmented
    segment=first|last
    semantic=muted|success|error|play|expression

The standard Segoe UI font family permits Qt fallback; no font file is loaded.
Offscreen widgets prove the application/panel/primary/disabled/semantic colors
are actually applied by Qt. No MainWindow or musical state cards are constructed.

## Preview

Public API:

    render_role_preview(frame_bgr: np.ndarray, routed_hands: RoutedHands) -> np.ndarray

Rejects invalid/nonempty-frame contracts consistently with ValueError:
uint8 H x W x 3 NumPy BGR input is required.

Always returns a separate same-shape/dtype array. No-hands output is a pixel-
identical copy. Read-only/noncontiguous/tiny inputs are supported.

Only RoutedHands.play and RoutedHands.expression determine role colors/tags.
No handedness routing, NORMAL/SWAPPED logic, gesture/music state, or Z decision.
Accepted HAND_CONNECTIONS and raw image landmarks are reused.

X/Y are clamped to [0,1] before conversion using (width-1,height-1). Connections,
21 joint points, and Latin PLAY/EXPRESSION tags are painted with OpenCV.

Colors come from the shared theme constants:

    PLAY RGB #22C55E -> BGR (94,197,34)
    EXPRESSION RGB #3B82F6 -> BGR (246,130,59)

Input BGR and source hand arrays remain unchanged; repeated rendering is
deterministic. No Qt widgets are needed by the renderer.

## TDD evidence

Packaging:
- RED: 1 failed, 1 passed in 0.14s; required dependency absent.
- GREEN: 2 passed in 0.04s; provider assertion preserved.

Settings:
- RED: 1 expected collection error in 1.56s; musicpower.gui absent.
- GREEN: 75 passed in 3.38s.

Preview:
- RED: 1 expected collection error in 0.83s; preview module absent.
- GREEN renderer subset: 27 passed, 3 deselected in 0.51s.

Theme/import audit:
- RED: 3 failed, 27 deselected in 1.23s; theme module absent.
- GREEN preview/theme suite: 30 passed in 1.99s.
- After GREEN, preview colors were refactored to consume the shared palette.

CR-C01:
- RED: initial full suite rejected the newly required sixth dependency in the
  old strict-list assertion; 1 failed, 1704 passed in 39.39s.
- GREEN: after the authorized single-list addition, the exact failing test
  passed alone (1 passed in 0.88s), then focused and full gates passed.

## Verification

QT_QPA_PLATFORM=offscreen for Qt tests/smokes.

- Baseline before mutation: 1599 passed in 14.75s.
- Baseline pip check: PASS.
- Initial focused settings/preview/packaging: 107 passed in 5.77s.
- Post-CR focused settings/preview/packaging: 107 passed in 3.69s.
- Post-CR full: PASS — 1705 passed in 15.08s; zero failures.
- Post-CR pip check: PASS, No broken requirements found.
- compileall src tests: PASS.
- Imports of musicpower, app, music_app, gui, settings, theme, preview: PASS.
- QApplication.instance() remained None during import smoke.
- Native fluidsynth was not imported or initialized.
- Fresh subprocess import guards prove GUI imports construct no QApplication/
  QCoreApplication/QSettings and load no camera/tracker/audio backend.
- A separate package-import guard proves musicpower.gui does not even import
  PySide6/OpenCV/MediaPipe/FluidSynth.
- Installed OpenCV provider audit: exactly opencv-contrib-python.
- git diff --check: PASS.
- Tracked/staged/unmerged protection, the exact legacy-assertion change, and
  raw-byte audits are included in the final review package.

## Scope and Git

Music Core, runtime production source, Vision, Gesture, .gitignore, README, and
all tests outside the expanded allowlist remain unchanged. Exactly the ten
declared paths form the committed delta. The eight previously implemented
source/test/dependency files retain their pre-ruling raw-byte hashes; only the
report and the one newly authorized legacy test expectation changed on resume.
The original main worktree's 98 inventoried files remain byte-for-byte unchanged.
The 85 baseline files outside the expanded ownership set remain byte-for-byte
unchanged in this worktree. The legacy test is verified separately against the
baseline as one exact expected-list addition.
No MainWindow, worker/QThread, MusicSession, gui_app, initial-instrument Core
change, runtime Start/Stop, file dialog, status-card implementation, or v0.3 work.

One source/report commit uses the requested message and descends directly from
the frozen baseline. Publication is restricted to this C branch with a normal
push; no main merge, force push, or Agent D/E launch. Post-commit status, ancestry,
diff/stat, HEAD, and remote SHA evidence is generated for the review package.

The final untracked review ZIP/manifest supersede the earlier blocked package.
They include the committed candidate, CR-C01 ruling, historical RED evidence,
fresh passing gates, scope/protection evidence, committed diff/stat, and matching
local/remote SHA. CRC, exact member allowlist, duplicate/path safety, archived
source hashes, and ZIP SHA256 are verified. No native/model/SoundFont/font/data/
cache/venv assets are included.

## Review and remaining gates

Author self-review only; no Agent D/E was started, as explicitly requested.
CR-C01 is resolved with the strict assertion preserved. No remaining source
concerns were found within this foundation's scope.

Production Windows settings, full MainWindow visual/manual acceptance, camera,
audio, real SoundFont, and clean-environment release acceptance are NOT RUN.
Those are later owning-agent/release gates, not Qt foundation success claims.

## References

- Frozen v0.5 design and implementation plan in this baseline.
- Qt QSettings API: https://doc.qt.io/qtforpython-6/PySide6/QtCore/QSettings.html
- Qt Style Sheet syntax: https://doc.qt.io/qt-6/stylesheet-syntax.html
