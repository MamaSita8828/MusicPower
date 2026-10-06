# MusicPower performance measurement plan

This plan measures the accepted v0.5 GUI runtime without a participant study. One operator supplies a reproducible hand workload. It is ready for coordinator review, with instrumentation still proposed. No values below are measured results. Authority is `main d5a269fbb0b0b329072cb988a8e245a84a19efd9`, with unchanged accepted product/test bytes.

## Measurement boundaries

Use the real MainWindow, MusicSessionWorker, 10 ms worker timer, MusicSession, TwoHandTracker, controller and FluidSynth engine. A headless tight loop measures a different workload and must have a separate run kind. CPU includes GUI, camera thread, inference, native synthesizer threads and measurement overhead in the same PID. Monitor/helper CPU outside that PID is recorded separately if an external sampler is used.

All new wall durations use `time.perf_counter_ns()`. Preserve original camera observation seconds in their monotonic domain. The current interpreter reports 15.625 ms monotonic resolution and 100 ns perf-counter resolution; do not substitute ns units for real precision. [Python time APIs](https://docs.python.org/3.11/library/time.html#time.perf_counter_ns).

## Metrics and acquisition

| Metric | Point/API | Cadence | Unit/output |
| --- | --- | --- | --- |
| Camera publication rate | Committed `_sequence` changes; preferred per-publication probe after `_latest` assignment in `tracker.py:179–180` | Event every publication; 1 s bins | publications/s, camera events CSV and summary |
| Camera publication count | Unique `(session_id, sequence)` committed events | Every publication | integer |
| Successful processing rate | Successful non-None `MusicSession.process_latest()` return | Every call, count only non-None success; 1 s bins | completed frames/s |
| Consumed/attempted count | Non-None newer frame returned by `get_latest`; session accepts sequence | Every accepted sequence | integer; separate from success |
| No-frame polls | `process_latest()` returns None | Every call | count; never FPS |
| Sequence gaps | Accepted sequences, ordered per session | Every accepted frame | skipped publications count |
| Publication skips | Publication cohort reconciliation below | Per window/run | fraction [0,1] and counts |
| Camera read failures | Not exported by the preferred two camera probes; requires a separately reviewed read delegate/probe | If later enabled, every failed read | count; UNAVAILABLE in the minimal scope, separate from intentional skips |
| CPU process | `time.process_time_ns()` in target PID; or `GetProcessTimes` externally | Baseline plus 1 s samples | CPU ns; one-core-equivalent %, machine-normalized % |
| RAM RSS equivalent | Windows `GetProcessMemoryInfo.WorkingSetSize` | 1 s | bytes; render MB=bytes/1e6 and MiB=bytes/2^20 |
| RAM OS peak | `PeakWorkingSetSize`, separate from sampled peak | At start/end | bytes, process-lifetime peak |
| Start/stop durations | Lifecycle wrappers and direct/queued signal observers | Each start/stop | ms, lifecycle samples CSV |
| Stage durations | Perf-counter boundaries specified in latency plan | Every successfully reached stage | ms distribution; stratified by hands/command type |
| GUI poll/cycle duration | Worker poll entry/return, preview completed and main-window frame receipt | Each poll/frame where probed | ms, optional diagnostics |

Existing code has no exported GUI processing count, per-stage timestamps or exact publication timestamp. `_sequence` can be sampled under `_slot_lock` without copying a frame; such snapshots measure counter deltas over bracketed sample boundaries, not an exact timestamp per publication. The preferred complete plan adds only the proposed camera probes plus measurement-script wrappers. **Do not call get_latest solely to sample camera FPS**: it copies full pixels and adds avoidable measurement work.

## CPU and memory semantics

For consecutive valid samples with wall interval `dt=(p_i-p_(i-1))/1e9`:

```text
cpu_one_core_percent = 100 * (cpu_ns_i-cpu_ns_(i-1)) / (p_i-p_(i-1))
cpu_machine_percent = cpu_one_core_percent / machine_logical_cpu_count
```

One-core-equivalent utilization may exceed 100% because the process has multiple threads. Machine normalization uses all active logical CPUs; record CPU model, machine count, affinity/processor groups and any limit. An affinity-normalized value, if offered, must have a different name/denominator. The current environment reports 20 CPUs through os.cpu_count; future runs must resnapshot it.

For an external process sampler, `GetProcessTimes` provides user+kernel FILETIME counts in 100 ns units. `GetProcessMemoryInfo` gives working set and lifetime peak. Use a read/query process handle and verify PID plus creation time to detect PID reuse. Close the sampler handle on completion. [Microsoft process times](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes), [memory query](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo), [memory fields](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters).

Preferred zero-dependency Windows implementation: stdlib `time.process_time_ns`, `ctypes`, `os`. PowerShell `Get-Process` CPU and WorkingSet64 are an alternative external sampler when their sample timestamps/units and lifetime semantics are recorded. `resource.ru_maxrss` is not the recommended Windows RSS API.

psutil is absent from accepted pyproject and current venv. If portability warrants it later, install a pinned psutil only as a temporary measurement environment dependency, record it, and do not expand application dependencies. No package installation is part of R4.

The first CPU sample initializes the baseline; it is not a 0% utilization observation. Use actual sample intervals, never assume a delayed timer equals exactly 1 s. Pause/sleep, errors and partial final bins must be marked. RSS is a point observation; CPU utilization is an interval observation. CPU peak means peak sampled 1 s interval, not an instantaneous peak. OS peak working set includes startup and may predate the measured window.

## Latest-frame accounting

The camera begins at sequence -1 and first committed frame is 0. Every successful publication increments sequence once. A failed camera read creates no sequence. `_latest` always stores at most one frame; storing a newer frame replaces the previous slot even when the previous frame has already been consumed. Therefore:

```text
slot_replacements = max(0, publications_since_camera_start - 1)
interior_sequence_gaps = sum(max(0, consumed_seq[i]-consumed_seq[i-1]-1))
```

Slot replacements are not a loss/error count. Interior gaps count publications skipped by the session between consumed frames. Do not infer sensor/driver drops upstream of `read()` from these sequence values. They are application publication IDs.

For a bounded measurement window W=[a,b), define the publication cohort `Pub_W={seq: t_publish_perf_ns in W}`. Declare a separate reconciliation cutoff c≥b, normally confirmed session termination. Every fate below is assessed at that same c, and `unread_at_cutoff` means unread at c, not unread at b. Reconcile by sequence, not by subtracting different window counters:

```text
Pub_W = consumed_by_c_W + skipped_overwritten_by_c_W + unread_at_c_W
consumed_by_c_W = successful_by_c_W + failed_by_c_W + in_flight_at_c_W
```

Here consumed/successful mean the fate of publications belonging to Pub_W, even if consumption/completion occurs shortly after b but before c. A frame consumed in W but published before a is a carry-in and is excluded from this cohort. Processing throughput separately counts successful completions with `t_process_return in W`. Record c in run metadata; do not mix outcomes at b with outcomes at c.

A publication is definitely skipped when a later sequence is accepted by the session while that sequence was never accepted. The trailing latest frame is **unread/censored**, not silently a skip. At actual session close, remaining published frames never consumed before termination become `unread_at_stop`; keep that intentional boundary category. Record warm-up leading gaps, carry-in, post-window consumption and in-flight outcomes. No forced drain of old frames or change to normal consumption is allowed.

```text
finalized_skip_fraction = skipped_overwritten_by_c_W / (consumed_by_c_W + skipped_overwritten_by_c_W)
publication_not_consumed_fraction_at_cutoff = (skipped_overwritten_by_c_W + unread_at_c_W) / publications_W
```

The first metric excludes censored outcomes; the second is descriptive at the declared cutoff. Return null when denominator is zero. For a complete session report also show `(skipped + unread_at_stop)/publications` with its termination label. Successful/failed/in-flight classifications must reconcile; failed processing after consumption is not a camera skip. Telemetry overflow makes exact frame accounting INVALID.

## One short reproducible real-session procedure

Use approximately four minutes including preparation/stop; observation is 30 s warm-up plus 180 s measured work. No run is required today.

1. Preflight expected commit and source/assets hashes. Record interpreter/packages, Windows build, CPU, power plan/AC power, background workload, camera model/index/backend, actual frame dimensions, requested/reported FPS (if readable), audio driver/device/sample-rate/buffer settings where actually observable, SoundFont/model hashes. Unknown camera/audio values stay null. No assumption of 720p, 30 Hz, dsound, 512 samples or 44100 Hz.
2. Launch proposed measurement GUI launcher from a fresh process. Use actual MainWindow/worker factories with instrumented delegates. Camera/audio remain idle until Start. Use a temporary QSettings INI so the measurement does not overwrite the user's preferences. Keep normal app theme, 1440×900 window, visible preview and normal display scaling recorded. No screenshot/video capture during the primary performance run.
3. Select **AIR_INSTRUMENT, TWO_HAND, NORMAL, PIANO, SCALE**. Right Play hand and left Expression hand, both visible under steady room lighting. Expression at mid-height so note activation is audible. Keep camera position/distance stable. Fix Piano/SCALE throughout the primary run; VICTORY/INDEX_UP are separate optional runs.
4. Press Start once. Capture click-handler, worker entry, session.start entry/return, worker session_started observation, GUI RUNNING receipt, first completed camera frame and first completed Play-hand frame. Failure ends this attempt with an error record; do not replace it with a successful time.
5. Warm up for **30 s after GUI RUNNING**, not after process launch. Maintain two hands and slowly move Play vertically. Keep startup data separately. Resource samples run throughout, warm-up samples excluded from steady-state summaries.
6. Measure **180 s**, resource/counter aggregation every **1 s** and timing records on **every frame/command**. Six 30 s labeled workload segments: still open palm; slow vertical sweeps; alternate OPEN_PALM/FIST about every 2 s; continuous vertical sweeps while playing; remove/reintroduce Expression about every 5 s; remove/reintroduce Play about every 5 s. Maintain two hands except intentional removal segments. The observer marks real segment boundaries; it is a workload protocol, not gesture-recognition accuracy research.
7. At the planned endpoint press Stop; record actual window endpoint and actual duration if the operator is late. Preserve queued-stop wait, session.stop duration, worker session_stopped, thread finished and GUI READY. Close normally; verify owned camera worker and QThread finish. Report cleanup errors instead of hiding them. Never terminate a worker thread to improve timing.
8. Export JSON + CSV only after safe stop, outside the repository. Seal hashes and source manifest. Any startup failure, incomplete run, collector overflow or external interruption gets a quality/deviation record. Publish descriptions, not invented threshold verdicts.

ONE_HAND/NORMAL and TWO_HAND/SWAPPED, CONTINUOUS pitch or other instruments may be measured as separately labeled repeats only if needed. Do not silently combine modes or compare a real GUI run with a headless benchmark. One pilot run supports a description of this machine/workload; repeat runs later for stability, not an automatic full user study.

## Startup definitions

| Name | Exact interval |
| --- | --- |
| Process launch to GUI ready | Parent immediately before spawning process → child post-show/event-loop-ready marker; includes import/window work, not a camera session |
| GUI click to worker start | `_start_session` entry accepted in READY → worker start_session entry |
| GUI click to session_started observation | Accepted `_start_session` entry → same-worker-thread direct observer called by session_started signal |
| GUI click to RUNNING UI | Accepted `_start_session` entry → completion of MainWindow `_on_session_started` setting RUNNING |
| Session startup | `MusicSession.start` entry → successful return; includes files, audio/SoundFont, tracker/model, bootstrap, camera open/thread launch |
| Start to first processed frame | Accepted Start entry → first successful non-None process_latest return, any hand count |
| Start to first processed Play-hand frame | Accepted Start entry → first successful update with `routed_hands.play is not None` |
| Optional first stable gesture | Accepted Start entry → first stabilizer transition, named separately from first detected hand |
| Queued stop delay | Stop request/emission observer → session.stop entry |
| Session stop duration | session.stop entry → terminal STOPPED return or error |
| GUI stop to READY | Accepted Stop handler entry → `_on_thread_finished` completed with READY |

session_started occurs after camera start returns and before the polling timer starts; it does not wait for a hand frame. Missing hands are censored, not infinitely slow model startup. A fresh process with its first session is a **process-cold session start**. OS disk/model/camera caches are uncontrolled unless explicitly tested; never claim an OS-cold start or clear caches/reset devices for this plan. Start→Stop→Start is a warm process restart with a new MusicSession. Keep these cohorts separate.

## Summaries and output

JSON metadata and distributions follow `metrics-schema.json`. Raw sidecars use UTF-8 CSV, one header, relative paths and SHA256:

- `resource_samples.csv`: interval timestamps, CPU ns/deltas/percent, RSS bytes, counters and sample quality.
- `camera_events.csv`: acquired/published sequence and perf timestamps, read-failure/aborted-publication events if probes are enabled.
- `frame_samples.csv`: all reached stages, original monotonic observation seconds, completion status, hands/workload, command count.
- `command_samples.csv`: per-frame command ordinal/type and dispatch begin/return/error; bootstrap/shutdown labeled separately.
- `lifecycle_samples.csv`: Start/Stop/process/worker/GUI markers and errors.
- `gesture_events.csv`: candidate episode, first eligible retained observation, event frame and matched command where causally known.

Report total successful frames/actual measured duration as aggregate processing FPS. Show camera FPS separately. Also report mean, median, p95, minimum and maximum of valid 1 s rates. For responsiveness, include frame-completion interval p95/max and FPS p05/min; a high FPS p95 is not a worst-case delay metric. Do not average `1/dt` frame rates to estimate run throughput.

CPU mean is time-weighted or total CPU delta divided by total wall delta; median/p95/peak refer to valid sampled intervals. RSS mean is time-weighted over sampled holds, plus median/p95/sampled peak; OS lifetime peak is a separate field. Stage durations use mean, median, nearest-rank p95, min/max, n and failed/censored counts. For n observations sorted ascending, p95 is item `ceil(.95*n)`; n=0 produces null. A single startup trial remains one value with n=1; its p95 is not evidence of a stable startup tail. No statistical inference from autocorrelated frames is claimed.

Keep all warm-up/error/deviation samples available with labels. Collector overhead is not subtracted speculatively. Before real measurement, compare instrumented versus uninstrumented synthetic delegates for identical frame sequence decisions, exact command order and cleanup, and characterize instrumentation overhead. Report that separately from product performance.

## GPU and old targets

GPU is **NOT_REQUIRED**. Accepted TwoHandTracker creates a VIDEO HandLandmarker without an explicit GPU delegate; no PyTorch/ONNX GPU runtime or GPU-vs-CPU experiment is part of accepted main. This does not assert that GUI rendering or drivers use zero GPU. If a later profiling question requires GPU counters, record engine/device/PID attribution and classify them as optional diagnostics. Do not install nvidia-smi or resurrect the old two-platform experiment for R4.

≥30 FPS, CPU≤35% and RAM≤700 MB are OLD_PROJECT_TARGET. Retain them in a separate historical-target block only. Without matching camera/workload/CPU denominator/memory units, results are descriptive. The <50 ms old target belongs to an external latency plan, not to a FPS or software-dispatch PASS condition.
