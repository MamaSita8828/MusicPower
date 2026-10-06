# MusicPower — Document / Prototype Reconciliation Design

**Date:** 2026-10-06
**Status:** Draft for user review
**Purpose:** reconcile the scientific/project documents with the actually implemented and accepted MusicPower prototype before v1.0 coursework release.

## 1. Authority hierarchy

For the final coursework package, factual claims about the prototype must follow this authority order:

1. accepted `main` implementation and accepted runtime behavior;
2. accepted implementation/design reports for v0.1–v0.5;
3. real automated/manual acceptance evidence;
4. experiment results actually measured;
5. earlier NIR/project documents only where they still match the implementation.

Early project documents are not allowed to override accepted implementation facts.

If an early document describes an unimplemented architecture, it must be labeled as:
- original design proposal;
- future work;
- deferred experimental direction;
rather than current implemented fact.

## 2. Decision labels

Every reconciliation item receives exactly one primary disposition:

### KEEP_ACTUAL_UPDATE_DOCS
The current implementation is accepted and should remain. Documentation is changed to describe it truthfully.

### IMPLEMENT_BEFORE_V1
A missing feature is sufficiently important to the coursework claim that it should be implemented before v1.0.

### MEASURE_VALIDATE
The implementation already exists or the claim is measurable, but evidence is missing. Add instrumentation/experiment and report the real result.

### DEFER_FUTURE
The feature/claim is nonessential for the coursework release and remains future work.

A secondary note may say:
- `EXPERIMENT_TOMORROW`
- `NO_USER_SESSION_REQUIRED`
- `REQUIRES_USERS`
- `DOCS_ONLY`
- `CODE_CHANGE_REQUIRED`

## 3. Reconciliation matrix

| Area | Early-document claim | Accepted prototype | Disposition |
|---|---|---|---|
| Camera buffering | FIFO depth 3 | one-slot latest-frame architecture | KEEP_ACTUAL_UPDATE_DOCS |
| Preprocessing | MOG2 + hand ROI | full-frame MediaPipe Hand Landmarker; no MOG2/ROI | KEEP_ACTUAL_UPDATE_DOCS |
| Hand count | mainly single-hand architecture | TWO_HAND + ONE_HAND; Play/Expression roles | KEEP_ACTUAL_UPDATE_DOCS |
| Landmark representation | 21 landmarks, wrist-relative normalization | 21 raw + normalized landmarks, geometric/motion features | KEEP_ACTUAL_UPDATE_DOCS |
| Static recognizer | MobileNetV3-Small, 18 classes | deterministic rule recognizer, 4 known gestures + UNKNOWN | KEEP_ACTUAL_UPDATE_DOCS |
| Dynamic recognizer | BiLSTM, 8 classes | not implemented | DEFER_FUTURE |
| Fusion CNN/BiLSTM | dynamic-priority fusion | not implemented | DEFER_FUTURE |
| Experimental ML | MobileNet/BiLSTM concept | v0.3 82-D feature vector + StandardScaler + sklearn MLP | KEEP_ACTUAL_UPDATE_DOCS + MEASURE_VALIDATE |
| Personalization | EWC + replay buffer + SQLite/JSON profile | not implemented | DEFER_FUTURE |
| Online learning | background update every 50 sessions | not implemented | DEFER_FUTURE |
| Rollback threshold 0.90 | implemented personalization guard | not implemented | DEFER_FUTURE |
| Accuracy 92.4% | projected/base target | not measured for current prototype | MEASURE_VALIDATE |
| ≥95% personalized accuracy | expected after 50 sessions | no implementation/evidence | DEFER_FUTURE |
| Open palm | hand height controls pitch | OPEN_PALM gates playing; Play-hand Y controls pitch | KEEP_ACTUAL_UPDATE_DOCS |
| Fist | mute/pause | Note Off / stop | KEEP_ACTUAL_UPDATE_DOCS |
| Victory | instrument selection | cycles 5 instruments | KEEP_ACTUAL_UPDATE_DOCS |
| Index-up | volume/velocity | toggles SCALE/CONTINUOUS | KEEP_ACTUAL_UPDATE_DOCS |
| Volume | index-up velocity | Expression-hand Y → MIDI CC11 | KEEP_ACTUAL_UPDATE_DOCS |
| Tempo | horizontal movement → BPM | no sequencer/tempo-controlled subsystem | DEFER_FUTURE |
| Reverb | finger spread → reverb | not implemented | DEFER_FUTURE |
| Pan | wrist rotation → pan | not implemented | DEFER_FUTURE |
| Mapping config | JSON-remappable gesture→parameter mappings | frozen mappings in controller | DEFER_FUTURE |
| Pitch range | MIDI 36–84 | C3–C6 / MIDI 48–84 | KEEP_ACTUAL_UPDATE_DOCS |
| Pitch modes | single mapping concept | SCALE C Major + CONTINUOUS pitch bend | KEEP_ACTUAL_UPDATE_DOCS |
| Audio stack | pretty_midi → FluidSynth 2.3 | direct pyFluidSynth 1.4 → FluidSynth 2.6.1 | KEEP_ACTUAL_UPDATE_DOCS |
| GUI framework | PyQt6 | PySide6 6.11.2 / Qt 6.11.2 | KEEP_ACTUAL_UPDATE_DOCS |
| UI layout | central video + left status + right gesture dictionary | single Soft Modern window: preview + right settings + bottom status cards | KEEP_ACTUAL_UPDATE_DOCS |
| Confidence feedback | green/red skeleton by confidence | Play/Expression role colors; no confidence visualization | KEEP_ACTUAL_UPDATE_DOCS |
| Audio feedback on mode switch | dedicated short confirmation tone | instrument/audio change itself; no dedicated beep | DEFER_FUTURE |
| Interactive onboarding | first-run gesture tutorial | not implemented | DEFER_FUTURE |
| Multi-hand semantics | future direction | already implemented Play/Expression two-hand control | KEEP_ACTUAL_UPDATE_DOCS |
| Latency <48/<50 ms | projected target | no rigorous end-to-end measurement | MEASURE_VALIDATE |
| Lighting robustness >90% | projected target | not measured | DEFER_FUTURE for v1.0 unless easy pilot is available |
| CPU/RAM/FPS | projected 30–35%, 600–700 MB, ≥30 FPS | not formally measured | MEASURE_VALIDATE |
| UX error reduction 25% | projected | not measured | DEFER_FUTURE |
| SUS / NASA-TLX | planned user-study metrics | not measured | DEFER_FUTURE |
| Open source / MIT | proposed open platform + plugin API | Git repository exists; plugin API not implemented | KEEP_ACTUAL_UPDATE_DOCS; verify/license separately |
| Plugin API | promised extensibility | no explicit plugin subsystem | DEFER_FUTURE |

