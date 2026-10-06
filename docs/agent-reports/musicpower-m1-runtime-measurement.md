# MusicPower M1 script-only runtime measurement tooling

RESULT: PASS. DECISION: READY_FOR_SCRIPT_ONLY_REVIEW. The launcher and deterministic measurement contracts are implemented. Real camera, real audio and real measurement are NOT RUN. No MusicPower performance or physical latency value is claimed.

## Authority and scope

- Baseline: `b0ac9e077999a942bc55e93c07d16e7a7ff6fd0d`; freshly fetched local main and origin/main matched. Remote main was checked again before publication.
- Branch: `agent-m1/pre-v1-runtime-measurement`.
- Worktree: `C:\Users\isari\.codex\worktrees\musicpower-m1\MusicPower`.
- HEAD during implementation and final regression: the exact baseline above. The final publication SHA and remote verification are recorded in the review package's Git evidence; a commit cannot contain its own SHA.
- Mutation owner: Agent M1, only the five new paths below. No source, existing tests, product contracts, dependencies, README, pyproject or ignore-file change.

Created paths:

1. `scripts/measure_runtime.py`
2. `tests/test_measure_runtime.py`
3. `docs/reconciliation/2026-10-06-r4-metrics-schema.json`
4. `docs/reconciliation/2026-10-06-r4-instrumentation-proposal.json`
5. `docs/agent-reports/musicpower-m1-runtime-measurement.md`

The four specified tracked R4/reconciliation documents and the actual tracker, two-hand tracker, recognizer, stabilizer, controller, audio, session, worker, MainWindow and GUI launcher were inspected. Both external accepted R4 JSONs were copied byte-for-byte, parsed successfully and hash-verified. Their historical authority/proposal text was preserved, including the broader optional camera-probe proposal; this task implements only the newly authorized M1 subset.

## Launcher contract

```powershell
python scripts/measure_runtime.py --output-dir <NEW_EXTERNAL_DIRECTORY>
```

Supported arguments: required `--output-dir`; `--warmup-seconds` (30), `--measure-seconds` (180), `--sample-interval-seconds` (1.0), `--camera` (0), `--soundfont` (`soundfonts/default.sf2`), `--hand-mode two|one` (two), `--hand-roles normal|swapped` (normal), `--initial-instrument piano|violin|acoustic-guitar|flute|cello` (piano).

Camera indices follow the actual GUI range 0–99. There is no duplicated model/backend CLI. The model remains the accepted relative `models/hand_landmarker.task`. Run from the normal project working directory with the accepted external assets and native audio environment. The script resolves its own source checkout ahead of any older editable installation.

Existing files/directories and output inside any registered checkout of this repository are refused. The output parent must already exist. File/argument/import/hash preflight precedes output-root creation; mkdir is exclusive. Export uses exclusive UTF-8 file creation, without append/overwrite. Import and `--help` use only stdlib and do not create a QApplication, settings, camera, tracker, model, synthesizer or output directory.

The real accepted QApplication/MainWindow/MusicSessionWorker/MusicSession and algorithms remain in control. Existing factory injection constructs measured session delegates; process-local proxies wrap session-module factories/functions and are restored on every context exit. There is no parallel music runtime or dispatcher implementation.

## Preferences and lifecycle

`SettingsStore(QSettings(<output>/measurement-settings.ini, IniFormat))` is injected with fallbacks disabled. CLI preferences are prepopulated through the accepted SettingsStore; geometry uses normal defaults. The INI is preserved as evidence. No production QSettings are constructed by the measurement window.

Each accepted Start receives a separate session ID. Warmup begins after the actual MainWindow RUNNING handler completes. MEASURE then lasts the configured interval; its end changes the telemetry phase to POST_WINDOW without stopping the worker. The user uses normal Stop/close. Early Stop truncates the actual interval and yields INCOMPLETE. Restarts have separate windows and sequence baselines.

The default 180-second window has six planned 30-second `expected_workload_segment` labels. Custom windows have null labels. Labels do not establish operator actions, gesture ground truth or accuracy.

Lifecycle markers include script entry, QApplication/window construction/show, accepted Start, worker-thread session factory entry, session start entry/return/error, direct session_started observation, GUI receipt/RUNNING, first successful frame/Play frame, Stop request, session stop entry/return/error, worker stopped/finished, queued thread-finished receipt, GUI READY and accepted window close. Startup/stop durations use matching perf-counter markers. The actual worker start-slot entry, parent process-spawn marker and display scanout are unavailable; factory entry and queued thread-finished receipt are explicitly named observation boundaries.

