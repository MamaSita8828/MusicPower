# MusicPower Music Engine v0.4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a safe monophonic Air Instrument that uses one or two tracked hands to control pitch, expression, instruments, and note lifecycle through FluidSynth while preserving accepted Vision Core v0.1 and Gesture Engine v0.2.

**Architecture:** v0.4 is a separate musical runtime (`musicpower.music_app`). A new two-hand tracker provides up to two validated `HandFrame` values; a pure Music Core routes hand roles, maps palm position to pitch/expression, and emits deterministic MIDI-like commands; a lazy FluidSynth adapter executes those commands. The accepted one-hand `musicpower.app` and deterministic v0.2 gesture contracts remain unchanged.

**Tech Stack:** Python `>=3.11,<3.12`, existing MediaPipe/OpenCV/NumPy/pytest stack, `pyFluidSynth==1.4.0`, native FluidSynth 2.x as an external Windows runtime, `Pillow>=11,<13` for Russian HUD text.

**Spec:** `docs/2026-10-04-musicpower-music-engine-v0.4-design.md`

**Stable product baseline before v0.4 docs:** `77105c1ebdeb4f239f31c6ff8327c7d30e2addfd`

## Global Constraints

- v0.1 Vision Core and v0.2 Gesture Engine remain the accepted functional foundation.
- v0.3 Gesture ML code remains on its separate integration branch; v0.4 must not merge or depend on it.
- Existing `python -m musicpower.app` behavior remains unchanged.
- New runtime is `python -m musicpower.music_app`.
- Only `MusicMode.AIR_INSTRUMENT` is implemented; `DRUM_PAD` and `LOOPER` are future enum values only.
- Default hand mode is `TWO_HAND`; `ONE_HAND` is explicit, never an automatic fallback.
- Default roles are `NORMAL`: Left = Expression, Right = Play; `SWAPPED` reverses them.
- Play Hand alone is gesture-recognized with frozen v0.2 rules/stabilizer.
- Global palm Y uses raw landmark indices `(0,5,9,13,17)`, never `HandFeatures.palm_center`.
- Vertical control zone is `[0.15, 0.85]`; top maps to musical position `1.0`, bottom to `0.0`.
- Position smoothing time constant is `0.12 s`; equal timestamps advance by zero; decreasing timestamps are invalid.
- Pitch range is MIDI `48..84` (`C3..C6`).
- SCALE is C Major only in v0.4.
- SCALE hysteresis is `0.15` of one scale-note cell.
- CONTINUOUS uses anchor MIDI `66` (`F#4`) and pitch range `±18` semitones.
- Pitch bend uses 14-bit MIDI `0..16383`, center `8192`.
- Air Instrument is monophonic: at most one active note.
- TWO_HAND Expression uses CC11 `0..127`; ONE_HAND fixed expression is `100`.
- Expression-hand missing hold is `0.18 s`; fade-to-zero duration is `0.35 s`.
- Instrument cycle is Piano(0/SCALE) → Violin(40/CONTINUOUS) → Acoustic Guitar Steel(25/SCALE) → Flute(73/CONTINUOUS) → Cello(42/CONTINUOUS) → Piano.
- Gesture mapping is frozen: OPEN_PALM=play, FIST=stop, VICTORY=next instrument, INDEX_UP=toggle SCALE/CONTINUOUS.
- VICTORY/INDEX_UP stop current sound, reset pitch, make their change, and require a new OPEN_PALM before sound resumes.
- Any shutdown/error path performs best-effort Note Off + CC123 All Notes Off + pitch center.
- SoundFont default is external `soundfonts/default.sf2`; `.sf2` files are never committed or included in review packages.
- No polyphony, chords, drum pad, looper, DAW/VST, audio recording, v0.3 ML training, personalization, or EWC.
- No unmeasured latency or instrument-fidelity claims.

## Review Focus

1. **Role identity instability:** ambiguous/temporarily missing handedness must not swap Play and Expression hands; safe continuity or unassigned is preferable to guessing.
2. **Stuck-note paths:** exception, mode switch, instrument switch, EXIT, and shutdown must all leave controller state silent and backend pitch centered.
3. **Time anomalies:** equal timestamps are valid and produce zero smoothing/fade progress; decreasing timestamps must fail before controller state mutation.
4. **Boundary chatter:** SCALE note hysteresis must behave correctly in both directions, including large jumps across multiple cells.
5. **Native audio absence:** importing and unit-testing MusicPower must remain possible without FluidSynth DLL/SoundFont; production audio failure must be clear and must occur before camera start where practical.

---

# 0. Documentation Freeze and v0.4 Baseline

**Agent:** Agent I / documentation owner.

**Files:**
- Add: `docs/2026-10-04-musicpower-music-engine-v0.4-design.md`
- Add: `docs/2026-10-04-musicpower-music-engine-v0.4-implementation.md`
- Modify: `docs/2026-10-02-musicpower-roadmap-v1.0.md`

