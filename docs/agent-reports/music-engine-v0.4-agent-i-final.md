# Music Engine v0.4 — Final Agent I Report

Date: 2026-10-05 (Asia/Bishkek).

## Status

MUSIC ENGINE CODE: **PASS**.

HARDWARE ACCEPTANCE: **PENDING**.

This release candidate is not v0.4 acceptance. No native/audio/camera acceptance was performed.

## Inputs and branch

| Input | Accepted commit |
| --- | --- |
| Corrected v0.4 baseline | a71e4059e8dd808a2d8e3d2cb193991b26c40797 |
| Agent A | 48f28aa82ac49650e21d05cac5fd5e532c8d9fc4 |
| Agent B | 914a52c0e28d07808d58abe60aa429f512479373 |
| Agent C | f882a449cb64f0afbcd1de7b533b01173ca061f3 |
| Foundation | b4fd4225f037313f099878b3e8042539e2a66eb3 |
| Accepted Agent D / final branch parent | 293069f580636ed07dd949dded99764762bf30c6 |

Branch: `agent-i/music-v0.4-integration`.

Isolated managed worktree:
`C:/Users/isari/.codex/worktrees/music-v04-final/MusicPower`.

The branch started at exact accepted D. Remote D matched after fetch.
Foundation and A/B/C are ancestors of D. No feature merge, rebase,
cherry-pick, squash or accepted-algorithm edit was needed.

## Final HEAD after report

The final code HEAD is the documentation commit containing this report,
a direct child of accepted D. Its full immutable SHA and matching remote SHA
are recorded after commit in `evidence/final-head.txt` and
`evidence/publication.json` in the review ZIP and in the final handoff.
This avoids a self-referential commit hash in the report's own contents.

## Allowed authored changes

- `README.md`.
- `docs/agent-reports/music-engine-v0.4-agent-i-final.md`.

README now documents current milestone status, the separate music command,
TWO_HAND/ONE_HAND/NORMAL/SWAPPED, exact gesture actions, C3–C6 pitch modes,
five instruments, live Expression, external native FluidSynth/GM SoundFont,
Russian HUD, exit behavior and the pending physical gate.

Accepted legacy diagnostic CLI, Space capture, JSON/NPZ storage, NTFS/hard-link
limitation, external MediaPipe model, evaluator and relative-coordinate semantics
are retained. v0.3 is explicitly separate and not required for music.
DRUM_PAD/LOOPER and adaptation remain future work.

Design, implementation plan and roadmap remain frozen planning snapshots.
README records current release-candidate status.

## Accepted-source integrity

**PASS**.

Before documentation changes, Git blob identity and raw SHA256 were recorded
for all 84 tracked accepted-D files, including all 27 Python source files.
All 27 source hashes remain identical. All 83 frozen paths other than the
authorized README remain identical. Tests and configuration were not changed.

Critical protected source:

- `vision/two_hand_tracker.py`.
- `music/__init__.py`.
- `music/models.py`.
- `music/hand_control.py`.
- `music/pitch.py`.
- `music/controller.py`.
- `music/audio.py`.
- `music/hud.py`.
- `music_app.py`.
- `app.py`.

The legacy `app.py` Git blob also equals the accepted foundation version.
The complete per-file hashes and accepted-D blobs are included in the review evidence.

## Current environment

Interpreter:
`C:/Users/isari/Cursor/MusicPower/.venv/Scripts/python.exe`.

Commands used the final worktree as cwd and explicitly resolved
`PYTHONPATH` to this worktree's `src`.

| Component | Actual version |
| --- | --- |
| Python | 3.11.16 |
| pip | 24.0 |
| MediaPipe | 0.10.35 |
| NumPy | 2.4.6 |
| OpenCV provider | opencv-contrib-python 4.14.0.94 |
| cv2 runtime | 4.14.0 |
| pyFluidSynth Python binding | 1.4.0 |
| Pillow | 12.3.0 |
| pytest | 9.1.1 |

Exactly one cv2 provider is installed. No other GUI/headless OpenCV wheel
was found. Required project dependencies satisfy their accepted bounds.
Full `pip show` output and cv2's actual module path are retained in evidence.

