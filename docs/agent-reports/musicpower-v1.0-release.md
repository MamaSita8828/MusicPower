# MusicPower v1.0 Coursework Release

STATUS: READY_FOR_PUBLICATION; published release authority is annotated tag `v1.0`.
DATE: 2026-10-07 (Asia/Bishkek).
AGENT: RLS1.
MAIN BEFORE / BASE_SHA: `e6b86a5539c5257feafd1d333c6a579e6e0c318c`.
WORKTREE: `C:/Users/isari/Cursor/MusicPower`, branch `main`.
PACKAGE: `musicpower==1.0.0`.
PYTHON: CPython 3.11.16, Windows x64, project `.venv/Scripts/python.exe`.

## Release identity and publication

Release SHA authority: `git rev-parse 'v1.0^{commit}'`, the commit containing
this report and targeted by the annotated tag
[v1.0](https://github.com/MamaSita8828/MusicPower/tree/v1.0).
The literal V1_RELEASE_SHA is recorded in the final response and the external
`publication.json` below. A committed report cannot embed its own commit hash.

Publication requires the postcommit full suite and pip check to pass, a fresh
fetch proving origin/main still equals BASE_SHA before normal main push, tag
absence before creation, and local/remote main plus dereferenced tag equality.
No force push, merge, rebase or v0.3 integration is authorized or performed by
this release preparation. Final command outputs and remote equality are sealed
externally after publication, without an extra report/amend commit.

## Scope and accepted lineage

v0.5 Final UI / Demo, M1 measurement tooling and coursework documents are
ACCEPTED under the supplied release authority. Final user hardware smoke is
12/12 PASS. No new feature, architecture change or research is included.

Changed paths are limited to:

- `pyproject.toml`: historical 0.1.0 becomes 1.0.0; dependency declarations,
  package/module names and Python requirement stay unchanged.
- `README.md`: current Windows launch, assets, compact accepted feature
  summary, coursework documents, validation and limitations.
- `docs/agent-reports/musicpower-v1.0-release.md`: this release record.
- `docs/2026-10-02-musicpower-roadmap-v1.0.md`: release readiness and deferred
  optional follow-ups.

Accepted runtime: MediaPipe tracking; TWO_HAND / ONE_HAND; NORMAL / SWAPPED;
OPEN_PALM / FIST / VICTORY / INDEX_UP; SCALE / CONTINUOUS; Play Y controls pitch
C3-C6 and Expression Y controls CC11; Piano, Violin, Acoustic Guitar, Flute and
Cello; real FluidSynth audio; PySide6 GUI; Start/Stop/restart/error cleanup;
script-only runtime measurement tooling.

Product algorithm changes: 0. No changes under `src/`, `tests/` or `scripts/`.
All protected tracked bytes, coursework DOCX and user/untracked preflight
files are preserved. No DB/Prisma/ES/Redis mutation or destructive cleanup.

## Fresh validation

Preflight fetch/prune succeeded. main and origin/main both equalled BASE_SHA.
Tracked/staged/unmerged state was clean; 10 existing untracked files were
recorded for preservation. The verification environment is the existing
project Python 3.11 virtual environment.

| Gate | Actual precommit result |
| --- | --- |
| `python -m pip install -e .` | PASS; musicpower 1.0.0 installed editable from this worktree |
| `python -c "import musicpower; print(musicpower.__file__)"` | PASS; current `src/musicpower/__init__.py` |
| GUI module import and callable main | PASS; current `src/musicpower/gui_app.py` |
| `importlib.metadata.version("musicpower")` | 1.0.0; editable direct_url points to this repository |
| PYTHONPATH development module/GUI imports | PASS; also checked with `.pth` processing disabled |
| Legacy music CLI `--help` | PASS |
| Measurement launcher `--help` | PASS |
| `QT_QPA_PLATFORM=offscreen; python -m pytest -q` | 2009 passed in 29.38 s; exit 0 |
| `python -m pip check` | PASS; No broken requirements found |
| `python -m compileall src tests scripts` | PASS; exit 0 |

The supported PowerShell launch workflow is:

```powershell
cd C:\Users\isari\Cursor\MusicPower
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m musicpower.gui_app
```

The no-MusicPower-install development alternative requires the same Python
dependencies in the activated environment:

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m musicpower.gui_app
```

RLS1 verified installation and imports, not a new real GUI/camera/audio run.
No GUI main entrypoint, real camera or synthesizer session was started.
Offscreen automated tests use fake camera/audio resources. Final release-commit
pytest and pip-check outputs are recorded in the external evidence after commit.

## Required runtime assets

The GUI entrypoint is `python -m musicpower.gui_app` with Python 3.11.x.
Default external assets were present and hash-verified:

| Asset | SHA256 |
| --- | --- |
| `models/hand_landmarker.task` | `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1` |
| `soundfonts/default.sf2` | `9575028c7a1f589f5770fccc8cff2734566af40cd26ed836944e9a5152688cfe` |

Both assets remain ignored/untracked. Native FluidSynth 2.x, its Windows DLL
and dependent DLLs must be available to the Python library loader.
pyFluidSynth is a binding and does not supply the native library or SoundFont.
Real audio acceptance comes from the manual user confirmation below.

## Manual hardware acceptance

HARDWARE SMOKE: **12/12 PASS - manual user confirmation on 2026-10-07**.

User-confirmed coverage: GUI opens and READY; Start; camera; Play/Expression
overlays; OPEN_PALM; Play pitch; Expression CC11; FIST; VICTORY; INDEX_UP;
Stop/cleanup; Start -> Stop -> Start; safe close. These are the supplied
12/12 protocol results; automated import checks do not replace them.
No source mutation was required by that smoke.

## Coursework documents

All three DOCX are tracked and unchanged. Fresh SHA256 matches the accepted
[coursework documents report](musicpower-coursework-docs-final.md) exactly.
The 14/6/17 page counts are reused from its accepted Word and LibreOffice
renders; documents were not rerendered or edited in this release task.

| Document | Status / accepted pages | Preserved SHA256 |
| --- | --- | --- |
| `docs/coursework/НИР_MusicPower_v1.0.docx` | TRACKED / 14 | `1b4e8a3e7f21529422e740909cc4fe28f37334470e5ba4b6eedd3f399dc83ba8` |
| `docs/coursework/Описание_системы_MusicPower_v1.0.docx` | TRACKED / 6 | `b18503f88fb59e457af4d937263c3e7af3ce4150c5a04cd793d5c0ea898ff8a0` |
| `docs/coursework/Методология_эксперимента_MusicPower_v1.0.docx` | TRACKED / 17 | `2d4d3fd4cb584737de02c5534255560c8858ee5bdd20c5f2ca5fe2b523ed2bb3` |

## Deferred work and known limitations

- Experimental v0.3: CODE COMPLETE / VALIDATION DEFERRED / SEPARATE BRANCH.
  Real-data metrics are PENDING. Its code is not merged/packaged and it is not
  a dependency of coursework v1.0 runtime.
- Real performance run: NOT_MEASURED / OPTIONAL FOLLOW-UP.
- Physical hand-to-speaker latency: NOT_MEASURED; requires external
  synchronization and is not inferred from software dispatch return.
- No personalization or EWC.
- No dynamic gestures.
- No BiLSTM, MobileNet gesture classifier, tempo, reverb, pan, plugin API or
  JSON remapping feature is implemented.
- AIR_INSTRUMENT is monophonic and uses relative image landmarks; no metric
  3D interpretation or measured accuracy/robustness/instrument fidelity claim.

These are non-blocking limitations of the coursework prototype v1.0.

## Evidence and integrity

External evidence directory:
`C:/Users/isari/.codex/reports/musicpower-v1.0-release-2026-10-07-9f5a32b8`.

It contains preflight raw status and 133 tracked/10 user-file hash records,
editable install/import/version/help logs, precommit pytest/pip-check/compileall
logs, scope/integrity audits and, after commit, release-commit validation plus
normal push/tag/remote verification and the literal release SHA.
Evidence files are kept outside the repository.

Fresh precommit byte audit: all 65 tracked files under `src/`, `tests/` and
`scripts/` are identical to BASE_SHA. All 130 original tracked files outside
the three edited release files, 10/10 original user/untracked files and both
runtime assets retain their preflight SHA256. Dependency/other pyproject
metadata equality and `git diff --check` pass; unmerged entries are absent.
The new report is the only additional release file. The four-path staged
allowlist is checked before commit. Final tracked/staged/unmerged state must
be clean; existing user files remain untracked.

Authorized commit: `release: prepare MusicPower v1.0 coursework release`.
Authorized annotated tag message: `MusicPower v1.0 coursework release`.

CONCERNS: none; deferred empirical work remains non-blocking.