- [ ] Verify local `main` and `origin/main` both equal `77105c1ebdeb4f239f31c6ff8327c7d30e2addfd`.
- [ ] Verify no v0.3 implementation commit is present on main.
- [ ] Update roadmap status to:
  ```text
  v0.1 Vision Core       ACCEPTED
  v0.2 Gesture Engine    ACCEPTED
  v0.3 Gesture ML        CODE COMPLETE / VALIDATION DEFERRED
  v0.4 Music Engine      CURRENT
  v0.5 Final UI / Demo   PLANNED
  v1.0 Coursework Release TARGET
  ```
- [ ] Commit only the two v0.4 docs + roadmap with `docs: define Music Engine v0.4`.
- [ ] Run current full suite, `pip check`, `compileall`, and import smoke.
- [ ] Push `main`.
- [ ] Record result as `V0_4_BASELINE_SHA`.

Agent A and Agent B branch independently from `V0_4_BASELINE_SHA` and may run in parallel.
Agent C starts only after Agent B is independently ACCEPTED and branches from accepted Agent B HEAD.

---

# File / Agent Ownership

## Agent A — Two-hand Vision Adapter

Creates:
- `src/musicpower/vision/two_hand_tracker.py`
- `tests/test_two_hand_tracker.py`
- `docs/agent-reports/music-engine-v0.4-agent-a.md`

Does not modify accepted `tracker.py`, `models.py`, or app runtime.

## Agent B — Pure Music Core

Creates:
- `src/musicpower/music/__init__.py`
- `src/musicpower/music/models.py`
- `src/musicpower/music/hand_control.py`
- `src/musicpower/music/pitch.py`
- `src/musicpower/music/controller.py`
- `tests/test_music_models.py`
- `tests/test_music_hand_control.py`
- `tests/test_music_pitch.py`
- `tests/test_music_controller.py`
- `docs/agent-reports/music-engine-v0.4-agent-b.md`

No MediaPipe, OpenCV, FluidSynth, or filesystem dependency.

## Agent C — FluidSynth Audio Backend

Branches from accepted Agent B HEAD, only after independent acceptance of B.

Consumes `MusicCommand` and `MusicCommandType` from Agent B's
`src/musicpower/music/models.py`. Agent C must not redefine or duplicate them.

Creates:
- `src/musicpower/music/audio.py`
- `tests/test_music_audio.py`
- `docs/agent-reports/music-engine-v0.4-agent-c.md`

Modifies:
- `pyproject.toml`
- `.gitignore`

Adds `pyFluidSynth==1.4.0`.

Does not import native FluidSynth at module import time.

## Agent I-F — Foundation Integration

Starts from accepted Agent C HEAD, which already contains accepted Agent B,
then merges accepted Agent A into:
- `agent-i/music-v0.4-foundation`

No separate Agent B merge is needed because B is an ancestor of C.

Resolves only package/export or mechanical conflicts. Runs integrated unit/regression tests.

## Agent D — Music Runtime + Russian HUD

Branches from accepted Agent I-F foundation.

Creates:
- `src/musicpower/music/hud.py`
- `src/musicpower/music_app.py`
- `tests/test_music_hud.py`
- `tests/test_music_runtime.py`
- `docs/agent-reports/music-engine-v0.4-agent-d.md`

Modifies:
- `src/musicpower/music/__init__.py`
- `pyproject.toml` only to add `Pillow>=11,<13`
- `README.md` only if required for runtime docs at task boundary; final README remains Agent I responsibility.

## Agent I — Final Integration / Clean Verification

Branches from accepted D, updates README, performs full/clean verification, builds final review package, leaves native audio/manual hardware NOT RUN until user test.

---

# Task A: Two-Hand Vision Adapter

**Branch:** `agent-a/music-v0.4-two-hand-vision` from `V0_4_BASELINE_SHA`

**Interfaces:**
- Consumes accepted `HandFrame`, `normalize_landmarks`.
- Produces:
  ```python
  class TwoHandTracker:
      def __init__(self, model_path: str | PathLike[str]) -> None: ...
      def process_bgr(self, frame_bgr: np.ndarray, timestamp_s: float) -> tuple[HandFrame, ...]: ...
      def close(self) -> None: ...
  ```

## A1. Contract

`TwoHandTracker` follows accepted `HandTracker` conventions but sets:

```text
num_hands = 2
```

and returns zero, one, or two validated `HandFrame` values in MediaPipe result order.

Do not assign Music roles in the tracker.

## A2. Timestamp behavior

Use the same MediaPipe millisecond monotonicization as accepted `HandTracker`:

- public `HandFrame.timestamp_s` remains original observation time;
- equal input timestamps are permitted;
- MediaPipe internal milliseconds are made strictly increasing;
- non-finite/negative timestamp rejected.

## A3. Per-hand conversion

