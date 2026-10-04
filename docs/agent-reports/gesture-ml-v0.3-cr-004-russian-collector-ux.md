# Gesture ML v0.3 — CR-004 Russian Collector UX

## Status and authority

DONE — presentation correction implemented and verified without a physical
camera or real participant collection. Gesture ML v0.3 remains NOT ACCEPTED.

- Accepted integration parent: 3b4a2ed2fae9337441d2f23a182c71de67da3528.
- Unchanged main/documentation baseline: 77105c1ebdeb4f239f31c6ff8327c7d30e2addfd.
- Original accepted collector: 05fab9d17b561ff28b22022e700d7311b62f90b7.
- Branch: cr-004/russian-collector-ux.
- Worktree: C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-cr004.
- Source commit: 1019b36be0e1bfc657307de4599c1d8208aeed42 (fix: localize guided collector UX).
- This report is committed separately as docs: report Gesture ML v0.3 CR-004.
  Its eventual SHA and matching remote HEAD are recorded in the final handoff.

Preflight fetch/prune succeeded after a transient connection-reset retry;
both specified remote SHAs matched. Worktree started at the exact accepted
integration parent. All nine required files were read fully before edits.

## Trigger

User hardware review found English/internal protocol instructions unclear
before real participant collection. The collector technically worked, but a
first-time participant had to interpret gesture/condition codes and text
drawn over the camera image.

## Decision

Russian-only participant UI for coursework. Internal labels, conditions,
metadata and developer CLI/log messages retain their accepted meanings.
The CR-004 user correction supersedes old English overlay examples and the
earlier OpenCV-only text-rendering wording; OpenCV remains the window backend.

The pure immutable _UiCopy translates all five labels and eight conditions.
Known conditions explain distance and rotation separately. Left/right explicitly
means rotating the hand, rather than moving it across the image. UNKNOWN prompts
explain the requested unsupported pose. Status messages cover readiness, active
recording, cooldown, poor hand visibility, excessive movement and completion.
Active recording permits gentle variation; ENTER readiness and exit controls
are displayed in the appropriate states.

## Rendering

Pillow Image/ImageDraw renders Unicode using Windows system fonts.
Regular font resolution tries Segoe UI, Arial, then Calibri beneath %WINDIR%\Fonts.
All Russian letters including Ё/ё must have nonempty glyphs distinct from a
missing-character glyph. Bold Segoe UI is preferred; a usable regular font
provides the fallback. No font file is bundled or shared.

Frozen _UiFonts resources are constructed once in main before _run and before
camera/tracker construction, then reused by every render. No per-frame
ImageFont.truetype or cv2.putText call renders participant text.
Missing/unusable Cyrillic fonts return a clear Russian error before camera start.

The dedicated instruction card sits below the camera image, separated from
identity/progress statistics. Measured text wrapping and dynamic panel height
avoid clipping long hints. Synthetic 640-pixel previews had 243-pixel initial
and 263-pixel active panels. These previews are visual checks of synthetic
frames, not a Windows webcam acceptance claim.

BGR -> RGB -> BGR conversion produces an independent uint8 three-channel output
of the original width and increased height. The entire camera content area
remains pixel-identical, including channel order; input BGR is not mutated.
Dataset saves still receive the original selected observation, never the UI canvas.
OpenCV imshow/waitKey and the ASCII window title remain in use.

## Data contracts

UNCHANGED.

The accepted controller, dataset schema/storage, 82-D extractor, IDs, label and
condition codes, exact 23-block/150-sample plan, 0.5 s stability, real-observation
medoid, earliest-valid tie rule and 0.8 s cooldown are unchanged.
CR-002 observation timestamps and CR-003 shutdown lifecycle are unchanged.

A structural AST comparison proved that _run matches its parent after removing
only the extra private font argument and its renderer pass-through. Parser and
argument preflight ASTs match exactly. All 83 protected tracked files remain
SHA256-identical to the initial worktree snapshot.
The primary checkout retained main at its baseline, original dirty/untracked
state and all 70 original tracked/nonignored file hashes.
Shared environment distribution versions were preserved; only a NEW child
verification environment was installed.

## Changed files

Exactly six source/documentation paths in the source commit:

- pyproject.toml
- src/musicpower/collect_dataset.py
- tests/test_gesture_ml_collector.py
- tests/test_gesture_ml_collector_ui.py
- docs/gesture-ml-data-collection-guide-ru.md
- README.md

The separate report commit adds only:

- docs/agent-reports/gesture-ml-v0.3-cr-004-russian-collector-ux.md

The existing collector test file changes only its fake renderer boundary and
obsolete English UI assertions. All 88 original behavioral cases remain.
No app, Vision Core, gesture engine, collector controller, storage, model,
training or comparison source was changed.

## Guide

