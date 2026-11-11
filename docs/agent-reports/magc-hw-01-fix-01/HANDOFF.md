# MUSICPOWER — MAGC Agent B — HW-01-FIX-01

RESULT = PASS — targeted software repair and guarded regression only.
No camera, native audio, real model inference, hardware rerun or participant study.

BASELINE = actual uncommitted 375-file R1/R2-A/R2-B/FIX-01 candidate from independent
HW review, existing worktree `${USER_HOME}\.codex\worktrees\musicpower-magc-r1-agent-b\MusicPower`.
Historical HEAD/main `b4a7685c6a7ef31e3d7fbb456249bf12645459df`.
FIX-01 authority manifest `d94a9df7012106436a888d019205dc1b62d6cd5ec028761b3e35ca8ee452778b`.
Original HW evidence manifest `0df4a6a992e23226bd0c45677bc294f89efdf9de2bc7357d8f391e5a25a6a94f`.
Read both HW reports before edits; preimages.json binds all 375 candidate paths,
83 HW entries and 17 independent HW review entries. Old manifests remain historical
evidence; this repair's postimage manifest binds the authorized overlay.

SOURCE_INTEGRITY = PASS. 371/375 old files raw unchanged; exactly four authorized
existing mutations. All R1/R2-A 82 files, A/B/C/D, calibration, production adapters,
MusicSession/GestureStabilizer/GUI/Pad, public DTO/profile/dependencies/model and
old tests/data/evidence preserved. Canonical 251, R0 29, HW 83 and HW-review 17
entries verified unchanged, including manifest bytes. HEAD/main/tags unchanged.
Agent B sole mutation owner; internal reviewer read-only. Saved original bytes
of all four changed files under preimages/. No Git destructive operations or commits.

MUTATED_PATHS = existing:

- experiments/magc/live/runner.py
- experiments/magc/live/vision.py
- experiments/magc/live/__main__.py
- experiments/magc/LIVE.md

New helpers: live/shutdown.py, no_audio.py, metadata.py, bootstrap/sitecustomize.py.
New tests: test_magc_shutdown_repair.py, test_magc_no_audio.py, magc_worker_fakes.py.
New documentation/evidence only in this scoped directory. No changes to Recorder,
calibration importer, live audio executor or scientific parameters.

SHUTDOWN_LIFECYCLE = PASS SOFTWARE. Separate bounded control queue and stop-aware
data puts; parent drains/classifies while joining. Worker publishes stop ACK,
construction/start/frame/inference/resource close, feeder flush and process-exit
stages. Camera close remains before tracker close, in the owning child. Per-stage
entry/exit/errors are observable without changing production camera adapters.
The last ACK phase is an observable wrapper boundary, not an internal native stack.

NORMAL_DONE = PASS. Requires DONE, zero exit, no errors/queue/audit failure, no timeout
or force. Delayed terminal visibility after exit gets bounded drain grace. Slow fake
close (.65 s, longer than old .5 s budget) completes with resource close/flush ACKs.

WORKER_ERROR = PASS. ERROR and DONE are distinct; ERROR+DONE remains WORKER_ERROR.
Camera close exceptions preserve their reason and still attempt tracker cleanup.
Exit without DONE never becomes normal. A zero exit with missing terminal event
times out the terminal visibility boundary as SHUTDOWN_TIMEOUT.

FORCED_TERMINATION = PASS SOFTWARE. Default shutdown wait is 4.0 s: documented
camera.close joins .5+2.0 s plus 1.5 s engineering allowance for current work/tracker/
IPC. This is not a native execution guarantee. Timeout records exact last ACK phase;
SHUTDOWN_TIMEOUT and forced path are separate transitions. Reap budget 1 s, optional
kill join .2 s, drain grace .1 s. Unreaped/forced/timeout/error always incomplete.
A natural exit racing terminate OSError retains DONE/summary and stays abnormal;
force_requested is separate from successful terminate/kill invocation.

TERMINAL_EVENT_DRAIN = PASS. Classification occurs before recorder append and does
not stop when append fails. No recorder abort before terminal drain. Both channels
drained during wait and bounded after exit/force; feeder pressure test sends 400
messages and completes. Terminal events are also retained in shutdown quality.
Single-owner repeated stop and finish are idempotent; Recorder finalizes once.
The old forced-drain RECORDER_ERROR masking path no longer manufactures a terminal
Trial error merely because producer abort made post-stop append unavailable.

ROOT_CAUSE_PREVIOUS_HW_HANG = UNKNOWN

ROOT_CAUSE_EVIDENCE = historical parent .5 s forced path proven, but no child phase
ACK/native stack was captured. Camera adapter contains .5+2.0 s joins and native
release; tracker close/inference have no Python cancellation bound. New fake tests
prove supervision behavior/observability, not which call delayed old real runs.
No blame assigned to MediaPipe/OpenCV and no hardware rerun used to infer a cause.

NO_AUDIO_ISOLATION = PASS FOR THE CONTROLLED OWNED IMPORT/INITIALIZATION GRAPH.
Guard runs before native-capable imports in CLI/direct/Windows spawn; the child
site hook runs before caller-main reimport, failed bootstrap exits 78. Preloaded
forbidden Python modules or audio DLLs reject preflight before a recording starts.
Own loaded-library inspection uses OS process APIs, not audio initialization.
Parent/child receipts document checks and proof scope. Missing child receipt is
explicitly reported as unavailable, not independently attested child isolation.

