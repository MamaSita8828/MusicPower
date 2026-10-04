# MusicPower Music Engine v0.4 — Design Specification

**Date:** 2026-10-04  
**Status:** Draft for user review  
**Project purpose:** coursework prototype and demonstration  
**Accepted functional baseline:** Vision Core v0.1 + Gesture Engine v0.2  
**Current stable main:** `77105c1ebdeb4f239f31c6ff8327c7d30e2addfd`  
**Gesture ML v0.3:** code complete on a separate integration branch; real-data validation deferred; **not a dependency of v0.4**

---

## 1. Goal

Music Engine v0.4 turns MusicPower from a hand-gesture recognizer into a playable musical instrument.

The primary mode is:

```text
AIR_INSTRUMENT
```

The user controls music in real time with hand position and the four already accepted static gestures.

The primary demonstration target is:

```text
camera
→ hand tracking
→ gesture / hand-position control
→ Music Controller
→ MIDI
→ FluidSynth
→ General MIDI SoundFont
→ audible instrument sound
```

The milestone must remain usable even if Gesture ML v0.3 is never empirically validated. The accepted deterministic Gesture Engine v0.2 is the authoritative gesture backend for v0.4.

---

## 2. Coursework scope

Required remaining project path:

```text
v0.1 Vision Core       ACCEPTED
v0.2 Gesture Engine    ACCEPTED
v0.3 Gesture ML        CODE COMPLETE / VALIDATION DEFERRED
v0.4 Music Engine      CURRENT DESIGN
v0.5 Final UI / Demo   PLANNED
v1.0 Coursework Release
```

v0.4 does not require real v0.3 participant data, an ML artifact, or measured ML-vs-rules results.

---

## 3. Music modes

The architecture reserves:

```python
class MusicMode(str, Enum):
    AIR_INSTRUMENT = "AIR_INSTRUMENT"
    DRUM_PAD = "DRUM_PAD"      # future
    LOOPER = "LOOPER"          # future
```

Only `AIR_INSTRUMENT` is implemented in v0.4.

`DRUM_PAD` and `LOOPER` are future extension points and must not increase v0.4 implementation scope.

---

## 4. High-level architecture

```text
Webcam
  ↓
Two-hand capable tracker
  ↓
Hand Role Router
  ├────────────────────────────┐
  ↓                            ↓
Expression Hand             Play Hand
  ↓                            ↓
global palm Y               global palm Y
  ↓                            ↓
Expression CC11             pitch C3–C6
                               ↓
                         Gesture Engine
                               ↓
                    OPEN_PALM / FIST /
                    VICTORY / INDEX_UP
                               ↓
                         Music Controller
                               ↓
                        MIDI commands
                               ↓
                          FluidSynth
                               ↓
                    GM SoundFont (.sf2)
                               ↓
                              Audio
```

---

## 5. Separation from accepted v0.1/v0.2 runtime

The existing accepted one-hand application:

```text
python -m musicpower.app
```

must remain available and retain its accepted behavior.

v0.4 introduces a separate musical runtime, preferred:

```text
python -m musicpower.music_app
```

This avoids turning the accepted Vision/Gesture diagnostic application into an audio application and limits regression risk.

---

## 6. Gesture backend

v0.4 uses the frozen deterministic v0.2 recognizer:

```text
HandFeatures
→ recognize_gesture()
→ GesturePrediction
→ GestureStabilizer
```

Only the **Play Hand** is passed through gesture recognition.

The Expression Hand does not need semantic gesture recognition in v0.4.

Gesture ML v0.3 may later be connected through the existing backend abstraction, but this is not required for Music Engine v0.4.

---

## 7. Two-hand vision extension

Accepted v0.1/v0.2 single-hand tracking remains untouched.

v0.4 adds a separate two-hand-capable tracker, adjacent to the accepted tracker rather than changing `HandTracker` behavior.

Conceptual output:

```python
@dataclass(frozen=True)
class TrackedHands:
    left: HandFrame | None
    right: HandFrame | None
```

Requirements:

