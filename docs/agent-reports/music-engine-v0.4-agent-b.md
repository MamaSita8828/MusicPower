# Music Engine v0.4 — Agent B: Pure Air Instrument Music Core

## Status and authority

DONE: implementation, deterministic verification, and one independent read-only
source review complete; the review finding was corrected with RED-to-GREEN tests.

- Baseline: `a71e4059e8dd808a2d8e3d2cb193991b26c40797`.
- Branch: `agent-b/music-v0.4-core`.
- Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\music-v04-b`.
- Final HEAD: the commit containing this report. Its literal SHA is recorded after
  commit in the review ZIP's `evidence/git-head.txt`, ancestry/log evidence, and
  final handoff; embedding a commit's own hash inside its contents is circular.
- Full design and implementation plan read before edits:
  `docs/2026-10-04-musicpower-music-engine-v0.4-design.md` and
  `docs/2026-10-04-musicpower-music-engine-v0.4-implementation.md`.
- Fresh baseline verification: `1026 passed in 8.61s`.

## Exact existing contracts consumed

`musicpower.vision.models.HandFrame` supplies `raw_landmarks`, `wrist_position`,
and `handedness`. Palm indices come from `musicpower.vision.topology.PALM_POINTS`.
Input frames and their arrays are read only.

The controller consumes the actual accepted
`musicpower.gesture.models.GestureUpdate(timestamp_s, raw, stable_label, event)`;
events are actual `GestureEvent(type, timestamp_s, previous, current)` values using
`GestureEventType.ENTER`, `CHANGE`, and `EXIT`, and `GestureLabel`.
`GesturePrediction(label, score, fingers)` remains the raw contract. Score is not
a probability and is not used to make musical decisions.

Accepted upstream `GestureStabilizer.update(prediction, timestamp_s)` and
`recognize_gesture(features, config)` are unchanged. The music controller performs
neither recognition nor stabilization. Integration tests construct accepted
`FingerStates`/`FingerState`/`GesturePrediction` and exercise the real
`GestureStabilizer`, including duplicate timestamps and short raw-label loss.

## Public music API

All APIs below are also exported by `musicpower.music`.

- Enums: `MusicMode`, `HandMode`, `HandRoles`, `PitchMode`, `InstrumentId`,
  `MusicCommandType`. DRUM_PAD and LOOPER are reserved enum values only.
- Frozen dataclasses: `InstrumentProfile`, `RoutedHands`, `MusicCommand`,
  `MusicControllerConfig`, `MusicState`, `MusicControllerUpdate`.
- Immutable ordered tuple: `INSTRUMENT_PROFILES`.
- `HandRoleRouter(max_continuity_distance=0.25).route(hands, hand_mode, hand_roles)`
  returns `RoutedHands`; `reset()` clears continuity.
- `global_palm_y(hand)` and `vertical_position(palm_y, top=0.15, bottom=0.85)`.
- `TimeSmoother(tau_s=0.12).update(target, timestamp_s)` and `reset()`.
- `scale_note(position)`,
  `scale_note_with_hysteresis(position, current_note, fraction=0.15)`,
  `midi_note_name(midi_note)`.
- `continuous_target_pitch(position)`, `pitch_bend_value(position)`,
  `display_pitch(position)` and the frozen C-major/continuous constants.
- `AirInstrumentController(config=MusicControllerConfig())`: `bootstrap()`,
  `update(*, timestamp_s: float, hands: RoutedHands, gesture: GestureUpdate)
  -> MusicControllerUpdate`, `shutdown()`.

Command validation rejects unsupported types, bool/non-integer payloads, illegal
velocity fields, and values outside MIDI ranges. NOTE_ON requires velocity 1–127;
ALL_NOTES_OFF takes no payload. Controller commands are immutable tuples.

Config validation: enum instances; finite positive smoothing/fade durations;
finite non-negative hold duration; finite vertical bounds
`0 <= top < bottom <= 1`; finite hysteresis fraction in `[0, 1]`; integer fixed
expression in 0–127 and note velocity in 1–127. Booleans are rejected as numbers.

## Instrument profiles

| ID | Russian display | MIDI program | Default pitch mode |
| --- | --- | ---: | --- |
| PIANO | ФОРТЕПИАНО | 0 | SCALE |
| VIOLIN | СКРИПКА | 40 | CONTINUOUS |
| ACOUSTIC_GUITAR | АКУСТИЧЕСКАЯ ГИТАРА | 25 | SCALE |
| FLUTE | ФЛЕЙТА | 73 | CONTINUOUS |
| CELLO | ВИОЛОНЧЕЛЬ | 42 | CONTINUOUS |

## Router semantics

NORMAL uses Right for Play and Left for Expression; SWAPPED reverses them.
Unique expected handedness wins before continuity. An ambiguous observation may
propose only its uniquely closest unresolved role within the inclusive XY
Euclidean distance limit. A role accepts only its uniquely closest proposed hand.
Distance ties stay unresolved; input order does not choose an identity. Duplicate
handedness needs continuity. A uniquely labelled opposite-role hand is never
reassigned. The same observation cannot fill two roles.

ONE_HAND resolves only the configured Play hand. TWO_HAND never falls back to
ONE_HAND. Missing/unsafe assignments preserve prior positions; confident
assignments snapshot XY as immutable float tuples. `reset()` removes that history.
NORMAL/SWAPPED changes remap the existing role-history references, preserving
physical handedness identity. A previously unseen new Play role remains unresolved
instead of borrowing the opposite hand's history in ONE_HAND mode.

## Palm mapping and smoothing

Palm Y is the arithmetic mean of raw image-landmark Y at `(0, 5, 9, 13, 17)`;
no wrist-relative normalized palm center is used. Coordinates are image-space
features, not metric measurements.

Position is `clamp((bottom - palm_y) / (bottom - top), 0, 1)`. Defaults map the
15%–85% vertical zone, upward to higher pitch/expression.

The first smoother observation initializes directly. Later observations use
`alpha = 1 - exp(-dt/tau)`; the equivalent weighted interpolation avoids
overflow in `target - previous`. Default tau is 0.12 seconds. Equal timestamps
produce zero interpolation. Decreasing/non-finite timestamps and non-real or
non-finite targets raise before state mutation. Reset clears value and time.

## Pitch mappings

SCALE uses the exact 22-note C3–C6 C-major tuple and nominal index
`floor(clamp(position, 0, 1) * 21 + 0.5)`. Hysteresis retains the current cell until
position crosses `(i + 0.5 + fraction)/21` upward or
`(i - 0.5 - fraction)/21` downward. Large jumps go directly to the nominal note;
endpoints remain reachable even at the largest valid custom fraction.

MIDI note names use standard sharp pitch classes and octave `note // 12 - 1`.

