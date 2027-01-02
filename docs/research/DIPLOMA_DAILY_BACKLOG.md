# MusicPower — diploma work queue

Historical baseline check: 2026-12-26 (Asia/Bishkek).

- Historical production `main` / v1.1: `b4a7685c6a7ef31e3d7fbb456249bf12645459df`.
- Published MAGC snapshot: `6c8fc547ace68b9b19bc53170353df739be5aecb` (five additive commits from v1.1). This is the selected experimental starting point, not a new production release.
- The 40 remote branches and 20 registered local worktrees were inspected read-only. No tracked worktree changes were reported; untracked historical reports, experiments and documents remain in place and are not published by this task.
- The historical snapshot records software verification, not hardware or participant acceptance. At initial baseline, no production merge was authorized; a separate development branch allowed review before integration.
- Each cycle should be a bounded useful task, favoring independently runnable checks, and stopping if resource or permission conditions prevent a safe run.

## Current checkpoint — 2027-01-02

The v1.1 release tag remains frozen at `b4a7685c`. Development `main` is
authorized for reviewed, non-force daily publications since 2026-12-28. This
packet starts from verified `a6865099de31c331ec75b26fb962ae002531351c`.
Earlier results and the original seven-slot plan below are historical;
the actual daily queue was reordered around confirmed defects.

| Task | Verified checkpoint | Actual scoped work |
|---|---|---|
| MP-D01 | `7faa97a` | Historical numeric comparisons and missing-latency reporting |
| MP-D02 | `569298e` | CSV eligibility and duplicate trial identities |
| MP-D03 | `496814f` | Skip/resume and atomic preservation of prior trials |
| MP-D04 | `2d1f751` | Camera/tracker cleanup on startup exceptions |
| MP-D05 | `bb18892` | Scored-row session/class coverage |
| MP-D06 | `77e81d3` | TRACKED vs unavailable observations and conditional UNKNOWN rejection |
| MP-D07 | `a686509` | Pooled vs TRACKED frame-processing timing |
| MP-D08 | Current candidate | Conditional known-gesture FRR and coverage; targeted tests before review |

Remaining independent work from the historical queue: examine actual MAGC
recorder terminal behavior and audio-dispatch instrumentation, validate a
concrete invalid-profile/setup defect in the v1.1 GUI if demonstrated, and
complete the separate acquisition/protocol and hardware evidence when
authorized. A separate classifier-only timer would be a different metric
from the current frame-processing intervals. Select the next bounded task
from actual current source/evidence; these deferred scopes are not verified
defects or proof of implementation. Do not duplicate completed tasks.

## Historical result — MP-D02 (2026-12-27)

**Scope:** offline CSV scoring only (`scripts/calculate_accuracy_metrics.py` and its synthetic regression suite). The separate `musicpower.gesture_eval` evaluator and the collector were not changed.

- JSON `input_quality` and Markdown list rows read, scored and excluded, with one primary reason per excluded row. Missing or invalid labels never become `UNKNOWN`. A real `UNKNOWN` is still scored; `NO_HAND` for a known gesture with predicted `UNKNOWN` counts as a false rejection, and `SUCCESS` is not a correctness label.
- `trial_id` is a positive decimal identity across the whole collector CSV, not scoped to `session_id`. Leading zeros do not distinguish an ID. All occurrences of a repeated ID are ineligible for scoring; missing and invalid IDs are shown explicitly. Legacy CSVs without `trial_id` still work and report identity verification as unavailable, with unknown duplicate count (`null`).
- A structurally invalid CSV (e.g. duplicate headers or a broken quoted record) fails with a diagnostic, without generating a report. Ragged rows are counted as exclusions; malformed or missing latency in otherwise valid rows excludes the latency only. Classification latency is not physical audio latency.
- Historical reference thresholds are not rated when input rows have been excluded, even if the remaining 250 trials form a balanced sample. Existing valid-input metrics and thresholds are unchanged.

Windows Python 3.11.16: all 7 existing offline tests passed on the baseline; the 5 new regression cases exposed the defects. After the change, 12/12 targeted tests passed, including the actual CSV-to-JSON/Markdown command. Fixtures are synthetic. Camera, audio, participant research and measured efficacy were not validated.

Reproduce the scoped verification: `python -B -m unittest discover -s tests -p test_accuracy_report.py -v`.

Cloud verification: 12/12 targeted tests passed (with three CSV-format subtests) on Python 3.11.18. Full-project pytest collection stopped on `NO_AUDIO_PRELOADED_MODULE: _sounddevice` in `test_magc_live_integrity_fix.py`, `test_magc_live_runner.py` and `test_magc_shutdown_repair.py`. The unchanged MP-D01 baseline produced the same three errors in the same environment; this is not a full-suite pass.

## Previous result — MP-D01 (2026-12-26)

**Goal:** prevent false success claims and a crash in the offline accuracy Markdown report.
**Priority:** research integrity (P2; directly confirmed defect, independent of hardware).
**Owner:** development coordinator, AI-assisted implementation and testing.
**Scope:** `scripts/calculate_accuracy_metrics.py`, `tests/test_accuracy_report.py`.
**Dependencies:** published MAGC snapshot; no new application dependencies.
**Acceptance:** computed statuses compare actual values to historical (not scientific acceptance) reference thresholds; incomplete class/latency support is not rated; absent latency creates JSON and Markdown without error.
**Status:** SOFTWARE PASS (seven synthetic regression tests; see verification below). Physical camera, audio, participant research, and full application integration: NOT_RUN.