- one camera;
- at most two active hands;
- same MediaPipe Hand Landmarker model;
- preserve original raw landmark coordinates;
- preserve `HandFrame` validation;
- no FIFO;
- latest-frame architecture remains;
- no camera side effect on import;
- CR-003 safe camera shutdown remains unchanged.

---

## 8. Handedness and role continuity

The router uses MediaPipe handedness as the primary identity signal:

```text
Left
Right
```

If handedness is unavailable or ambiguous:

- prefer continuity with the previous assigned role using wrist-position proximity;
- do not arbitrarily swap Play and Expression roles;
- if safe assignment cannot be made, leave that role temporarily unassigned.

A missing or ambiguous hand must never silently become the other role.

---

## 9. Hand modes

```python
class HandMode(str, Enum):
    TWO_HAND = "TWO_HAND"
    ONE_HAND = "ONE_HAND"
```

Default:

```text
TWO_HAND
```

---

## 10. Hand role configuration

```python
class HandRoles(str, Enum):
    NORMAL = "NORMAL"
    SWAPPED = "SWAPPED"
```

Default:

```text
NORMAL
```

### NORMAL

```text
Left  = Expression Hand
Right = Play Hand
```

### SWAPPED

```text
Right = Expression Hand
Left  = Play Hand
```

This supports left-handed users without changing controller algorithms.

---

## 11. ONE_HAND mode

In `HandMode.ONE_HAND` only the configured Play Hand is required.

It controls:

- pitch;
- `OPEN_PALM`;
- `FIST`;
- `VICTORY`;
- `INDEX_UP`.

Expression is fixed:

```text
100 / 127
```

Default fixed expression is configurable later by the final settings UI.

No second-hand volume control is required in one-hand mode.

ONE_HAND is an explicit user mode, not an automatic fallback when TWO_HAND temporarily loses a hand.

---

## 12. Global palm position

Do not use `HandFeatures.palm_center` for screen-space music control.

`HandFeatures.palm_center` is a normalized feature-space quantity and is not the absolute location of the hand in the camera image.

Music control uses a global palm center computed from the raw image landmarks:

```text
PALM_POINTS = (0, 5, 9, 13, 17)
```

For pitch/expression:

```text
global_palm_y =
mean(raw_landmarks[i].y for i in PALM_POINTS)
```

This remains in the MediaPipe image-normalized coordinate space.

---

## 13. Vertical control zone

Useful vertical range:

```text
top    = 0.15
bottom = 0.85
```

Values are clamped.

Normalized musical position:

```text
position = clamp((0.85 - palm_y) / 0.70, 0.0, 1.0)
```

Therefore:

```text
palm near 15% of frame height → position 1.0
palm near 85% of frame height → position 0.0
```

The user does not need to move the hand to the physical frame edges.

---

## 14. Position smoothing

Both Play-Hand pitch position and Expression-Hand volume position use a time-based exponential smoother.

Default time constant:

```text
tau = 0.12 s
```

Conceptual update:

```text
alpha = 1 - exp(-dt / tau)
smoothed = previous + alpha * (target - previous)
```

Properties:

- actual observation timestamps are used;
- equal timestamps produce `dt=0` and do not move the smoother;
- decreasing timestamps are invalid;
- behavior is not tied to FPS.

---

## 15. Play Hand responsibilities

The Play Hand controls:

```text
global palm Y
→ pitch

OPEN_PALM
→ Play / Note On

FIST
→ Stop / Note Off

VICTORY
→ Next Instrument

INDEX_UP
→ SCALE ↔ CONTINUOUS
```

Only stable gesture state/events are used for musical commands.

Raw single-frame classifications must not directly switch instruments or pitch modes.

---

## 16. Gesture-to-music semantics

### OPEN_PALM

A stable transition to `OPEN_PALM` starts the current musical note.

### FIST

A stable transition to `FIST`:

```text
Note Off
Pitch Bend reset
```

### VICTORY

A stable transition to `VICTORY`:

1. stop current sound;
2. reset pitch bend;
3. select next instrument cyclically;
4. switch to that instrument's default PitchMode;
5. remain silent until a new stable `OPEN_PALM`.

