# MusicPower v1.1 — Agent B — B1 handoff

RESULT = PASS
BASELINE = 27e576db735df75f1ad7451704e0784cb7192562; 2009 tests PASS
B1_CONTRACTS = PASS
LEGACY_AIR_COMPATIBILITY = PASS (configuration + deterministic command trace)
NEW_TESTS = 144 PASS
FULL_REGRESSION = 2153 PASS
SOURCE_INTEGRITY = PASS (release byte-identical; candidate Git contents unchanged)
READY_FOR_B2 = YES (contracts ready; B2 not started)
READY_FOR_AGENT_C_CONTRACT_HANDOFF = YES
NEXT_ACTION = User review of this frozen B1 handoff; no automatic phase transition

Scope: configuration contracts only. No profile is installed into MusicSession,
AirInstrumentController, GUI or audio execution. No B2 or Agent C was started.
The protected application/package version stays 1.0.0; profile schema version is 1.

## A. Verified baseline and isolation

- Protected release: `C:/Users/isari/Cursor/MusicPower`, branch `main`.
- Release HEAD and `v1.0^{commit}`: `27e576db735df75f1ad7451704e0784cb7192562`.
- Independently observed: 134 tracked paths, no tracked/staged/unmerged changes,
  10 existing untracked documentation files, package 1.0.0.
- Baseline regression: 2009 passed in 34.02s, exit 0, before B1 source creation.
- Isolated worktree: `C:/Users/isari/.codex/worktrees/musicpower-v1-1-b1/MusicPower`.
- New branch: `codex/musicpower-v1.1-b1`; HEAD remains the release SHA.
- Created with the app's managed worktree tool at the verified SHA, then created
  the dedicated branch after checking for collision. No existing path/branch overwritten.
- Existing venv: `C:/Users/isari/Cursor/MusicPower/.venv/Scripts/python.exe`,
  CPython 3.11.16. No dependency installation/upgrade or editable reinstall.

## B. Files and ownership

New product files only:

- `src/musicpower/config/__init__.py`: explicit public configuration API.
- `src/musicpower/config/models.py`: frozen typed models and pure legacy adapter.
- `src/musicpower/config/validation.py`: strict parsing, defaults, semantic checks,
  structural schema evaluation and separate fail-closed runtime compatibility gate.
- `src/musicpower/config/profile.schema.json`: closed Draft 2020-12 contract.
- `tests/test_profile_contracts.py`: 144 configuration and compatibility tests.

No existing tracked file has a Git content change. The additional report directory is justified
by the requested plan, baseline/integrity evidence, exact test logs, examples,
signatures and this handoff. `postflight.json` and `frozen-manifest.json` enumerate
the final evidence and bytes. No dependencies, models, SoundFont or release tags changed.

## C. Immutable models and reuse

`ProfileConfig` owns metadata, ProfileMode, schema_version, HandSettings,
AirInstrumentSettings, TempoConfig, AudioConfig, MIDI capabilities and a tuple of
GestureBinding. All new dataclasses are frozen, use slots, validate constructors,
and reject wrong enum classes and mutable nested payloads. Serialization detaches
data. Validating a model establishes configuration validity, not execution support.

Reuse existing InstrumentId, PitchMode, HandMode, HandRoles, GestureLabel,
GestureStabilizerConfig, pitch constants and INSTRUMENT_PROFILES. ProfileMode is an
explicit adapter because existing MusicMode contains DRUM_PAD, not GESTURE_PAD.
AirInstrumentSettings adapts configurable controller fields into the existing
MusicControllerConfig; no new recognition or pitch algorithm exists.

## D. Schema and normalization

The bundled schema is the structural authority: closed objects, enumerated tags,
numeric bounds, duration variants, repeat/control conditionals, metadata limits.
No jsonschema package exists in the release environment. A small local evaluator
implements only this trusted schema's keywords, without remote refs or user-supplied
schemas. It is not a general JSON Schema library. Python validation additionally
requires integer JSON representations for integer fields (`1.0` is rejected).

`validate_schema_document(document)` checks raw structure, never defaults or runtime
support. Binding uniqueness, mode/action rules and ordered coordinate bounds also
need semantic validation. Use `validate_profile`, not the structural API alone.

`normalize_profile` returns a detached document and explicitly applies documented
defaults; it is not a validation certificate. Defaults include TWO_HAND/NORMAL,
legacy Air settings/stabilization/audio/MIDI, disabled tempo (120 BPM stored),
PLAY_NOTE velocity/expression 100, FIXED expression source and disabled repeat.
An omitted initial pitch_mode follows the selected instrument's existing default.
Explicit values, including invalid ones, are never replaced, coerced or clamped.
Repeat intervals, continuous controllers and pan/reverb values are not invented.

