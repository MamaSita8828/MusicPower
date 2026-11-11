# MAGC R2-A implementation plan

Authority: current R2-A request, R0 algorithm §8/protocol §4/§9, accepted R1.
R1 manifest SHA256: 8cc6c90fb8d0cdb50d66b6fe551184137756409c096dec8649f6f1b27a0f2e47.
Verified before writes: R1 40/40 postimages + manifest, R0 29/29; no extra files,
tracked diff empty, HEAD b4a7685c6a7ef31e3d7fbb456249bf12645459df.
Owner: same Agent B/current chat, sole writer in existing isolated R1 worktree.

Only NEW experiments/magc/calibration/**, tests/test_magc_calibration*.py,
experiments/magc/CALIBRATION.md, docs/agent-reports/magc-r2-a/**.
All R1 files, tests, source and evidence remain byte-identical. No Git mutations,
dependencies, public DTO/schema, live, participants or R2-B.

- [x] Tests RED → strict whole-recording dataset validation and immutable snapshot.
  One participant, exactly two A blocks + one B block; A/B may share calibration
  visit session (R0), never recording/block/parent/content identities. Reject T1/T2
  before looking at their payload. Detect renamed/clock-shifted copies independently
  of annotations; declared source hashes and content hashes both in manifest.
- [x] Tests RED → minimal semantic one-to-one scorer, arrival latency p95 inverse
  empirical CDF, capped all-intended latency, FP/FN family weights and exact R0 J.
  Match switch destination + safety epoch; early/wrong/late/repeated outputs FP,
  unmatched targets FN. Accepted virtual dispatch required, STOP silence semantic.
- [x] Tests RED → exhaustive 81-grid, episode shrinkage, support guards, screening
  and tie-break. Freeze unsupported A families at zero; if candidate support becomes
  insufficient, zero that family and replay to a monotone fixed point (≤4 families).
  Record every original grid point including equivalent effective offsets.
- [x] Tests RED → one-shot B validation and deterministic global fallback on failed
  support/gates/J. No B-dependent candidate generation or re-selection. B evaluated
  only after A selection. All input validation completes before search; no skipping
  corrupt recordings. Immutable result offsets, audit and source/config hashes.
- [x] Synthetic fixture/CLI/report, separate-process determinism, D-zero/C and
  unchanged A/B/C. Preserve 85 R1 tests, focused 665, relevant full regression,
  source integrity, whitespace, independent read-only review and handoff.

Builder decisions: minimum scorer consumes pre-adjudicated point onsets and fixed
default AIR mapping; no human annotation UI/statistics/physical latency. Dataset
codec uses unchanged R1 cached prediction + palm_y events; no recognizer training.
Calibration support is ≥10 correct matches per family on each split, not ≥20 test
matches or CI. A family fallback may coexist with supported personalized families;
low support is explicitly not calibration PASS. Any B support failure zeros all.

Ledger: 37 data/scoring +10 search +4 integration/CLI =51 tests initially green.
Independent review found one Important numeric cancellation defect. Three added
boundary tests observed RED, fixed using exact decimal-token arithmetic in new
calibration only; 40 data/scoring green. Author found analogous FN/N boundary;
one more RED→GREEN test and integer cross-products give 41 data/scoring green.
Final full suite 2432/2432 includes 55 new
tests and all 85 R1 tests; focused+R1 subset 750/750 separately green. No R1 tuning.
Two independent calibration processes agree on report/offsets/D journals; A/B/C
and D-zero sanity preserved. Low-support synthetic fixture gives global zero.
Ruling: interpret supplied decimal timestamp tokens exactly for calibration
window/difference/screen arithmetic, isolated precision 768; preserve true excess
and all R1 float semantics. Cost if wrong: callers need canonical common-clock
inputs; source/config hashes explicitly freeze this numerical convention.
Miss-rate +5 pp uses exact integer FN/N cross-products, not displayed repeating
fractions; the final full suite and independent-process replay were repeated.
Ruling: scoped semantic J does not claim full FMA/intent-interval analysis; lack
of that later scorer limits scientific evaluation, not this calibration search.
Final review exclusions: R2-B, participants/live/hardware/annotation quality remain
unverified, as requested; author supplies CLI/full evidence independently.
No outstanding confirmed findings or deferred minors. No commit/push/merge.