CONTINUOUS target is `48 + 36 * position`, centered on anchor note 66 with ±18
semitones. Bend uses 8192 units below center and 8191 above center, half-up rounded
and clamped to 0–16383. Exact endpoints are 0, 8192, 16383 at positions 0, .5, 1.
Display uses the nearest MIDI note with half-up rounding and signed fractional
cents `(target - nearest) * 100`.

## Controller and safety

Initial state is silent Piano/SCALE with no active note, expression 0 in TWO_HAND
or configured fixed expression (default 100) in ONE_HAND. Bootstrap emits program,
centered bend, expression in that order, never NOTE_ON. It is repeatable before
observations. Bootstrap after observations and update after shutdown are rejected
without reactivating sound.

Only new stable ENTER/CHANGE events dispatch OPEN_PALM/FIST/VICTORY/INDEX_UP;
EXIT stops. Raw prediction jitter cannot switch instruments or modes.

- OPEN starts only when silent with a real routed Play hand.
- FIST/EXIT stop the active note, center bend, and clear pitch/smoother state.
- VICTORY stops/centers, cycles the ordered instrument profiles, selects that
  profile's default mode, emits PROGRAM_CHANGE, and stays silent.
- INDEX_UP stops/centers, toggles pitch mode, and stays silent.
- A new OPEN event is required to restart after switching; repeated stable frames
  do not repeatedly switch or issue NOTE_ON.
- SCALE changes emit NOTE_OFF old before NOTE_ON new.
- CONTINUOUS starts with bend then NOTE_ON 66; subsequent movement emits only
  changed integer bends. Stop emits NOTE_OFF 66 then centered bend.
- Temporary physical Play-hand absence holds note/pitch until a true stable EXIT.

The controller tracks one active note or None. A seeded 300-observation simulation
through the real zero-dwell stabilizer verifies every command prefix has at most
one active note, including instrument/mode changes and duplicate timestamps.

First shutdown emits NOTE_OFF if needed, ALL_NOTES_OFF, then centered bend;
the state becomes silent. Subsequent calls return the same state and no commands.

## Expression

TWO_HAND expression uses its own time smoother and raw global palm position;
half-up rounded CC11 is emitted only when its integer value changes. The last
valid observation time and held expression are retained independently.

Loss at `<= 0.18 s` holds. Afterwards output fades linearly from that held value
to zero over 0.35 s, calculated from absolute observation time. Missing
observations synchronize the expression smoother to the actual fade position
and time, so return resumes smoothing without jumping back to stale pre-loss
volume. Duplicate timestamps advance neither hold/fade nor interpolation.

ONE_HAND keeps configured expression (default 100), ignores a second hand, and
uses no expression loss timer. Play is never reassigned as Expression.

## TDD and verification

All commands use Python 3.11.16 from
`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`, with command-local
`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\music-v04-b\src`.
Import resolution was printed and confirmed against this worktree.

Initial RED, before creating production files:

```text
python -m pytest tests/test_music_models.py tests/test_music_hand_control.py tests/test_music_pitch.py tests/test_music_controller.py -q
4 errors in 0.24s: ModuleNotFoundError: No module named 'musicpower.music'
```

