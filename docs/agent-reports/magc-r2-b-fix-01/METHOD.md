# Reproduction and limits

Run from the existing MusicPower worktree. Use the existing interpreter; do not
install dependencies or create devices. All new data below is synthetic.

```powershell
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONPATH="$PWD\src;$PWD"
& '${MUSICPOWER_ROOT}\.venv\Scripts\python.exe' -B -m pytest -q -p no:cacheprovider tests/test_magc_live_integrity_fix.py
```

For a new local reproduction directory (choose an unused absolute path):

```powershell
& '${MUSICPOWER_ROOT}\.venv\Scripts\python.exe' -B docs/agent-reports/magc-r2-b-fix-01/reproduce.py --output '${USER_HOME}\.codex\visualizations\2026\11\01\magc-fix01-repro-new'
```

This runs only simulated observations and virtual MIDI, imports the existing
supported R2-A report, checks exact report binding and repeat A-D replay, then
injects quality write failure and verifies incomplete manifest/loader rejection.
Existing output directories are rejected, never erased/resumed/overwritten.
The archived reproduction is in calibrated-simulated-run, calibrated-replay-*.json,
quality-write-failure and reproduction.json. Original independent E reproduction
artifacts were read in place; original-review-reproductions.json records rejection
of both quality failures and both bad calibration reports without modifying them.

Exact regression commands, environment, exit codes, summaries and source hashes
are recorded in test-metadata.json. run_checks.py reproduces those commands but
rewrites only this repair's logs; preserve the frozen evidence before rerunning
that helper. The direct pytest commands do not rewrite these evidence files.
verify_integrity.py checks the 335-file preimage allowlist, main/HEAD/tags, all
canonical/R0/review files, repeat archived replay and valid report imports. It
refreshes repair.patch and integrity-and-determinism.json in this repair directory.

## Publication contract

The single writer closes and fsyncs events.jsonl before finalization. A complete
session is not exposed until all mandatory artifacts have been written, fsynced,
closed, read back and checked by the loader. Publication uses same-directory
pending files and os.replace for the final manifest. Before that replacement,
manifest is missing/incomplete and readers reject it. Failed finalization retains
the journal, pending files and incomplete marker; best-effort marker records the
cause. There is no automatic recovery that promotes a partial dataset.

Standalone Recorder journals keep their existing contract without quality.
Runner sessions, including old recordings, are distinguished by capture_outputs
in their hash-chained header. These require the quality hash binding, complete
recorder/producer metadata and start/stop lifecycle. A missing auxiliary map no
longer bypasses session quality validation. Old intact sessions remain readable.

Atomic replace/fsync/read-back is a local filesystem consistency scheme. It does
not establish power-loss durability of every filesystem/controller, directory
metadata persistence, or physical hardware safety. Subsequent missing/corrupt
artifacts are rejected by the reader even if a complete manifest survives.

## Frozen calibration import

The accepted hash-bound R2-A manifest/reference fixes required core source
identities and R0 config. Old reports have 53 core source hashes; newer reports
may additionally hash current experimental modules. All declared paths/digests
are checked. Empty/subset maps, unsafe identities, config/source digest drift,
test splits, participant/recording conflicts and inconsistent audit rows reject
before session creation. No input is silently repaired or normalized.

Validation checks all 81 grid rows, support/rho/applied offsets, support resets,
screening, same-effective-offset metrics, zero=C, tie-break, chosen full metrics,
B validation, final support, status/fallback and final offsets. It uses unchanged
R2-A scoring helpers and never optimizes/replays calibration or consumes test
labels. Actual imported byte digest plus dataset/config/source digests are
recorded in the header. This establishes internal consistency and traceability,
not trusted owner approval, sensor authenticity or a cryptographic signature.
Raw calibration recordings are not embedded in the result report, so import is
not an independent recomputation of all compact candidate metrics from raw data.

No production, A/B/C/D algorithm/formula, old test/evidence/data, dependency or Git
changes. Camera/native audio/participants remain NOT_RUN and unauthorized here.