PORTAUDIO_INITIALIZATION_GUARD = PASS. sounddevice and _sounddevice imports denied
before execution; optional sounddevice ImportError is supported by MediaPipe and
leaves audio_record.sd=None. ctypes audit and cffi.FFI.dlopen reject known audio
library loads before loader effects. Fake native-init markers never execute.
Tests cover preloaded module/native state, failed scan, attempted ctypes/CFFI load
and guarded MediaPipe import without resources. No Pa_Initialize or audio stream
was invoked to test rejection. FluidSynth/native audio path remains blocked.

HARDWARE_METADATA = PASS SOFTWARE. Additive quality_schema=MAGC_LIVE_QUALITY_V2,
hardware_status schema MAGC_HARDWARE_STATUS_V2. Separate CAMERA_HARDWARE,
MEDIAPIPE_RUNTIME, NO_AUDIO_MODE, NATIVE_AUDIO=NOT_RUN, PHYSICAL_AUDIO_LATENCY=
UNMEASURED. Camera status depends on observed stage/frame ACKs, not requested source
alone; close failure/timeout is distinct. Synthetic aggregate hardware stays NOT_RUN.
Legacy parser returns an explicitly unverified interpretation, retaining original
literal/digest. Old HW quality/manifest/journals were not rewritten.

DATASET_INTEGRITY = PASS. Original hash chain/completion loader preserved byte for
byte. Normal fake runs complete and accept/replay; ERROR/timeout/forced runs remain
incomplete and reject. Injected quality write/finalization failure cannot publish
complete. Finalization occurs only after producer outcome classification/drain.

NEW_TESTS = 27 passed, 11.44 s, exit 0.
TARGETED_REGRESSION = 899 passed, 103.89 s, exit 0:
665 existing focused +85 R1 +55 R2-A +44 R2-B +50 FIX-01.
FULL_REGRESSION = 2553 passed, 148.39 s, exit 0, final source hashes unchanged
throughout all checks. Guarded harness preserves no-audio bootstrap even where old
tests override subprocess PYTHONPATH. All resource tests use fakes; real MediaPipe
import only verifies optional audio disabled, no HandLandmarker/camera construction.
Initial 2552 run is intermediate, deliberately not final acceptance because the
terminate/exit race repair changed source while it ran. Exact logs/commands in
test-metadata.json; source-bound verification rejected that intermediate run.

DETERMINISM = PASS. Normal/slow/feeder fake recordings replay repeatedly through
independent A/B/C/D, selected C equals online, D-zero=C. Old B frozen equivalence,
calibration/recorder/safety/replay tests preserved and pass. No test tuning.

NEW_REGRESSIONS = none observed.
OPEN_DEFECTS = no confirmed open Critical/Important software defect in this scoped
repair; underlying old HW delay remains unlocalized and new hardware acceptance
NOT_RUN. Known synchronous live-audio executor blocker remains outside this repair.

KNOWN_LIMITATIONS = Python/native process shutdown is not safe native-call
cancellation. Forced termination does not prove graceful camera release or sound
silence. Timings are software budgets, not OS scheduling, damaged IPC, disk/power-loss
or hardware bounds. No-audio proof covers current controlled entry/import/native
load graph, not an adversarial process, arbitrary compiled extensions/native
injection or universal _cffi_backend.FFI sandboxing. Existing sounddevice path is
closed at imports as well as checked native loads. Previously initialized foreign
audio cannot be retroactively undone; preloaded state rejects. Use dedicated
no-audio processes. No physical latency/silence or scientific efficacy measured.

READY_FOR_INDEPENDENT_REVIEW = YES
READY_FOR_HARDWARE_RERUN = NO
READY_FOR_LIVE_AUDIO = NO
READY_FOR_PARTICIPANT_STUDY = NO

NEXT_ACTION = independent Agent E software acceptance of exact postimages and fault
evidence. A further hardware smoke requires a separate owner task/authorization
after acceptance. No R3, native audio, participants or hardware rerun starts here.
Commit/push/merge not performed.

## Reproduction and evidence

- [Exact repair diff](repair.patch), [preimage/ownership snapshot](preimages.json),
  [integrity receipt](integrity-after.json), postimages.sha256.json.
- [Plan](PLAN.md), [read-only internal review](REVIEW.md), [live contract](../../../experiments/magc/LIVE.md).
- [Initial shutdown RED](shutdown-red.txt), [no-audio RED](no-audio-red.txt),
  [terminal visibility RED](missing-terminal-red.txt), [race RED](terminate-race-red.txt).
- [New tests](new-tests.txt), [prior focused](targeted-regression.txt), [full](full-regression.txt), test-metadata.json.
- [Fault case summary](fault-runs/summary.json), [reproduction log](fault-reproduction.txt),
  seven original fake recording directories and online results under fault-runs/.
- guarded-test-processes.json records propagated Python child guards/postflight.

Software-only commands from worktree, existing interpreter, no installations:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONUTF8='1'
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONPATH="$PWD\experiments\magc\live\bootstrap;$PWD\src;$PWD"
& '${MUSICPOWER_ROOT}\.venv\Scripts\python.exe' -B -m pytest -q -p no:cacheprovider tests/test_magc_shutdown_repair.py tests/test_magc_no_audio.py
```

reproduce_faults.py --output <new-local-path> recreates only fake process/resource
faults, never real camera/model/audio. Existing output directories are rejected.
Fixtures are explicitly SIMULATED/FAKE_CAMERA_TRACKER_NO_HARDWARE even though the
camera code path is exercised via injection. They are not participant or real
hardware evidence. run_checks.py repeats full guarded checks and rewrites only
this repair's logs; preserve frozen evidence before rerunning it.