docs/gesture-ml-data-collection-guide-ru.md contains the requested 13 short
Russian sections for participants/helpers. It explains gestures, relative
distances, hand rotation, automatic blocks, gentle movement, troubleshooting,
unsupported poses, Q/Esc exit and interrupted sessions. It states that full
webcam frames, coordinates and technical features are recorded with participant
consent, under P01/P02/P03 without a stored real name. Restarted counts begin
at zero while old files are retained. The README adds only a concise Russian
UI note and link in its existing dataset collector section.

## Dependency and clean environment

The only pyproject change is the direct dependency Pillow>=11,<13.
Observed Pillow version: 12.3.0.

NEW environment:
C:\Users\isari\Cursor\MusicPower\.venv\gesture-ml-cr004-verify-e422cd8201664bdba586afc34176f294

Created from the known CPython 3.11.16 base runtime. Before install it contained
only pip 24.0 and setuptools 79.0.1; include-system-site-packages=false and user
site disabled. Installation from the CR-004 worktree with
python -m pip install -e ".[dev]" passed. Clean checks clear PYTHONPATH; editable
module paths resolve to gesture-ml-cr004/src, not the primary checkout.

| Component | Observed version |
| --- | --- |
| Python | 3.11.16 |
| Pillow | 12.3.0 |
| MediaPipe | 0.10.35 |
| OpenCV provider | opencv-contrib-python 4.14.0.94 |
| cv2 | 4.14.0 |
| NumPy | 2.4.6 |
| scikit-learn | 1.9.1 |
| joblib | 1.6.0 |
| pytest | 9.1.1 |

All four OpenCV distribution names were audited. Exactly one provider exists;
opencv-python, opencv-python-headless and opencv-contrib-python-headless are absent.

## TDD and tests

Initial RED/GREEN used the existing interpreter read-only, with command-local
PYTHONPATH pointing to CR-004/src. Final checks used the new environment above.
For commands below, python means the corresponding exact Scripts/python.exe.

| Stage / command | Actual result |
| --- | --- |
| Parent baseline: python -m pytest -q | 1646 passed in 44.71s |
| Copy RED: python -m pytest tests/test_gesture_ml_collector_ui.py -q --tb=short | 45 failed in 1.66s, AttributeError: _build_ui_copy absent |
| Copy GREEN: same UI file -q | 45 passed in 1.40s |
| Renderer/font RED: UI file -q -k 'render or font' --maxfail=1 --tb=short | Missing _load_ui_fonts, 1 setup error / 54 deselected in 1.53s |
| Direct-dependency RED: UI file -q -k pillow_is --tb=short | Pillow absent from direct dependencies; 1 failed / 60 deselected in 1.48s |
| Renderer + original collector GREEN | 149 passed in 2.58s; 61 new UI and 88 existing collector cases |
| Focused A models/features/dataset + collector + UI in clean env | 434 passed in 15.36s |
| All test_gesture_ml_*.py, explicit file list in clean env | 681 passed in 22.04s |
| All 14 accepted v0.1/v0.2 regression files in clean env | 1026 passed in 12.77s |
| Full clean suite: python -m pytest -q | 1707 passed in 30.41s |
| python -m pip check | PASS — No broken requirements found |
| python -m compileall src tests | PASS, exit 0 |
| python -c "import PIL; import musicpower.collect_dataset; import musicpower.gesture_ml; print('CR-004 imports OK', PIL.__version__)" | PASS — CR-004 imports OK 12.3.0 |
| git diff --check / git diff --cached --check | PASS |

The focused command was:

    python -m pytest tests/test_gesture_ml_models.py tests/test_gesture_ml_features.py tests/test_gesture_ml_dataset.py tests/test_gesture_ml_collector.py tests/test_gesture_ml_collector_ui.py -q

All-v0.3 file selection avoids PowerShell literal-wildcard handling:

    $taskV03Tests = @(rg --files tests -g 'test_gesture_ml_*.py' | Sort-Object)
    python -m pytest @taskV03Tests -q

The accepted regression command was:

    python -m pytest tests/test_models.py tests/test_features.py tests/test_motion.py tests/test_stability.py tests/test_capture.py tests/test_storage.py tests/test_tracker.py tests/test_pipeline.py tests/test_gesture_models.py tests/test_gesture_recognizer.py tests/test_gesture_stabilizer.py tests/test_gesture_evaluation.py tests/test_gesture_pipeline.py tests/test_packaging.py -q

An initial literal-wildcard invocation yielded no tests/exit 4; the observed
681-test result above is the successful corrected rerun.
A status audit initially compared --short --branch with a --short snapshot;
matching flags corrected that comparison, with all original bytes preserved.

