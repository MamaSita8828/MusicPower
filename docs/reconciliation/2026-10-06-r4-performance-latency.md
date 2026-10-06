# MusicPower R4 performance and latency measurement preparation

Agent R4 completed the source and document reconciliation and prepared a measurement plan. No runtime performance or latency result was collected. Internal timing is **PARTIAL in the accepted code**: frame observation timestamps and sequence numbers exist, but completion timestamps and an exported telemetry stream do not. Physical hand-to-speaker latency requires an external synchronized measurement.

The next action is coordinator review of the proposed measurement scope. No source change, hardware run, document rewrite, or Git publication follows automatically from this report.

## Authority and integrity

| Item | Verified authority |
| --- | --- |
| Repository | `C:\Users\isari\Cursor\MusicPower` |
| Branch and HEAD | `main`, `d5a269fbb0b0b329072cb988a8e245a84a19efd9` |
| Local main and origin/main ref | Both equal expected HEAD; no network fetch performed |
| Accepted v0.5 code baseline | `f9dda581739a59601e73f75337d64dbaf3a9a36b` |
| Product baseline comparison | `git diff --exit-code f9dda581… HEAD -- src tests pyproject.toml .gitignore` returned 0 with no diff |
| Tracked dirty state | Clean; staged and unmerged empty |
| Existing untracked state | 11 paths: reconciliation draft, eight old diff/manifest files, two DOCX sources |
| Byte authority | `evidence/preflight.json`: 121 tracked/untracked files plus model, SoundFont and external NIR hashes |
| Postflight | PASS: `evidence/integrity.json`, all 121 file hashes, assets/NIR, Git state and index bytes unchanged |

The reconciliation spec is an existing **untracked draft**, read at its actual bytes. This report prepares its R4 work package; it does not approve or freeze the draft. Source authority wins where earlier project prose differs.

## Documents inspected

DOCX sources were read through OOXML text extraction, including table cells and available footnote/endnote text. References below use document section/table names and reproducible extraction lines, not unverified page numbers. No DOCX was rewritten or delivered.

| Source | Location and SHA256 |
| --- | --- |
| Reconciliation design | repo `docs/2026-10-06-musicpower-reconciliation-design.md`; exact hash in preflight |
| Old methodology | repo `docs/Методология_эксперимента_шаблон.docx`; `1e9a39a9e0af31b42b00f79818d1b60aeef85793aa16dc8ee952265d5235c78b` |
| NIR article | `C:\Users\isari\Downloads\Telegram Desktop\НИР_Примова_Муктарканова_КоадаптивныеМузСистемы_final.docx`; `32ab2632d7e5eb63e853352a4bcaa8844449bdb038b881aa40186a96e540216e` |
| Old system description | repo `docs/Коадаптивная_музыкальная_система_описание.docx`; `e4545ffd2c0f500a2d7843c9edcffea0a78e614eb17aa3e78fffc58c80ce67bd` |
| Accepted reports | `docs/agent-reports/final-ui-v0.5-acceptance.md`, `final-ui-v0.5-agent-i-final.md`, `final-ui-v0.5-agent-b.md` |

The current acceptance record reports 1964 PASS in current/clean environments and user-confirmed H3 22/22. These are existing acceptance evidence, **not tests or hardware checks rerun by R4**, and they contain no measured latency result. Product/configuration/test bytes were compared directly to the accepted code head before reusing the architecture.

## Actual timing path

Module references below are under canonical `src/musicpower/`; test and document references are relative to the repository above.