### Verification for MP-D01

Before the change: 7/7 new regression tests failed; a CSV with no latency values raised a TypeError. Historical values in output previously claimed achieved targets regardless of observations, and named 250/200 trials even on partial input. After the change:

```sh
python -B -m unittest discover -s tests -p test_accuracy_report.py -v
```

Result: 7/7 PASS in an isolated cloud Python 3.12 environment, and 7/7 PASS on Windows using the existing project Python 3.11.16 interpreter. All tests use synthetic input, including an actual CLI invocation with temporary CSV/JSON/Markdown. The script itself is standard-library-only. The project requires Python 3.11 and camera/audio/GUI dependencies; this limited verification does not establish full runtime compatibility or measured gesture accuracy. The input-label and protocol-validity checks, quantile convention and complete hardware evidence are explicitly separate follow-up tasks. The original snapshot's source and release records are retained unmodified by the local checkout process.

## Original seven-workday plan (historical, superseded by actual checkpoints above)

Each day: verify actual baseline and task ownership first, implement one bounded change when a problem is confirmed, targeted tests, review, then publish one meaningful package. A day marked blocked is not PASS. Dates are planning slots, not evidence of activity. Reorder against actual findings and prioritize core stability over new features.

| Slot | Task ID | Priority | Goal / scope | Dependency | Owner | Acceptance criteria | Status |
|---|---|---|---|---|---|---|---|
| 1 | MP-D02 | P2 research integrity | Validate CSV inputs to offline accuracy metrics; investigate invalid true/predicted labels, duplicate trial IDs and malformed measurements, without silently treating unknown strings as rejected gestures. | MP-D01; actual collector CSV contract | Coordinator, assigned implementation/testing | Tests cover malformed/duplicate input and explain excluded or rejected observations; valid fixtures still yield hand-calculated counts. No fabricated measurements. | SOFTWARE PASS (12 targeted tests) |
| 2 | MP-D03 | P1 core stability | Review collector resume/skip/redo lifecycle and safe exit, reproduce one concrete defect via hardware-free state inspection or fake camera only. | MP-D02; existing collector plan and tests | Coordinator, isolated executor | Reproduction and regression test on documented resume/redo path; no duplicate IDs and no loss of prior completed trials for confirmed fix. If no defect, select next useful verified task. | QUEUED |
| 3 | MP-D04 | P1 core stability | Inspect production camera/worker lifecycle against existing CR-003 and tests; address only a newly demonstrated failure (e.g. camera acquisition/start/close exceptions). | Current production lineage; injected resources | Coordinator, isolated executor | Targeted test proves exception cleanup and no leaked owned resources; no real camera claims; protected production branch unchanged until accepted. | QUEUED |
| 4 | MP-D05 | P1/P2 | Review MAGC live runner/recorder terminal behavior using existing synthetic fault tests; correct proven unhandled edge or explicit diagnostic gap. | Verified MAGC branch and no-audio harness | Coordinator, isolated executor | No device calls; deterministic test of chosen stop/error/completeness contract, no false complete recording. | QUEUED |
| 5 | MP-D06 | P2 MAGC | Establish the audio-dispatch blocker from current code and recorded evidence; develop a narrow fake-backend test or instrumentation for one missing observable dispatch boundary, not a native audio enablement. | MP-D05; existing audio acceptance rules | Coordinator, isolated executor | Explicit attempt/accept/failure evidence and regression; physical sound/latency remains UNMEASURED unless separately authorized and evaluated. | QUEUED |
| 6 | MP-D07 | P2/P5 | Document the offline metrics quantile convention and check estimator edge cases; preserve compatibility or document a deliberate, tested correction with known examples. | MP-D02; numerical definitions | Coordinator, isolated executor | Small deterministic tests for median/p95/empty input and reproducible report metadata; no changes to previous measurement receipts. | QUEUED |
| 7 | MP-D08 | P3/P5 | Review existing v1.1 profile/Gesture Pad invalid-config behavior and setup/demo instructions; fix a demonstrated scoped error or improve an actionable runbook from verified behavior. | Production v1.1 source; no hardware unless approved | Coordinator, isolated executor | Targeted validation or verified CLI instructions; no fabricated hardware test or feature claim, no broad UX rewrite. | QUEUED |

## Gates and blocked work

- Current audio-dispatch hardware and graceful shutdown remain unaccepted; real camera/audio use, participant data, and any consent/retention protocol require distinct authorization and verified conditions.
- The baseline's MAGC R1, R2-A and R2-B software infrastructure is preserved. A synthetic fixture, prior functional acceptance, or software test does not establish scientific efficacy or physical latency.
- No numerical diploma-completion percentage is claimed: the whole-project acceptance denominator has not been agreed. Verified scoped software changes are listed by checkpoint above, not a diploma completion measure.
- Only reviewed, verified daily changes may enter development `main` by non-force publication. Do not change historical release tags or existing worktrees simply to increase activity.
- This package was AI-assisted. Human review and understanding of the method, code, and limitations are required before a defense. No participant data or raw measurement records are included.
