# MusicPower — Roadmap to v1.0

**Date:** 2026-10-07\
**Status:** Project roadmap  
**Current milestone:** v1.0 Coursework Release READY\
**Accepted v0.5 code:** `f9dda581739a59601e73f75337d64dbaf3a9a36b`

---

## 1. Purpose

This document defines the required coursework milestone sequence from
MusicPower Vision Core v0.1 to the v1.0 Coursework Release. The accepted
v0.1/v0.2 behavior remains the baseline for later work.

The roadmap defines scope and order, not final implementation details.
Each milestone receives its own design specification, implementation plan,
tests, independent review, and acceptance gate before that milestone
is treated as accepted. Experimental milestones do not block work that uses
an already accepted functional baseline.

Later milestones must not retroactively dictate implementation details of
earlier milestones unless a concrete integration defect or measured need
requires a documented contract change.

---

## 2. Milestone overview

| Version | Milestone | Main outcome | Status |
|---|---|---|---|
| v0.1 | Vision Core | Reliable hand tracking, features, motion, capture and storage | **ACCEPTED** |
| v0.2 | Gesture Engine | Deterministic recognition of four static gestures + UNKNOWN | **ACCEPTED** |
| v0.3 | Gesture ML | Coursework-sized static classifier compared with frozen v0.2 rules | **CODE COMPLETE / VALIDATION DEFERRED** |
| v0.4 | Music Engine | Gesture-to-music state machine and audio output | **ACCEPTED** |
| v0.5 | Final UI / Demo | Coursework-facing interface, polish and demonstration | **ACCEPTED** |
| v1.0 | Coursework Release | Verified integrated coursework prototype | **READY; release identified by tag v1.0** |

---

# 3. v0.1 — Vision Core

## Goal

Make the system reliably perceive one hand and produce stable,
deterministic feature data without yet recognizing semantic gestures.

## Implemented

```text
Webcam
  ↓
MediaPipe Hand Landmarker
  ↓
21 landmarks
  ↓
Normalization
  ↓
Geometry Features
  ↓
Motion
  ↓
Stability
  ↓
Explicit Space Capture
  ↓
Pose Medoid
  ↓
JSON + NPZ
```

## Accepted capabilities

- one RGB webcam;
- one active hand;
- 21 MediaPipe landmarks;
- raw and normalized coordinates;
- deterministic geometry features;
- wrist velocity / acceleration;
- stability assessment;
- explicit labeled static-sample capture;
- pose-medoid representative sample;
- safe local JSON + NPZ persistence;
- OpenCV debug UI;
- CLI application;
- full deterministic test suite;
- clean install;
- independent review;
- manual Windows camera acceptance.

## Status

**ACCEPTED**

---

# 4. v0.2 — Gesture Engine

## Goal

Convert `HandFeatures` into stable semantic static gestures using a
fully deterministic and explainable baseline.

## Initial vocabulary

```text
OPEN_PALM
FIST
VICTORY
INDEX_UP
UNKNOWN
```

## Main components

```text
HandFeatures
    ↓
Finger State Extractor
    ↓
Geometric Gesture Recognizer
    ↓
GesturePrediction
    ↓
Temporal Stabilizer
    ↓
Stable Gesture
    ↓
ENTER / CHANGE / EXIT
```

## Accepted capabilities

- `EXTENDED / CURLED / AMBIGUOUS` finger states;
- deterministic geometric gesture rules;
- explicit `UNKNOWN`;
- heuristic score, not probability;
- temporal dwell filtering;
- `ENTER`, `CHANGE`, `EXIT` events;
- gesture debug overlay;
- offline evaluator over v0.1 samples;
- confusion matrix / accuracy / UNKNOWN rate.

## Non-goals

- ML classifier;
- dynamic gestures;
- personalization;
- music output.

## Status

**ACCEPTED** — including CR-002 non-decreasing gesture timestamps and
CR-003 two-phase camera shutdown.

---

# 5. v0.3 — Gesture ML

## Goal

Introduce a small trainable static-gesture classifier on the same
`HandFeatures` contract and compare it fairly against the frozen v0.2
geometric baseline.

## Architecture

```text
HandFeatures
      ↓
82-D static vector
      ↓
StandardScaler + MLPClassifier
      ↓
UNKNOWN rejection threshold
      ↓
GesturePrediction
```

## Code scope and deferred validation

- collect approximately 150 accepted samples per session for anonymous
  participants P01/P02/P03 across S01/S02, with matching frames and features;