The actual MusicSessionWorker is used without overriding its Qt slots. Offscreen verification proves READY → STARTING → RUNNING → STOPPING → READY, worker-thread ownership, the unchanged 10 ms timer and cleanup. An experimental worker slot wrapper failed this affinity check and was removed before final validation; its failed evidence is retained.

## Clocks, resources and frame accounting

All new wall events use `time.perf_counter_ns()`. CPU uses `time.process_time_ns()`. Actual clock implementations/resolutions are recorded on a future run. Camera observation seconds remain unchanged metadata, never a subtraction operand against perf-counter markers. The 0.12/0.18-second stabilizer dwell values are configuration, not measured latency.

A dedicated Event-driven sampler records actual intervals, process CPU counters, os.cpu_count, Windows working set and OS lifetime peak, phase/UI/segment, sequence and processing counters. ctypes binds GetCurrentProcess/GetProcessMemoryInfo with pointer-width memory fields. Unsupported/API-failed readings are null with an explicit reason and do not crash the session. The standalone live API feasibility smoke passed; its values are not reported as MusicPower measurements.

CPU one-core utilization is `100*delta_cpu_ns/delta_perf_ns`, without a 100% cap; machine utilization divides by the logical CPU count. The first sample is a baseline, with null utilization. Steady-state summaries use valid intervals wholly within MEASURE; CPU also has a time-weighted mean. RSS has point-sample distributions and a separately labeled time-weighted sampled-hold mean. OS peak is process-lifetime data and remains separate.

Private camera `_sequence` is read under `_slot_lock`, without calling get_latest or copying pixels. Failure yields null plus availability. Delta sequence over actual interval is labeled SAMPLED_PUBLICATION_RATE; no exact camera event trace is claimed.

Counters distinguish process calls, no-frame polls, accepted new-frame attempts, successful returns, processing errors, last consumed sequence and interior consumer-skipped publication IDs. Old/repeated sequences and None polls never inflate FPS. Failed attempts preserve consumed sequence and original exceptions. Sequence gaps reset at session boundaries and describe all consumed-session observations, not sensor/driver drops or exact publication-window fates.

Aggregate FPS is successful completions within the half-open MEASURE window divided by actual measured duration. Rate bins use actual sampler interval endpoints (clipped/partial intervals are labeled), not averaged reciprocal frame intervals. Distribution outputs use n/mean/median/nearest-rank p95/min/max; empty results are null. Historical FPS/CPU/RAM/physical-latency targets remain separate with NOT_EVALUATED verdicts.

## Stage/audio timings and limits

Measured accepted boundaries: get_latest entry/return, TwoHandTracker.process_bgr, recognize_gesture/unknown path, GestureStabilizer.update, AirInstrumentController.update, original execute_music_commands and total MusicSession.process_latest. Successful consumed-return-to-command-dispatch durations share the perf-counter clock. These are software stage/internal dispatch timings.

The AudioEngine proxy delegates original protocol methods exactly once. The original dispatcher determines order and first-error behavior. CSV captures actual command ordinal/method/arguments and begin/return/error markers, including separate FRAME/BOOTSTRAP/SHUTDOWN labels. NumPy integer payload identity is preserved. Bootstrap/shutdown and empty batches are excluded from frame-command latency distributions; failed stage/batch markers remain in raw records without fabricated successful endpoints. InvalidLandmarks fallback remains the accepted successful fallback with a separately marked failed tracking stage.

Unavailable markers remain null: `t_frame_acquired_perf_ns`, `t_frame_published_perf_ns`. Their availability is UNAVAILABLE_SCRIPT_ONLY_SCOPE. No physical hand-to-speaker metric is derived; the output states NOT_MEASURED_REQUIRES_EXTERNAL_SYNC. Exact publication cohorts/fates and A2 multi-frame response are unavailable/partial. Optional preview rendering and GUI frame receipt are not instrumented.

Storage caps: 100,000 frame records; 250,000 commands; 20,000 resource samples; 10,000 lifecycle records; 1,000 errors; 1,000 session records. Additional detail is dropped after capacity, telemetry_overflow is recorded and status cannot be COMPLETE for exact detail. Telemetry clock failures become collector errors and do not skip original calls or replace product exceptions. There are no hot-stage CSV/JSON file writes, per-frame terminal output, inserted sleeps or timer changes.