For each returned MediaPipe hand:
- convert exactly 21 `(x,y,z)` landmarks to float32;
- call accepted `normalize_landmarks`;
- use handedness category at the same result index when available;
- preserve handedness as `str | None`;
- wrist position = raw landmark 0 copy.

If result has no hands: return `()`.

If a detected hand cannot produce a valid accepted `HandFrame`, propagate the accepted validation error rather than returning a malformed partial contract.

## A4. Lifecycle

- lazy resource ownership: constructor creates landmarker, not camera;
- `close()` idempotent;
- process after close raises;
- context manager mirrors accepted `HandTracker`;
- no side effects on import.

## A5. TDD

Write RED tests for:
- `num_hands=2`;
- zero/one/two results;
- independent handedness preservation;
- result-order preservation;
- raw/normalized/wrist values;
- equal public timestamps accepted while internal ms advances;
- invalid BGR/timestamp;
- no more than two frames;
- close/context manager/idempotency;
- no import camera side effect.

Use MediaPipe fakes; no `.task` or webcam.

## A6. Verification

Run:
- `tests/test_two_hand_tracker.py`;
- accepted `tests/test_tracker.py`;
- full suite;
- `pip check`;
- `compileall`;
- import smoke.

Commit:
`feat: add two-hand vision adapter`

Then report/review package. Do not modify main.

---

# Task B: Pure Music Core

**Branch:** `agent-b/music-v0.4-core` from `V0_4_BASELINE_SHA`

**Files:** as ownership map.

**Interfaces:**
- Consumes accepted `HandFrame`, `GestureUpdate`, `GestureLabel`, `GestureEventType`.
- Produces all music enums/contracts, role router, palm/smoothing/pitch helpers, `AirInstrumentController`.

## B1. Public enums

```python
class MusicMode(str, Enum):
    AIR_INSTRUMENT = "AIR_INSTRUMENT"
    DRUM_PAD = "DRUM_PAD"
    LOOPER = "LOOPER"

class HandMode(str, Enum):
    TWO_HAND = "TWO_HAND"
    ONE_HAND = "ONE_HAND"

class HandRoles(str, Enum):
    NORMAL = "NORMAL"
    SWAPPED = "SWAPPED"

class PitchMode(str, Enum):
    SCALE = "SCALE"
    CONTINUOUS = "CONTINUOUS"

class InstrumentId(str, Enum):
    PIANO = "PIANO"
    VIOLIN = "VIOLIN"
    ACOUSTIC_GUITAR = "ACOUSTIC_GUITAR"
    FLUTE = "FLUTE"
    CELLO = "CELLO"
```

Only `AIR_INSTRUMENT` may be instantiated by the controller in v0.4.

## B2. Instrument profiles

```python
@dataclass(frozen=True)
class InstrumentProfile:
    id: InstrumentId
    display_name_ru: str
    midi_program: int
    default_pitch_mode: PitchMode
```

Exact ordered tuple:
1. Piano / `ФОРТЕПИАНО` / program 0 / SCALE
2. Violin / `СКРИПКА` / 40 / CONTINUOUS
3. Acoustic Guitar Steel / `АКУСТИЧЕСКАЯ ГИТАРА` / 25 / SCALE
4. Flute / `ФЛЕЙТА` / 73 / CONTINUOUS
5. Cello / `ВИОЛОНЧЕЛЬ` / 42 / CONTINUOUS

## B3. Routed hand contract

```python
@dataclass(frozen=True)
class RoutedHands:
    play: HandFrame | None
    expression: HandFrame | None
```

## B4. HandRoleRouter

```python
class HandRoleRouter:
    def __init__(self, max_continuity_distance: float = 0.25): ...
    def route(
        self,
        hands: Sequence[HandFrame],
        hand_mode: HandMode,
        hand_roles: HandRoles,
    ) -> RoutedHands: ...
    def reset(self) -> None: ...
```

Routing:
- expected Play handedness: Right in NORMAL, Left in SWAPPED;
- expected Expression handedness: opposite;
- exact unique handedness match wins;
- remaining ambiguous hand may fill an unresolved role only by continuity to that role's previous wrist XY and only within distance `<=0.25`;
- one current hand cannot fill both roles;
- equal-distance ambiguity is left unassigned rather than guessed;
- missing roles remain `None`;
- TWO_HAND never automatically becomes ONE_HAND;
- ONE_HAND returns Expression=`None` and only resolves configured Play role.

Router preserves previous role positions only when a role is confidently assigned.

## B5. Global palm and vertical mapping

```python
PALM_POINTS = (0,5,9,13,17)

def global_palm_y(hand: HandFrame) -> float: ...
def vertical_position(palm_y: float, top: float = 0.15, bottom: float = 0.85) -> float: ...
```

`global_palm_y` = arithmetic mean raw Y for exact five points.

`vertical_position`:
```text
clamp((0.85 - palm_y) / 0.70, 0, 1)
```