Endpoint regression RED: two custom maximum-hysteresis cases returned 83/50
instead of 84/48. After endpoint clamping, `2 passed, 56 deselected in 0.10s`.

Review regression RED: changing NORMAL/SWAPPED with ambiguous observations reused
the old role positions. `3 failed, 65 deselected in 0.20s`; after remapping history,
`3 passed, 65 deselected in 0.09s`, covering both input orders and ONE_HAND.

| Verification | Command | Actual result |
| --- | --- | --- |
| Music focused | `python -m pytest tests/test_music_models.py tests/test_music_hand_control.py tests/test_music_pitch.py tests/test_music_controller.py -q` | 228 passed in 0.44s |
| Accepted Gesture Engine | `python -m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py tests/test_gesture_evaluation.py tests/test_gesture_pipeline.py -q` | 438 passed in 3.25s |
| Accepted Vision Core | `python -m pytest tests/test_capture.py tests/test_features.py tests/test_models.py tests/test_motion.py tests/test_packaging.py tests/test_pipeline.py tests/test_stability.py tests/test_storage.py tests/test_tracker.py -q` | 588 passed in 6.03s |
| Full suite | `python -m pytest -q` | 1254 passed in 8.38s |
| Dependencies | `python -m pip check` | No broken requirements found |
| Static compilation | `python -m compileall src tests` | PASS, exit 0 |
| Imports | musicpower, app, gesture, music and all four music implementation modules | Agent B Music Core imports OK |

Import/constructor/bootstrap/shutdown also pass in a subprocess that blocks cv2,
mediapipe, fluidsynth and PIL imports. No clean-install or hardware/audio claim.

## Scope and review

Exact created tracked paths:

1. `src/musicpower/music/__init__.py`
2. `src/musicpower/music/models.py`
3. `src/musicpower/music/hand_control.py`
4. `src/musicpower/music/pitch.py`
5. `src/musicpower/music/controller.py`
6. `tests/test_music_models.py`
7. `tests/test_music_hand_control.py`
8. `tests/test_music_pitch.py`
9. `tests/test_music_controller.py`
10. `docs/agent-reports/music-engine-v0.4-agent-b.md`

All 62 existing tracked paths have empty Git/index diffs. The Windows checkout
uses CRLF while Git blobs use LF; scope verification accounts for checkout
filters instead of mistaking that representation difference for a source edit.
The primary checkout and its existing untracked artifacts are preserved.
Vision Core, Gesture Engine, app.py, pyproject.toml, README and .gitignore remain
unchanged. No dependency added. Zero audio/MediaPipe runtime dependency in Music
Core; no file/environment reads, inference, rendering, or audio execution.

## Independent review and execution decisions

Agent E reviewed the complete scoped candidate read-only using a fresh context
on gpt-6-astra (high reasoning), checked all 45 pre-commit ZIP entries and their
hashes against live files, and ran focused tests independently: 225 passed in
0.44s before the three review-regression cases were added. No Critical or
Important findings were reported; one Minor role-reconfiguration edge was found.

Executor regraded that edge as Important because the public route method accepts
hand_roles per call and stale continuity can select the wrong configured hand.
One bounded fix pass remapped history references, with genuine RED/GREEN and fresh
focused/Gesture Engine/full verification. There was no second reviewer or new API.
No finding remains deferred.

The reviewer set aside physical tracking, audio/native/SoundFont, camera/HUD and
end-to-end cleanup because they belong to subsequent authorized tasks; this
delivery makes no acceptance claim for them. Post-commit identity/package checks
are verified separately after publication rather than inferred from the earlier
pre-commit package.

- Config fraction is a finite fraction in `[0, 1]`; hold permits zero, smoothing
  and fade durations must be positive. Custom endpoint behavior is tested.
- Hysteresis requires strict crossing of the expanded boundary, matching the
  documented crossing wording. Equal boundary holds the previous note.
- Explicit task command lifecycles govern FIST/EXIT/switch command order;
  ALL_NOTES_OFF is part of shutdown. Audio exception best-effort execution belongs
  to the later backend/runtime task.
- Expression recovery continues from the faded value/time, rather than stale
  pre-loss smoother state. This is pinned by an equal-timestamp return test.
- No generic skill scratch files or per-step commits are created outside the
  task allowlist; this report carries the execution record. The requested single
  feature commit publishes the allowed scope.
- The role-change finding is fixed rather than deferred: preserve stored
  physical-hand identity when the caller explicitly swaps its musical roles.

## Known limitations and concerns

Pure deterministic source/testing delivery only. TwoHandTracker, audio backend,
SoundFont/RPN execution, music runtime/HUD and physical Windows musical acceptance
belong to subsequent authorized tasks. No real camera/audio/participant data used.
v0.4 is not marked accepted and main is not merged. Agent C is not started.

No known product defect or outstanding source-review finding. Physical musical
acceptance is still pending and is not claimed by these camera-free tests.