### INDEX_UP

A stable transition to `INDEX_UP`:

1. stop current sound;
2. reset pitch bend;
3. toggle `SCALE ↔ CONTINUOUS`;
4. remain silent until a new stable `OPEN_PALM`.

### EXIT / UNKNOWN after hand loss

A real stable `EXIT` from the Play Hand stops sound.

Brief tracking loss is filtered by the existing GestureStabilizer rather than immediately stopping audio.

---

## 17. Monophonic contract

Air Instrument v0.4 is monophonic.

At most:

```text
one sounding note
```

may exist.

The Music Controller owns the current active note.

Every transition must prevent note accumulation or stuck notes.

Polyphony is not part of v0.4.

---

## 18. Pitch modes

```python
class PitchMode(str, Enum):
    SCALE = "SCALE"
    CONTINUOUS = "CONTINUOUS"
```

Both modes cover:

```text
C3–C6
```

Using standard MIDI note convention:

```text
C3 = MIDI 48
C6 = MIDI 84
```

---

## 19. SCALE mode

Scale v0.4:

```text
C Major
```

Pitch classes:

```text
C D E F G A B
```

The available note set consists of C-major notes from MIDI 48 through MIDI 84 inclusive.

Movement:

```text
lower palm → lower scale note
higher palm → higher scale note
```

When the selected scale note changes while playing:

```text
Note Off old note
Note On new note
```

---

## 20. SCALE hysteresis

SCALE mode uses a Schmitt-style boundary hysteresis so small hand jitter does not produce rapid note flapping.

Default hysteresis:

```text
15% of one scale-note cell
```

The current note remains active until the smoothed position clearly crosses the next or previous note boundary plus the hysteresis margin.

No frame-count debounce is used.

---

## 21. CONTINUOUS mode

CONTINUOUS behaves like a theremin or continuous bowed-instrument controller.

One anchor note is held while the user moves the hand.

Anchor:

```text
F#4
MIDI note 66
```

Pitch-bend range:

```text
±18 semitones
```

Therefore:

```text
66 - 18 = MIDI 48 = C3
66 + 18 = MIDI 84 = C6
```

---

## 22. Continuous pitch mapping

Smoothed position maps linearly:

```text
0.0 → C3
1.0 → C6
```

Equivalent target MIDI pitch:

```text
target_pitch = 48 + 36 * position
```

Pitch delta from anchor:

```text
delta = target_pitch - 66
```

FluidSynth/MIDI pitch bend uses 14-bit range:

```text
0 ... 16383
center = 8192
```

The backend configures pitch-wheel sensitivity to:

```text
18 semitones
```

No continuous-mode rebasing is required in v0.4.

---

## 23. Continuous note lifecycle

On stable OPEN_PALM in CONTINUOUS mode:

1. calculate current bend;
2. set pitch bend;
3. `Note On` anchor note 66.

While playing:

```text
hand moves
→ update pitch bend
```

No repeated Note On/Off is used for normal continuous movement.

On stop, switch, or error:

```text
Note Off 66
Pitch Bend reset to 8192
```

---

## 24. Expression Hand

In TWO_HAND mode, the Expression Hand controls:

```text
MIDI CC11 Expression
```

Mapping:

```text
position 0.0 → CC11 0
position 1.0 → CC11 127
```

Therefore:

```text
hand lower → quieter
hand higher → louder
```

CC11 is used for live dynamics while the backend keeps a separate base instrument volume.

---

## 25. Expression smoothing and loss behavior

Expression position uses the same default smoothing time constant:

```text
0.12 s
```

Short loss behavior:

```text
hold last expression for 0.18 s
```

If the Expression Hand remains missing after the hold:

```text
fade expression toward 0
```

Default fade duration:

```text
0.35 s
```

If the hand returns during or after fade, smoothing resumes toward the current observed target.

In TWO_HAND mode, an absent Expression Hand may make the Play Hand inaudible. This is intentional because both hands participate.

---

## 26. ONE_HAND expression

In ONE_HAND mode:

```text
CC11 = 100
```

