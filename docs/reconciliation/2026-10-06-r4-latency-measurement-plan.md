# MusicPower latency measurement plan

The accepted prototype exposes observation time, not a complete latency trace. This plan separates single-frame software timing, multi-frame control response and physical motion-to-speaker latency. No latency number was measured by R4.

## Three distinct intervals

**A1 current-frame internal processing/dispatch:** acquired or consumed frame → tracking/rules/stabilizer/controller → software audio command return. It describes the work caused by an already available frame. The endpoint is native API return, not audible sound.

**A2 observed decision response:** first retained eligible observation of a new gesture/control change → stable event and causally corresponding command. It spans multiple frames and includes dwell/cadence. Its onset is first observed eligible input, not physical motion. It is internal software behavior and cannot stand in for B.

**B physical end-to-end:** physical pose/control transition → camera exposure/driver transport → latest-slot wait → hand processing/control policy → native synthesis/device buffering → loudspeaker acoustic output at a specified microphone position. It requires external synchronized recording or equipment.

Pitch/expression while OPEN_PALM is already stable follow a different response path from a newly activated gesture. Instrument attack envelope and Note Off decay also affect audible endpoints. Do not pool these as a single generic latency distribution.

## Existing timestamps and their meaning

| Existing field/point | Actual meaning | Limit |
| --- | --- | --- |
| `CameraFrame.timestamp_s` | `time.monotonic()` after successful read, before pixel copy and publication (`tracker.py:171–180`) | Not exposure, not exact publication, current clock quantized |
| `HandFrame.timestamp_s` | Same observation seconds (`two_hand_tracker.py:80–87`) | Not tracking completion |
| MediaPipe VIDEO integer milliseconds | Rounded observation ms with strict +1 progression if needed (`two_hand_tracker.py:50–63`) | API ordering value; not a clock measurement |
| HandFeatures timestamp / motion dt | Observation-driven features/differences (`vision/features.py`, `vision/motion.py`) | Not processing completion |
| GestureEvent/Update.timestamp_s | Input observation time (`gesture/stabilizer.py:64–69`) | Event completion and dispatch time unavailable |
| Controller input/state | Uses observation time for ordering/smoothing; MusicState has no timestamp | No generated/dispatch timing |
| `execute_music_commands` calls | Synchronous ordered backend calls (`music/audio.py:225–243`) | No trace, no DAC/speaker endpoint |
| GUI worker timer | 10 ms configured poll interval (`gui/worker.py:38`) | Not an actual latency measurement |

Source search found no production `perf_counter` timing in the accepted path. The Vision diagnostic app uses `time.monotonic` to calculate completion-interval FPS; GUI/MusicSession does not expose it.

