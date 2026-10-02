# MusicPower — Roadmap to v1.0

**Date:** 2026-10-02  
**Status:** Project roadmap  
**Current accepted milestone:** Vision Core v0.1  
**Current main:** `d631496eacb0c5d9f53caaaa37ee89785bc2ba4e`

---

## 1. Purpose

This document defines the planned milestone sequence from the accepted
MusicPower Vision Core v0.1 to the first integrated v1.0 release.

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
| v0.2 | Gesture Engine | Deterministic recognition of four static gestures + UNKNOWN | Design prepared |
| v0.3 | Gesture ML | Trainable static-gesture classifier compared with v0.2 baseline | Planned |
| v0.4 | Dynamic & Continuous Gestures | Dynamic gestures and continuous control signals | Planned |
| v0.5 | Music Engine | Gesture-to-music state machine, MIDI/FluidSynth and audio output | Planned |
| v0.6 | Personalization | User-specific calibration and personal models | Planned |
| v0.7 | Co-adaptive Learning | Safe continual learning, replay, forgetting control and rollback | Planned |
| v0.8 | Product & Research Validation | Full user-facing product shell and research validation | Planned |
| v1.0 | Integrated Release | Accepted integrated MusicPower system | Final target |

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

## Planned capabilities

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
small classifier
      ↓
GesturePrediction
```

## Planned work

- define train/validation/test data separation;
- create a small classifier, initially likely an MLP;
- train only on accepted feature vectors;
- preserve the v0.2 output contract;
- compare against deterministic rules;
- measure accuracy, macro-F1, confusion matrix, UNKNOWN behavior, inference time and per-user variation;
- decide whether ML replaces, complements or falls back to the deterministic baseline.

## Non-goals

- continual learning;
- EWC;
- music.

---

# 6. v0.4 — Dynamic & Continuous Gestures

## Goal

Extend interpretation from static hand pose to motion over time.

## Candidate dynamic gestures

```text
Swipe Left
Swipe Right
Move Up
Move Down
Rotate CW
Rotate CCW
```

The final vocabulary is frozen only in the v0.4 specification.

## Continuous signals

Potential controls include:

- wrist position;
- velocity;
- direction;
- finger spread;
- palm/wrist rotation;
- other stable geometric signals justified by measurement.

## Architecture

```text
HandFeatures(t-N ... t)
        ↓
Temporal Gesture Engine
        ↓
Dynamic Gesture

HandFeatures(t)
        ↓
Continuous Control Extractor
        ↓
Continuous Parameters
```

v0.4 should test whether deterministic trajectory rules are sufficient
before adopting GRU/TCN or another temporal ML method.

---

# 7. v0.5 — Music Engine

## Goal

Turn semantic gesture state into an actual musical instrument.

## Architecture

```text
Gesture / Gesture Event / Continuous Control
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
- wrist rotation controlling pan;
- dynamic movement controlling tempo or musical events.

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

---

# 8. v0.6 — Personalization

## Goal

Adapt the recognizer to a specific user using explicitly labeled examples.

## Planned capabilities

- user profiles;
- explicit gesture-training mode;
- Space-triggered labeled examples;
- personal calibration;
- personal thresholds and/or classifier weights;
- user-specific validation data;
- model/profile versioning;
- rollback to a previous personal configuration.

## Principle

A model must not use its own unconfirmed prediction as ground truth.

Automatic continual adaptation is deferred to v0.7.

---

# 9. v0.7 — Co-adaptive Learning

## Goal

Evaluate and implement safe incremental adaptation over repeated user
sessions while controlling catastrophic forgetting.

## Candidate methods

At minimum compare:

```text
A. No adaptation
B. Naive fine-tuning
C. Replay
D. Replay + EWC
```

Other continual-learning methods may be added only if justified by the
v0.7 research design.

## Required measurements

- user-specific accuracy before/after adaptation;
- base/general accuracy;
- forgetting;
- rollback reliability;
- training time;
- resource use;
- effect on realtime processing.

EWC is a candidate method, not an assumed mandatory solution.

---

# 10. v0.8 — Product & Research Validation

## Goal

Turn the engineering prototype into a complete user-facing experimental
product and perform the full planned study.

## Product work

- full GUI;
- onboarding;
- calibration flow;
- gesture configuration;
- personal profiles;
- visual/audio feedback;
- diagnostics;
- user-facing settings;
- packaging for Windows;
- experiment/export tooling.

## Research work

Candidate evaluation areas:

- gesture accuracy;
- UNKNOWN behavior;
- lighting robustness;
- dynamic recognition;
- gesture-to-sound latency;
- personalization benefit;
- forgetting;
- usability;
- CPU/RAM/GPU use;
- long-session stability.

All numeric targets must be measured rather than copied from the original
concept document.

---

# 11. v1.0 — Integrated Release

## Goal

Release the first fully integrated accepted MusicPower system.

## Integrated architecture

```text
Vision Core
    +
Static Gesture Recognition
    +
Dynamic / Continuous Gesture Engine
    +
Trainable Recognition
    +
Music Engine
    +
Personalization
    +
Co-adaptive Learning
    +
Full User Interface
```

## v1.0 acceptance requires

- every subsystem has an accepted contract;
- complete deterministic and ML test suites are green;
- clean installation / packaging is verified;
- no unresolved Critical/Important independent-review findings;
- manual end-to-end musical acceptance passes;
- research measurements are separated from assumptions;
- program/test documentation reflects the actual implementation;
- known limitations are documented.

---

# 12. Dependency order

```text
v0.1 Vision Core
      ↓
v0.2 Deterministic Static Gestures
      ↓
v0.3 Static Gesture ML
      ↓
v0.4 Dynamic / Continuous Gestures
      ↓
v0.5 Music Engine
      ↓
v0.6 Personalization
      ↓
v0.7 Co-adaptive Learning
      ↓
v0.8 Product + Research Validation
      ↓
v1.0 Integrated Release
```

The sequence keeps each research claim measurable:

- ML in v0.3 is compared against the deterministic v0.2 baseline;
- dynamic recognition is proven before musical use;
- musical latency is measured only after the audio engine exists;
- personalization is validated before continual learning;
- EWC is evaluated rather than assumed;
- final validation uses already accepted engineering subsystems.

---

# 13. Versioning rule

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

# 14. Change-control rule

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

# 15. Current project state

As of 2026-10-02:

```text
v0.1 Vision Core          ACCEPTED
v0.2 Gesture Engine       DESIGN STAGE
v0.3 Gesture ML           PLANNED
v0.4 Dynamic Gestures     PLANNED
v0.5 Music Engine         PLANNED
v0.6 Personalization      PLANNED
v0.7 Co-adaptive Learning PLANNED
v0.8 Product/Research     PLANNED
v1.0 Integrated Release   TARGET
```

The next implementation milestone is:

**MusicPower Gesture Engine v0.2**
