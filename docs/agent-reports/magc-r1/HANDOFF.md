# MUSICPOWER — MAGC Agent B — R1

RESULT = PASS (scoped isolated experimental implementation + virtual tests).

BASELINE = `b4a7685c6a7ef31e3d7fbb456249bf12645459df`, Git tree
`e07aecab1a8ab87c18f0bd950636954fd099ef91`.

WORKTREE = `${USER_HOME}\.codex\worktrees\musicpower-magc-r1-agent-b\MusicPower`,
detached HEAD; sole mutation owner MAGC Agent B. No commit/push/merge.

SOURCE_MUTATIONS = only new `experiments/magc/**`, `tests/test_magc_*.py`,
`docs/agent-reports/magc-r1/**`. Existing tracked source mutations = 0.
Production GestureStabilizer/MusicSession/GUI/Gesture Pad, public DTO, profile
schemas/dependencies, main and release tags remain unchanged.

SOURCE_INTEGRITY = R0 29/29 artifact hashes and canonical 251/251 raw file hashes
match; fingerprint `f907c5bc22d12b856111ad28d5f803a9c6b12ce0ec6fcbe190a7d90e0474b698`.
New checkout has 28 LF/CRLF-only differences from raw canonical snapshot; all
204 baseline tracked files match content after EOL normalization, Git diff empty.
This is not a raw-manifest PASS for every worktree file. Frozen B core raw SHA-256
`293e253c11a62e9b6e0b104d3175da052c6c054d860f21459a9b3a053ccdae7a` matches exactly.
Full path lists and tag objects/peeled targets: [source-integrity.json](source-integrity.json).

NEW_TESTS = 85 passed (1.69 s), exit 0, three new modules.
FOCUSED_REGRESSION = 665 passed (31.29 s), exit 0, exact eight-module R0 suite.
FULL_REGRESSION = 2377 passed (54.86 s), exit 0, after final source fix.
DIFF_CHECK = `git diff --check` clean; new-file whitespace separately checked.
TYPESCRIPT / ESLINT = N/A (Python). Browser/camera/hardware/audio = NOT_RUN.

POLICIES = A RAW; B unchanged production frozen core; C R0 adaptive dwell;
D immutable bounded frozen personal offsets. Core B directly compared over 2000
seeded observations including equal timestamps/sparse gaps. D-zero equals C over
1000 seeded observations and all three replay fixtures (except policy identity).
Action families select thresholds; geometry score is never a probability.

SAFETY = common validated ingress, .200 sensor/.180 hand-loss arrival watchdog,
epoch/terminal guard rechecked immediately before dispatch, accepted note ledger,
NOTE_OFF → ALL_NOTES_OFF → bend cleanup, atomic virtual batch validation.
Tested no late NOTE_ON after stop, stale/old epochs and frames, equal timestamps,
low FPS, camera loss, sustained holds, musical state changes and reject/partial
dispatch faults. Same forced active note A–D gives identical safety/dispatch
journals; four synthetic opportunities, zero participant observations.
Partial dispatch stays explicitly indeterminate even after virtual cleanup.

DETERMINISM = nominal/fault/low-FPS fixtures replayed twice in separate Python
processes; all A–D output bytes match each other across repeats and archived logs.
All archived fixtures end with zero unresolved virtual notes. Input/output hashes
in [determinism.json](determinism.json) and per-fixture summary files.

INDEPENDENT_REVIEW = one Important overflow validation defect found and fixed.
Seven reproductions observed RED then GREEN; full regression repeated after fix.
Reviewer did not re-review the fix; author verified it with regression evidence.
No outstanding Critical/Important findings or deferred minors.
Details and scope exclusions: [REVIEW.md](REVIEW.md).

KNOWN_LIMITATIONS = virtual acceptance does not prove sound, hardware Note Off,
physical latency, timing under process/backend/OS failure, or MAGC superiority.
No live timer is implemented. D accepts bounded frozen offsets; participant
calibration 81-grid selection/shrinkage/scoring and event matching are future
analysis work, not validated by this prototype. Sample size/power/event-support
must be checked from an authorized pilot; no participants/test tuning here.

Additional Gesture2Music 2026 and ECTS 2025 prior art, watchdog hardware limits,
future independent timer requirements and pilot/support rules are documented in
[README](../../../experiments/magc/README.md). Original R0 files were not modified.

NEXT_ACTION = owner reviews this isolated R1 and its exact postimage manifest.
Live integration, hardware experiments, participant collection and Git
commit/push/merge require a separate task/approval; none started automatically.

## Evidence

- [Plan and decisions](PLAN.md)
- [New tests](new-tests.txt)
- [Existing focused regression](focused-regression.txt)
- [Final full regression](full-regression.txt)
- [Common forced safety equivalence](common-safety-equivalence.json)
- [Nominal replay summary](replay/nominal/summary.json)
- [Fault replay summary](replay/faults/summary.json)
- [Low-FPS replay summary](replay/low_fps/summary.json)
- `postimages.sha256.json` lists all new file bytes, excluding itself.