Live clock snapshot: `monotonic=GetTickCount64`, resolution 15.625 ms; `perf_counter=QueryPerformanceCounter`, resolution 100 ns. Use `perf_counter_ns()` for **all new events across camera, worker and GUI threads**. Keep original seconds as a separate clock domain. Python documents these clocks as duration clocks with unspecified reference points. [Python 3.11 timing documentation](https://docs.python.org/3.11/library/time.html#time.monotonic).

Never directly compute `perf_counter_ns() - round(CameraFrame.timestamp_s*1e9)`. Using `monotonic_ns` for old-domain frame age is allowed but preserves the coarse resolution. A bracketed cross-clock calibration may be an explicitly approximate diagnostic with quantization/uncertainty; it is unnecessary when new camera probes use the same perf domain and must not be used to claim precise sub-50 ms physical latency.

## Minimal future instrumentation

Preferred future scope is one `scripts/measure_runtime.py`, one focused test file and a narrow optional probe interface in `src/musicpower/vision/tracker.py`. All aggregation, process sampling, wrapper installation, GUI adapters and serialization belong to the script. Only the camera's acquired/publication events need source hook placements; no distributed print/logging, MIDI changes, timing-policy edits or new production metrics package.

The coordinator may authorize the script/test-only subset first. That subset yields consumed-to-dispatch and stage durations, plus sampled publication counts, but must leave high-resolution acquired/published-to-dispatch distributions UNAVAILABLE. Full exact stage coverage requires approving the two camera probes. No such code was implemented by R4.

| Timestamp name | Point | Clock and aggregation |
| --- | --- | --- |
| `t_frame_acquired_perf_ns` | After successful read and stop check, before CameraFrame construction/copy; next candidate sequence recorded | perf_counter_ns; one camera event per acquired candidate |
| `t_frame_published_perf_ns` | Immediately after `_sequence/_latest` assignment under slot lock | perf_counter_ns; correlate committed publication by sequence |
| `t_consume_entry_perf_ns` | Entry to actual get_latest call | perf_counter_ns; include unsuccessful polls in separate counters |
| `t_frame_consumed_perf_ns` | get_latest returned a new copied frame; before tracking | perf_counter_ns; sequence from returned frame |
| `t_tracking_begin_perf_ns` / `t_tracking_end_perf_ns` | TwoHandTracker.process_bgr entry/return or error | perf_counter_ns; includes conversion, inference, validation; per-frame n/hands/status |
| `t_rules_end_perf_ns` | recognize_gesture or unknown_prediction return | perf_counter_ns; distinguishes normal and no-Play branches |
| `t_stabilizer_begin_perf_ns` / `t_gesture_end_perf_ns` | GestureStabilizer.update entry/return | perf_counter_ns; record raw/stable/event and existing observation timestamp separately |
| `t_controller_begin_perf_ns` / `t_commands_generated_perf_ns` | AirInstrumentController.update entry/return | perf_counter_ns; command tuple/count/type, state metadata |
| `t_dispatch_begin_perf_ns` / `t_dispatch_end_perf_ns` | Existing execute_music_commands entry/success/error return | perf_counter_ns; batch phase frame/bootstrap/shutdown |
| `t_command_begin_perf_ns` / `t_command_end_perf_ns` | Delegate AudioEngine command entry/return/error | perf_counter_ns; sequence + ordinal; record only commands actually called |
| `t_process_return_perf_ns` | Successful MusicSessionUpdate return after final frame copy | perf_counter_ns; throughput completion endpoint |
| `t_preview_end_perf_ns` | Worker role preview returned, before frame_ready emission | perf_counter_ns; optional GUI overhead, not audio timing |
| `t_frame_gui_received_perf_ns` | MainWindow receives frame_ready slot | perf_counter_ns; optional queue diagnostics; receipt is not display scanout |

`t_frame_acquired` is deliberately a **software read-return marker**. Exposure time still remains outside the trace. If stop aborts before committing publication, record acquired-but-unpublished rather than inventing a published ID. `t_frame_published` is captured under the existing slot lock, with lightweight event delivery after unlocking; events can arrive out of append order and are joined/sorted by timestamp and session/sequence.

Use preallocated bounded per-thread storage or another bounded lightweight sink; no disk IO, image copy, terminal logging or blocking callback in camera/worker stages. Serialize after stop. Preserve method return identity, command order, exceptions and best-effort cleanup. Explicitly record collector overflow and mark affected results invalid. No global time replacement, change of QTimer interval/type, or substitution of the frame observation timestamp.

## Derived internal durations

Only subtract timestamps in the perf-counter domain, matched to the same session/sequence. Convert ns→ms by /1e6.

```text
acquisition_to_publication = t_frame_published - t_frame_acquired
publication_to_consumption = t_frame_consumed - t_frame_published
get_latest_copy_and_lock = t_frame_consumed - t_consume_entry
tracking = t_tracking_end - t_tracking_begin
post_tracking_to_gesture = t_gesture_end - t_tracking_end
stabilizer = t_gesture_end - t_stabilizer_begin
controller = t_commands_generated - t_controller_begin
dispatch_batch = t_dispatch_end - t_dispatch_begin
consumed_to_dispatch = t_dispatch_end - t_frame_consumed
acquired_to_dispatch = t_dispatch_end - t_frame_acquired
published_to_dispatch = t_dispatch_end - t_frame_published
post_dispatch_copy = t_process_return - t_dispatch_end
```

Publication-to-consumption includes slot waiting, worker scheduling and the returned frame copy; it is not pure queue residence. No exact selection timestamp exists inside get_latest in the proposed two-probe scope. Nested durations such as stabilizer inside post-tracking-to-gesture overlap and must not be added twice. Direct endpoint subtraction is preferred to summing stage percentiles; in general, sum of stage p95 values is not end-to-end p95.

For a batch with no commands, record zero command count and wrapper overhead, but label **no dispatch**. Exclude empty batches from command-bearing latency distributions. A failed command yields a failed/censored record and only earlier successful per-command calls; no successful batch end. Tracking errors and InvalidLandmarks fallback have distinct outcomes. Startup bootstrap and shutdown commands never enter per-frame latency summaries.

Use n, mean, median, nearest-rank p95, min/max, status and missing/censored counts for each distribution. Stratify by hand presence, known/unknown gesture branch, command type, pitch mode and instrument/workload. Do not pool zero-work polls or commandless frames into Note On latency.

## Dwell and control response

Default activation dwell is 0.12 s; UNKNOWN release is 0.18 s. Source requires a continuing eligible candidate and advancing observation time. A known candidate interruption restarts the interval. Retain complete candidate episodes, including episodes interrupted or lacking an endpoint. A gesture event carries only its current observation timestamp.

Proposed script records raw prediction/score, effective eligibility, stable label, event, observation time and perf stage timestamps. Track candidate episode start from the retained trace or capture the accepted stabilizer's candidate observation start before it is cleared; verify equivalence with the default stabilizer in focused tests. Never simulate policy elapsed time from MediaPipe's adjusted ms.

For each attributable transition, join the first eligible candidate's acquired/consumed perf time, event-frame generated-command time and corresponding command API return. OPEN_PALM→NOTE_ON, FIST/UNKNOWN→NOTE_OFF when a note was active, and VICTORY→PROGRAM_CHANGE can be separate cohorts. INDEX_UP changes mode and may stop a note; absence of a Note On is not a failed mode change. Record unrelated expression commands separately rather than treating the first command in a batch as the gesture's response.

The 120/180 ms values are configured **observation-time policy**, not measured latency. They show why single-frame duration cannot substantiate new-gesture <50 ms. Smoothing tau=0.12 s is a response time constant, not a fixed 120 ms stage delay. Pitch scale hysteresis and expression hold/fade likewise require stimulus/endpoint-specific response measures. Do not tune these values to meet an old target within R4.

## Physical measurement requiring external setup

Use a synchronized motion/pose observation and acoustic recording, with calibrated alignment. A high-frame-rate video showing the hand plus a microphone recording the speaker on a common clock is one feasible method **only after verifying** timestamp synchronization, AV offset, buffering and uncertainty. A phone's advertised slow-motion FPS alone is not that verification. If a device cannot synchronously record sound in that mode, use a calibrated shared-trigger camera/audio interface or another synchronized recorder.

Define onset before collecting data:

- New-gesture onset: first physical frame meeting the predeclared eligible target pose/transition, with prior stable state stated. Optionally also report motion start as a separate endpoint; gradual human movement is not a single sharp trigger.
- Note On output: first reproducible acoustic onset above a predeclared background/envelope threshold at the recorded microphone position. Fix Piano/SoundFont/note/velocity/expression and do not compare it blindly with slow-attack strings.
- Pitch/expression response: change threshold in frequency/amplitude relative to the baseline; distinct from Note On. Note Off decay likewise has its own endpoint.

Record actual video frame period/exposure, audio rate, dropped recording frames, AV offset calibration, rolling-shutter/annotation uncertainty and acoustic path distance. Validate sync at start/end to detect drift. If an audio cable/loopback is used instead of a microphone, the endpoint is electrical/driver output and must be labeled separately from speaker/acoustic output. A software screen marker/audio loopback test omits physical gesture/exposure and cannot alone prove hand-to-speaker latency.

Proposed future pilot: a short calibration, 10 warm-up transitions and at least 100 attempted transitions per separately specified condition, preserving missed/misrecognized/no-sound outcomes. This is a descriptive pilot; the old methodology's 1000/100 placeholders are not automatically requirements. More events/repeats and an explicit uncertainty/confidence rule are needed for a strong p95 target claim. Do not discard slow or failed events; report response success rate and right-censored/no-response counts alongside successful-event latency.

External results must record a measured synchronization error budget. An interval estimate wider than the target margin cannot establish a <50 ms claim. No external setup or event sequence was run today.

## Old claims and proposed documentation update

Reject the statement that old `12 + 18 + 11.6` component estimates prove actual <48 ms. They belong to an earlier FIFO/MOG2/CNN/BiLSTM/audio-buffer concept; accepted main instead uses latest-frame/two-hand deterministic rules, observation-time dwell and direct native dispatch. Current source does not verify those stage bounds or audio settings.

Keep methodology §5.2's internal/external distinction, reproducibility and tail summaries. Replace its generic per-module clock plan with the domains and exact boundaries above. Split §9.2 Table 7 into internal-software distributions and external physical results, with unmeasured cells null. Preserve the NIR old <50/<48/<45 ms values only as OLD_PROJECT_TARGET/PROJECTED, never as prototype facts. Do not inherit GPU-vs-CPU or a universal perception-threshold assertion as this experiment's result.

Current result remains **INTERNAL LATENCY = PARTIAL; PHYSICAL END-TO-END = REQUIRES_EXTERNAL_MEASUREMENT; OLD <50MS CLAIM = UNVERIFIED**. Plan readiness is not implementation or empirical validation.