| Gate | Actual result |
| --- | --- |
| Accepted D reproduction, before README | 1599 passed in 28.19s |
| Accepted D pip / compile / imports | PASS |
| Full suite after README | 1599 passed in 12.30s |
| Current pip check | PASS — No broken requirements found |
| Current compileall src tests | PASS |
| Current fresh import smoke | PASS |
| Current lazy native proof | PASS |
| CLI help | PASS |
| Missing-file startup CLI | PASS |
| Windows system-font / synthetic HUD smoke | PASS |
| Pure whole-stack smokes A–M | PASS |

Post-commit current tests, pip check and compileall are mandatory before push;
their fresh outputs are retained in final verification evidence.

## New clean environment

A brand-new isolated venv was created at:

`C:/Users/isari/.musicpower-verification/v04-final-20261005-5e5cb9812fe7`.

Base runtime:
`C:/Users/isari/Cursor/MusicPower/.venv/base-runtime/python/python.exe`.

Python is exactly **3.11.16**, with system site-packages disabled.
No previous verification environment was reused.

From the final worktree:

```text
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Both operations passed. Complete resolver/install output is included.
No native FluidSynth or SoundFont installation was attempted.

| Component | Actual clean version |
| --- | --- |
| Python | 3.11.16 |
| pip | 26.2.1 |
| MediaPipe | 0.10.35 |
| NumPy | 2.4.6 |
| OpenCV provider | opencv-contrib-python 4.14.0.94 |
| cv2 runtime | 4.14.0 |
| pyFluidSynth Python binding | 1.4.0 |
| Pillow | 12.3.0 |
| pytest | 9.1.1 |

There is exactly one OpenCV provider. scikit-learn/joblib are absent in this
clean music environment. The editable installation resolves to final-worktree source.

| Clean gate | Actual result |
| --- | --- |
| Full suite | 1599 passed in 14.04s; no skips or xfails |
| pip check | PASS — No broken requirements found |
| compileall src tests | PASS |
| Fresh complete imports | PASS |
| Lazy native proof | PASS |
| CLI help / missing-file CLI | PASS |
| System-font / synthetic HUD | PASS |
| Pure whole-stack smokes A–M | PASS |

Only documentation is committed after clean verification; source/configuration
remain unchanged, so the clean environment does not require recreation.

## CLI and native boundary evidence

Help succeeds with exactly the five music options:
`--model`, `--soundfont`, `--camera`, `--hand-mode`, `--hand-roles`,
plus standard `-h/--help`. No ML option exists.

The actual module command with `definitely-missing.task` and
`definitely-missing.sf2` returned **1**, with an actionable `MusicPower error`,
and no traceback. Model preflight is the first startup operation; accepted
runtime tests independently prove no camera/audio construction before file preflight.

A fresh subprocess installed an import blocker for `fluidsynth`,
then imported audio and music runtime successfully.
No native import was attempted; `fluidsynth` was absent from `sys.modules`.
The complete module import smoke also started no external session resource.
Native DLL availability was not tested.

## Windows font and HUD smoke

`load_music_fonts()` passed with:

- Regular/small: `segoeui.ttf`.
- Bold: `segoeuib.ttf`.

A representative Violin/CONTINUOUS state rendered Russian text without exception.
Input: 640×480 uint8 BGR.
Output: 640×711 uint8 BGR, including the lower information panel.
The input was not mutated or shared with output. The local synthetic preview
was visually inspected and Cyrillic text was readable.

No font file was copied into source or the review package.
Runtime fake-session evidence confirms one font load per session.

## Pure whole-stack smokes

Accepted algorithms were executed with synthetic validated landmarks and fake IO.
The command executor and FluidSynth adapter executed against a recording fake Synth;
no native module or audio device was used. TEMP .task/.sf2 files were path-preflight
sentinels only, never real model/SoundFont data, and were removed.

| Case | Result |
| --- | --- |
| A NORMAL: Left Expression / Right Play | PASS |
| B SWAPPED: Right Expression / Left Play | PASS |
| C ONE_HAND: Play only / expression 100 | PASS |
| D OPEN_PALM → Note On | PASS |
| E FIST → Note Off + pitch reset | PASS |
| F VICTORY → stop/reset/program/default mode/new OPEN required | PASS |
| G INDEX_UP → stop/reset/mode toggle/new OPEN required | PASS |
| H SCALE: C Major C3–C6 | PASS |
| I CONTINUOUS: anchor 66 / pitch-bend movement | PASS |
| J Expression → actual adapter CC11 call | PASS |
| K Expression loss: hold then fade to zero | PASS |
| L Shutdown: Note Off / All Notes Off / pitch center | PASS |
| M Fake camera/tracker → real full runtime → Russian HUD | PASS |

M processed five unique frames from seven polls, including a duplicate, idle poll,
sequence gaps and a distinct new sequence with an equal timestamp.
Only Play was recognized; the Expression pose was deliberately different.
Actual routing, motion, feature extraction, recognizer, stabilizer, controller,
executor, adapter and HUD were used. Musical and resource cleanup passed.

A first TEMP-harness run completed its assertions and saved valid UTF-8 evidence,
then its console print hit CP1251's unsupported arrow character.
Rerunning with `-X utf8` passed in both environments. No product fix was made.

These smokes are engineering evidence, not real musical latency, sound quality,
camera behavior or hardware acceptance.

## Whole-stack contract audit

Source was manually reviewed against the complete frozen design and plan.
Executable default/integrity checks and full test evidence support the audit.

| Contract | Result |
| --- | --- |
| AIR_INSTRUMENT implemented; DRUM_PAD/LOOPER future only | PASS |
| TWO_HAND default; ONE_HAND explicit; no automatic fallback | PASS |
| NORMAL/SWAPPED roles; safe continuity without guessing | PASS |
| Separate TwoHandTracker; num_hands=2; accepted HandTracker unchanged | PASS |
| Play gestures only; Expression position only | PASS |
| Raw palm points 0,5,9,13,17 | PASS |
| Vertical zone 0.15..0.85 | PASS |
| Time smoothing 0.12 s; finite non-decreasing observations; equal zero elapsed | PASS |
| C Major SCALE; exact MIDI 48..84 note set | PASS |
| SCALE hysteresis 0.15 of a cell | PASS |
| CONTINUOUS anchor 66, ±18 semitones, center 8192 | PASS |
| CC11 Expression; ONE_HAND 100 | PASS |
| Expression loss hold 0.18 / fade 0.35 | PASS |
| Piano 0/SCALE | PASS |
| Violin 40/CONTINUOUS | PASS |
| Acoustic Guitar Steel 25/SCALE | PASS |
| Flute 73/CONTINUOUS | PASS |
| Cello 42/CONTINUOUS | PASS |
| Monophonic ownership and ordered note transitions | PASS |
| Switches require a new stable OPEN event | PASS |
| Lazy FluidSynth; RPN sensitivity 18; signed adapter bend | PASS |
| External SF2; ignored default path; no automatic download | PASS |
| Russian Pillow HUD; source image copied; system fonts once/session | PASS |
| Best-effort shutdown/error safety and resource cleanup | PASS |
| Fresh sequences only; original frame timestamp; idle does not advance state | PASS |
| Q/q/Esc; exact CLI defaults/options | PASS |
| Legacy app, capture/storage, CR-002 and CR-003 preserved | PASS |
| No v0.3 code/dependency/merge; no future-mode implementation | PASS |

Full source references and assertions are in `evidence/contract-audit.json`.

README audit: **PASS** for status, commands/parser, setup, external files,
hand modes/roles, gestures, pitch/instruments, acceptance boundary, storage,
future scope and absence of unmeasured claims.

## v0.3 separation and protected state

`src/musicpower/gesture_ml` is absent. Current `pyproject.toml` contains no
scikit-learn or joblib. The separate v0.3 integration HEAD is not an ancestor
of this candidate.

Main remains at `a71e4059e8dd808a2d8e3d2cb193991b26c40797`.
Existing canonical tracked and user untracked files are protected by snapshots.
No branches or previous artifacts are removed.

## Hardware status and next gate

TWO-HAND REAL CAMERA: **NOT RUN**.

NATIVE FLUIDSYNTH: **NOT RUN**.

SOUNDFONT: **NOT RUN**.

AUDIO HARDWARE: **NOT RUN**.

FULL MANUAL MUSIC ACCEPTANCE: **NOT RUN**.

Next gate is independent final code review, followed by separately authorized
Windows native FluidSynth/GM SoundFont setup and the design's 18 physical checks.
Automated code verification does not prove audible output or end-to-end latency.

## Concerns

None identified in the code/clean-install gate.
The native/audio/camera acceptance boundary remains pending.
