# MusicPower — Roadmap to v1.0

**Date:** 2026-10-03  
**Status:** Project roadmap  
**Current accepted milestone:** Gesture Engine v0.2  
**Accepted v0.2 main:** `f69faf9b1be39800bd6c0295c01cdadffa30ac2a`

---

## 1. Purpose

This document defines the required coursework milestone sequence from
MusicPower Vision Core v0.1 to the v1.0 Coursework Release. The accepted
v0.1/v0.2 behavior remains the baseline for later work.

The roadmap defines scope and order, not final implementation details.
Each milestone receives its own design specification, implementation plan,
tests, independent review, and acceptance gate before the next milestone
is treated as authoritative.

Later milestones must not retroactively dictate implementation details of
earlier milestones unless a concrete integration defect or measured need
requires a documented contract change.

---

## 2. Milestone overview

| Version | Milestone | Main outcome | Status |
|---|---|---|---|
| v0.1 | Vision Core | Reliable hand tracking, features, motion, capture and storage | **ACCEPTED** |
| v0.2 | Gesture Engine | Deterministic recognition of four static gestures + UNKNOWN | **ACCEPTED** |
| v0.3 | Gesture ML | Coursework-sized static classifier compared with frozen v0.2 rules | **CURRENT** |
| v0.4 | Music Engine | Gesture-to-music state machine and audio output | **PLANNED** |
| v0.5 | Final UI / Demo | Coursework-facing interface, polish and demonstration | **PLANNED** |
| v1.0 | Coursework Release | Verified integrated coursework prototype | **TARGET** |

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

## Planned work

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

**CURRENT** — approved planning scope; not yet implemented or accepted.

---

# 6. v0.4 — Music Engine

## Goal

Turn semantic gesture state into an actual musical instrument.

## Architecture

```text
Gesture / Gesture Event / available HandFeatures
                  ↓
          Music State Machine
                  ↓
              MIDI control
                  ↓
             FluidSynth
                  ↓
                Sound
```

## Planned capabilities

Mappings are not frozen yet, but candidates include:

- open palm enabling note control;
- hand height controlling pitch;
- fist muting/stopping notes;
- victory changing instrument;
- finger spread controlling reverb;
- wrist rotation controlling pan.

## Required engineering

- Note On / Note Off lifecycle;
- no stuck notes;
- one-shot event semantics;
- continuous-parameter smoothing;
- instrument switching;
- audio-thread isolation;
- tracking-loss safety.

This is the first milestone where physical-gesture-to-audible-sound latency
becomes a meaningful end-to-end metric.

## Status

**PLANNED**

---

# 7. v0.5 — Final UI / Demo

## Goal

Prepare a coursework-facing interface and polish the integrated gesture and
music demonstration. Interface details receive their own specification;
personal profiles and a broad research platform are not required.

## Status

**PLANNED**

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
Trainable Recognition
    +
Music Engine
    +
Final UI / Demo
```

## v1.0 acceptance requires

- every required coursework subsystem has an accepted contract;
- complete deterministic and ML test suites are green;
- clean installation / packaging is verified;
- no unresolved Critical/Important independent-review findings;
- manual end-to-end musical acceptance passes;
- measured coursework results are separated from assumptions;
- program/test documentation reflects the actual implementation;
- known limitations are documented.

Possible future work is not a prerequisite for this release.

## Status

**TARGET**

---

# 9. Dependency order

```text
v0.1 Vision Core
      ↓
v0.2 Gesture Engine
      ↓
v0.3 Gesture ML
      ↓
v0.4 Music Engine
      ↓
v0.5 Final UI / Demo
      ↓
v1.0 Coursework Release
```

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

As of 2026-10-03:

```text
v0.1 Vision Core        ACCEPTED
v0.2 Gesture Engine     ACCEPTED
v0.3 Gesture ML         CURRENT
v0.4 Music Engine       PLANNED
v0.5 Final UI / Demo    PLANNED
v1.0 Coursework Release TARGET
```

The current planning milestone is:

**MusicPower Gesture ML v0.3**

---

# 13. Possible future work

The original broader research vision remains possible after the coursework
release. These ideas are optional and are not required milestones before v1.0:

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
