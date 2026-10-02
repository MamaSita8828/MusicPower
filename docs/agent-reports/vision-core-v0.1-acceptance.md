# MusicPower Vision Core v0.1 — Acceptance

## Status

ACCEPTED

## Accepted commit

`7d6782b7684b595443058022f57e01e61aba49ec`

## Automated verification

Fresh verification used the existing project-local Python 3.11.16 environment
in `C:\Users\isari\Cursor\MusicPower`.

Before touching main, on `agent-i/integration-v0.1` at the accepted commit:

| Command | Actual result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q` | `581 passed in 5.65s`; exit 0 |
| `.\.venv\Scripts\python.exe -m pip check` | `No broken requirements found.`; exit 0 |
| `.\.venv\Scripts\python.exe -m compileall src tests` | Completed successfully; exit 0 |

After the fast-forward, on local `main` at the same accepted commit:

| Command | Actual result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q` | `581 passed in 5.46s`; exit 0 |
| `.\.venv\Scripts\python.exe -m pip check` | `No broken requirements found.`; exit 0 |
| `.\.venv\Scripts\python.exe -m compileall src tests` | Completed successfully; exit 0 |
| `.\.venv\Scripts\python.exe -c "import musicpower; import musicpower.app; print('main import OK')"` | `main import OK`; exit 0 |

The supplied whole-stack acceptance evidence also records a clean install PASS
and independent review with no Critical or Important findings.

## Manual Windows verification

User-reported hardware acceptance: **6/6 PASS**.

1. Camera: webcam opens — PASS.
2. Skeleton: skeleton follows one hand — PASS.
3. Overlay: debug overlay updates — PASS.
4. Stable capture: Space creates exactly one JSON+NPZ sample — PASS.
5. Unstable rejection: moving capture gives `REJECTED_UNSTABLE` and creates no sample — PASS.
6. Camera reopen: exit releases the webcam; immediate reopen works — PASS.

## Manual test model

- Filename: `models/hand_landmarker.task`
- Size: **7,819,105 bytes**
- SHA256: `FBC2A30080C3C557093B5DDFC334698132EB341044CCEE322CCF8BCF3607CDE1`

The local size and SHA256 were verified during publication preflight.
The binary remains untracked and ignored by `.gitignore`.

## Known limitations

- One hand.
- No gesture classification.
- No music synthesis.
- No personalization.
- Relative non-metric feature coordinates.
- Storage requires a hard-link-capable filesystem; the verified target is NTFS.
- MediaPipe runtime may emit non-fatal internal warnings/logging.

## Publication

Repository: `https://github.com/MamaSita8828/MusicPower.git`

- Main before: `ea3c08379f77df0dafeb7ec39003bd4821463daf`
- Main after source fast-forward: `7d6782b7684b595443058022f57e01e61aba49ec`
- Remote main verified after source push: `7d6782b7684b595443058022f57e01e61aba49ec`
- Merge mode: **FAST-FORWARD ONLY** via `git merge --ff-only agent-i/integration-v0.1`.
- Source publication: `git push origin main` succeeded.

Fresh fetches verified the expected remote main before integration and again
immediately before source push. `git merge-base --is-ancestor` returned exit 0;
the accepted range contains eight commits and no merge commits.

The tracked-tree and accepted-history safety audit found no model binary,
sample data, virtual environment, review ZIPs, `.env` files, or credential/key
files. Tracked modifications, staged changes, and unmerged entries were absent
at the integration gates. Local protected files were verified unchanged by
size and SHA256 after source publication.

Agent branches remain retained:

- `agent-b/geometry-features`
- `agent-c/motion-stability-capture`
- `agent-d/sample-storage`
- `agent-i/integration-v0.1`

This report records the source publication checkpoint. Its separate
documentation commit follows the accepted source commit.
