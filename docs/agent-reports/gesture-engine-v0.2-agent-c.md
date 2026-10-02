# Gesture Engine v0.2 — Agent C Offline Evaluation Report

Date: 2026-10-03

## Status

DONE for the Agent C implementation and verification scope. The candidate is
provided for coordinator review; this report does not declare whole-v0.2
acceptance or authorize integration.

## Frozen authority and Git

- Frozen documentation baseline: `97bb70e3154984cfcf63d242862af508c2793a6c`.
- Accepted Agent A parent: `da97d0b5e5e1439b6af5c4f3070f933cba23f1cf`.
- Branch: `agent-c/gesture-evaluation-v0.2`.
- Source commit: `ec359099b5e66df19434fec4c8ef71894e672e9e`.
- HEAD at report preparation: `ec359099b5e66df19434fec4c8ef71894e672e9e`.
- Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-c`.
- The separate report commit and final remote SHA are returned in the final
  handoff and recorded by the packaged Git log. This file cannot contain its own
  eventual commit SHA without changing that SHA.
- The worktree was created directly from accepted A, independently of B.
- Main and the main checkout's existing files are protected; no merge or other
  agent dispatch for integration is part of this task.

The design, implementation plan and roadmap were read before source mutation.
Task C interfaces and scope agree with the supplied task. Their historical
pre-documentation main references are provenance, not the branch parent.

## Changed tracked files

1. `src/musicpower/gesture/evaluation.py` — new library and report contract.
2. `src/musicpower/gesture_eval.py` — new dedicated CLI.
3. `src/musicpower/gesture/__init__.py` — additive public evaluation exports;
   existing A exports preserved.
4. `tests/test_gesture_evaluation.py` — real-storage library and CLI tests.
5. `docs/agent-reports/gesture-engine-v0.2-agent-c.md` — this separate report.

No dependency, pyproject, recognizer/model, Vision Core, app, debug-view or
README change. All 42 non-owned tracked parent files retain their original
raw-byte SHA256 values.

## Public interfaces

`EvaluationReport` is a frozen dataclass with exactly the specified fields:
`total`, `correct`, `accuracy`, `unknown_predictions`, `unknown_rate`,
`per_class_total`, `per_class_correct`, `per_class_accuracy`,
`confusion_matrix`. Produced mappings are read-only proxies and the produced
integer NumPy matrix is marked read-only. No generalized report-constructor
validation API was added.

`evaluate_samples(metadata_paths, config=GestureRecognizerConfig())` preserves
the supplied sample order. `evaluate_directory(data_dir,
config=GestureRecognizerConfig())` discovers sample metadata deterministically.
Both return an `EvaluationReport`.

`EvaluationError(ValueError)` identifies a failing metadata path. Ordinary
`load_sample(path)` failures are rethrown with their original exception as the
explicit cause. The catch is limited to the loader call; recognizer execution
remains outside it and `BaseException` cancellation is not caught.

The package adds exports for `EvaluationError`, `EvaluationReport`,
`evaluate_samples` and `evaluate_directory`.

## Evaluation behavior and metrics

Every accepted stored sample is one independent static observation:

`load_sample(path) -> sample.label / sample.features -> recognize_gesture(features, config)`.

No JSON/NPZ parser or storage schema is duplicated in production. Accepted
storage validation is unchanged. Corruption aborts evaluation explicitly,
rather than producing UNKNOWN, skipping a sample or returning a partial report.

Ground-truth strings are exactly `OPEN_PALM`, `FIST`, `VICTORY`, `INDEX_UP`.
UNKNOWN, case/whitespace variants, custom strings and empty strings fail with
metadata-path context. Labels are never stripped, normalized or coerced.

Matrix rows:

`OPEN_PALM FIST VICTORY INDEX_UP`

Matrix prediction columns:

`OPEN_PALM FIST VICTORY INDEX_UP UNKNOWN`

The matrix is always integer `(4, 5)`. Counts and per-class results are derived
from that same matrix, so its sum equals total. The four known diagonal cells
count correct predictions. The fifth column counts UNKNOWN predictions, which
never count as correct.

Accuracy is `correct / total`; UNKNOWN rate is
`unknown_predictions / total`. Each class accuracy is its correct count divided
by its ground-truth count. A zero denominator yields `0.0`. An empty dataset is
successful and returns zero counts/rates, all four zero-valued per-class
entries and a zero integer `(4, 5)` matrix.

## Discovery and error semantics

- Convert the root to `Path`.
- Missing root: `FileNotFoundError` naming the root.
- Existing non-directory: `ValueError` naming the root.
- List only direct children, filter regular sample files matching `*.json`,
  then sort by filename.
- Ignore nested directories, including a directory named with a .json suffix.
- Do not enumerate NPZ files as observations; `load_sample()` follows the JSON
  metadata's numeric filename.
- Use `iterdir()` so enumeration IO failures propagate, rather than being
  suppressed by `Path.glob()` and misreported as an empty successful dataset.
- Permission failures retain their standard `OSError` filename/path information.
  CLI errors display that standard representation.

## CLI

`build_parser() -> argparse.ArgumentParser` and
`main(argv: Sequence[str] | None = None) -> int` are public.
The module guard supports:

`python -m musicpower.gesture_eval --data-dir data/samples`

The default is `data/samples`, relative to the caller's working directory.
Success returns 0 and prints Total, Correct, Accuracy, Unknown predictions,
Unknown rate, four per-class accuracies/counts, the explicit prediction-column
order and the labeled confusion-matrix rows. Formatting is deterministic.

Expected user/data failures return 1, print a clear error with the responsible
path to stderr and produce no Python traceback or partial success report.
The module has no evaluation/output side effects at import. No threshold
tuning or automatic calibration options are added.

## Python and import provenance

Every check uses:

`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`

with process-local:

`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\gesture-c\src`.

Python is 3.11.16. Resolved module paths were explicitly checked for the new
evaluator/CLI, gesture package/recognizer and accepted Vision Core storage:
all point into this worktree's src. The shared editable installation and
dependencies were not changed.

## TDD evidence

| Phase | Observed RED | Observed GREEN |
|---|---|---|
| Library | 1 collection error in 1.20s, missing `musicpower.gesture.evaluation`, nonzero exit | 40 passed in 1.65s |
| CLI | 15 failed, 40 deselected in 0.56s, missing `musicpower.gesture_eval`, nonzero exit | 55 passed in 1.60s, including all library tests |
| Review regressions | 10 failed, 55 deselected in 1.75s, decoder errors/path loss/tracebacks and falsely successful unreadable directory | 10 passed, 55 deselected in 2.00s |
| Final evaluator + CLI | — | 65 passed in 2.39s |

Tests use actual temporary v0.1 pairs from accepted `save_sample()`.
Archive fault injection alters those generated files only; it does not add
a second storage schema/parser. Config tests change real recognizer behavior,
rather than merely inspecting mock calls. Discovery-order tests observe which
real invalid sample fails first. Two subprocess tests pin import/module
execution, and four subprocess archive regressions pin stderr/exit behavior.

The first regression fix run had 8 passes and 2 test assertion failures because
Windows `OSError` formats its filename using repr. The IO assertions were
corrected to inspect `PermissionError.filename` and that standard stderr
representation; the original failure/exit expectations remain strict.

## Independent candidate review and focused fixes

Agent E reviewed the frozen pre-fix candidate independently and reported:
0 Critical, 2 Important, 0 Minor. Candidate hashes were unchanged during review.
Agent E independently ran 55 candidate tests and the 822-test pre-fix full
suite. Its verdict was NEEDS_FIX, not a final post-fix acceptance.

Both Important findings were corrected in one focused pass, with regression
tests written and observed failing before the production changes:

1. Loader error taxonomy: unsupported compression, encrypted entry, invalid
   DEFLATE and a non-NPY member payload can surface NotImplementedError,
   RuntimeError, zlib.error and AttributeError. The evaluator now retains
   metadata-path context and the original cause for every ordinary loader
   failure. CLI presentation consequently remains clear and traceback-free.
2. Directory enumeration: `Path.glob()` can suppress PermissionError.
   Direct-child `iterdir()` discovery now propagates the error; a denied
   directory cannot be reported as a successful zero-sample dataset.

Permission verification used process-local IO fault injection, not an actual
filesystem ACL change. All archive cases used actual accepted-storage pairs.
No frozen storage/recognizer contract was changed to address either finding.
The fixes were validated by 10 regression tests and the renewed full suite;
no independent re-review or whole-stack acceptance is claimed.

Review boundaries retained: accepted A thresholds/configuration and B temporal
semantics are outside C's mutation scope; camera quality, empirical accuracy
and whole-v0.2 acceptance are separate gates. Additional symlink-containment
policy and deliberate dataclass/NumPy bypass protection were not introduced.

## Final verification

All commands ran in the isolated worktree with the explicit Python and
PYTHONPATH above.

| Check | Actual final result |
|---|---|
| Accepted A baseline, `-m pytest -q` before edits | 767 passed in 4.99s |
| `-m pytest tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_evaluation.py -q` | 251 passed in 2.39s |
| `-m pytest -q` | 832 passed in 10.66s |
| `-m pip check` | exit 0; No broken requirements found. |
| `-m compileall src tests` | exit 0 |
| Required import smoke | exit 0; Agent C imports OK |
| Import-origin assertions | PASS; all checked modules use gesture-c/src |
| `git diff --cached --check` before source commit | PASS |
| Protected parent-file raw hashes | PASS; 42 unchanged |
| Source commit staged scope | exactly the four source/test paths above |

The full suite increased from 767 to 832 by the 65 new evaluation/CLI cases.
These are deterministic synthetic feature-space tests persisted through real
storage; no empirical recognition-accuracy or hardware-quality claim is made.

## Contract audit A–P

| Gate | Result and evidence |
|---|---|
| A. Agent A recognizer unchanged | PASS; raw hashes and baseline diff; A tests included in final focused/full runs |
| B. Storage parser not duplicated | PASS; production has no JSON/NPZ parsing or schema implementation |
| C. load_sample used | PASS; evaluation.py:55 |
| D. Four exact ground-truth labels | PASS; evaluation.py:15–20; all four real-storage success cases |
| E. UNKNOWN GT rejected | PASS; exact-label lookup plus explicit error; regression covered |
| F. No label normalization | PASS; dictionary lookup on sample.label, case/whitespace/empty tests |
| G. Exact row order | PASS; explicit tuple; literal expected matrices |
| H. Exact five-column order | PASS; known tuple plus UNKNOWN; literal matrices and CLI output |
| I. Matrix shape 4x5 | PASS; evaluation.py:50; integer dtype/shape/sum tests |
| J. Exact zero empty behavior | PASS; library and CLI tests |
| K. Direct-child only | PASS; iterdir/filter and nested-directory tests |
| L. Deterministic sorting | PASS; filename sort and real first-failure ordering test |
| M. No stabilizer | PASS; static recognizer only, no temporal dependency/metrics |
| N. No threshold auto-tuning | PASS; supplied immutable config only, CLI has no tuning flags |
| O. Corrupt sample not UNKNOWN | PASS; chained EvaluationError; ordinary and adversarial real-archive tests |
| P. Vision Core unchanged | PASS; every protected tracked source/test/doc retains parent raw hash |

## Review artifacts

Post-report-commit artifacts remain uncommitted:

- `docs/agent-reports/gesture-engine-v0.2-agent-c-review.zip`
- `docs/agent-reports/gesture-engine-v0.2-agent-c-review.sha256.txt`
- `docs/agent-reports/gesture-engine-v0.2-agent-c-diff.txt`

The review allowlist contains the 15 requested source/contract/test/document
files plus the diff from accepted A to final C HEAD. Package integrity and the
ZIP SHA256 are confirmed in the final handoff after this report commit.
The ZIP, manifest and diff are excluded from both commits.

## Concerns

None within the authorized Agent C scope.
