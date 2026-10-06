# Final UI / Demo v0.5 — Agent A Report

## Status

DONE — Initial Instrument Support only. This is the Task A code gate, not acceptance of the complete Final UI milestone.

## Baseline, branch and HEAD

BASELINE: 64df873de47dad3b7907f51ff995c4eb76a86d10

BRANCH: agent-a/final-ui-v0.5-initial-instrument

WORKTREE: C:\Users\isari\.codex\worktrees\final-ui-v05-a\MusicPower

HEAD: agent-a/final-ui-v0.5-initial-instrument^{commit}

This report is included in the feature commit. Its final full HEAD SHA is recorded after that commit in the review ZIP's evidence/git-head-and-remote.txt, the external SHA256 manifest header and the final handoff, avoiding a circular self-reference inside the committed report.

Preflight git fetch origin --prune succeeded. Both local main and origin/main were exactly the requested baseline. The documentation headers name the accepted pre-v0.5 commit 820352573a2c9c7be391ca5d8893fb5e11e04e7f; Task 0 specifies a documentation-freeze commit producing V0_5_BASELINE_SHA. The requested 64df873de47dad3b7907f51ff995c4eb76a86d10 is that commit (docs: define Final UI v0.5), directly above the accepted v0.4 publication. There is no contract drift.

The isolated worktree was created with Codex's managed worktree tool from the exact baseline, then the requested branch was created there. Baseline ancestry check passed before mutation.

## Authoritative inputs

Read completely before editing:

- docs/2026-10-06-musicpower-final-ui-v0.5-design.md
- docs/2026-10-06-musicpower-final-ui-v0.5-implementation.md

Read accepted contracts and test helpers:

- src/musicpower/music/models.py
- src/musicpower/music/controller.py
- tests/test_music_models.py
- tests/test_music_controller.py

Task A is implemented; Tasks B onward were not started.

## Exact API addition

MusicControllerConfig gains:

    initial_instrument: InstrumentId = InstrumentId.PIANO

The field is appended after note_velocity, preserving the order and meaning of all ten existing positional constructor arguments.

Validation follows the existing dataclass style:

- any existing InstrumentId member is accepted and preserved;
- non-InstrumentId values raise ValueError;
- strings such as "VIOLIN" and "PIANO" are rejected, not converted;
- the frozen dataclass remains frozen.

No new public function, enum or profile definition is introduced.

## Default compatibility

AirInstrumentController() still starts in Piano / SCALE. Default bootstrap remains exactly:

    PROGRAM_CHANGE 0
    PITCH_BEND 8192
    EXPRESSION 0

ONE_HAND retains its existing default expression of 100. Existing defaults for hand_mode, hand_roles, smoothing_tau_s, vertical_top, vertical_bottom, scale_hysteresis_fraction, expression_hold_s, expression_fade_s, one_hand_expression and note_velocity are unchanged.

Old keyword and positional config construction remains valid. No initial PitchMode option is introduced.

## All five initial instruments and VICTORY cycle

| Selected initial InstrumentId | Initial PitchMode | Bootstrap MIDI program | First new VICTORY selects |
|---|---|---:|---|
| PIANO | SCALE | 0 | VIOLIN |
| VIOLIN | CONTINUOUS | 40 | ACOUSTIC_GUITAR |
| ACOUSTIC_GUITAR | SCALE | 25 | FLUTE |
| FLUTE | CONTINUOUS | 73 | CELLO |
| CELLO | CONTINUOUS | 42 | PIANO |

The controller finds the selected index deterministically in the existing INSTRUMENT_PROFILES tuple. Initial state and bootstrap PROGRAM_CHANGE derive from that selected profile.

The existing VICTORY handler is unchanged. Its canonical profile order, stop/reset/program-change order, ENTER/CHANGE event semantics and absence of repeated switching on a held stable VICTORY are preserved. Cello wraps to Piano; Violin advances directly to Acoustic Guitar.

## Environment and invocation

- Python executable: C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe
- Python: 3.11.16, Windows AMD64
- MediaPipe: 0.10.35
- NumPy: 2.4.6
- opencv-contrib-python: 4.14.0.94
- pyFluidSynth: 1.4.0
- Pillow: 12.3.0
- pytest: 9.1.1

All Python commands below used that exact project-local executable, with the isolated worktree as working directory. Process-local PYTHONPATH pointed at this worktree's src so subprocess/import smoke tests could not import the canonical checkout accidentally. No environment installation/update was performed.

## Actual tests and verification

Commands are listed as arguments to the exact Python executable above. Full captured outputs and exit codes are included in the review ZIP.