## E. Action union and capability status

| Tag | Payload | Current execution capability |
| --- | --- | --- |
| PLAY_AIR | none | v1.0 fixed OPEN_PALM meaning only |
| STOP_ALL | none | v1.0 fixed FIST meaning only |
| NEXT_INSTRUMENT | none | v1.0 fixed VICTORY meaning only |
| TOGGLE_PITCH_MODE | none | v1.0 fixed INDEX_UP meaning only |
| PLAY_NOTE | note, instrument, duration; optional velocity/expression/source/pan/reverb/repeat | unsupported; contract only |
| SET_INSTRUMENT | one of five InstrumentId values | unsupported as configurable gesture action |
| SET_TEMPO | finite BPM in [20,300] | unsupported; contract only |
| NONE | none | unsupported as replacement for a fixed v1.0 binding |
| SET_EXPRESSION | FIXED value or HAND control | unsupported as configurable gesture action |
| SET_PAN | FIXED value or HAND control | unsupported; no current MusicCommand |
| SET_REVERB_SEND | FIXED value or HAND control | unsupported; no current MusicCommand |

PLAY_AIR and TOGGLE_PITCH_MODE are Air-only; PLAY_NOTE and SET_TEMPO are Pad-only.
Remaining tags may be designed in either mode, subject to the runtime gate.
UNKNOWN is rejected in user bindings and remains an internal safety state.
MIDI declarations express requested capabilities and cannot grant support.

`validate_runtime_profile(ProfileConfig)` accepts only representable legacy Air
profiles: all four fixed gesture assignments, the complete legacy MIDI set,
default audio settings and stabilization, tempo disabled, and initial pitch mode
matching the selected instrument's legacy default. Controller settings and
ONE_HAND/TWO_HAND, NORMAL/SWAPPED pass through the pure adapter.
Pad, custom bindings, future controls and unsupported overrides are rejected with
the field and reason. No external capability override argument is provided.
Passing this gate means v1.0 compatibility; it does not install a profile or prove
camera, hardware, audio playback or future configurable-mapper execution.

## F. PLAY_NOTE and future timing semantics (not implemented)

- note [0,127], velocity [1,127], expression [0,127], optional pan/reverb [0,127].
  Instrument uses the five existing IDs. Numeric bool, fractional integer fields,
  NaN/Infinity, range overflow and unknown fields are errors.
- MS: integer [1,60000]. BEATS: finite value in (0,64]. GATE: no value field.
- Repeat defaults disabled. Enabled repeat requires an MS/BEATS interval with
  the same bounds; disabled repeat forbids an interval. GATE notes cannot repeat.
- Future onsets use stabilized ENTER/CHANGE into the assigned gesture. A held
  gesture alone does not generate repeated onsets unless repeat is explicitly on.
- All deadlines use one monotonic clock domain (seconds), never wall-clock time.
  Observation timestamps must be converted into that domain before scheduling.
  MS deadline = onset + value/1000. BEATS deadline = onset + beats*60/BPM, with BPM
  snapshotted at onset. SET_TEMPO affects future onsets, not existing note deadlines.
- Repeat's first onset is immediate; subsequent deadlines are absolute interval
  offsets, never “sleep after work”. Each interval snapshots its active tempo.
  Late intervals are skipped rather than producing a burst of catch-up notes.
  Repeat ends on stable gesture departure, UNKNOWN release, STOP_ALL or shutdown.
- GATE holds until stable gesture departure/UNKNOWN release, STOP_ALL or shutdown.
  Stop/shutdown cancel pending repeats/deadlines. A scheduler must implement and
  test note ownership/retrigger policy before advertising PLAY_NOTE support.
- PLAY_NOTE expression is a fixed value for FIXED, or a routed-hand controller
  request for HAND; the stored expression is its proposed fallback value.
  HAND source and every PLAY_NOTE remain unsupported by the current runtime.

Future hand-position controls use explicit PLAY/EXPRESSION role, raw normalized
image X/Y axis, input_min < input_max in [0,1], and optional inversion. Intended
output is MIDI 0..127 with half-up rounding and endpoint saturation of observed
positions (configuration values themselves are never clamped). HAND requires a
control object and forbids a fixed value; FIXED requires value and forbids control.
Loss-of-hand behavior, channel/note ownership and audio routing require B2 design
and acceptance; no continuous-controller executor is claimed by B1.

## G. Legacy compatibility evidence