## B6. Time smoother

```python
class TimeSmoother:
    def __init__(self, tau_s: float = 0.12): ...
    def update(self, target: float, timestamp_s: float) -> float: ...
    def reset(self) -> None: ...
```

- first observation initializes directly to target;
- equal timestamp returns unchanged value;
- decreasing/non-finite timestamp raises before mutation;
- exponential formula from spec.

## B7. Scale

Freeze C-major notes from MIDI 48 through 84 inclusive:

```python
C_MAJOR_NOTES = (
    48,50,52,53,55,57,59,
    60,62,64,65,67,69,71,
    72,74,76,77,79,81,83,
    84,
)
```

Provide pure helpers for:
- nominal note from normalized position;
- note with hysteresis relative to current note;
- MIDI note display name.

Hysteresis margin:
```text
0.15 / (len(C_MAJOR_NOTES)-1)
```

A large position jump may skip multiple notes; do not force single-step movement.

## B8. Continuous pitch

Constants:

```text
LOW_NOTE = 48
HIGH_NOTE = 84
ANCHOR_NOTE = 66
BEND_RANGE_SEMITONES = 18
PITCH_BEND_CENTER = 8192
```

Pure helpers:
```python
def continuous_target_pitch(position: float) -> float: ...
def pitch_bend_value(position: float) -> int: ...
def display_pitch(position: float) -> tuple[str, float]: ...
```

Exact endpoints:
- position 0 → target 48 → bend 0;
- position 0.5 → target 66 → bend 8192;
- position 1 → target 84 → bend 16383.

Use asymmetric MIDI positive/negative integer spans so endpoints and center are exact.

## B9. Commands

```python
class MusicCommandType(str, Enum):
    PROGRAM_CHANGE = "PROGRAM_CHANGE"
    NOTE_ON = "NOTE_ON"
    NOTE_OFF = "NOTE_OFF"
    PITCH_BEND = "PITCH_BEND"
    EXPRESSION = "EXPRESSION"
    ALL_NOTES_OFF = "ALL_NOTES_OFF"

@dataclass(frozen=True)
class MusicCommand:
    type: MusicCommandType
    value: int | None = None
    velocity: int | None = None
```

Validation by type:
- program 0..127;
- note 0..127;
- velocity 1..127 for NOTE_ON;
- bend 0..16383;
- expression 0..127;
- ALL_NOTES_OFF has no numeric payload.

## B10. Music state

```python
@dataclass(frozen=True)
class MusicState:
    hand_mode: HandMode
    hand_roles: HandRoles
    instrument: InstrumentId
    pitch_mode: PitchMode
    is_playing: bool
    active_note: int | None
    display_note: str | None
    cents_offset: float | None
    expression_value: int
    play_hand_detected: bool
    expression_hand_detected: bool
```

## B11. Controller config

```python
@dataclass(frozen=True)
class MusicControllerConfig:
    hand_mode: HandMode = HandMode.TWO_HAND
    hand_roles: HandRoles = HandRoles.NORMAL
    smoothing_tau_s: float = 0.12
    vertical_top: float = 0.15
    vertical_bottom: float = 0.85
    scale_hysteresis_fraction: float = 0.15
    expression_hold_s: float = 0.18
    expression_fade_s: float = 0.35
    one_hand_expression: int = 100
    note_velocity: int = 100
```

Validate all values.

## B12. Controller API

```python
@dataclass(frozen=True)
class MusicControllerUpdate:
    state: MusicState
    commands: tuple[MusicCommand, ...]

class AirInstrumentController:
    def __init__(self, config: MusicControllerConfig = MusicControllerConfig()): ...
    def bootstrap(self) -> MusicControllerUpdate: ...
    def update(
        self,
        *,
        timestamp_s: float,
        hands: RoutedHands,
        gesture: GestureUpdate,
    ) -> MusicControllerUpdate: ...
    def shutdown(self) -> MusicControllerUpdate: ...
```

`bootstrap()` returns the initial Piano program, centered pitch bend, and initial expression (`0` in TWO_HAND, `100` in ONE_HAND).

## B13. Timestamp transaction rule

Controller update timestamp must be finite and non-decreasing.

A decreasing timestamp raises before **any** state/smoother/expression mutation.

Equal timestamp is valid and advances neither smoothing nor loss/fade time.

## B14. Gesture command semantics

React only to stable event/state, never raw label for switching:

- event current OPEN_PALM → start sound if silent;
- FIST → stop;
- VICTORY → stop/reset, cycle instrument, set its default PitchMode, remain silent;
- INDEX_UP → stop/reset, toggle PitchMode, remain silent;
- GestureEventType.EXIT → stop/reset.

Repeated stable VICTORY/INDEX_UP frames with no new event do not repeat switching.

## B15. SCALE lifecycle

