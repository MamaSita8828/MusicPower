# MusicPower — Final UI / Demo v0.5 — Agent E

RESULT: PASS — source and synthetic UI verification complete.
DECISION: Authorized E-branch publication; real camera/audio GUI acceptance NOT RUN.

## Authority and scope

- Accepted D/base: `8e79dddb08662d1c3996b9fa87842fd004f23afd`.
- Branch: `agent-e/final-ui-v0.5-main-window`.
- Managed worktree: `C:\Users\isari\.codex\worktrees\final-ui-v05-e\MusicPower`.
- Both complete v0.5 design/implementation documents and exact accepted
  settings/theme/preview/worker/session/models/controller APIs were read.
- Verification HEAD before the E commit is the accepted D SHA. Published
  implementation HEAD is pinned in the review package's `evidence/head.txt`
  and publication manifest; a report cannot embed its own commit SHA.
- Allowed additions only: this report, `src/musicpower/gui/main_window.py`,
  `src/musicpower/gui_app.py`, `tests/test_gui_main_window.py`, `tests/test_gui_app.py`.
- Unexpected changed paths: NONE. All accepted foundation/music/vision/gesture,
  `music_app.py`, `pyproject.toml`, README and `.gitignore` unchanged.
- Raw-byte preflight/postflight: 103/103 parent and 98/98 canonical files matched.
  Canonical HEAD remains `64df873de47dad3b7907f51ff995c4eb76a86d10`, branch main,
  original raw status unchanged.
- No camera/audio/DB/storage mutation, install, new font asset, foundation change,
  merge, force push, PR or destructive cleanup.

## Window and visual layout

Normal resizable OS chrome, exact Russian window title, 1440×900 default and
1100×700 minimum. Valid saved geometry is restored by Qt; invalid geometry
falls back to the default. Qt constrains restored geometry to the current
display; the offscreen virtual screen is 800×800.

The accepted `APP_STYLESHEET` remains authoritative: MusicPower header/subtitle,
large rounded white preview, 320px settings panel, seven cards in one row,
gesture help/Q/Esc and a compact status line. Local font sizes use installed
Segoe UI/Qt fallback. No new theme.

Visual inspection caught compressed controls at 1100×700 despite an initially
green suite. Focused RED reproduced the 14px camera field. Compact spacing,
a camera label/input row and control minimum heights fix the cause inside
the owned file. Tests check all five initial instruments, containment,
non-overlap and long ONE_HAND/Acoustic Guitar running cards. All three requested
screenshots and a focused STOPPING screenshot were viewed; critical controls/cards
remain readable at minimum size.

Unique objectNames: `main_window`, `camera_preview`, `settings_panel`,
`camera_spin`, `soundfont_edit`, `soundfont_browse_button`,
`hand_mode_two_button`, `hand_mode_one_button`, `roles_normal_button`,
`roles_swapped_button`, `roles_help_label`, `initial_instrument_combo`,
`start_button`, `stop_button`, `instrument_card_value`, `pitch_mode_card_value`,
`note_card_value`, `volume_card_value`, `session_state_card_value`,
`play_hand_card_value`, `expression_hand_card_value`, `status_message`.

## QSettings and initial instrument

Preferences populate before signals connect; construction saves nothing and
creates no worker/thread/session. READY changes persist immediately through
accepted SettingsStore. SoundFont picker uses the .sf2 filter, validates before
updating, and retains the previous field on cancel/error. The read-only field
has a full-path tooltip. Missing stored files remain visible for session startup
validation. Final close alone saves geometry; runtime state is never persisted.

The five Russian combo labels are presentation only. A private combo adapter
restores `InstrumentId` from Qt's string QVariant representation for itemData/
currentData, so config receives the enum rather than a translated label. READY
instrument/mode cards use accepted profiles. Roles remain enabled in READY/
ONE_HAND. NORMAL and SWAPPED helper text reflects the selected role mapping.

## State machine and Start ownership

One `_set_ui_state` method controls enabled states, status and placeholders:

| State | Settings | Start | Stop |
| --- | --- | --- | --- |
| READY | enabled | enabled | disabled |
| STARTING | disabled | disabled | disabled |
| RUNNING | disabled | disabled | enabled |
| STOPPING | disabled | disabled | disabled |

