# MusicPower CR R3 01 protocol authority refresh

Date: 2026-10-07, Asia/Bishkek. Scope: documentation only.

RESULT: CORRECTION_VERIFIED. DECISION: publish the authorized documentation delta using commit `docs: refresh v0.3 pilot authority`.

## Authority

- Main/origin-main before correction: `98d3e1bcf002b6bc12af1b911bc4cd6090d161a9`, confirmed after `git fetch origin --prune`.
- Exact local/remote experimental branch: `agent-i/gesture-ml-v0.3-integration` at `fc7545fd18968dd8b3a18f6c6e63562c44fb6803`.
- Exact experimental worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-i`.
- Main contains published reconciliation documentation and no experimental Gesture ML implementation.

The coordinator ruling treats `98d3e1bcf002b6bc12af1b911bc4cd6090d161a9` as a trusted reconciliation baseline, rather than a permanent exact HEAD. Protocol preflight now requires this baseline to be an ancestor of current main, rejects changes under `src/`, `tests/`, `pyproject.toml` and `.gitignore`, and permits only reconciliation/protocol documentation paths in the committed delta. Other root/config/runtime paths are also rejected by that documentation allowlist. README is not experimental source authority.

The actual current main SHA is captured dynamically and saved to the experiment log `current-main-sha.txt`. No future publication SHA is hardcoded. The v0.3 branch, HEAD and frozen file-hash checks remain exact.

## Changed paths

1. `docs/reconciliation/2026-10-06-r3-tomorrow-v03-protocol.md`: baseline wording, repository-relative authority-manifest path, coordinator-approved ancestry/protected-path/documentation checks and dynamic main metadata.
2. `docs/reconciliation/2026-10-06-r3-v03-authority.json`: exact byte copy of the original external R3 `evidence/preflight.json`.
3. `docs/agent-reports/musicpower-cr-r3-01.md`: this report.

Manifest SHA256: `9b33d771e3bc28ecb88d87f4181bcb38cf80014f722fbff4155cb23f2954ed6e`.

The JSON is a historical frozen snapshot. Its embedded old main state was deliberately not rewritten. Protocol validation reads the exact v0.3 worktree entry and `files_sha256` map; current main uses the independent trusted-baseline lineage check.

## Validation

| Gate | Actual result |
|---|---|
| v0.3 source hashes | PASS: all 91 tracked files and all 95 frozen-map files match |
| Manifest copy | PASS: source and destination byte-identical, matching SHA256 |
| JSON | PASS: parsed; exact v0.3 worktree and non-empty files_sha256 map present |
| PowerShell native parser | PASS: 10 fenced blocks, zero syntax errors |
| Embedded Python syntax | PASS: four snippets parse |
| Protocol delta | PASS: only original CR changes plus coordinator-authorized main guard/logging and explanatory wording |
| Remaining PowerShell blocks | PASS: all nine other blocks byte-identical to preimage |
| Methodology | Unchanged: participants/tiers, S01/S02, 23 blocks, 150/session, 300 minimum, UNKNOWN poses, split, threshold, metrics, privacy, result policy and no unsafe resume |
| Regression | `QT_QPA_PLATFORM=offscreen`; main-source interpreter; `python -m pytest -q`: **1964 passed in 36.07s**, exit 0 |
| Dependency check | `python -m pip check`: **No broken requirements found**, exit 0 |
| Whitespace | `git diff --check`: PASS |

The regression was run once. Later edits remained within protocol/report documentation, so focused parser/delta/integrity checks cover those edits. No source, tests, pyproject or experimental branch changes were made. No collector, real training or experiment was started. No migration, DB/storage mutation, branch integration, force push or cleanup was performed.

Evidence is saved outside the repository at `C:\Users\isari\.codex\reports\musicpower-cr-r3-01-2026-10-07`: preflight/postflight inventories, protocol preimage and verification, parser results, pytest and pip-check logs. The publication commit SHA and remote equality are recorded in the final handoff and publication evidence after the commit exists.

## Scope disposition

The protocol's existing external references for copying `protocol-frozen.md` and locating the result-export schema remain unchanged, as required by the restriction on other commands. They still depend on the original local R3 report directory. This CR makes the **authority manifest** durable and resolves the main-HEAD publication contradiction; it does not relocate those other references. Hardware collector acceptance and empirical S02 results are not asserted by this documentation correction.