| Phase | Actual command | Actual result |
|---|---|---|
| Pre-mutation baseline | -m pytest -q | 1599 passed in 16.62s; exit 0 |
| Pre-mutation dependencies | -m pip check | No broken requirements found; exit 0 |
| RED before any production edit | -m pytest -q tests/test_music_models.py tests/test_music_controller.py -k initial_instrument --tb=short | 40 failed, 102 deselected in 0.44s; exit 1 |
| Config GREEN after field/validation only | -m pytest -q tests/test_music_models.py -k initial_instrument | 20 passed, 73 deselected in 0.11s; exit 0 |
| Controller RED before controller edit | -m pytest -q tests/test_music_controller.py -k initial_instrument --tb=short | 16 failed, 4 passed, 29 deselected in 0.31s; exit 1 |
| Focused GREEN | -m pytest -q tests/test_music_models.py tests/test_music_controller.py | 142 passed in 0.65s; exit 0 |
| All current music tests | -m pytest -q tests/test_music_models.py tests/test_music_hand_control.py tests/test_music_pitch.py tests/test_music_controller.py tests/test_music_audio.py tests/test_music_hud.py tests/test_music_runtime.py | 551 passed in 5.02s; exit 0 |
| Full regression | -m pytest -q | 1639 passed in 12.79s; exit 0 |
| Dependencies | -m pip check | No broken requirements found; exit 0 |
| Compilation | -m compileall src tests | PASS; exit 0 |
| Import smoke | Exact command below | Agent A v0.5 imports OK; exit 0 |

Exact import command (with the process-local PYTHONPATH stated above):

    & 'C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe' -c "import musicpower; import musicpower.app; import musicpower.music; import musicpower.music.models; import musicpower.music.controller; import musicpower.music_app; print('Agent A v0.5 imports OK'); print(musicpower.__file__); print(musicpower.music.models.__file__); print(musicpower.music.controller.__file__); print(musicpower.music_app.__file__)"

Printed module paths all resolve within the isolated worktree.

### RED causes

Before production edits, failures were AttributeError for the absent initial_instrument attribute and TypeError for the absent constructor keyword.

After implementing only config, the non-Piano controller cases failed because the controller still selected Piano and its first VICTORY selected Violin. This separately demonstrates that the controller tests detect the actual missing startup behavior.

### Coverage

40 added test cases cover default Piano, every enum, invalid strings/types, frozen config, legacy positional compatibility, all five initial states/programs in TWO_HAND and ONE_HAND, repeatable bootstrap, the exact bootstrap ordering, and first ENTER/CHANGE VICTORY from every selected instrument without repeated switches on a held gesture.

Existing test bodies were left unchanged; new tests are appended. No skips/xfails or weakened checks were introduced.

## Files changed

Exactly the tracked task scope:

- src/musicpower/music/models.py
- src/musicpower/music/controller.py
- tests/test_music_models.py
- tests/test_music_controller.py
- docs/agent-reports/final-ui-v0.5-agent-a.md

Review-only artifacts, untracked:

- docs/agent-reports/final-ui-v0.5-agent-a-review.zip
- docs/agent-reports/final-ui-v0.5-agent-a-review.sha256.txt

Neither artifact is staged or committed.

## Contract and scope audit

PASS — author self-audit; independent review is the next acceptance step.

- Accepted instrument profiles/programs/canonical order are unchanged.
- The only models changes are the appended field and its explicit enum validation.
- All preexisting config defaults and other model definitions are unchanged (AST comparison against baseline).
- Only controller __init__ and bootstrap are changed; all other controller methods, including VICTORY, are unchanged (AST comparison against baseline).
- Both modified test files preserve the entire accepted test body and append new tests.
- All 84 existing tracked files outside the four modified source/test paths remain byte-for-byte unchanged in this worktree.
- Primary checkout's 98 tracked/nonignored untracked files and its status were snapshotted and verified unchanged.
- git diff --check passed.
- No dependency/pyproject change.
- No GUI, PySide6, MusicSession or gui_app.
- No CLI mutation.
- No v0.3 mutation.
- No Vision, Gesture, Audio, hand-control, pitch or HUD mutation.
- No merge to main or other-agent execution.

## Review and Git evidence

Commit message: feat: support initial Air Instrument selection.

The review ZIP includes an explicit list of modified and relevant accepted source/tests, the frozen v0.5 documents, this report, baseline..HEAD diff, git show --stat, RED/GREEN/regression output, pip check, compileall, imports, scope audit, status, ancestry and final local/remote SHA evidence.

The external manifest records SHA256 for every archive member and for the ZIP. Archive checks require valid CRC, unique safe relative names and archived hashes matching current files.

No .task, .sf2, DLLs, fonts, data, venv, cache, older ZIP or v0.3 artifacts are packaged. The branch alone is pushed without force; main is not merged or published by this task.

## Known limitations

None blocking Task A.

Tests exercise deterministic config/controller decisions and emitted MusicCommands. They are not physical-camera, real SoundFont/audio playback, clean-install, GUI or end-to-end demo acceptance. Those remain later milestone gates.