While stable OPEN_PALM and Play Hand present:
- compute smoothed play position;
- choose C-major note with hysteresis;
- if silent after OPEN_PALM event: NOTE_ON selected note;
- if playing and selected note changes: NOTE_OFF old then NOTE_ON new;
- never more than one active note.

## B16. CONTINUOUS lifecycle

On OPEN_PALM:
- compute bend;
- emit PITCH_BEND then NOTE_ON 66.

While playing:
- update bend only when integer bend value changes;
- no repeated Note On.

On stop/switch/shutdown:
- NOTE_OFF 66 if active;
- pitch center.

## B17. Expression

TWO_HAND:
- detected Expression Hand → update smoother, map `round(position*127)`, emit only on integer change;
- first valid expression observation initializes to target;
- missing `<=0.18 s` from last-seen → hold;
- after `0.18 s`, linear fade from last-seen expression toward 0 across `0.35 s`;
- after fade → 0;
- return resumes normal smoothing;
- no hand-role reassignment inside controller.

ONE_HAND:
- expression always 100;
- no loss/fade behavior.

## B18. Shutdown

`shutdown()` is idempotent.

First call emits, in order where applicable:
1. NOTE_OFF active note;
2. ALL_NOTES_OFF;
3. PITCH_BEND center.

State becomes silent/active_note None.

Repeated shutdown emits no duplicate NOTE_ON and may either emit only fail-safe ALL_NOTES_OFF/PITCH_BEND or return no commands; choose one deterministic behavior and pin it. Preferred: first shutdown emits safety commands, later calls return empty commands.

## B19. TDD

Write RED tests for:
- all exact enums/profiles/config defaults;
- role routing NORMAL/SWAPPED/TWO/ONE;
- ambiguous continuity/no guessing;
- palm mapping/clamp;
- smoother equality/decreasing transactional behavior;
- exact scale list/endpoints/hysteresis both directions/large jumps;
- continuous bend endpoints/center/display;
- command validation;
- controller bootstrap;
- OPEN/FIST/VICTORY/INDEX/EXIT;
- no repeated event switches;
- monophony;
- expression hold/fade/return;
- one-hand fixed expression;
- shutdown/idempotency;
- error-before-mutation timestamp contract.

No camera/MediaPipe inference/audio/native dependency.

## B20. Verification

Run focused music-core tests, then accepted v0.1/v0.2 regression, full suite, pip check, compileall, imports.

Commit:
`feat: add Air Instrument music core`

Then report/review package.

---

# Task C: FluidSynth Audio Backend

**Branch:** `agent-c/music-v0.4-fluidsynth` from accepted Agent B HEAD, only after B is independently ACCEPTED

**Files:**
- Create: `src/musicpower/music/audio.py`
- Create: `tests/test_music_audio.py`
- Modify: `pyproject.toml`
- Modify: `.gitignore`
- Create report.

**Interfaces:**
- Consumes accepted `MusicCommand` and `MusicCommandType` from Agent B's `src/musicpower/music/models.py`; do not redefine or duplicate these contracts.
- Produces `AudioEngine`, `FluidSynthAudioEngine`, `AudioBackendError`, and `execute_music_commands`.

## C1. Dependency

Add exact Python binding:

```text
pyFluidSynth==1.4.0
```

Do not add PyAudio.

Native FluidSynth is external and not bundled.

Add `.gitignore`:

```text
soundfonts/*.sf2
```

## C2. Lazy native import

`musicpower.music.audio` must import successfully even if native FluidSynth DLL is unavailable.

Do **not**:

```python
import fluidsynth
```

at module top level.

Load it inside backend startup via a small private loader.

Native import/init errors become `AudioBackendError` with actionable text.

## C3. Protocol

```python
class AudioEngine(Protocol):
    def start(self, soundfont_path: Path) -> None: ...
    def program_change(self, program: int) -> None: ...
    def note_on(self, note: int, velocity: int) -> None: ...
    def note_off(self, note: int) -> None: ...
    def pitch_bend(self, value: int) -> None: ...
    def set_pitch_bend_range(self, semitones: int) -> None: ...
    def expression(self, value: int) -> None: ...
    def all_notes_off(self) -> None: ...
    def close(self) -> None: ...
```

## C4. FluidSynth startup

`FluidSynthAudioEngine` defaults:
- channel 0;
- base CC7 volume 100;
- bend sensitivity 18;
- center 8192.

`start(path)`:
1. validate regular `.sf2`;
2. lazy import `fluidsynth`;
3. create `fluidsynth.Synth()`;
4. start default audio driver;
5. load SF2 with `sfload`;
6. select initial Piano program via `program_select(channel,sfid,0,0)`;
7. send base CC7=100;
8. set pitch sensitivity to 18;
9. center bend;
10. mark started.

On any failure, best-effort delete synth and raise `AudioBackendError`.

## C5. Pitch bend sensitivity via MIDI RPN

Do not depend on a pyFluidSynth high-level method that may not exist.

