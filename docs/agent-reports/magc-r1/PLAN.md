# MAGC R1 isolated implementation plan

Owner: MAGC Agent B, this chat only. Baseline: b4a7685c6a7ef31e3d7fbb456249bf12645459df.
Spec: ${USER_HOME}/.codex/visualizations/2026/11/01/musicpower-magc-r0/MAGC-ALGORITHM-SPEC.md
R0 artifact manifest: 29/29 exact hashes; source-before: 251/251 exact hashes.
Source fingerprint: f907c5bc22d12b856111ad28d5f803a9c6b12ce0ec6fcbe190a7d90e0474b698.

## Scope and architecture

Only new experiments/magc/**, tests/test_magc_*.py, docs/agent-reports/magc-r1/**.
No tracked production edits, dependencies, public DTO/schema edits, commits or live activity.
Python 3.11, existing NumPy and pytest, unchanged AIR controller/mapper and frozen B imports.
One ingress contract feeds independent A/B/C/D state, controller, safety and virtual ledgers.
Source time drives evidence; arrival time drives watchdog and virtual dispatch.

## Tasks

- [x] Policy tests RED, then A RAW, B frozen adapter, C adaptive state machine,
  D immutable bounded offsets GREEN. Assert R0 literal .080 PLAY, .040 STOP,
  .160/.200 switch examples, weighted S/Q, strict 3 timestamps and gap boundaries.
- [x] Ingress/safety/executor tests RED, then shared validation, heartbeat, hand loss,
  epoch/stop and atomic virtual dispatch GREEN. Reuse unchanged AIR renderer.
  Validate repeated frames/timestamps, malformed payloads, stale frame age,
  exact deadline before observation, pending old epoch and partial fault cleanup.
- [x] Replay tests RED, then JSON fixtures/CLI and independent event logs GREEN.
  Compare B directly to production core; D-zero to C ignoring identity metadata;
  common active-note safety fixture A-D; rerun fixtures byte-for-byte.
- [x] Existing R0 focused suite + new tests; full regression; source integrity,
  diff whitespace check including new files; independent final code review.
- [x] Record limitations, prior art, source hashes, replay hashes and handoff.

## Review focus

Equal-time replacement must not rewrite history/integral. Watchdog cannot be
kept alive by frozen t or duplicates. A frame at an expired deadline starts a
fresh run. A failed dispatch cannot leave a successful ledger claim. Timeout
retains instrument/pitch mode; gesture STOP and toggles do not reset epochs.

## Ledger

Preflight: clean tracked baseline, detached isolated worktree created by native tool;
existing focused subset 439 passed. No other MAGC paths found in registered worktrees.
Ruling: apply initial explicit R1 implementation authorization over historical R0
IMPLEMENTATION_AUTHORIZED=NO; R0 records its own earlier authorization state only.
Ruling: D takes validated frozen offsets; participant calibration/search and scoring
are future experimental analysis, no participant data or test tuning in R1.

Policy/runtime/replay tasks: tests first; corrected hand arithmetic in synthetic
expectations (history agreement and existing G4 mapping); algorithm coefficients
never tuned. 78 tests green before independent review, 665 existing focused green.
Final review: independent read-only reviewer found numeric overflow bypass.
Final: fixed overflow — seven RED reproductions, shared boundary and decoder fix,
85 new tests GREEN, full regression 2377/2377. Initial full run was 2370/2370.
Ruling: Git-native checkout has 28 EOL-only raw differences from canonical R0
snapshot; same Git tree and no content mismatches after LF/CRLF normalization.
Canonical 251 raw files and frozen B core match exactly. This is not a claim of
raw equivalence for all worktree files; source-integrity.json lists all paths.
Final: Ruling: review exclusions remain unverified future work (D calibration
optimizer, participants/hardware/live). Reviewer did not certify manifests/full
suite; author provides separate measured evidence. No deferred minors.
Retain detached worktree and all uncommitted postimages; no commit/push/merge.
