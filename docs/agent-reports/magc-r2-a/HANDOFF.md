# MUSICPOWER — MAGC Agent B — R2-A

RESULT = PASS — scoped automatic offline D calibration implementation/tests.
No scientific efficacy, participant or live readiness claim.

BASELINE = existing detached R1 worktree
`${USER_HOME}\.codex\worktrees\musicpower-magc-r1-agent-b\MusicPower`;
historical HEAD `b4a7685c6a7ef31e3d7fbb456249bf12645459df` plus exact uncommitted R1.
The worktree was continued in place, never reset/deleted/recreated from base SHA.

R1_CANDIDATE_INTEGRITY = 40/40 postimages + manifest preserved byte-for-byte.
Manifest SHA256 `8cc6c90fb8d0cdb50d66b6fe551184137756409c096dec8649f6f1b27a0f2e47`
matches independent Agent E acceptance. Original 85 R1 test files and evidence
unchanged. Snapshot: [r1-preserved-snapshot.json](r1-preserved-snapshot.json).

SOURCE_MUTATIONS = only NEW `experiments/magc/calibration/**`,
`experiments/magc/CALIBRATION.md`, `tests/test_magc_calibration*.py`,
`docs/agent-reports/magc-r2-a/**`. Existing tracked changes = 0. Production,
DTO/schema/dependencies, A/B/C/D/safety/replay, main and release tags unchanged.
Single mutation owner: Agent B/current chat. Reviewer was read-only.

AUTO_CALIBRATION = all 81 Cartesian {-20,0,+20} ms raw points; episode-based
n/(n+20), insufficient-support zeros, bounded immutable final Offsets. Each raw
point retains audit even when effective offsets share a cached replay. No online
learning or alternative objective.

CALIBRATION_A = exact R0 J, FP 2/2/4/4 and FN 2/4/1/1, all-intended capped latency
.500, empirical inverse-CDF p95, absolute/relative/miss/safety screens, objective
then L1 then lexicographic family preference 0,+,-. Support guard zeros a newly
unsupported family and recomputes monotonically (max four families). Unsupported
families are explicit fallback and never reported as calibration PASS.

CALIBRATION_B = one independent baseline C and one selected D scoring pass after
A selection, same support/gates plus J_D<=J_C. No re-optimization or candidate
generation using B. Final trace export is replay without scoring/selection.

FALLBACK = global zero for B support/screen/J failure or no eligible A candidate;
retains proposed/rejected offsets, reason codes and support. Low-support synthetic
case explicitly reports FALLBACK with A_INSUFFICIENT_SUPPORT and
B_INSUFFICIENT_SUPPORT. Validated zero candidate is distinguishable from fallback.

LEAKAGE_GUARDS = one participant; exactly two whole A blocks + one B; session/block,
recording/source/content/parent-lineage checks. Reject T1/T2/development before
payload access; reject invalid IDs, clocks, scores, families, destination, malformed
records and JSON duplicate keys. Entire input validates before search; no skipping
corrupt samples. Policies receive only unlabelled event rows. Caller snapshots
cannot mutate validated recordings or frozen result. Declared source provenance
is audited, not claimed to authenticate a real sensor.

DETERMINISM = independent Python processes produce identical report, offsets,
three D logs and summary for supported synthetic calibration. Repeated selected-D
replay agrees; D-zero=C and A/B/C unchanged. [determinism.json](determinism.json).

NEW_TESTS = 55 passed (four modules, included in final full suite).
FOCUSED_REGRESSION = 665 existing +85 R1 =750 passed, exit 0, 13.19 s.
FULL_REGRESSION = 2432 passed, exit 0, 118.37 s, after final source fixes.
NEW_REGRESSIONS = none observed in these checks.
DIFF_CHECK = tracked git diff --check clean; all new-file whitespace checked.

REVIEW = independent reviewer found numeric float cancellation at inclusive
latency boundaries. Three RED reproductions fixed by deterministic decimal-token
calibration arithmetic (no epsilon, no R1 timing change); true nextafter excess
still rejected. Author also fixed a repeating FN/N +5 pp boundary using exact
integer cross-products, with a fourth RED→GREEN reproduction. 41 data/scoring
tests and fresh full suite green. Author verified
the correction; independent reviewer did not re-review it. [REVIEW.md](REVIEW.md).

LIMITATIONS = minimal semantic-action scorer with pre-adjudicated point onsets,
default AIR and unchanged cached-prediction/palm_y codec. Full FMA/intent intervals,
recorders/annotation/statistics, power/event-support analysis, participants,
physical sound/latency and independent live timer are not implemented. Synthetic
J/offsets demonstrate software branches only; MAGC benefit remains UNVERIFIED.
No READY_FOR_LIVE claim; R2-B not started. No commit/push/merge.

NEXT_ACTION = owner reviews isolated R2-A, report/schema and exact new postimages;
any R2-B, real data, live integration or Git integration needs a separate task.

## Reproducible artifacts

- [Usage and precise schema/limits](../../../experiments/magc/CALIBRATION.md)
- [Synthetic input](synthetic-input.json), [supported report](synthetic-result/report.json)
- [Low-support input](synthetic-low-support-input.json), [fallback report](synthetic-fallback-result/report.json)
- [Independent-process verifier](verify_repeats.py)
- [Final full test output](full-regression.txt), [focused+R1](focused-and-r1-regression.txt)
- [Numeric RED](numeric-boundary-red.txt), [GREEN](numeric-boundary-green.txt)
- [FN/N boundary RED](miss-boundary-red.txt), [GREEN](miss-boundary-green.txt)
- [Read-only manifest verifier](verify_manifest.py)
- `integrity.json`, `test-metadata.json`, `postimages.sha256.json` bind final files.