unless later changed by user settings.

No Expression-Hand loss logic is active.

---

## 27. Instrument profiles

v0.4 contains exactly five General MIDI instrument profiles.

Code uses zero-based MIDI program numbers.

| Instrument | GM program | Default PitchMode |
|---|---:|---|
| Piano — Acoustic Grand | 0 | SCALE |
| Violin | 40 | CONTINUOUS |
| Acoustic Guitar — Steel | 25 | SCALE |
| Flute | 73 | CONTINUOUS |
| Cello | 42 | CONTINUOUS |

Cycle order:

```text
Piano
→ Violin
→ Acoustic Guitar
→ Flute
→ Cello
→ Piano
```

The names/programs live in immutable `InstrumentProfile` definitions.

---

## 28. Instrument switching

Instrument change uses MIDI Program Change on the configured MusicPower channel.

Default channel:

```text
0
```

Changing instrument first guarantees the current note is off and pitch bend is centered.

The new profile's default PitchMode becomes current.

A new `OPEN_PALM` is required before sound resumes.

---

## 29. Audio backend

Primary backend:

```text
FluidSynth
```

Python binding target:

```text
pyFluidSynth 1.4.x
```

Native requirement:

```text
FluidSynth 2.x
```

The native FluidSynth library/runtime is an external Windows dependency and is checked during startup.

The music core depends on an internal audio interface rather than importing pyFluidSynth throughout controller code.

---

## 30. SoundFont

Default external path:

```text
soundfonts/default.sf2
```

The SoundFont:

- is not committed to Git;
- is not included in review ZIPs;
- must be a General MIDI-compatible `.sf2`;
- is provided separately.

No automatic SoundFont download is required.

---

## 31. Audio abstraction

Preferred interface:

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

Music-control tests use a fake or recording backend; they do not require native FluidSynth.

---

## 32. Base MIDI values

Defaults:

```text
MIDI channel: 0
Note velocity: 100
Base CC7 volume: 100
ONE_HAND CC11 expression: 100
Pitch bend center: 8192
Continuous bend range: ±18 semitones
```

All MIDI values are range-validated.

---

## 33. FluidSynth startup preflight

Before camera/audio session starts, validate:

1. `.sf2` path exists and is a regular file;
2. native FluidSynth backend can be loaded;
3. audio engine can initialize;
4. SoundFont loads successfully;
5. instrument program selection is usable.

Failure:

- clear MusicPower error;
- no camera starts where practical;
- no partial sounding note remains.

No silent fallback to a fake or no-audio backend in production.

---

## 34. Safety / stuck-note invariant

At all times:

```text
MusicPower must know whether a note is active.
```

On any:

- `FIST`;
- Play-Hand stable `EXIT`;
- instrument switch;
- pitch-mode switch;
- application exit;
- camera or tracker exception;
- audio exception;
- explicit Music Controller shutdown;

perform best-effort:

```text
Note Off current note
CC123 All Notes Off
Pitch Bend = 8192
```

Then mark local state as silent.

Shutdown cleanup must be idempotent.

---

## 35. Controller separation

Musical decision logic remains pure and testable.

Preferred decomposition:

```text
Hand observations / GestureUpdate
             ↓
      AirInstrumentController
             ↓
        MusicCommand[]
             ↓
       FluidSynthAudioEngine
```

The controller decides:

- instrument;
- pitch mode;
- note lifecycle;
- pitch;
- expression;
- fail-safe commands.

The backend executes MIDI/FluidSynth operations.

---

## 36. Music state

Suggested public read-only state:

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

Internal timestamps and smoothing state remain private.

---

## 37. Command model

Suggested command types:

```text
PROGRAM_CHANGE
NOTE_ON
NOTE_OFF
PITCH_BEND
EXPRESSION
ALL_NOTES_OFF
```

A single input observation may produce multiple ordered commands.

Example `VICTORY` while playing:

```text
NOTE_OFF
PITCH_BEND center
PROGRAM_CHANGE
```

Example continuous OPEN_PALM:

```text
PITCH_BEND current
NOTE_ON 66
```

---

