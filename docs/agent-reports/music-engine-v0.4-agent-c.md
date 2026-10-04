# Agent C — Music Engine v0.4 FluidSynth Audio Backend

## Status

DONE — deterministic/fake-based Agent C code gate complete.
This is not native/audio hardware acceptance and does not authorize integration
or publication to main.

## Authority and Git boundary

- Accepted Agent B parent: `914a52c0e28d07808d58abe60aa429f512479373`.
- Parent branch: `origin/agent-b/music-v0.4-core`.
- Task branch: `agent-c/music-v0.4-fluidsynth`.
- Isolated managed worktree:
  `C:\Users\isari\.codex\worktrees\music-v04-c\MusicPower`.
- The branch was created directly from the exact accepted B commit.
- Preflight root/main existed independently at
  `a71e4059e8dd808a2d8e3d2cb193991b26c40797`; equality with B was not required.
- Frozen v0.4 design and implementation plan were read completely from B.
- No v0.3 implementation, Agent A two-hand adapter, or other branch was merged.

**Final HEAD:** the single `feat: add FluidSynth audio backend` commit containing
this report. Its full SHA and verified remote SHA are recorded after commit in
the review ZIP's `evidence/git-head.txt`, `evidence/remote-branch.txt`, and
`evidence/git-show-stat.txt`, and in the final handoff. Keeping this report in
the requested single commit means its own SHA cannot be embedded in its bytes.
In this checkout it resolves with:

```text
git rev-parse agent-c/music-v0.4-fluidsynth
```

## Exact changed files

- `src/musicpower/music/audio.py`
- `tests/test_music_audio.py`
- `pyproject.toml`
- `.gitignore`
- `docs/agent-reports/music-engine-v0.4-agent-c.md`

All Music Core, Vision Core, Gesture Engine, existing app, README, frozen docs,
and other parent files remain unchanged. There are no storage/camera/HUD/runtime
or musical decision algorithms in this delta.

## Python dependency and environment

Added exactly `pyFluidSynth==1.4.0` to runtime dependencies, following the
existing TOML list style. Existing MediaPipe, NumPy, and OpenCV dependencies
remain intact.

Installed only that Python binding into the existing developer environment:

```text
C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe -m pip install pyFluidSynth==1.4.0
```

Observed Python: 3.11.16. Observed binding distribution: pyFluidSynth 1.4.0.
The only OpenCV provider is opencv-contrib-python 4.14.0.94.
No native DLL, SoundFont, font, device driver, or forbidden audio dependency
was installed or bundled. This is a working-environment check, not a clean
environment claim.

All checks used that interpreter with process-local PYTHONPATH pointing to this
worktree's `src`; smoke evidence records module paths in this worktree.
The shared editable installation was not relocated to this branch.

## Public interfaces and frozen command contracts

`musicpower.music.audio` provides:

- `AudioBackendError(RuntimeError)`
- `AudioEngine(Protocol)`
- `FluidSynthAudioEngine`
- `execute_music_commands(engine, commands) -> None`

The protocol supplies `start`, `program_change`, `note_on`, `note_off`,
`pitch_bend`, `set_pitch_bend_range`, `expression`, `all_notes_off`, and
`close`, with the requested signatures.

The executor consumes the exact accepted
`musicpower.music.models.MusicCommand` and `MusicCommandType` objects:

| Accepted command type | AudioEngine call |
|---|---|
| PROGRAM_CHANGE | program_change(value) |
| NOTE_ON | note_on(value, velocity) |
| NOTE_OFF | note_off(value) |
| PITCH_BEND | pitch_bend(value) |
| EXPRESSION | expression(value) |
| ALL_NOTES_OFF | all_notes_off() |

Dispatch preserves input order and repeated commands. It neither deduplicates
nor invents commands. The first execution failure propagates unchanged; later
commands are not executed. Malformed command objects/types raise ValueError.

Accepted `INSTRUMENT_PROFILES` supplies the initial Piano program;
accepted `BEND_RANGE_SEMITONES` and `PITCH_BEND_CENTER` are consumed from
Music Core. No command, profile, enum, config, or controller was redefined.

## Lazy native loading and SoundFont validation

Importing the adapter performs no FluidSynth import or initialization.
The private `_load_fluidsynth_module()` uses
`importlib.import_module("fluidsynth")` only during startup.