Tests cover all copy mappings, all states, no exposed codes, immutable copy,
real Pillow/FreeType rendering, Cyrillic text receipt, wrapping at 320 pixels,
synthetic camera color/alias preservation, load once/reuse, fallback order,
missing Cyrillic and missing-font pre-camera errors, import isolation and all
previous controller/runtime behavior. No OCR, real model, webcam or participant
data was used.

## Contract audit

PASS A–X.

| ID | Evidence |
| --- | --- |
| A | Participant panel copy is Russian; all label/condition/state cases pass |
| B | Frozen internal label enums/models unchanged; mappings are display-only |
| C | Frozen condition constants unchanged; all eight translated and codes hidden |
| D | Metadata schema/models unchanged; focused round-trip tests pass |
| E | Controller/plan unchanged, exact 23 blocks / 150 pinned |
| F | Stability source/defaults and accepted behavioral assertions unchanged |
| G | Medoid source/parity/same-observation tests unchanged and green |
| H | Cooldown source/default 0.8 and duplicate-time cases unchanged and green |
| I | Dataset storage unchanged; original save-coherence/runtime tests retained |
| J | Primary copy contains human instructions instead of protocol codes |
| K | Both left/right explain rotating the hand rather than translating across image |
| L | Relative guidance only; no exact distance/angle claim |
| M | Save labels still come from requested block; recognizer guards remain green |
| N | Actual Pillow renderer receives Cyrillic; cv2.putText forbidden by renderer test |
| O | No font files in tracked change scope or review allowlist |
| P | Font resources loaded once before runtime and reused across frame renders |
| Q | Missing/font-without-Cyrillic errors occur before camera/tracker construction |
| R | Synthetic BGR and every camera-region pixel/channel remain unchanged |
| S | OpenCV imshow/waitKey backend and existing Q/q/Esc/ENTER behavior retained |
| T | Participant guide has all 13 requested sections |
| U | README guide link present; unrelated text unchanged |
| V | Existing privacy text retained; guide states full-frame capture and consent |
| W | ML artifact/training/recognizer/comparison paths SHA256-identical |
| X | No real participant data collected, accessed for collection, committed or packaged |

## Independent source review

A single fresh-context Agent E reviewed the exact staged six-file candidate,
tree 27074114ea65c90c0657bef567bdea313871e067, against CR-004 and the accepted parent.
Result: PASS / READY_FOR_SOURCE_COMMIT. No Critical, Important or Minor finding.

Independent checks: 149 collector/UI tests passed in 2.00s. A camera-free probe
checked all 23 blocks x 6 states x 320/640-pixel widths: 276 combinations.
Every text bounding box stayed inside the canvas, and camera pixels were
preserved. At 640 px panels measured 178–263 px across all states; at 320 px,
178–369 px. Read-only postflight showed no source/index/HEAD drift.

Reviewer boundaries and executor rulings:

- Live camera/window usability, DPI, frame rate and participant comprehension
  require hardware retest. Synthetic rendering cannot establish these results.
- S02 leakage, class ordering and artifact loading retain their accepted
  frozen implementations; this correction audits unchanged scope and runs
  regression, without reopening their previous semantic acceptance.
- Historical RED and clean-environment creation remain executor evidence;
  the reviewer independently reproduced the 149 relevant tests.
- Final report/ZIP/remote SHA follow source acceptance; the executor is
  responsible for their separate integrity/publication checks.

The explicit user correction governs presentation over old English examples.
Generic skill scratch/ledger scripts are omitted to respect the exact write
allowlist. Reviewing the frozen staged source before its required commit keeps
any necessary fixes within that source commit; report/archive follow afterward.
None of these choices changes a product/data contract.
No deferred minor or unresolved review finding.

## Review package

The untracked ZIP, SHA256 manifest and parent-to-final-HEAD diff use an exact
14-file allowlist: pyproject, CLI, frozen collector/models, original collector
and new UI tests, guide, README, frozen design/implementation, accepted B/I
reports, this report and the diff. No fonts, participant JPG/NPZ, data directory,
model .task/.joblib, venv/cache or previous archive is included.

Integrity gates: exact allowlist, no duplicate/absolute/drive/traversal names,
CRC success, archived SHA256 equal to current raw file bytes. Each archive
entry is listed in the separate manifest; the ZIP hash is reported separately.
Coordination artifacts stay untracked/ignored and outside both commits.

## Hardware

RUSSIAN UI RETEST REQUIRED.
No Windows webcam run was performed by this task; deterministic rendering and
fake-resource cleanup do not constitute participant or hardware acceptance.

## Real dataset

NOT COLLECTED. No real P01/S01 was started.

## Concerns

No unresolved correction defect. Russian UI manual retest, real-data collection
and remaining v0.3 acceptance gates remain separate. v0.3 is NOT ACCEPTED;
main/integration branches are unchanged. No Agent I reintegration or v0.4 work
was started.