- use S01 for development and S02 only for the final local test; S02 must not
  influence scaler/classifier fitting, architecture or UNKNOWN-threshold selection;
- use the frozen 82-D feature vector and StandardScaler + MLPClassifier
  configuration from the approved v0.3 design and implementation plan;
- train the four known classes; UNKNOWN is threshold rejection, not a fifth
  trained class;
- select the threshold by highest validation macro-F1, with the lowest
  threshold winning ties;
- preserve v0.2 rules, stabilizer, CR-002/CR-003 and Vision Core contracts;
- keep rules as the runtime default and offer an explicit ML backend;
- compare both methods on the same S02 records using accuracy, macro-F1,
  per-class/UNKNOWN accuracy and confusion matrices.

ML does not replace the rules automatically. No claim that ML is better is
made before measurement. Public data is optional and is not an acceptance
blocker; local participant data stays outside Git.

Authoritative planning documents:

- [Gesture ML v0.3 design](2026-10-03-musicpower-gesture-ml-v0.3-design.md)
- [Gesture ML v0.3 implementation](2026-10-03-musicpower-gesture-ml-v0.3-implementation.md)

## Non-goals

- dynamic gestures;
- personalization;
- continual learning/EWC;
- music;
- final GUI redesign.

## Status

**CODE COMPLETE / VALIDATION DEFERRED** — implementation remains on the separate
`agent-i/gesture-ml-v0.3-integration` branch and is not merged into stable main.
Real participant data collection, coursework model training and final S02
metrics remain deferred. v0.3 is **not accepted** and is not a dependency or
acceptance blocker for v0.4, v0.5 or the v1.0 Coursework Release.

---

# 6. v0.4 — Music Engine

## Goal

Turn semantic gesture state into an actual musical instrument.

## Architecture

```text
Raw hand landmarks / frozen v0.2 GestureUpdate
                  ↓
          Music State Machine
                  ↓
              MIDI control
                  ↓
             FluidSynth
                  ↓
                Sound
```

## Accepted capabilities

The approved v0.4 scope is monophonic `AIR_INSTRUMENT`:

- `TWO_HAND` by default; `ONE_HAND` is an explicit option;
- NORMAL roles: Left = Expression, Right = Play; SWAPPED reverses them;
- Play-Hand global palm Y controls pitch; Expression-Hand global palm Y controls CC11;
- `OPEN_PALM` plays, `FIST` stops, `VICTORY` selects the next instrument,
  `INDEX_UP` toggles SCALE / CONTINUOUS;
- C Major SCALE or CONTINUOUS pitch across C3–C6;
- Piano, Violin, Acoustic Guitar Steel, Flute and Cello;
- separate `python -m musicpower.music_app` runtime with FluidSynth and an external GM SoundFont.

The accepted one-hand `python -m musicpower.app` remains unchanged. v0.4 uses
the accepted v0.1/v0.2 foundation and frozen deterministic gesture backend;
it requires no v0.3 data, ML artifact or empirical ML acceptance.

Authoritative planning documents:

- [Music Engine v0.4 design](2026-10-04-musicpower-music-engine-v0.4-design.md)
- [Music Engine v0.4 implementation](2026-10-04-musicpower-music-engine-v0.4-implementation.md)

## Required engineering

- Note On / Note Off lifecycle;
- no stuck notes;
- one-shot event semantics;
- continuous-parameter smoothing;
- instrument switching;
- tracking-loss safety.

This is the first milestone where physical-gesture-to-audible-sound latency
becomes a meaningful end-to-end metric.

## Status

**ACCEPTED** — automated code gate passed, H1 native audio passed and H2
real-camera/manual acceptance passed 18/18. See the
[v0.4 acceptance report](agent-reports/music-engine-v0.4-acceptance.md).

---

# 7. v0.5 — Final UI / Demo

## Goal

Prepare a coursework-facing interface and polish the integrated gesture and
music demonstration. Interface details receive their own specification;
personal profiles and a broad research platform are not required.

## Status

**ACCEPTED** — current and clean automated suites passed 1964 tests each;
user-confirmed H3 real GUI acceptance passed 22/22. See the
[v0.5 acceptance report](agent-reports/final-ui-v0.5-acceptance.md).

Planning documents:

- [v0.5 design](2026-10-06-musicpower-final-ui-v0.5-design.md).
- [v0.5 implementation plan](2026-10-06-musicpower-final-ui-v0.5-implementation.md).