Start locks STARTING before factory execution, reads one immutable config using
`models/hand_landmarker.task`, selected SoundFont/camera/mode/roles/instrument,
and creates one worker/QThread. Repeated Start cannot start another session.
Start→Stop→Start uses fresh workers/threads and retains selected settings.

## QThread wiring and queued Stop

The window holds both references through `thread.finished`, moves the worker
to that thread, and connects `thread.started` to worker startup. Frame/state/
started/error signals connect to QObject GUI slots with explicit QueuedConnection.
A class Signal queues `stop_session` exactly once; no direct worker stop,
terminate, blocking wait or UI polling loop.

`worker.finished` connects to `thread.quit`/`worker.deleteLater`;
`thread.finished` queues window cleanup and schedules `thread.deleteLater`.
Real QThread + accepted MusicSessionWorker/fake session tests prove construction,
start/stop on the worker thread and clean terminal ownership. Separate signal
tests observe all widget writes on the QApplication thread. Qt affinity/timer/
running-thread destruction warnings: ZERO.

## Frames and authoritative MusicState cards

Only RUNNING accepts nonempty H×W×3 uint8 BGR. RGB conversion uses independent
storage; `QImage.copy()` detaches pixels before QPixmap creation. Source arrays/
landmarks are never modified; only the current display pixmap is retained.
KeepAspectRatio/SmoothTransformation reacts to preview resize. Expanding policy
and 1×1 minimum permit shrinking; mutation-after-display tests prove ownership.

Malformed frames safely enter STOPPING, queue stop and show one error after
thread cleanup. STOPPING clears the pixmap immediately, shows the stopping
placeholder and ignores late frames/state/started. READY restores configured
initial instrument and pre-start cards, not the runtime-switched instrument.

RUNNING uses MusicState: profile Russian name, ГАММА/ПЛАВНЫЙ, SCALE display note
or signed rounded CONTINUOUS cents (`+0` at zero), clamped expression percent
(0→0%, 100→79%, 127→100%) and ИГРАЕТ/ТИШИНА. Physical hand names/detection markers
come only from state roles/booleans. ONE_HAND adds the fixed-volume suffix and
Expression `Не используется`. NORMAL/SWAPPED presentation is table-tested.
Play is green, Expression blue and playing has success semantic.

## Error recovery, close_pending and Q/Esc/X

Startup/runtime errors wait for actual thread cleanup, then restore READY,
show one actionable Russian-titled dialog and permit another Start. Factory
failure also recovers without leftover refs. Real accepted worker tests cover
startup/runtime terminal signal ordering. No stderr parsing or reinterpretation
of accepted nonblocking FluidSynth/MediaPipe diagnostics.

X, q/Q and Esc share `close()`. Active close sets close_pending, enters STOPPING,
clears preview, queues stop and ignores the event. Repeated close does not queue
twice. Late startup cannot return RUNNING. Finished clears refs and QTimer
schedules final close; only that close saves geometry and accepts. Slow shutdown
waits safely. Window shortcuts preserve normal modal dialog behavior.

## GUI entry point

`python -m musicpower.gui_app` creates QApplication with supplied/default argv,
sets MusicPower organization/application identity, applies accepted QSS,
constructs/shows MainWindow and returns the event-loop result. No custom CLI,
auto-start or import-time QApplication/resource/session/thread construction.

## Verification

Existing project-local Python 3.11.16, PySide6/shiboken6 6.11.2, MediaPipe 0.10.35,
one cv2 provider opencv-contrib-python 4.14.0.94. No dependency installation.
Interpreter: `C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`.
Commands run from E worktree with `PYTHONPATH=<worktree>\src`,
`QT_QPA_PLATFORM=offscreen`. The GUI fixture/manual smoke points Windows offscreen
Qt to existing `C:\Windows\Fonts`; production does not configure/load fonts.

