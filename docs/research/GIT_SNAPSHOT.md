# MusicPower experimental Git snapshot

Date: 2026-11-12 (Asia/Bishkek).
Base: `b4a7685c6a7ef31e3d7fbb456249bf12645459df` (published v1.1).
Branch: `codex/musicpower-magc-verified-snapshot`.

This branch preserves the existing production release and the MAGC R1 virtual
replay, R2-A offline calibration, R2-B live infrastructure, R2-B-FIX-01 and
HW-01-FIX-01 software repairs. Production source, dependencies and release tags
are unchanged. No production code imports the experimental package.

## Recovery and publication

The original MAGC worktree was absent at preflight. The complete archive was
recovered from local Codex snapshot commit
`6caf3617fc6e5463c9d6a530202879a6d6148858`. All 444 original working-file SHA-256
values matched the independent review's saved manifest, including original CRLF
bytes. This archive was a single preservation commit based on v1.1, not a series
of published MAGC development commits. Its private/raw artifacts are not ancestors
of this publication branch. Existing published history is retained.

Publication copies remove user-specific paths and use explicit line endings for
source-hash contracts. This changes the R1/R2-A manifest digests. The three digest
literals in calibration/search and live import/header validation are rebound to
the complete portable manifests. Every hash check and fail-closed rejection is
retained. Calibration results' source hashes are rebound; metrics, configuration,
grid, selected offsets, screening and data lineage are unchanged. See
[PORTABLE_BINDINGS.json](PORTABLE_BINDINGS.json) and the historical
[original manifests](original-manifests/).

The only test logic adjustment replaces an absolute legacy camera-quality path
with a three-field [metadata projection](../../tests/fixtures/magc/README.md).
It contains no recording or participant data. The original file is unchanged.

R1/R2-A synthetic fixtures and replay outputs required by the existing integrity
contracts are included. They are generated software data, not local participant
datasets or empirical evidence of an advantage. The simulated recorder fixture
used by integrity tests is included with its original content hashes.

Stage handoffs/logs are historical records. Their original paths, statuses and
links describe the original stage; some raw evidence remains local. They do not
override this publication receipt or establish current hardware acceptance.

## Safe software verification

Use Python 3.11 and the dependencies in `pyproject.toml`. After installing the
project's development extra in an appropriate environment, from the checkout:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONUTF8='1'
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONPATH="$PWD\experiments\magc\live\bootstrap;$PWD\src;$PWD"
python -B scripts/verify_magc.py "$env:TEMP\musicpower-test-receipt.json" -q -p no:cacheprovider
```

The harness preserves the accepted no-audio bootstrap in Python subprocesses.
Tests use injected fake camera/tracker/audio resources. Do not run the hardware
CLI, the benchmark collector or `measure_analog.py` for this verification.
Current software results are recorded under [validation](validation/).

## Local exclusions and preserved work

No original worktree, dataset, recording, release tag or local change was deleted.
Original untracked files remain in their source worktrees. Reusable source and
portable document copies are committed here. See
[snapshot inventory](SNAPSHOT_INVENTORY.json) for exact paths, hashes and exclusions.

- `experiments_output/`, sample/recording directories, models, SoundFonts,
  virtual environments and caches stay local.
- Original Office documents stay local; proposal/methodology prose is preserved
  under `historical-proposals/` without Office author metadata or original layout.
  These are historical proposals/templates, not implemented-feature claims.
- Old review ZIPs and duplicate diff/hash packages stay local. Their source is
  already present in published branches; a compact original-file inventory is
  preserved instead of duplicating those changes.
- Raw/intermediate MAGC logs, preimages, repair patches and fake fault-run archives
  remain in the local recovered archive. Selected technical handoffs, full-suite
  summaries, original manifests and required synthetic fixtures are published.
- Two historical verification helpers with machine-specific paths are excluded;
  the portable harness replaces their local execution dependency.

The additional measurement scripts are preserved research utilities. Their
hardware paths are unverified in this task. `calculate_accuracy_metrics.py`
contains fixed success wording in its Markdown formatter; do not treat those
labels as validated acceptance. Only the numerical offline smoke checks were run.

## Acceptance boundary

Software regression and source integrity do not establish graceful shutdown on
real hardware. Live audio and participant-study readiness remain unaccepted.
No camera, native audio or participant experiment was run. No new scientific
research or efficacy claim is included. A merge into `main` needs a separate
decision and appropriate acceptance; this task only publishes the feature branch.