1. `vision/tracker.py:158–180`: camera thread calls `VideoCapture.read()`. After a successful read, `CameraFrame(timestamp_s=time.monotonic())` is constructed. Its constructor copies pixels (`vision/models.py:150–162`). Only afterward, under `_slot_lock`, `_sequence` and `_latest` are updated. The observation timestamp therefore precedes publication and includes neither exposure onset nor a sensor timestamp.
2. `gui/worker.py:35–43,55`: accepted worker owns a 10 ms QTimer and calls `MusicSession.process_latest()`. The interval is configuration, not measured processing FPS or a promised maximum wait. Timer overrun can delay a poll. [Qt QTimer accuracy](https://doc.qt.io/qt-6/qtimer.html#accuracy-and-timer-resolution).
3. `music/session.py:145–155`: `get_latest(after_sequence=…)` returns an owned copy; `None` and old/repeated sequences perform no pipeline work. A new sequence is recorded **before** tracking, so `_last_sequence` is a consumed/attempted counter, not a count of successful completions.
4. `vision/two_hand_tracker.py:50–87`: BGR→RGB, MediaPipe image construction, synchronous `detect_for_video`, conversion/normalization of up to two hands. MediaPipe's integer timestamp is `max(round(timestamp_s*1000), previous_ms+1)`. HandFrame keeps the original seconds. The advanced integer time is an API ordering value, not elapsed latency.
5. `music/session.py:156–164`: route hands; Play-hand motion/features/rules, or UNKNOWN for missing/invalid Play; then temporal stabilizer. Expression-hand processing is a controller input, not a second gesture recognizer.
6. `gesture/stabilizer.py:39–69`: observation-time dwell controls transition events. Defaults in `gesture/models.py:74–76` are activation 0.12 s and UNKNOWN release 0.18 s. Event/Update timestamps still name the camera observation, not stabilizer completion.
7. `music/session.py:165`, `music/controller.py:52–98`: controller generates ordered MusicCommands and MusicState. Neither contract contains a real completion/dispatch timestamp (`music/models.py:83–87,140–158`). Pitch/expression smoothing has a 0.12 s time constant; expression hold/fade are 0.18/0.35 s (`music/models.py:108–113`). These are control-policy parameters, not measured stage runtimes.
8. `music/session.py:166`, `music/audio.py:225–243`: commands dispatch in order through AudioEngine into pyFluidSynth/native calls. Successful return means software dispatch completed, not that a sample reached the speaker. Bootstrap and shutdown command batches are separate from frame processing.
9. `music/session.py:167`, `gui/worker.py:58–64`, `gui/main_window.py:439–461`: copy frame, render role preview, emit signals, deliver them to GUI, convert/scale pixels. This work affects throughput but follows audio dispatch; it is excluded from dispatch-ended latency and included in GUI throughput observations.

The path is consistent with accepted code: **ACTUAL TIMING PATH = PASS**. The measurement gaps are missing evidence/instrumentation, not a demonstrated runtime defect.

## A material clock limitation

The live project interpreter is CPython 3.11.16 on Windows. `get_clock_info()` reports:

| Clock | Implementation | Reported resolution |
| --- | --- | --- |
| `monotonic` | `GetTickCount64()` | 0.015625 s |
| `perf_counter` | `QueryPerformanceCounter()` | 0.0000001 s |
| `process_time` | `GetProcessTimes()` | 0.0000001 s |

Nanosecond return units do not improve the underlying monotonic clock's resolution. Keep `CameraFrame.timestamp_s` as observation time. Use **perf_counter_ns for every new measurement event** and do not directly subtract it from `timestamp_s*1e9`. [Python 3.11 time APIs](https://docs.python.org/3.11/library/time.html#time.get_clock_info).

A legacy frame-age estimate can use `time.monotonic() - frame.timestamp_s`, visibly labeled coarse and quantized. High-resolution acquired/published-to-dispatch timing needs camera probes in the same perf-counter domain. This was not evident from static timestamp field names alone.

## Honest measurability now

| Metric | Accepted code availability | Measurement disposition |
| --- | --- | --- |
| Camera publications | Private `_sequence` increases once per committed publication | Counter snapshots feasible; exact event timing needs probe |
| Successful processing FPS / frames | One non-None returned MusicSessionUpdate per completed frame | Wrapper/factory observer feasible; GUI has no telemetry export |
| Attempted frames / failures | `_last_sequence` advances before work | Track separately from successful returns |
| Consumer skips | Consumed CameraFrame.sequence gaps | Feasible with a correlated observer and defined boundaries |
| Replacement/overwrite behavior | One slot always replaces previous stored frame | Semantics proven by source/tests; replacement is not automatically an unconsumed frame |
| CPU and RSS | OS process counters | Feasible without camera, participant study or new dependency; real-runtime values require a session |
| Startup and stop | Lifecycle methods/signals exist | Feasible with wrappers; no accepted timestamp log |
| Per-stage duration | Synchronous method boundaries exist | Feasible with process-local wrappers; not measured today |
| Physical motion→speaker | No sensor exposure/audio device output timestamps | REQUIRES_EXTERNAL_MEASUREMENT |
| GPU inference comparison | No accepted GPU-delegate/inference-selection contract | NOT_REQUIRED |

Legacy `musicpower.app` shows interval FPS (`app.py:117–124`); that is the Vision diagnostic path, not the accepted GUI MusicSession performance result. It must not be copied into a GUI measurement table.

## Document claims and disposition

| Location | Claim/experiment | R4 disposition |
| --- | --- | --- |
| NIR §5 stage 4, Figure 4, §6.1/6.2/6.4; extracted 143,147,151,156–157,165 | Old stage bounds 12/18/28/11.6 ms and <48 ms | UNVERIFIED for accepted prototype; label old projection or replace with measured current-path results later |
| Old description §2/3/5, extracted 21,35,49,83 | Sum of old capture/inference/audio estimates | Reject as measurement evidence |
| NIR §7.5 Table 5, extracted 260–283 | CPU ~30→35%, RAM ~600→700 MB, <50/<45 ms | OLD_PROJECT_TARGET; personalization-dependent second column does not describe accepted main |
| Methodology H2/H7, extracted 28–31,52–56 | p95 <50 ms; ≥30 FPS; CPU≤35%; RAM≤700 MB | OLD_PROJECT_TARGET, no current threshold PASS |
| Methodology §5.2 Э2, extracted 163–164 | Internal timestamps plus external recording | Keep separation; update clocks/stages and synchronize true physical onset/audio endpoints |
| Methodology §5.6 Э6, extracted 172–173 | 30 minutes, GPU-vs-CPU, retraining impact | Replace with short local v0.5 pilot; omit unimplemented retraining/profile tests and unnecessary GPU experiment |
| Methodology §9.2 Table 7 | Old per-stage latency results | Keep fact cells empty pending new data; dispatch duration is not synthesis/output latency |
| Methodology §9.6 Table 13/14 and §9.9 Table 17 | Resources, cold start, forecast versus fact | Preserve forecast/fact distinction; revise metric boundaries and remove unimplemented-background-training rows |

`12 + 18 + 11.6 = 41.6 ms` is arithmetic on old estimates, **not evidence for actual <48/<50 ms**. Accepted audio source does not set a verified 512-sample/44100-Hz output configuration. No device-buffer measurement was made. New-gesture activation also spans at least the configured 0.12 s of eligible observations; current-frame dispatch time omits that multi-frame policy. This is a source-derived timing constraint, not a measured physical latency number or authorization to change dwell.

## Target reporting policy

| Old target | Recommendation |
| --- | --- |
| ≥30 processing FPS | Retain as optional historical comparison only with actual camera publication rate/resolution/workload recorded. No pass/fail gate for a camera producing less than 30 publications/s |
| CPU≤35% | Descriptive first. Show both one-core-equivalent and machine-normalized CPU. Historical denominator/hardware are unspecified, so direct comparison is not established |
| RAM≤700 MB | Descriptive RSS/working set in bytes, MB and MiB with units explicit; retained historical comparison requires confirming meaning of old MB/memory type |
| <50 ms latency | Internal-dispatch distributions are descriptive. Physical target remains unverified and must be split by gesture transition, pitch and expression behavior before a meaningful external test |

No target has been met, failed or waived by this task. A pilot does not establish population-level confidence or a UX perception threshold.

## Safe checks actually performed

- Read-only Git preflight, byte/hash manifests, accepted-source comparison and `git diff --check`.
- Static audit of camera, two-hand tracker, gesture recognition/stabilizer, controller, audio, MusicSession, GUI worker/window and focused existing tests/reports.
- DOCX text extraction with the bundled document runtime, writing copies only under this external report directory.
- Project-runtime package/clock/version snapshot with `python -B`; no product import, GUI creation, model load, native audio initialization or camera access.
- `GetProcessTimes` and `GetProcessMemoryInfo` binding self-checks on the short-lived evidence helper. These prove API feasibility; their values are not MusicPower CPU/RAM measurements.
- Read-only process inventory found zero matching MusicPower GUI/music/Vision entrypoint Python processes. No process was killed. This inventory is limited to those entrypoints.
- Primary Python/Qt/Microsoft API documentation consulted to check clock/timer/resource-counter semantics.

`psutil` is neither declared in pyproject nor installed in the project venv. Preferred measurement uses stdlib/Windows APIs. Optional psutil would be a pinned **temporary measurement dependency**, recorded separately and not added to product requirements now.

No test suite, synthetic benchmark, hardware session or latency experiment was run. TypeScript/ESLint are not applicable to this Python/Qt research task.

## Result

```text
STATUS: DONE
DECISION: READY_FOR_COORDINATOR_MEASUREMENT_SCOPE_REVIEW
ACTUAL TIMING PATH: PASS
INTERNAL LATENCY: PARTIAL
PHYSICAL END-TO-END LATENCY: REQUIRES_EXTERNAL_MEASUREMENT
FPS PLAN: READY
CPU/RAM PLAN: READY
STARTUP PLAN: READY
FRAME-SKIP PLAN: READY
GPU: NOT_REQUIRED
OLD <50MS CLAIM: UNVERIFIED
OLD CPU/RAM/FPS TARGETS: PROJECT TARGETS ONLY
INSTRUMENTATION PLAN: READY
PRODUCT MUTATIONS: 0
TEST MUTATIONS: 0
DOC MUTATIONS: 0 repository or original DOCX changes; requested external reports created
GIT MUTATIONS: 0
READY_FOR_INTEGRATION: NOT_APPLICABLE
COMMIT/PUSH/PR: NONE
```

Concerns: different clock domains/resolutions; missing per-stage/publication telemetry; multi-frame dwell and smoothing must be represented; device/exposure/output delay is outside software dispatch. All are explicitly handled by the plan. No accepted-product blocker was established.

## Output

The five requested deliverables are in `C:\Users\isari\.codex\reports\musicpower-r4-2026-10-06`:

- `REPORT.md`
- `performance-measurement-plan.md`
- `latency-measurement-plan.md`
- `metrics-schema.json`
- `instrumentation-proposal.json`

Supporting manifests, extracted source documents, version/API feasibility checks and validation records are in `evidence/`. The plan is prepared for review; it has not been coordinator-approved or implemented.