## 38. Command de-duplication

Do not send redundant MIDI messages every camera frame.

At minimum:

- do not re-send identical Program Change;
- do not re-send identical Note On;
- SCALE note change only when note actually changes;
- CC11 only when integer expression changes;
- pitch bend may be skipped when 14-bit value is unchanged.

---

## 39. Play-hand loss

When the Play Hand disappears:

- runtime supplies no-hand/UNKNOWN observations to its GestureStabilizer;
- brief loss does not instantly stop sound;
- accepted v0.2 release dwell handles transient loss;
- stable EXIT/UNKNOWN stops sound.

During brief loss, the last pitch may be held because no new valid Play-Hand position exists.

---

## 40. Expression-hand loss

Expression loss is independent from Play-Hand gesture stabilization:

```text
0–0.18 s missing → hold
then → fade CC11 to 0 over ~0.35 s
```

Do not automatically reassign the Play Hand as the Expression Hand.

---

## 41. Musical HUD

The music runtime adds a Russian music-specific HUD.

Example TWO_HAND:

```text
Режим рук: ДВЕ РУКИ
Инструмент: СКРИПКА
Режим высоты: ПЛАВНЫЙ
Нота: G4 + 32 cents
Громкость: 78%

PLAY HAND: обнаружена
EXPRESSION HAND: обнаружена

Состояние: ИГРАЕТ
```

SCALE example:

```text
Нота: E4
```

ONE_HAND:

```text
Режим рук: ОДНА РУКА
Громкость: 79% (фиксированная)
```

The existing technical gesture overlay may remain available, but musical state must be visually prominent.

---

## 42. Russian HUD terminology

Preferred user-facing mappings:

```text
TWO_HAND   → ДВЕ РУКИ
ONE_HAND   → ОДНА РУКА

SCALE      → ГАММА
CONTINUOUS → ПЛАВНЫЙ

Piano            → ФОРТЕПИАНО
Violin           → СКРИПКА
Acoustic Guitar  → АКУСТИЧЕСКАЯ ГИТАРА
Flute            → ФЛЕЙТА
Cello            → ВИОЛОНЧЕЛЬ

PLAYING → ИГРАЕТ
SILENT  → ТИШИНА
```

Internal enums remain English.

---

## 43. Runtime CLI

Preferred command:

```text
python -m musicpower.music_app   --model models/hand_landmarker.task   --soundfont soundfonts/default.sf2
```

Defaults:

```text
--hand-mode two
--hand-roles normal
```

One-hand:

```text
--hand-mode one
```

Left-handed role swap:

```text
--hand-roles swapped
```

---

## 44. Runtime defaults

```text
MusicMode: AIR_INSTRUMENT
HandMode: TWO_HAND
HandRoles: NORMAL
Instrument: Piano
PitchMode: SCALE
Scale: C Major
Range: C3–C6
Expression: CC11
ONE_HAND expression: 100
```

---

## 45. Error handling

Expected startup failures:

- missing `.task`;
- missing `.sf2`;
- invalid SoundFont;
- native FluidSynth unavailable;
- audio device initialization failure.

These should fail clearly and, where practical, before camera start.

Runtime failures:

- tracker failure;
- audio backend failure;
- invalid timestamp;
- unexpected controller invariant violation.

All runtime failure paths perform best-effort stuck-note cleanup.

---

## 46. Testing strategy

Most v0.4 tests run without:

- webcam;
- MediaPipe inference;
- SoundFont;
- native FluidSynth;
- audio device.

Use:

- synthetic `HandFrame`;
- synthetic `GestureUpdate`;
- fake two-hand tracker;
- recording `AudioEngine`.

Native FluidSynth is verified separately in environment and hardware smoke tests.

---

## 47. Required unit-test areas

### Global palm control

- exact points 0,5,9,13,17;
- 15–85% clamp;
- top→1, bottom→0;
- time-based smoothing;
- equal timestamps do not advance smoothing.

### Role routing

- NORMAL;
- SWAPPED;
- TWO_HAND;
- ONE_HAND;
- missing one hand;
- ambiguous handedness does not swap roles.