## 4. What must NOT be implemented just to match old text

The following are explicitly not required before v1.0 unless the coordinator reopens scope:

- FIFO depth 3;
- MOG2;
- ROI cropping;
- MobileNetV3 static classifier;
- BiLSTM dynamic classifier;
- ONNX Runtime inference path;
- EWC;
- replay buffer;
- SQLite personalization profile;
- 50-session online adaptation;
- tempo control;
- reverb control;
- pan control;
- JSON gesture-mapping editor;
- onboarding tutorial;
- dedicated confirmation beep;
- plugin API.

Reason: these belong to an earlier conceptual architecture and would materially expand the project after v0.5 acceptance.

## 5. What should be measured before v1.0

### 5.1 v0.3 gesture ML — tomorrow

The real v0.3 architecture is the object of experimental validation:

```text
82-D static feature vector
→ StandardScaler
→ sklearn MLPClassifier (64, 32)
→ 4 known gesture classes
→ UNKNOWN by threshold
```

Required honest outputs:

- dataset/session counts actually collected;
- train/validation/test or S01/S02 split exactly as implemented;
- Accuracy;
- Macro-F1;
- 5×5 confusion matrix including UNKNOWN evaluation;
- frozen rules baseline on the same final evaluation data;
- MLP result on the same final evaluation data;
- no fabricated winner if evidence is weak;
- no claim of EWC/personalization.

The original 92.4% and ≥95% values are not inherited as results.

### 5.2 performance — can prepare today / measure without participants

Measure on the actual accepted v0.5 system:

- processing FPS;
- camera publication FPS if available;
- CPU average/peak;
- RAM average/peak;
- cold start time;
- optionally GPU usage;
- dropped/replaced frame behavior appropriate to latest-frame design.

Do not force old thresholds if measurement methodology differs.

### 5.3 latency — prepare instrumentation today

Instrument actual accepted stages using monotonic/perf-counter timestamps:

- camera frame timestamp;
- hand/gesture processing completion;
- MusicController command generation;
- audio command dispatch.

This is an internal software-path latency measurement.

It must be labeled separately from true physical end-to-end gesture→speaker latency, because software timestamps do not include all camera exposure/audio-device output delay.

A true <50 ms claim requires a suitable external measurement method.

## 6. Documentation updates required

### 6.1 NIR article

Revise all sections that describe the prototype as implemented.

Required changes:
- distinguish "initial proposed architecture" from "implemented prototype";
- replace MobileNetV3/BiLSTM current-implementation wording with actual rule recognizer + optional MLP experiment;
- move EWC/replay/50-session personalization to future work;
- replace FIFO/MOG2/ROI with latest-frame MediaPipe architecture;
- replace pretty_midi/PyQt6 with pyFluidSynth/PySide6;
- replace gesture mapping table with the accepted Air Instrument mappings;
- describe TWO_HAND/ONE_HAND, NORMAL/SWAPPED;
- describe SCALE/CONTINUOUS;
- describe the five instruments;
- describe accepted GUI structure;
- remove unverified metrics from factual result language;
- keep projected/hypothesis values only when explicitly labeled as projected.

### 6.2 Detailed system-description document