## Output/failure contract

After accepted worker cleanup and app closure: metadata.json, summary.json, resource_samples.csv, frame_samples.csv, lifecycle_samples.csv, command_samples.csv, quality.json, source-manifest.json and README.txt, plus preserved measurement-settings.ini. CSV empty cells represent unavailable/null fields. No raw images, camera frames or landmark dataset are exported.

The output contract is `M1_SCRIPT_ONLY_V1`, a documented reduced R4 subset. It does not claim conformity to the broader proposed full-R4 measurement.json schema. Metadata records explicit availability, run kind, clocks, planned intervals and limits. The source manifest records Git HEAD/branch/status, Python/packages/Qt/Windows/CPU count, initial model/SoundFont paths and hashes, script hash and accepted product-source hashes. Per-session configuration records actual GUI selections; prelaunch asset hashes describe the initial CLI assets.

Quality records output freshness, session startup, completed windows, clean stops, thread-finished receipts, errors/warnings and collector overflow/failure. Summary status is COMPLETE, INCOMPLETE or FAILED; no old-target pass/fail is inferred. Product errors propagate through measurement delegates to the normal worker/GUI error path without retry or configuration changes. Optional unavailable metrics do not masquerade as product defects. Abnormal launcher/event-loop failure is propagated; an active worker prevents export. Process termination cannot promise a completed export.

## Verification and integrity

Project interpreter: `C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`. Commands used `QT_QPA_PLATFORM=offscreen` and `PYTHONPATH=<M1 worktree>\src`.

| Gate | Actual result |
| --- | --- |
| Initial unadjusted baseline | 1962 passed, 2 failed: subprocess import checks used stale editable foundation checkout |
| Corrected source-path baseline | 1964 passed in 23.90 s; pip check PASS |
| New-tests RED before script | Missing launcher asserted; 1 failed, 30 fixture errors; retained as preimplementation evidence |
| Additional focused RED cases | Collector clock/NumPy payload, RSS weighting and cross-worktree output guard; retained |
| Final focused | 45 passed in 1.67 s |
| Final full regression | 2009 passed in 25.69 s; zero failures |
| pip check | No broken requirements found |
| compileall src tests scripts | PASS |
| Help/import smoke | PASS; heavy imports/resources blocked during import/help |
| Windows memory API feasibility | PASS, no MusicPower performance value claimed |
| Offscreen GUI | PASS with actual accepted worker and fake session; no hardware |
| Existing tracked byte authority | 121/121 baseline files unchanged |
| R4 JSON parse and byte equality | PASS |
| Scope/staged/unmerged/diff checks | Exact five-path scope checked before commit; no unmerged entries; see sealed Git evidence |
| TypeScript / ESLint | NOT_APPLICABLE, Python/Qt tooling |
| DB/Prisma/ES/Redis mutations | NONE |
| Real camera / real audio / real measurement | NOT RUN / NOT RUN / NOT RUN |

The baseline import failure was traced to the venv's editable installation pointing to the older final-ui-v05-foundation worktree. Only the command environment was corrected; no package installation or product/test change was used to repair that harness issue. Final tests include pure math, fresh output/no overwrite, import/help, preference isolation, fake providers, clock domains, exception and argument identity, original command order, actual-session differential behavior, duplicate/failed frame accounting, bounded storage/restarts, synthetic COMPLETE export and GUI/thread cleanup.

## Publication and review package

User-authorized publication: exact five paths, commit message `feat: add runtime measurement tooling`, normal push to `origin/agent-m1/pre-v1-runtime-measurement`, no force, no main merge and no PR. This report is the precommit verified snapshot; final Git operation outputs, ancestry and remote SHA are sealed in the review package.

Review artifact: untracked `musicpower-m1-runtime-measurement-review.zip` in this worktree. It contains explicit members only: tooling/test/report, accepted R4 context/support files, read-only runtime context, diff/stat, validation/integrity evidence, Git status/ancestry/remote revision and a member SHA256 manifest. Model/SoundFont/native binaries, images, private datasets, venv and old ZIPs are excluded. Archive CRC, exact membership and member-byte SHA256 equality are checked. The ZIP SHA256 sidecar and final publication record live under `C:\Users\isari\.codex\reports\musicpower-m1-2026-10-07`.

CONCERNS: no product/source blocker established. Remaining acquisition/physical/A2/optional GUI markers are the declared M1 evidence limits. A future real GUI measurement remains necessary for any product performance conclusion.