Before native loading, start normalizes Path and checks that it exists, is a
regular file, and has a case-insensitive `.sf2` suffix. Failures identify the
path through AudioBackendError. Tests use fake placeholder bytes in pytest
temporary directories, never a real SoundFont.

ImportError, OSError, and other normal library-load exceptions become actionable
AudioBackendError explaining that both pyFluidSynth and native FluidSynth 2.x
must be available. Useful original exception causes are retained.
Production never silently falls back to fake/no audio.

## Startup lifecycle

Startup order is pinned by ordered fake calls:

1. Reject an already-started engine with RuntimeError.
2. Validate the SoundFont path.
3. Lazy-load the binding.
4. Construct `Synth()`.
5. Call `synth.start()` with the default audio driver.
6. Load via `sfload(str(path))`.
7. Validate a nonnegative integer SoundFont ID (bool/None/noninteger rejected).
8. Select Piano through `program_select(0, sfid, 0, 0)`.
9. Send `cc(0, 7, 100)`.
10. Configure pitch sensitivity 18 through MIDI RPN.
11. Center native pitch with signed value 0, corresponding to public 8192.
12. Store synth/SFID and mark started only after all steps succeed.

The binding's exposed settings/synth pointers and post-start audio_driver are
checked for null values when present. This matters because pyFluidSynth 1.4.0
start() returns FLUID_OK without checking that an audio driver was created.
The installed wrapper was inspected as source without importing it; reference:
[pyFluidSynth v1.4.0 source](https://github.com/amberwhitehead/pyfluidsynth/blob/v1.4.0/fluidsynth.py).

A startup failure attempts synth.delete() if construction returned a handle,
clears local ownership, and leaves the object unstarted. Cleanup errors do not
replace the startup error. The same object can retry a fresh startup.
Failed constructor calls cannot supply a Synth handle for deletion.

## MIDI mapping and validation

- Fixed channel 0, bank 0.
- Program changes always use the loaded SFID through program_select.
- Base volume is CC7=100 at startup.
- Live expression is CC11, never CC7.
- All Notes Off is CC123=0.
- Program/note/expression range: 0..127.
- Note-on velocity: 1..127.
- Public pitch bend: 0..16383.
- Pitch-bend range: 0..72 semitones; v0.4 default 18.
- Public values must be Integral, excluding bool; NumPy integer values match
  the accepted MusicCommand contract and are converted to native Python ints.
- Invalid values raise ValueError before any native operation.
- All command methods before successful start or after close consistently raise
  `RuntimeError("audio engine is not started")`.
- Double start raises without deleting/replacing the current synth.

## Pitch-bend conversion

Public values are absolute 14-bit MIDI. Native wrapper values are signed offsets:

| Public value | Synth.pitch_bend argument |
|---:|---:|
| 0 | -8192 |
| 8192 | 0 |
| 16383 | 8191 |

The adapter subtracts accepted PITCH_BEND_CENTER exactly once.

## RPN sensitivity order

```text
cc(0, 101, 0)
cc(0, 100, 0)
cc(0, 6, semitones)
cc(0, 38, 0)
cc(0, 101, 127)
cc(0, 100, 127)
```

Every result is checked. Both RPN-null messages are attempted even when
selection/data entry/first deselection fails. The first failure is retained.
A native failure can prevent actual deselection; the backend reports it rather
than claiming successful native state.

## Result-code and error handling

Negative native results from start, sfload, program_select, noteon, noteoff,
pitch_bend, cc, and delete are failures. sfload additionally requires a valid
integer ID. Void/None returns are compatible for operations where no result is
provided; no blanket assumption that every wrapper operation returns None is
made. Exceptions from native operations become AudioBackendError with operation
and arguments, preserving their cause.

## Close safety and original exceptions

Unstarted/previously closed objects return cleanly without native calls.
For a started object, close attempts in exact order:

1. CC123=0.
2. Signed pitch center 0.
3. synth.delete().
4. Clear synth/SFID/started ownership unconditionally.

Normal failures in one cleanup operation do not prevent the remaining attempts.
A standalone close with cleanup failures raises one AudioBackendError after
all attempts and state clearing, with errors collected in operation order.

When another exception is already active, close preserves it and attaches the
collected cleanup diagnostics as one Python 3.11 exception note. It does not
replace that runtime exception with a secondary cleanup error.
Repeated close sends no further native operations.

This is best-effort cleanup; fake evidence cannot prove hardware/native
resource release when native operations themselves fail.

## TDD and fresh-context review

Initial RED, before audio.py existed:

```text
python -m pytest -q tests/test_music_audio.py
1 expected collection error in 0.32s
ImportError: cannot import name 'audio' from musicpower.music
```

Initial implementation run: 3 failed, 176 passed in 1.51s.
The three failures were a harness mistake: a raw WindowsPath was interpreted
as pytest's regex and failed with incomplete escape U. Replacing the regex
with literal path containment preserved the intended path assertion.
Next GREEN: 179 passed in 1.34s.

Fresh-context read-only review by Agent E found one Important issue:
close could mask a primary exception during finally cleanup. There were no
other Critical, Important, or Minor findings. The reviewer changed no files.

Seven regression cases were added before the fix:

```text
RED:   7 failed, 179 deselected in 0.48s
GREEN: 7 passed, 179 deselected in 0.40s
```

They prove primary exception identity (including an in-flight KeyboardInterrupt),
all safety attempts, collected diagnostics, cleared ownership, and idempotency.
The fix was verified by the author with focused and full reruns.
This does not claim separate final coordinator acceptance.

## Test results

Before source/config mutation:
- Full accepted B baseline: **1254 passed in 10.48s**.
- pip check: PASS.

Final verification after the review fix:
- Audio focused: **186 passed in 2.30s**.
- B + audio: **414 passed in 1.64s** (228 B + 186 audio cases).
- Full suite: **1440 passed in 11.84s**.
- pip check: PASS — No broken requirements found.
- compileall src tests: PASS.
- Import smoke: PASS.

All added tests use a fake module/Synth; no actual native library, SoundFont,
or audio device is required. Native calls/arguments, negative results,
individual startup failures, RPN cleanup, value boundaries, retry, direct close
errors, exception cleanup, and command ordering/stop points are exercised.

## Lazy import smoke

Both ordinary import smoke and a fresh subprocess with a blocking import finder
successfully import:

```text
musicpower
musicpower.app
musicpower.music
musicpower.music.audio
```

The subprocess raises on any attempt to import fluidsynth and asserts that
fluidsynth is absent from sys.modules. The adapter's imports and accepted model
identities resolve from this C worktree.

## Gitignore evidence

Using git check-ignore --no-index without creating any SoundFont:

```text
soundfonts/test.sf2   -> ignored by .gitignore: soundfonts/*.sf2 (exit 0)
soundfonts/README.md  -> not ignored (exit 1)
```

No entire soundfonts-directory ignore rule was added.

## Scope and integrity audit

PASS:
- Exact B parent/ancestry and independent main existence.
- Only the five declared tracked paths.
- All 70 protected parent files retain their original raw SHA256 bytes.
- All 72 tracked/nonignored-untracked files in the main checkout retain their
  preflight bytes and status.
- MusicCommand, MusicCommandType, profiles, algorithms and package exports unchanged.
- No Vision/Gesture/app/README changes.
- Exactly one added Python dependency; one OpenCV provider.
- No v0.3 dependency/code, runtime, collector, tracker, camera, HUD or music logic.
- No downloaded SoundFont, native DLL, font, model, or real data.
- No merge/rebase/force/main mutation.
- Review artifacts remain uncommitted.

Post-commit package evidence records exact changed paths, ancestry, status,
full HEAD, remote SHA, baseline-to-head diff, stat, tests/static checks, and
module/ignore proofs. Package members are explicitly allowlisted and verified
for CRC, duplicates, safe relative paths, exclusions and SHA256 byte equality.

## Native/hardware status

- NATIVE FLUIDSYNTH: **NOT RUN**.
- SOUNDFONT: **NOT RUN**.
- AUDIO HARDWARE: **NOT RUN**.
- Audible output, latency and instrument fidelity: **NOT RUN**.

## Concerns and remaining boundary

No unresolved Agent C source or fake-based verification blocker.

Native FluidSynth 2.x, a separately supplied GM SoundFont, and target audio
hardware are still external requirements. Native/SoundFont/hardware acceptance
must occur later before whole-v0.4 acceptance. No actual audio or latency
claim is inferred from these tests.

Future Agent D owns camera/runtime orchestration and larger best-effort
shutdown. Thread-safe/concurrent adapter access is not an accepted usage
contract; frozen MusicCommand mutation is not a supported producer behavior.
No integration, Agent D, or Agent I-F was started.