| Evidence | Actual result |
| --- | --- |
| Accepted D baseline | 1873 passed in 22.26s; pip PASS |
| Initial READY RED→GREEN | absent module → 15 passed |
| Lifecycle RED→GREEN | 58 expected failures → 73 passed |
| Entry RED | absent gui_app collection failure |
| Controls RED | missing ▶/■ labels → fixed |
| Minimum layout RED→GREEN | 14px input failure → 7 focused passes |
| Review findings RED→GREEN | wrong help/108px STOPPING in 86px label → 10 focused passes |
| Final focused GUI | 91 passed in 10.71s |
| GUI/foundation regression | 239 passed in 13.04s |
| Music/session/core/audio/HUD regression | 636 passed |
| Final full regression | 1964 passed in 26.72s; zero failures |
| pip check | PASS; no broken requirements |
| compileall src tests | PASS |
| Fresh eight-module import smoke | PASS; QApplication None; resources 0 |
| Offscreen real window/synthetic worker smoke | PASS; READY and close cleanup |
| Qt warnings | ZERO |
| Static hardware/domain/loop/CLI safety audit | PASS |
| Protected bytes/canonical identity | 103/103 parent, 98/98 canonical |

GUI regression runs new QWidget tests before accepted worker tests, whose
fixture can otherwise create QCoreApplication. Normal full-suite ordering also
creates QApplication first. No foundation test edited. Raw command logs, hashes
and runnable smoke/integrity scripts are included under ZIP `evidence/`.

Untracked screenshots:

- `final-ui-v0.5-agent-e-evidence/READY-1440x900.png`
- `final-ui-v0.5-agent-e-evidence/READY-1100x700.png`
- `final-ui-v0.5-agent-e-evidence/RUNNING-synthetic-1440x900.png`
- `final-ui-v0.5-agent-e-evidence/STOPPING-1100x700.png` (focused review finding)

Ruling: immediate STOPPING pixmap clear follows exact task authority rather
than retaining a stale camera image — no foundation behavior change.
Ruling: raw-file review hashes/external evidence replace generic skill workspace
files — exact five-path allowlist — equivalent reviewer byte authority without
additional tracked paths.

## Acceptance and publication boundary

Independent fresh-context review (Agent E / GPT-6 Astra / xhigh): original frozen
candidate source FAIL / visual PARTIAL, Critical NONE. Reviewer independently
reran 88 GUI tests and inspected three screenshots; raw hashes matched before/
after. One Important finding: incorrect gesture-help semantics. One Minor
finding: clipped STOPPING card. The minimum-size readability requirement makes
the latter a required visual correction, so both entered one focused fix pass.

Final: fixed help semantics — `test_gesture_help_matches_accepted_play_stop_instrument_and_mode`
observed RED→GREEN; exact OPEN_PALM/FIST/VICTORY/INDEX_UP instructions now match
task section31/design section32/accepted controller. No music behavior changed.
Final: fixed clipped STOPPING — `test_transition_card_fits_at_minimum_window`
observed RED→GREEN; card uses `СТОП...`, full status/placeholder still describes
stopping. Both transitions fit. Fresh suite1964/1964 and all screenshots updated.
No deferred minors. No second reviewer verdict for post-fix bytes is claimed;
the executing-plans review policy closes findings with observed tests and suite.

Final: Ruling: hardware/native Windows/DPI judgment remains NOT RUN — explicit
separate manual gate — cost is no hardware/DPI acceptance certificate here.
Final: Ruling: clean-install acceptance remains NOT RUN, ZIP/publication are
verified by the executor afterward — task scope — no clean-install claim.
Final: Ruling: arbitrary invalid MusicState fields/contract-breaking injected
factories remain trusted internal contract boundaries — no production trigger
found, bad frames tested — future contract drift would require new validation.
Final: Ruling: accepted foundation/legacy CLI acceptance is not restarted —
raw bytes unchanged and required regressions green — no repeat manual CLI claim.

Authorized commit: `feat: add MusicPower Final UI`. Authorized non-force push
target: `origin/agent-e/final-ui-v0.5-main-window` only. Remote SHA, ancestry,
scope/staged/unmerged state and ZIP hashes are captured after publication.
No merge to main or Final Agent I.

Real camera/audio GUI acceptance: **NOT RUN**. RUNNING evidence is synthetic.
Native window behavior, physical camera, MediaPipe inference, SoundFont/audio
output and real hardware recovery remain separate acceptance gates. This report
does not declare whole-v0.5 hardware acceptance.