Use standard CC sequence through `Synth.cc()`:

```text
CC101 (RPN MSB) = 0
CC100 (RPN LSB) = 0
CC6   (Data Entry MSB) = semitones
CC38  (Data Entry LSB) = 0
CC101 = 127
CC100 = 127
```

For v0.4 semitones = 18.

Tests pin exact sequence.

## C6. Adapter values

Public AudioEngine pitch bend accepts `0..16383`.

pyFluidSynth `Synth.pitch_bend()` accepts signed offset around center.

Adapter calls:

```text
signed = value - 8192
```

then `Synth.pitch_bend(channel, signed)`.

Expression calls:

```text
Synth.cc(channel, 11, value)
```

All Notes Off:

```text
Synth.cc(channel, 123, 0)
```

Base volume:

```text
Synth.cc(channel, 7, 100)
```

Program change uses loaded SoundFont explicitly:

```text
Synth.program_select(channel, sfid, 0, program)
```

## C7. Validation

Validate public values before native calls:
- program/note 0..127;
- velocity 1..127;
- bend 0..16383;
- sensitivity 0..72, v0.4 uses 18;
- expression 0..127.

Calling command methods before `start()` raises.

`start()` twice raises or is idempotent; choose one contract. Preferred: second start raises `RuntimeError`/`AudioBackendError` to avoid accidentally replacing active synth.

## C8. Close

`close()` idempotent.

If started:
1. best-effort CC123;
2. best-effort pitch center;
3. delete synth;
4. clear internal handles.

Do not mask an original runtime exception with cleanup failure; backend cleanup failures may be collected/reported separately but close should make best effort.

## C9. Command executor

```python
def execute_music_commands(
    engine: AudioEngine,
    commands: Sequence[MusicCommand],
) -> None:
    ...
```

Dispatch exact command order.

Unknown command type is impossible with enum but reject malformed values.

## C10. TDD

Use fake `fluidsynth` module/Synth:
- module import works with no native DLL;
- missing sf2 rejected before import;
- native import failure clear;
- Synth/start/sfload/program setup order;
- sfload failure cleanup;
- exact RPN bend-range CC sequence;
- pitch center conversion;
- note/program/CC dispatch;
- validation;
- command order;
- all-notes-off;
- close safety/idempotency;
- no SoundFont committed.

No actual audio device required.

## C11. Verification

Run `test_music_audio`, full accepted regression, full suite, pip check, compileall, import with native FluidSynth deliberately unavailable.

Commit:
`feat: add FluidSynth audio backend`

Then report/review package.

---

# Task I-F: Foundation Integration A+C

**Branch:** `agent-i/music-v0.4-foundation`

Start from accepted Agent C HEAD, which already contains accepted Agent B.
Merge only accepted Agent A with `--no-ff`; no separate B merge is needed.

Expected ancestry:

```text
V0_4_BASELINE_SHA
├── Agent A ────────────────────┐
└── Agent B                     │
      └── Agent C               │
            ↓                  ↓
          Agent I-F ← merge accepted A
```

Expected overlaps:
- none in product algorithms;
- package directory coexistence only.

## I-F1. Verify branch SHAs/ancestry/scope

Agent A and Agent B branch independently from `V0_4_BASELINE_SHA`.
Verify accepted Agent B is an ancestor of accepted Agent C, and C branches
from the exact accepted B HEAD. Foundation starts from accepted C and merges
accepted A; B is included through C's lineage, not a second merge.

Unexpected overlapping product path is a blocker.

## I-F2. Integrated tests

Run:
- two-hand tracker;
- all music-core tests;
- audio backend tests;
- accepted v0.1/v0.2 regression;
- full suite;
- pip check;
- compileall;
- imports with no native FluidSynth requirement.

## I-F3. Foundation report

Create:
`docs/agent-reports/music-engine-v0.4-agent-i-foundation.md`

Record exact merged SHAs, conflicts, test counts, dependency state.

Push foundation branch.

Agent D starts only after independent review of this foundation.

---

# Task D: Music Runtime + Russian HUD

**Branch:** `agent-d/music-v0.4-runtime` from accepted Agent I-F foundation

**Files:**
- Create: `src/musicpower/music/hud.py`
- Create: `src/musicpower/music_app.py`
- Create: `tests/test_music_hud.py`
- Create: `tests/test_music_runtime.py`
- Modify: `src/musicpower/music/__init__.py`
- Modify: `pyproject.toml` to add `Pillow>=11,<13`
- Create report.

No modification to accepted `musicpower.app`, `vision/tracker.py`, Gesture Engine, or Music Core algorithms.

## D1. CLI

```text
python -m musicpower.music_app
  --model models/hand_landmarker.task
  --soundfont soundfonts/default.sf2
  --camera 0
  --hand-mode {two,one}
  --hand-roles {normal,swapped}
```