### SCALE

- C-major note set C3–C6;
- exact endpoints;
- hysteresis prevents boundary chatter;
- upward movement raises note;
- only one note active.

### CONTINUOUS

- anchor MIDI 66;
- ±18 semitone range;
- endpoints C3/C6;
- pitch bend 0–16383;
- center behavior;
- no repeated Note On while moving.

### Gestures

- OPEN_PALM play;
- FIST stop;
- VICTORY cycle;
- INDEX_UP mode toggle;
- switches stop current sound;
- new OPEN_PALM required after switch.

### Expression

- CC11 0–127;
- ONE_HAND fixed 100;
- short loss hold;
- prolonged loss fade;
- role does not auto-swap.

### Safety

- exception cleanup;
- all notes off;
- pitch reset;
- idempotent close.

---

## 48. FluidSynth integration tests

Environment-specific integration tests verify:

- native FluidSynth loads;
- configured SoundFont loads;
- program change succeeds;
- Note On/Off accepted;
- CC11 accepted;
- pitch bend accepted;
- pitch-wheel sensitivity 18 accepted;
- close succeeds without hanging.

Pure unit tests do not require native audio.

---

## 49. Manual Windows acceptance

On target Windows hardware verify:

1. Music runtime starts with `.task` + `.sf2`.
2. Piano/SCALE starts as default.
3. TWO_HAND identifies Play and Expression hands correctly.
4. Play Hand vertical movement selects C-major notes across C3–C6.
5. Expression Hand vertical movement audibly changes loudness.
6. `OPEN_PALM` starts sound.
7. `FIST` stops sound.
8. `VICTORY` switches through all five instruments and applies each default mode.
9. `INDEX_UP` toggles SCALE/CONTINUOUS.
10. SCALE does not chatter badly around note boundaries.
11. CONTINUOUS produces smooth pitch movement.
12. Brief Play-Hand loss does not instantly cut sound; real EXIT does.
13. Expression-Hand brief loss holds, prolonged loss fades.
14. ONE_HAND works without second hand at fixed expression.
15. SWAPPED roles work for left-handed configuration.
16. Q/Esc produces immediate silence and clean shutdown.
17. Application can restart and play again without stuck audio/camera resources.
18. HUD correctly shows mode, instrument, pitch mode, note, expression, hand detection, and state.

---

## 50. Acceptance criteria

Music Engine v0.4 is accepted when:

1. existing v0.1/v0.2 regressions remain green;
2. v0.3 empirical validation is not required;
3. separate music runtime exists;
4. two-hand tracking/router works without altering accepted single-hand contracts;
5. TWO_HAND and ONE_HAND are both implemented;
6. NORMAL/SWAPPED roles work;
7. Air Instrument is monophonic;
8. five instrument profiles work through GM program changes;
9. SCALE uses C Major C3–C6 with hysteresis;
10. CONTINUOUS uses anchor F#4 / MIDI 66 with ±18-semitone bend;
11. Play gesture mapping is exact;
12. Expression CC11 behavior is correct;
13. note/pitch cleanup invariants are proven;
14. FluidSynth/SoundFont hardware smoke passes;
15. manual Windows acceptance passes;
16. no stuck notes remain after exit/error;
17. no unsupported claim about instrument fidelity or measured latency is made.

---

## 51. Non-goals

Explicitly excluded from v0.4:

```text
DRUM_PAD implementation
LOOPER implementation
polyphony
two independent melodic hands
chord recognition
automatic accompaniment
recording audio to disk
DAW integration
VST plugins
MIDI hardware input
dynamic gesture vocabulary
new ML training
v0.3 real-data validation
personalization
EWC / continual learning
final production GUI
```

---

## 52. Future extension points

After coursework core completion, the architecture may add:

```text
MusicMode.DRUM_PAD
MusicMode.LOOPER
```

Additional controls may include:

- sustain;
- reverb;
- vibrato depth;
- pan;
- chord/harmony control;
- alternate scales;
- fingertip pitch controller;
- multi-hand polyphony.

These are not acceptance requirements for v0.4.
