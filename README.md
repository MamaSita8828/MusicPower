# MusicPower — coursework and research

## Published v1.1 source release

The [v1.1 release](https://github.com/MamaSita8828/MusicPower/releases/tag/v1.1)
includes Air Instrument, polyphonic Gesture Pad, configurable gesture mappings,
and the GUI Profile Editor. It is a source release (ZIP and tar.gz), not a
Windows installer or standalone runnable application. The external model,
native FluidSynth and General MIDI SoundFont described below are still required.
See the [Russian v1.1 release report](https://github.com/MamaSita8828/MusicPower/blob/b4a7685c6a7ef31e3d7fbb456249bf12645459df/docs/agent-reports/musicpower-v1.1-final/RELEASE_CANDIDATE_v1.1.md)
for the historical offscreen automated verification (2292 tests). It is not a
camera/audio demonstration or current hardware/participant acceptance.
`main` is ongoing development and research, separate from the frozen release.

## Development and research status

The development `main` preserves the v1.1 production baseline and the separate MAGC research
pipeline. See [MAGC](experiments/magc/README.md),
[calibration](experiments/magc/CALIBRATION.md),
[live infrastructure](experiments/magc/LIVE.md), and
[snapshot scope](docs/research/GIT_SNAPSHOT.md).
Production does not import `experiments/magc`. Software checks do not establish
hardware acceptance, live audio readiness, participant-study readiness or a
scientific advantage. Local recordings and experiment datasets are excluded.

The additional measurement scripts are preserved research utilities. Hardware
entry points require a separate authorized run. In particular, the accuracy
Markdown report compares numeric values against historical reference thresholds,
not scientific acceptance criteria. New collector records distinguish usable
tracking (`TRACKED`), no detection (`NOT_DETECTED`), and invalid landmarks
(`INVALID_LANDMARKS`). The report preserves historical label-only metrics and
adds separate conditional rejection metrics for explicitly tracked attempts:
UNKNOWN-target rejection recall/FAR and known-gesture FRR (predicted UNKNOWN).
The latter uses all scored known TRACKED rows, regardless of timing availability,
and reports its support, coverage among scored known rows, count and rate.
A wrong known prediction is a classification error, not a false rejection.
Zero tracked-known support leaves conditional FRR unavailable; legacy statuses
cannot recover tracking evidence. The report preserves numeric
`latency_stats` for all valid recorded intervals and separately reports
`tracked_processing_stats` (explicit TRACKED rows, including UNKNOWN; valid
count, coverage among TRACKED, missing/invalid counts, median and p95).
Zero valid TRACKED timings leave the summary values unavailable. The current
collector measures frame processing after capture/copy: tracking, motion and
feature extraction, and recognition for TRACKED, or fallback handling without
recognition otherwise. Legacy timing boundaries cannot be inferred. Neither
summary is classifier-only, gesture confirmation, or physical sound latency;
no timing threshold is evaluated. Historical sorted indices n // 2 and
int(0.95 * n) are preserved (zero-based). These are software results, not
measurements of participants or physical sound latency.

## Historical v1.0 coursework baseline

The v1.0 coursework prototype was designed for hand-controlled music.

| Milestone | Status |
| --- | --- |
| v0.1 Vision Core | ACCEPTED |
| v0.2 Gesture Engine | ACCEPTED |
| v0.3 Gesture ML | CODE COMPLETE / VALIDATION DEFERRED; separate branch |
| v0.4 Music Engine | ACCEPTED |
| v0.5 Final UI / Demo | ACCEPTED |
| v1.0 Coursework Release | READY; published release is identified by tag `v1.0` |

Music Engine uses the accepted deterministic v0.2 gesture backend.
Gesture ML v0.3 is not required for the music runtime and is not merged here.

Accepted features: MediaPipe hand tracking; TWO_HAND / ONE_HAND and
NORMAL / SWAPPED roles; OPEN_PALM, FIST, VICTORY and INDEX_UP; SCALE /
CONTINUOUS pitch modes; Play Y → pitch C3–C6; Expression Y → MIDI CC11;
five instruments with real FluidSynth audio; a PySide6 GUI with
Start/Stop/restart and error cleanup; runtime measurement tooling.

## Historical v1.0 Air Instrument scope

Webcam → MediaPipe Hand Landmarker → hand-role router → Play-Hand features
and geometric gestures → temporal stabilizer → monophonic Music Controller
→ FluidSynth commands → external General MIDI SoundFont.

At v1.0 only `AIR_INSTRUMENT` was implemented. `DRUM_PAD` and `LOOPER` were
future work. v1.1 adds `GESTURE_PAD` as described above; no Looper release is claimed.
The accepted one-hand Vision/Gesture diagnostic application and explicit
JSON/NPZ sample capture remain available.

## Requirements and setup

- Windows and Python 3.11.x; the verification runtime is CPython 3.11.16.
- RGB webcam for real operation.
- External MediaPipe Hand Landmarker `.task` model.
- For music: native FluidSynth 2.x and an external General MIDI `.sf2` SoundFont.
- A hard-link-capable local filesystem for legacy sample storage; the verified
  Windows development target is NTFS.

From PowerShell, use a Python 3.11 environment. For a fresh checkout, create
it once with `py -3.11 -m venv .venv` after changing to the repository root.
The supported Windows GUI launch workflow is:

```powershell
# Run from your MusicPower checkout.
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m musicpower.gui_app
```

Editable installation makes the `src/` package importable from the repository
root. For tests, install the development extra with
`python -m pip install -e ".[dev]"`.
If activation is unavailable, use `.\.venv\Scripts\python.exe`
in place of `python`.
Python dependencies include `mediapipe==0.10.35`,
`opencv-contrib-python>=4,<5`, `PySide6==6.11.2`, `pyFluidSynth==1.4.0`
and `Pillow>=11,<13`.
Keep exactly one OpenCV provider installed: `opencv-contrib-python`.

## External model and audio files

Obtain the official Hand Landmarker model bundle using the
[MediaPipe Hand Landmarker documentation](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker)
and place it at `models/hand_landmarker.task`. The GUI uses this path;
the legacy CLI also accepts a custom path with `--model`.
The model is external and untracked.

The Python package `pyFluidSynth==1.4.0` is a binding; it does not provide
the native synthesizer. Native FluidSynth 2.x must be available to the Python
library loader on Windows. No native FluidSynth binary is bundled or installed
automatically by MusicPower.

Provide a General MIDI-compatible `.sf2` SoundFont at
`soundfonts/default.sf2`, choose an existing `.sf2` with the GUI's
**Обзор...** button, or supply its path to the legacy CLI with `--soundfont`.
No SoundFont is bundled or downloaded automatically. `soundfonts/*.sf2`
files remain gitignored and are excluded from review packages.

The default runtime assets are `models/hand_landmarker.task` and
`soundfonts/default.sf2`. On Windows, the native FluidSynth DLL and its
dependent DLLs must be discoverable by the Python library loader; installing
the Python binding alone is insufficient.

The shared music session validates external file paths, then starts audio
and the tracker before opening the camera. The GUI reports session errors
in a dialog after cleanup and returns to READY for a new Start.
The legacy CLI also preflights its Russian HUD system fonts; controlled
fatal errors print `MusicPower error` and return a nonzero exit code.

## Desktop GUI

The following detailed controls and acceptance notes describe the historical
v1.0 Air Instrument baseline. For the v1.1 mode selector and profile editor,
see the tagged release report above.

With the environment activated, launch from the project root:

```powershell
python -m musicpower.gui_app
```

For development without installing MusicPower itself, keep the required Python
dependencies installed in the activated environment and explicitly add `src`:

```powershell
# Run from your MusicPower checkout.
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "$PWD\src"
python -m musicpower.gui_app
```

Release validation checked editable installation, version metadata and GUI
imports for both workflows. The PYTHONPATH import was also checked with
editable `.pth` processing disabled. It did not open a camera/audio session.
Historical v1.0 GUI operation is covered by the user-confirmed hardware smoke below.

One Russian PySide6 window contains an embedded camera preview, a settings
sidebar and seven status cards: instrument, pitch mode, note, volume,
playing/silent state, Play Hand and Expression Hand.

Choose camera index **0–99**, SoundFont, **TWO_HAND / ONE_HAND**,
**NORMAL / SWAPPED**, and one of five initial instruments: Piano, Violin,
Acoustic Guitar, Flute or Cello. Defaults are camera 0, TWO_HAND, NORMAL
and Piano. Each instrument starts in its existing profile's default pitch mode.

**Старт** creates a new session. Camera/audio stay inactive before Start.
Settings are locked through STARTING, RUNNING and STOPPING; **Стоп** is
available while RUNNING. After cleanup, READY restores the placeholder,
clears the previous runtime cards and unlocks settings. Start → Stop → Start
uses a fresh worker, thread and musical session.

QSettings (`MusicPower` / `MusicPower`) persists camera index, hand mode,
hand roles, initial instrument, SoundFont path and window geometry.
Live instrument changes, note, pitch mode, expression and playing/hand state
are not persisted. **Q**, **Esc** and the window **×** request safe shutdown.

The default window is **1440×900**, minimum **1100×700**, with a resizable
Light / Soft Modern layout. Qt renders Russian text using system fonts.
The GUI presents the shared `MusicSession`; music decisions remain in the
accepted core.

**Final UI / Demo v0.5 was ACCEPTED.** Historical automated suites
passed **1964 tests** with Python **3.11.16**, PySide6 **6.11.2** and Qt **6.11.2**.
User-confirmed H3 real GUI acceptance passed **22/22**: embedded camera and
FluidSynth audio, TWO_HAND / ONE_HAND, NORMAL / SWAPPED, initial instrument,
QSettings persistence, Start → Stop → Start, safe X/Q/Esc shutdown and error
recovery. See the [v0.5 acceptance report](docs/agent-reports/final-ui-v0.5-acceptance.md).

## Legacy music runtime

With the environment activated:

```powershell
python -m musicpower.music_app --model models/hand_landmarker.task --soundfont soundfonts/default.sf2
```

Defaults are `--camera 0 --hand-mode two --hand-roles normal`.
`--camera` accepts an integer camera index.

Explicit one-hand mode:

```powershell
python -m musicpower.music_app --model models/hand_landmarker.task --soundfont soundfonts/default.sf2 --hand-mode one
```

Swapped roles:

```powershell
python -m musicpower.music_app --model models/hand_landmarker.task --soundfont soundfonts/default.sf2 --hand-roles swapped
```

Use `python -m musicpower.music_app --help` to inspect the five music options.
The music runtime has no ML option.

## Hand roles and gestures

`TWO_HAND` is the default. Roles use tracked handedness:

| Configuration | Expression Hand | Play Hand |
| --- | --- | --- |
| NORMAL | Left | Right |
| SWAPPED | Right | Left |

In explicit `ONE_HAND` mode, only the configured Play Hand is required.
Expression is fixed at **100/127**. There is no automatic TWO_HAND → ONE_HAND
fallback when a hand disappears.

Only the Play Hand is gesture-recognized:

| Stable gesture | Action |
| --- | --- |
| OPEN_PALM | Play |
| FIST | Stop |
| VICTORY | Next instrument |
| INDEX_UP | Toggle SCALE / CONTINUOUS |

Instrument and pitch-mode switches stop the current note and reset pitch bend.
A new stable OPEN_PALM is required to resume. Brief Play-Hand loss is filtered
by the accepted stabilizer; sustained loss produces EXIT and stops the note.

The Expression Hand's global palm Y controls live dynamics through MIDI CC11.
Short loss holds the last expression for 0.18 s, then fades it to zero over
0.35 s. In TWO_HAND mode, prolonged Expression-Hand loss can make a playing
note inaudible.

## Pitch and instruments

The instrument is monophonic: at most one note is active.
Play-Hand global palm Y controls pitch across **C3–C6**.

- **SCALE:** C Major, with hysteresis around note boundaries.
- **CONTINUOUS:** smooth pitch-bend mode across the same range.

Palm control uses raw image landmarks 0, 5, 9, 13 and 17, within the vertical
15–85% control zone. Moving upward raises pitch or expression. Position
smoothing uses a 0.12 s time constant.

| Instrument, in cycle order | Default pitch mode |
| --- | --- |
| Piano | SCALE |
| Violin | CONTINUOUS |
| Acoustic Guitar — Steel | SCALE |
| Flute | CONTINUOUS |
| Cello | CONTINUOUS |

Piano/SCALE remains the default and the legacy CLI's initial profile.
The GUI can select another initial profile before Start; VICTORY then cycles
from that selection. Audible results depend on the supplied SoundFont;
v0.4 acceptance used GeneralUser GS 2.0.3.

## Legacy music HUD and exit

The Russian HUD shows hand mode, instrument, pitch mode, note, expression,
Play/Expression detection and playing/silent state. It uses Windows Segoe UI,
Arial or Calibri system fonts through Pillow; font files are not bundled.
Fonts load once before the camera starts.

Focus the OpenCV window. **Q**, **q** or **Esc** exits.
Exit/error cleanup performs best-effort Note Off, All Notes Off and pitch-bend
reset, then closes audio, tracker, camera and OpenCV windows.

Only new camera-frame sequences advance recognition and music state.
Equal observation timestamps are valid and contribute zero elapsed time;
decreasing timestamps are rejected.

## Accepted Vision/Gesture diagnostic runtime

The existing command remains:

```powershell
python -m musicpower.app --model models/hand_landmarker.task --camera 0 --label OPEN_PALM --data-dir data/samples
```

It tracks one hand and recognizes OPEN_PALM, FIST, VICTORY, INDEX_UP or UNKNOWN.
The geometric score is a heuristic, **not a probability**. The thumb is not a
required discriminator. Default activation dwell is 0.12 s, release dwell
0.18 s and minimum known score 0.50.

In this diagnostic application, **Space** requests an explicit labeled **0.5 s
stability window**; it does not instantly record one frame. The capture label
comes from `--label`, independently of recognition.
Unstable, insufficient and no-hand windows are rejected without saving.
Space autorepeat is debounced using 0.30 s of quiet time.
**Q**, **q** and **Esc** release resources and exit.

The overlay shows geometry/motion, processing FPS, capture state, raw/stable
gesture, finger states and transition events. Processing FPS measures processed
frames, not a guaranteed camera rate. Coordinates and velocities are relative
MediaPipe/normalized feature quantities; z is not metric depth.

Accepted timestamp and camera lifecycle corrections remain in place:
CR-002 permits non-decreasing gesture timestamps; CR-003 uses two-phase camera
shutdown.

## Saved samples and offline evaluation

Each accepted diagnostic capture produces JSON metadata and one matching NPZ.
Its representative is a real pose medoid from the stability window.
The complete NPZ is published first, then JSON as the complete-record marker.

Storage uses same-directory hard links for atomic publication without overwrite.
The sample directory must support hard links; **NTFS** is the verified Windows
target. Unsupported filesystems raise `OSError` with no unsafe fallback.
FAT/exFAT, network and cloud filesystems have not been verified.
A process/OS crash can leave an orphan NPZ.

```powershell
python -m musicpower.gesture_eval --data-dir data/samples
```

The evaluator uses stored samples through `load_sample()`.
Exact supported ground-truth labels are OPEN_PALM, FIST, VICTORY and INDEX_UP.
UNKNOWN is a prediction, not valid evaluator ground truth.
Output includes totals, accuracy, UNKNOWN results, per-class results and a
4×5 confusion matrix. Corrupt records fail explicitly; an empty directory
returns a zero report.

## Tests and acceptance

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest -q
python -m pip check
python -m compileall src tests scripts
```

Deterministic tests use synthetic observations and fake camera/audio IO.
They require no real webcam, `.task`, `.sf2`, native FluidSynth or audio device.
Storage round-trip tests require a hard-link-capable test filesystem.
Use `QT_QPA_PLATFORM=offscreen` for automated Qt tests; launch the real desktop
GUI in a separate shell without that test setting.

**Music Engine v0.4 is ACCEPTED.** Acceptance evidence:

- Automated current and clean full suites: **1599 passed** each.
- Clean verification Python: **3.11.16**.
- Native audio setup: **FluidSynth 2.6.1 x64**, **pyFluidSynth 1.4.0**,
  **GeneralUser GS 2.0.3** SoundFont.
- H1 native audio: **PASS**.
- H2 real-camera/manual acceptance: **18/18 PASS**.

Hardware results are user-confirmed. See the
[acceptance report](docs/agent-reports/music-engine-v0.4-acceptance.md) and
[manual protocol](docs/2026-10-04-musicpower-music-engine-v0.4-design.md#49-manual-windows-acceptance).
Automated tests alone do not establish hardware behavior or measured latency;
H1/H2 validate the tested Windows setup. No latency measurement is claimed.

## Coursework v1.0

Package version: **1.0.0**. Release regression: **2009 passed** with
CPython **3.11.16**; `pip check` and `compileall src tests scripts` passed.

Final manual Windows hardware smoke on **2026-10-07**: **12/12 PASS**, confirmed
by the user. It covers GUI/READY, Start, camera and hand overlays, the four
gestures, Play pitch and Expression CC11, Stop/cleanup, Start → Stop → Start
and safe close. No source change was required.

Accepted runtime measurement tooling is available through
`python scripts/measure_runtime.py --help`. A real performance run remains
pending; software dispatch timing does not measure physical hand-to-speaker
latency.

The accepted coursework documents are tracked and unchanged:

- [НИР](docs/coursework/НИР_MusicPower_v1.0.docx): 14 pages.
- [System description](docs/coursework/Описание_системы_MusicPower_v1.0.docx): 6 pages.
- [Experiment methodology](docs/coursework/Методология_эксперимента_MusicPower_v1.0.docx): 17 pages.

Their accepted render counts are recorded in the
[coursework documents report](docs/agent-reports/musicpower-coursework-docs-final.md).
Release validation and limitations are recorded in the
[v1.0 release report](docs/agent-reports/musicpower-v1.0-release.md).

## Limitations and future work

- Static gestures, one Play Hand and one optional Expression Hand.
- Relative image landmarks; no metric 3D interpretation.
- Monophonic AIR_INSTRUMENT only.
- Native FluidSynth and a compatible external SoundFont are required for sound.
- Experimental v0.3 remains CODE COMPLETE / VALIDATION DEFERRED on its separate
  branch. Real-data validation is PENDING; it is not a dependency of the
  coursework v1.0 runtime and its code is not included in this release.
- Real performance measurements and physical hand-to-speaker latency are
  NOT_MEASURED; optional follow-up, not coursework prototype v1.0 blockers.
- No dynamic gestures, personalization/EWC, BiLSTM, MobileNet gesture classifier,
  tempo, reverb, pan, plugin API or JSON remapping are implemented.
- DRUM_PAD, LOOPER, personalization and continual learning/EWC are optional
  future work, not required coursework blockers.
- No claim of measured latency, accuracy, robustness or instrument fidelity.