---

# 8. v1.0 — Coursework Release

## Goal

Release the verified integrated MusicPower coursework prototype.

## Integrated architecture

```text
Vision Core
    +
Static Gesture Recognition
    +
Music Engine
    +
Final UI / Demo
```

## v1.0 acceptance requires

- every required coursework subsystem has an accepted contract;
- complete test suites for the required accepted coursework subsystems are green;
- clean installation / packaging is verified;
- no unresolved Critical/Important independent-review findings;
- manual end-to-end musical acceptance passes;
- measured coursework results are separated from assumptions;
- program/test documentation reflects the actual implementation;
- known limitations are documented.

Deferred v0.3 empirical ML validation and possible future work are not
prerequisites for this release. Trainable recognition remains an optional
experimental extension.

## Preparation status

- Reconciliation: **ACCEPTED**; see the
  [authority record](agent-reports/musicpower-reconciliation-acceptance.md).
- v0.3 empirical validation: **DEFERRED / OPTIONAL FOLLOW-UP**; it remains a
  separate experimental branch and is not a v1.0 acceptance blocker.
- Runtime measurement tooling M1: **ACCEPTED**.
- Performance real measurement: **OPTIONAL FOLLOW-UP / NOT_MEASURED**.
- Physical hand-to-speaker latency: **NOT_MEASURED**; requires external synchronization.
- Coursework documents: **ACCEPTED**, tracked, with 14 / 6 / 17 pages.
- Final manual hardware smoke on 2026-10-07: **12/12 PASS**, user-confirmed.

## Status

**READY**; published coursework v1.0 is identified by the annotated tag `v1.0`.

---

# 9. Dependency order

```text
v0.1 Vision Core
      ↓
v0.2 Gesture Engine
      ↓
v0.4 Music Engine
      ↓
v0.5 Final UI / Demo
      ↓
v1.0 Coursework Release
```

Gesture ML v0.3 is a separate code-complete experimental branch from the v0.2
foundation. Its real-data validation is deferred and is not a prerequisite for
Music Engine v0.4, Final UI / Demo v0.5 or the v1.0 Coursework Release.
No v0.3 implementation merge is required for the coursework path.

The sequence keeps coursework results measurable:

- ML in v0.3 is compared against the deterministic v0.2 baseline;
- musical latency is measured only after the audio engine exists;
- final validation uses already accepted engineering subsystems.

---

# 10. Versioning rule

A roadmap version identifies an **accepted project milestone**, not merely
files written by an agent.

For every milestone:

```text
Design
  ↓
Implementation Plan
  ↓
Agent Implementation
  ↓
Task Reviews
  ↓
Independent Whole-Stack Review
  ↓
Manual / Hardware Acceptance where applicable
  ↓
Merge to main
  ↓
Acceptance Record
```

Only after this sequence passes is the milestone considered accepted.

---

# 11. Change-control rule

The roadmap may change when implementation or experiments reveal a real
architectural issue.

A significant change must state:

- what changed;
- why;
- which milestone is affected;
- whether an accepted contract changes;
- what regression/revalidation is required.

Future milestones must not silently rewrite accepted earlier behavior.

---

# 12. Current project state

As of 2026-10-07:

```text
v0.1 Vision Core        ACCEPTED
v0.2 Gesture Engine     ACCEPTED
v0.3 Gesture ML         CODE COMPLETE / VALIDATION DEFERRED
v0.4 Music Engine       ACCEPTED
v0.5 Final UI / Demo    ACCEPTED
v1.0 Coursework Release READY
```

**MusicPower v1.0 Coursework Release** is ready for the final publication gates.
The [release report](agent-reports/musicpower-v1.0-release.md) records validation;
tag `v1.0` identifies the published release commit. Deferred empirical work
remains optional follow-up, with no completed measurement claimed.

---

# 13. Possible future work

The original broader research vision remains possible after the coursework
release. These ideas are optional and are not required milestones before v1.0:

- Drum Pad and Looper music modes;
- dynamic gestures and richer continuous controls, using trajectory rules or
  temporal models only when justified by measurement;
- personalization through explicitly labeled examples, calibration and
  versioned personal models with rollback;
- co-adaptive/continual learning, replay, forgetting control and evaluation
  of EWC as a candidate method;
- broader product and research validation, including robustness, usability,
  resource use and long-session studies.

Any future adaptation must preserve confirmed ground truth rather than
treating a model's own unconfirmed predictions as labels.