Defaults:
- camera 0;
- hand-mode `two`;
- hand-roles `normal`.

## D2. Startup preflight/order

Before camera start:
1. validate `.task` file;
2. validate `.sf2` file;
3. load Russian HUD fonts;
4. instantiate/start FluidSynth backend and load SoundFont;
5. instantiate `TwoHandTracker`.

Then create/start `LatestFrameCamera`.

Any failure before camera construction must leave camera unopened.

If failure after audio start, close audio before returning.

## D3. Windows fonts / Pillow

Add direct:

```text
Pillow>=11,<13
```

Use Windows system fonts, no bundled font file:
- `%WINDIR%\Fonts\segoeui.ttf`
- fallback Arial/Calibri;
- bold variants when available.

Fail before camera if no Cyrillic-capable font loads.

Load font objects once per runtime session.

## D4. Per-frame pipeline

For every **new** `CameraFrame.sequence`:
1. `TwoHandTracker.process_bgr`;
2. `HandRoleRouter.route`;
3. Play Hand:
   - if absent: reset Play `MotionEstimator`, use `unknown_prediction`;
   - if present: `MotionEstimator.update` → `extract_features` → frozen `recognize_gesture`;
4. update one persistent `GestureStabilizer`;
5. pass routed hands + gesture update + frame timestamp to `AirInstrumentController.update`;
6. execute returned commands in order;
7. render music HUD;
8. `cv2.imshow`.

No-new-frame polling:
- no tracker;
- no controller update;
- no gesture update;
- no fabricated fade/time advancement.

Expression fade therefore advances only on real camera observations.

## D5. Role router lifetime

One `HandRoleRouter` per music runtime session.

Do not reset it on brief missing hands.

Reset only on runtime construction/shutdown.

## D6. Music Controller lifetime

One `AirInstrumentController` per session.

Call `bootstrap()` once after audio is ready and execute commands before frame loop.

## D7. Error cleanup

Any exception after audio start:
- obtain controller `shutdown()` commands if controller exists;
- best-effort execute them;
- `audio.close()`;
- close tracker/camera through deterministic cleanup;
- destroy windows.

Normal Q/q/Esc uses same musical cleanup before exit.

No stuck note may remain.

## D8. HUD

`render_music_frame(...) -> np.ndarray` is stateless.

It may draw:
- both hand skeletons with distinct Play/Expression visual markers;
- Russian lower information panel via Pillow.

Required Russian text:
- `Режим рук: ДВЕ РУКИ / ОДНА РУКА`
- `Инструмент: ...`
- `Режим высоты: ГАММА / ПЛАВНЫЙ`
- `Нота: ...`
- `Громкость: N%`
- `PLAY HAND: обнаружена / не обнаружена`
- `EXPRESSION HAND: обнаружена / не обнаружена` (or `не используется` in ONE_HAND)
- `Состояние: ИГРАЕТ / ТИШИНА`
- `Q / Esc — выйти`

Input frame is not mutated.

## D9. Display note

SCALE:
```text
Нота: E4
```

CONTINUOUS:
```text
Нота: G4 + 32 cents
```

Use controller state; HUD must not recalculate musical pitch.

## D10. TDD

Camera/audio-free runtime tests:
- parser defaults and swapped/one modes;
- startup missing model/sf2/font/audio fails before camera;
- audio start once;
- tracker/camera lifecycle;
- one pipeline processing per new sequence;
- replay ignored;
- equal timestamp/new sequence processed;
- TWO_HAND routing;
- ONE_HAND routing/fixed expression;
- only Play Hand recognizer path;
- Expression hand never gesture-recognized;
- controller commands executed exactly in order;
- Q/Esc safety cleanup;
- processing exception safety cleanup;
- audio command failure safety cleanup;
- CR-003 camera close unchanged;
- old `musicpower.app` untouched/importable.

HUD tests:
- Cyrillic copy;
- two/one states;
- scale/continuous display;
- five instrument names;
- hand detection statuses;
- playing/silent;
- source frame not mutated;
- font resources loaded once.

## D11. Verification

Run:
- all A/B/C foundation tests;
- D runtime/HUD tests;
- accepted v0.1/v0.2 regression;
- full suite;
- pip check;
- compileall;
- imports.

Commit:
`feat: add Air Instrument runtime`

Then report/review package.

---

# Task I: Final v0.4 Integration / Clean Verification

**Branch:** `agent-i/music-v0.4-integration` from accepted Agent D HEAD

No algorithm merge is expected because D already descends from accepted foundation.

## I1. README

Document:
- v0.4 status `implemented / under hardware acceptance`;
- separate `musicpower.music_app`;
- TWO_HAND default / ONE_HAND / SWAPPED;
- gesture mappings;
- C3–C6 / C Major / SCALE / CONTINUOUS;
- five instruments;
- external `soundfonts/default.sf2`;
- `pyFluidSynth` Python binding + required native FluidSynth 2.x;
- no auto-download;
- Q/Esc stuck-note-safe shutdown;
- v0.3 ML validation is deferred and not required;
- Drum Pad/Looper future only.