Convert it from an outdated "implementation description" into either:
- an updated actual architecture description; or
- a clearly labeled original design proposal.

Preferred: update it to the actual accepted architecture so coursework documents tell one consistent story.

### 6.3 Experimental methodology

Rewrite experiments around what exists.

Keep:
- reproducibility/version recording;
- Accuracy/Macro-F1/confusion matrix;
- latency methodology principles;
- performance measurements;
- explicit separation of forecast vs fact;
- protocol logging and deviations.

Replace/remove:
- MobileNetV3/BiLSTM-specific E1 procedure;
- EWC/replay H4/H5 as current implementation tests;
- server/client split if actual prototype is local;
- PyTorch/ONNX/pretty_midi/PyQt6 software table;
- 50-session claims as required prototype acceptance.

Any experiments not performed remain explicitly deferred, not filled with invented values.

## 7. New authoritative actual architecture

The coursework's factual architecture should become:

```text
RGB Webcam
→ LatestFrameCamera
→ MediaPipe Hand Landmarker (up to 2 hands)
→ HandFrame / normalized geometry
→ Hand Role Router

Play Hand
→ motion + feature extraction
→ deterministic Gesture Engine
→ temporal stabilizer

Expression Hand
→ global vertical position
→ expression control

Play position + stable gesture + Expression position
→ AirInstrumentController
→ MIDI-like MusicCommands
→ pyFluidSynth
→ native FluidSynth
→ General MIDI SoundFont
→ audio output

MusicSession
→ shared runtime lifecycle

PySide6 GUI
→ settings / embedded live preview / status
```

Optional experimental branch:

```text
stored gesture samples
→ 82-D feature vector
→ StandardScaler
→ sklearn MLP
→ comparison against deterministic rules
```

It is not the default runtime dependency.

## 8. Actual music-control table

The final documents should use this table:

| Input | Actual effect |
|---|---|
| OPEN_PALM | start/play current note |
| FIST | stop / Note Off |
| VICTORY | next instrument + its default pitch mode |
| INDEX_UP | toggle SCALE ↔ CONTINUOUS |
| Play Hand vertical position | pitch C3–C6 |
| Expression Hand vertical position | MIDI CC11 expression/volume |
| Expression Hand absent briefly | hold last expression |
| Expression Hand absent longer | fade toward 0 |
| Play Hand sustained loss | stop after stabilizer release |
| ONE_HAND | fixed expression 100/127 |
| SWAPPED | left/right Play/Expression roles reversed |

Pitch:
- SCALE = C Major, C3–C6;
- CONTINUOUS = anchor F#4 / MIDI 66 with ±18 semitone bend.

Instruments:
- Piano;
- Violin;
- Acoustic Guitar;
- Flute;
- Cello.

## 9. Research claims policy

For v1.0, every quantitative statement must be one of:

### MEASURED
Actually measured on the current prototype, with procedure and evidence.

### PROJECTED
From design/literature, explicitly labeled "expected/projected".

### LITERATURE
Reported by another source and attributed to that source.

Never convert PROJECTED/LITERATURE numbers into MusicPower prototype results.

## 10. Work packages

### R1 — Actual Architecture & Technology Stack

Research-only/document-analysis task.

Produces:
- actual architecture diagram/spec text;
- actual module table;
- actual dependency/technology table;
- list of outdated architecture statements in NIR and detailed description.

No source-code mutation.

### R2 — Music Mapping & UI Reconciliation

Research-only/document-analysis task.

Produces:
- authoritative gesture/music table;
- old-vs-new mapping comparison;
- exact NIR sections/tables that must change;
- actual v0.5 UI description.

No source-code mutation.

### R3 — Experimental Methodology Reconciliation

Research-only/document-analysis task.

Produces:
- revised hypotheses that can honestly be tested;
- tomorrow's v0.3 data-collection protocol;
- exact metrics and split;
- experiments to keep/defer/remove;
- no fabricated results.

No source-code mutation.

### R4 — Performance / Latency Measurement Preparation

May inspect source and propose instrumentation.

Produces:
- current measurable points;
- exact measurement procedure;
- required scripts/tests/instrumentation plan;
- distinction between internal software latency and physical end-to-end latency.

No product mutation until coordinator approves the measurement plan.

## 11. Parallelization

R1–R4 may run in parallel because they are analysis-only and have no mutation ownership conflicts.

Their outputs are reconciled by one final coordinator pass before:
- editing NIR/docx files;
- changing methodology;
- adding measurement instrumentation;
- collecting v0.3 data.

## 12. Exit criteria for reconciliation

Reconciliation is complete when:

1. every major NIR claim has a disposition;
2. actual architecture is documented;
3. actual music mapping is documented;
4. v0.3 tomorrow protocol is frozen;
5. performance/latency measurement plan is frozen;
6. no unverified projected number is treated as a prototype result;
7. no large old architecture subsystem is implemented merely to match stale prose;
8. documentation-edit scope for v1.0 is explicit.