Default mappings: OPEN_PALM/PLAY_AIR, FIST/STOP_ALL, VICTORY/NEXT_INSTRUMENT,
INDEX_UP/TOGGLE_PITCH_MODE. Mapping references the unchanged C-major tuple 48..84;
continuous anchor 66 and bend range +/-18; programs 0,40,25,73,42 and existing
per-instrument SCALE/CONTINUOUS defaults. Initial Piano, velocity 100, CC11
expression, one-hand expression 100, Play/Expression hand roles and dwell filtering
remain the existing values. SoundFont `soundfonts/default.sf2`, channel/bank 0,
CC7 base volume 100. Synth driver/sample rate/gain continue to use native binding
defaults; B1 does not invent numeric values for them.

Tests cover all 20 hand-mode/role/instrument adapter combinations; a second test
checks omitted pitch-mode normalization for all five instruments. A deterministic
trace compares complete updates/commands of the unchanged default controller and
the adapter-configured controller, with stabilization, pitch motion, stop, cycle,
toggle, UNKNOWN release and CC11 changes. No native audio/camera is used.

## H. Validation evidence

Run from release root for baseline; run all other pytest commands from the isolated
B1 worktree. Interpreter below is the existing release venv, not system Python.

`C:/Users/isari/Cursor/MusicPower/.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider`

- Baseline exit 0: 2009 passed in 34.02s (`baseline-tests.txt`).
- Final full regression exit 0: 2153 passed in 43.22s (`full-regression.txt`).
  PYTHONDONTWRITEBYTECODE=1 was also set for the full candidate run.

`C:/Users/isari/Cursor/MusicPower/.venv/Scripts/python.exe -B -m pytest tests/test_profile_contracts.py -q -p no:cacheprovider`

- Initial RED exit 1: 125 failed because configuration package was absent.
- First implementation exit 1: 124 passed, one causal-diagnostic failure.
- Initial GREEN exit 0: 125 passed in 0.40s.
- Additional boundary RED exit 1: 140 passed, four failed (three instrument default
  modes and parser integer-limit error wrapping).
- Final focused GREEN exit 0: 144 passed in 0.42s (`tests-green-boundaries.txt`).
- `.../python.exe -B -m pip check`: exit 0, No broken requirements found.
- Candidate imports resolve to this worktree's src; installed package metadata 1.0.0.
- Independent Agent E source review: PASS, no actionable findings. Its separate
  focused run: exit 0, 144 passed in 0.43s; see `independent-review.txt`.
- Hardware tests/physical measurements: NOT_RUN. TypeScript/ESLint: not applicable
  to this Python-only change. No new linter/typechecker dependency was installed.

## I. Frozen Agent C interface and examples

See `public-signatures.txt`, `frozen-manifest.json` and these normalized examples:

- `default-air.json`: schema/profile-valid and v1.0-compatible; not auto-installed.
- `gesture-pad-contract.json`: schema/profile-valid, runtime-unsupported.
- `future-controls-contract.json`: schema/profile-valid, runtime-unsupported.

Stable boundary:

```python
parse_profile_json(text: str) -> ProfileConfig
normalize_profile(document: dict) -> dict
validate_schema_document(document: dict) -> None
validate_profile(document: dict) -> ProfileConfig
validate_runtime_profile(profile: ProfileConfig) -> ProfileConfig
profile_to_dict(profile: ProfileConfig) -> dict
default_air_profile() -> ProfileConfig
ProfileConfig.to_legacy_controller_config() -> MusicControllerConfig
```

Failures use `ProfileValidationError(ValueError)` with `.field` and `.reason`.
The in-memory ProfileConfig is immutable; persist its detached JSON representation,
never pickle/eval or arbitrary Python objects. Schema version and app version are
independent. Future schema versions fail closed; no silent migration exists.

## J. Remaining B2 work (not started)

Authorize and design GestureActionMapper, runtime-specific capability authority,
profile loading/activation and configuration-to-session integration. Then implement
Pad/note ownership, monotonic scheduler, GATE/repeat cancellation and retrigger
policy, continuous control/loss-of-hand safety, pan/reverb command and backend
support if approved. GUI editor/QSettings changes, hardware/audio acceptance and
packaging/distribution evidence belong to later authorized phases.

## K. Integrity and Git disposition

Postflight compares every protected tracked/untracked release byte and both ignored
assets with `baseline-manifest.json`: zero release drift. The managed checkout uses
the existing `core.autocrlf=true`; 28 original tracked candidate files have LF/CRLF
differences from the release filesystem. Each is exactly identical after newline
normalization, and all original tracked Git contents remain clean. This is checkout
representation, not a B1 source delta; it is enumerated explicitly in postflight.
No existing file was rewritten to hide the difference. Candidate byte hashes are
frozen separately in `candidate-tracked-manifest.json`.
Expected change set contains only the five new product files
plus this evidence directory. No tracked changes, staged/unmerged files, commits,
pushes, PRs, merge, rebase/reset, tag changes, DB mutations or cleanup are part of B1.
Keep the branch/worktree and uncommitted new files for the next explicit decision.