No measured latency/fidelity claims.

## I2. Current environment

Run:
- all v0.4 tests;
- accepted v0.1/v0.2 regression;
- full suite;
- pip check;
- compileall;
- imports.

Native FluidSynth may be absent; unit tests/imports must still work because backend import is lazy.

## I3. Clean environment

Create new Python 3.11.16 venv and `pip install -e ".[dev]"`.

Record:
- Python;
- MediaPipe;
- OpenCV provider/cv2;
- NumPy;
- pyFluidSynth;
- Pillow;
- pytest.

Exactly one OpenCV provider.

Run full tests, pip check, compileall, imports.

## I4. Pure functional smokes

Without native audio:
- two-hand tracker fake smoke;
- router NORMAL/SWAPPED;
- controller SCALE/CONTINUOUS command sequences;
- expression hold/fade;
- fake audio command executor;
- runtime fake end-to-end;
- HUD rendering with Windows font in target environment.

## I5. Native status

Report separately:

```text
NATIVE FLUIDSYNTH:
NOT RUN / PASS / FAIL

SOUNDFONT:
NOT RUN / PASS / FAIL
```

Do not block code gate merely because native audio hardware is deferred, but v0.4 cannot be ACCEPTED until both pass on the user's Windows machine.

## I6. Whole-stack contract audit

Audit at minimum:
- v0.3 code not merged;
- accepted `musicpower.app` unchanged;
- TwoHandTracker separate;
- num_hands=2;
- roles NORMAL/SWAPPED/ONE/TWO exact;
- continuity does not guess ambiguous hands;
- palm points exact;
- 15–85 mapping;
- 0.12 smoothing;
- non-decreasing time;
- C-major notes exact;
- hysteresis exact;
- continuous anchor/bend exact;
- gesture mapping exact;
- five instruments/programs/default modes exact;
- expression hold/fade exact;
- one-hand expression=100;
- monophony/stuck-note invariant;
- FluidSynth lazy import;
- RPN sensitivity 18;
- external SF2 ignored;
- Russian HUD;
- no Drum Pad/Looper implementation.

## I7. Final review package

Include all v0.4 source/tests/docs/reports and relevant accepted v0.1/v0.2 contracts.

Exclude:
- `.sf2`;
- native DLLs;
- font files;
- v0.3 participant data/model artifacts;
- `.task`;
- venv/cache;
- previous ZIPs.

Generate final diff and SHA manifest; leave untracked.

## I8. Final code-gate status

Required response says:

```text
MUSIC ENGINE CODE:
PASS / BLOCKED

NATIVE FLUIDSYNTH:
NOT RUN

SOUNDFONT:
NOT RUN

MUSIC HARDWARE:
NOT RUN
```

until user performs real audio acceptance.

Do not merge main before independent final code review and manual audio acceptance.

---

# Dependency / Review Flow

```text
v0.4 docs freeze
       ↓
 ┌───────────────┐
 ↓               ↓
 A               B
two-hand       music core
 ↓               ↓
independent    independent B review
A review         ↓
 │               C
 │             audio backend
 │               ↓
 │             independent C review
 └───────┬───────┘
         ↓
 Agent I-F foundation
      ↓
 independent foundation review
      ↓
 Agent D runtime + HUD
      ↓
 independent D review
      ↓
 Agent I final clean/code package
      ↓
 independent whole-stack review
      ↓
 native FluidSynth + SoundFont setup
      ↓
 manual Windows music acceptance
      ↓
 v0.4 acceptance
      ↓
 main
```

Agent A and Agent B may run in parallel because their mutation scopes are disjoint.
Agent C waits for independently ACCEPTED B, branches from that accepted B HEAD,
and consumes B's `MusicCommand` / `MusicCommandType` without duplicating them.
Agent I-F starts from accepted C (including B) and merges accepted A only.

One worktree = one mutation owner.

Any shared-contract contradiction stops dependent work until coordinator ruling.

---

# Native/Hardware Acceptance after Code Gate

Only after final independent code review:

1. Install/verify native FluidSynth 2.x on Windows.
2. Place a GM SoundFont at `soundfonts/default.sf2`.
3. Run FluidSynth backend smoke.
4. Launch `musicpower.music_app`.
5. Perform the 18 manual acceptance checks from the design.
6. Record any SoundFont-specific limitations honestly.
7. Only then mark v0.4 ACCEPTED and publish to main.

No synthetic test substitutes for audible sound verification.

---

# Acceptance Boundary

v0.4 code may be fully implemented and reviewed while v0.3 ML validation remains deferred.

Do not merge v0.3 implementation code into the v0.4 branch.

Do not start v0.5 Final UI until Music Engine v0.4 has real audible Windows acceptance.
