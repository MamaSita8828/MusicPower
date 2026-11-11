# MAGC R2-B experimental local infrastructure

R1 и R2-A продолжаются в существующем uncommitted candidate; прежние source/tests/
evidence не меняются. Все новые компоненты находятся в `experiments/magc/live`.
Это software infrastructure, а не приёмка камеры/звука/участников.

## Безопасный порядок запуска

В этой задаче выполняются только synthetic/simulated tests. Camera и hardware
помечаются NOT_RUN. Подготовленные команды для последующего локального оператора:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = "$PWD\src;$PWD"
$pythonMagc = '${MUSICPOWER_ROOT}\.venv\Scripts\python.exe'
# 1. Targeted tests (camera/device APIs are not called):
& $pythonMagc -B -m pytest -q -p no:cacheprovider tests/test_magc_live_recording.py tests/test_magc_live_engine.py tests/test_magc_live_audio.py tests/test_magc_live_runner.py
# 2. Simulated observation producer emits six OPEN frames then stalls, no audio:
& $pythonMagc -B -m experiments.magc.live --source simulated --policy C --duration 0.7 --output docs/agent-reports/magc-r2-b/simulated-run
# 3. Offline round-trip, never interpreted as live/physical latency:
& $pythonMagc -B docs/agent-reports/magc-r2-b/replay_and_verify.py docs/agent-reports/magc-r2-b/simulated-run --output docs/agent-reports/magc-r2-b/replay
```

Use a new output directory per recording; existing directories are not overwritten.
Separate `--source blocked` intentionally hangs a spawned vision process after
six frames. The supervisor still issues timeout cleanup. Forced worker termination
marks producer completeness unknown, so the recording is INCOMPLETE and CLI exit 2.
This fault run is diagnostic, not a valid study recording.

After software review, an operator can run the prepared **no-audio** camera path:

```powershell
& $pythonMagc -B -m experiments.magc.live --source camera --model C:\path\hand_landmarker.task --camera 0 --policy C --duration 10 --output C:\local\magc\new-no-audio-run
```

This command is documented, not executed in R2-B. Use a local existing `.task`;
no download/cloud upload occurs. Policy choices A/B/C/D use the same production
recognizer defaults and AIR ONE_HAND/NORMAL routing. D defaults to zero offsets;
`--policy D --calibration-report <approved R2-A report.json>` applies bounded
frozen offsets after source-hash checks. No learning occurs during capture.

`--audio` returns **BLOCKED_FOR_LIVE_AUDIO** before any camera/recording/backend
creation. There is no flag pretending that owner permission has been granted.
A controlled local audio smoke requires a separate owner-authorized task, measured
backend/deadline acceptance and independent safety review. Current real backend
adapter is synchronous; a blocked native call could block its executor. That
independence has not been established, therefore it is not enabled for live audio.

## Data flow and independent clock

The parent owns `Engine → unchanged R1 Trial → policy/controller/mapper → common
safety → virtual executor`. A separate Windows spawn process owns
`LatestFrameCamera → TwoHandTracker → HandRoleRouter → MotionEstimator →
extract_features → recognize_gesture`. Production classes/functions are reused
without source changes. No camera lock/inference/backend work runs in the parent's
10 ms target service loop. A blocked vision process, including native/GIL hangs,
cannot hold the parent's interpreter or state lock.

The parent services a real monotonic clock independently of observations; target
period .010 s is not an upper bound on scheduling/dispatch delay. Each actual tick
and policy-availability arrival is recorded. Source timestamps are camera-read
proxies relative to the same parent origin, not exposure/physical gesture onset.
Recognizer start/end/availability and CPU duration are separate from parent
arrival, queue delay, engine thread CPU and dispatch acceptance. Accelerated replay
reuses recorded t/r and ticks; replay CPU speed is never a live latency estimate.

R1 sensor ≥.200 and observed no-hand ≥.180 deadlines, equal-time/age/epoch rules
are unchanged. No new frame creates only clock ticks, never fictitious UNKNOWN.
A new actual frame without valid Play hand produces UNKNOWN; invalid landmarks
also have an explicit diagnostic. Frames with age>.200 are recorded and dropped
by common ingress. Sequence gaps/duplicates remain visible. Terminal stop/error
revokes hardware adapters before cleanup; late messages cannot open a note.

The supervisor consumes at most one worker message per cycle. Latest-camera
overwrites are visible through sequence gaps. The interprocess queue is bounded;
backpressure blocks only vision, allowing sensor timeout. Post-stop messages are
retained as diagnostic records and classified. Worker ERROR, abnormal exit,
missing DONE or forced termination prevents a successful complete recording.

## Local technical recorder

One asynchronous writer owns JSONL IO. The engine uses nonblocking queue append;
queue overflow or IO failure causes terminal cleanup and explicit incomplete
recording. Journal entries have contiguous index, previous hash and SHA256 of
canonical body. A final manifest binds count, chain end and journal bytes; quality
JSON is also hash-bound. Missing/tampered/truncated/reordered chains or incomplete
manifests are rejected. No append/resume/overwrite of an earlier recording.
Checksums provide integrity checking, not proof of authentic sensor provenance.

Header records recording/session namespace, policy/offsets, configuration, source
hashes, model hash (camera mode), schema and SIMULATED/LIVE_LOCAL provenance.
Default recording/session IDs are independent UUID pseudonyms; Python/library
versions and shared monotonic origin are recorded with the configuration.
Each observation stores stream/capture epoch/sequence, source t, parent arrival r,
raw gesture label, geometry score, four finger states and Play-hand presence.
Timing records include source gap, frame age, dropped-before count, recognizer
timing/CPU and engine CPU. Outputs contain policy decisions, action events, safety
interventions, epoch, ordered commands and virtual dispatch outcome. Quality
reports observed processed FPS/intervals, sequence gaps/stale/invalid observations,
CPU, safety interventions, dispatch failures and worker/recording completeness.

For ONE_HAND AIR the renderer consumes five float32 palm y samples. Those exact
samples are stored; replay builds a render-input proxy HandFrame that preserves
the exact `global_palm_y` result. It does not claim to reconstruct a hand pose.
The frozen cached GesturePrediction is replayed directly; feature inference is
not re-run from proxy geometry. This avoids storing full landmarks or images.

Raw video, images, names and automatic cloud transfers are absent. `--record-video`
is explicitly blocked pending separate owner authority/implementation. Data is
local, participant_id=null for these local smoke tests; recording IDs are
pseudonymous local identifiers. Pseudonymization is not anonymity. Consent,
retention duration/access and deletion rules must be set before any participant
collection; there is no participant-study launch command or automatic deletion.

## Executor safety and limitations

`HardwareExecutor` accepts an already-initialized injected backend; it creates no
device by itself. Full batch/epoch/channel/order validation happens before backend
effects. Its note ledger changes only after API success. Unknown failed NOTE_ON
is tracked separately for cleanup. Failures/partial batches latch INDETERMINATE
and revoke new notes. Cleanup attempts NOTE_OFF, ALL_NOTES_OFF, bend reset and
backend close even if a preceding cleanup call fails. Command attempts record
actual monotonic API start/end and success/failure, separate from logical r.
Unit tests use fake backends only; API success is not acoustic silence.

The CLI uses only VirtualExecutor and no audio backend. A native backend hang,
stopped process/OS or hardware disconnection has no mathematical Note Off bound
here. Future audio integration needs independently serviced timer/executor, queue
cancellation/epoch checks at the physical call, measured scheduling/dispatch
budgets and blocked-backend recovery. Physical action-to-sound latency remains
UNMEASURED, regardless of clean virtual ledgers.

## Acceptance boundary

Software replay/fault/lifecycle tests do not establish real camera compatibility,
MediaPipe throughput, audio-device reliability, consent or participant usability.
Hardware checks are NOT_RUN. READY_FOR_PARTICIPANT_STUDY=NO; no MAGC efficacy or
publication-study claim is made. The next step is independent review of this
candidate and a separately authorized no-audio local camera check.

## HW-01-FIX-01 software repair (supersedes earlier startup/shutdown notes)

Hardware rerun is **not authorized by this repair**. The previous camera datasets
remain immutable/incomplete; their precise native hang cause remains UNKNOWN.

All experimental entry paths now install the no-audio guard before native-capable
imports. `run_session` also prepares a child interpreter site hook before Windows
spawn can reimport caller main. Bootstrap failure exits 78, without starting a
recording; direct preflight failure raises NO_AUDIO_* before creating its directory.
Preloaded forbidden Python modules and loaded PortAudio/FluidSynth libraries are
rejected. Optional sounddevice raises ImportError before module execution (the
MediaPipe-supported sd=None path). Native ctypes audit and CFFI load wrappers reject
known audio-library loads. Parent/worker receipts state the checks and barriers;
they are evidence for this controlled import/native-load graph, not OS sandboxing
against arbitrary foreign native code or a retroactive undo of earlier audio init.
Only VirtualExecutor is used. Native/live audio remains BLOCKED_FOR_LIVE_AUDIO.

There are now separate bounded observation and control queues. Control records
identify inference, frame polling, camera/tracker construction/start/close, stop
acknowledgement, data feeder flush and pending process exit. Data puts are stop-aware.
The parent drains/classifies both queues while joining, before recorder abort.
DONE and ERROR are retained independently from append success; ERROR+DONE is an
error outcome. Queue visibility after process exit gets a bounded drain grace.
Repeated stop and finalization are idempotent on the single-owner supervisor.

The default total worker wait is 4.0 s: owning camera.close documents .5+2.0 s
bounded joins, leaving 1.5 s for current work/tracker/IPC. This is an engineering
failure budget, not a bound on native release/inference/landmarker.close. A timeout
records the last acknowledged wrapper phase, SHUTDOWN_TIMEOUT and, when required,
FORCED_TERMINATION. Terminate/reap has a separate 1 s budget, kill gets .2 s, drain
grace is .1 s. Unreaped/forced/missing-terminal/error outcomes cannot complete.
No stage ACK can identify a blocked internal native subcall inside camera.close;
the phase is the exact observable wrapper boundary, not a fabricated native stack.
OS scheduling, IPC corruption/OS failure and filesystem stalls are not hard-time
guarantees. Termination does not prove graceful release or physical sound silence.

Quality uses additive `quality_schema=MAGC_LIVE_QUALITY_V2` and a versioned
`hardware_status` with CAMERA_HARDWARE, MEDIAPIPE_RUNTIME, NO_AUDIO_MODE,
NATIVE_AUDIO=NOT_RUN and PHYSICAL_AUDIO_LATENCY=UNMEASURED. Camera status depends
on observed initialization/frame/cleanup ACKs, not merely requested source. The
legacy aggregate hardware remains NOT_RUN for synthetic sources, and becomes
CAMERA_HARDWARE_<status> for camera requests. A missing worker guard receipt is
reported explicitly, never upgraded to independently attested child isolation.
metadata.parse_hardware_status interprets old quality without modifying it.
Existing header/journal/manifest and FIX-01 strict completeness contracts remain
compatible; policies, calibration and production adapters are unchanged.

Software tests use fake camera/tracker/resources and controlled spawn processes.
Use the guarded bootstrap for collection before importing MediaPipe dependencies:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONPATH="$PWD\experiments\magc\live\bootstrap;$PWD\src;$PWD"
& $pythonMagc -B -m pytest -q -p no:cacheprovider tests/test_magc_shutdown_repair.py tests/test_magc_no_audio.py
```

No camera/audio/model inference is performed by these tests. Real MediaPipe is
imported only under the guard to verify optional audio is disabled; fake trackers
replace its constructors in lifecycle tests. Full-suite harness additionally
preserves the bootstrap when older tests override child PYTHONPATH. Existing
synthetic block hook remains explicitly SIMULATED, not a real camera-stall proof.
