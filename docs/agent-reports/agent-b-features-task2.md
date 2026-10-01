# Agent B — Geometry Features Task 2 Report

## Status

DONE

Date: 2026-10-01 (Asia/Bishkek).
Project root: `C:\Users\isari\Cursor\MusicPower`.
Task 2 only; no merge into main and no Agent C task started.

## Baseline

`ea3c08379f77df0dafeb7ec39003bd4821463daf`

Live preflight verified branch `main` and exact equality of HEAD and
origin/main to this baseline. The accepted models/topology agree with the
Task 2 frozen interfaces. Baseline regression was observed as
`167 passed in 1.14s` before any implementation.

## Branch

`agent-b/geometry-features`

Created with `git switch -c agent-b/geometry-features`; HEAD was verified
to remain the approved baseline immediately after branch creation.

## Changed paths

- `src/musicpower/vision/features.py`
- `tests/test_features.py`
- `docs/agent-reports/agent-b-features-task2.md`

The source commit contains only the first two paths. The separate report
commit contains only the third path. Unexpected changed paths: none.

## Public API

```python
def extract_features(
    frame: HandFrame,
    motion: MotionState,
) -> HandFeatures:
    ...
```

Implementation uses NumPy and the accepted models/topology only. It has no
camera, MediaPipe, OpenCV, scipy, sklearn, ML, caching or mutable global state.

## Feature contract

All returned numeric arrays are float32, copied and validated by the existing
`HandFeatures` contract. Intermediate geometry uses float64.

| Field | Shape |
| --- | --- |
| normalized_landmarks | (21, 3) |
| bone_vectors | (21, 3) |
| joint_angles_rad | (10,) |
| finger_distances | (9,) |
| palm_center | (3,) |
| palm_normal | (3,) |
| wrist_position | (3,) |
| wrist_velocity | (3,) |
| wrist_acceleration | None or (3,) |

### 21 bone vectors

For every `(a, b)` in `HAND_CONNECTIONS`, the vector is exactly
`normalized[b] - normalized[a]`, without per-bone unit normalization.
The frozen constant is consumed directly in this order:

```text
(0,1), (0,5), (5,9), (9,13), (13,17), (0,17),
(1,2), (2,3), (3,4),
(5,6), (6,7), (7,8),
(9,10), (10,11), (11,12),
(13,14), (14,15), (15,16),
(17,18), (18,19), (19,20)
```

### 10 joint angles

| Output index | Joint | Triplet (a, b, c) |
| --- | --- | --- |
| 0 | thumb_mcp | (1, 2, 3) |
| 1 | thumb_ip | (2, 3, 4) |
| 2 | index_pip | (5, 6, 7) |
| 3 | index_dip | (6, 7, 8) |
| 4 | middle_pip | (9, 10, 11) |
| 5 | middle_dip | (10, 11, 12) |
| 6 | ring_pip | (13, 14, 15) |
| 7 | ring_dip | (14, 15, 16) |
| 8 | pinky_pip | (17, 18, 19) |
| 9 | pinky_dip | (18, 19, 20) |

The vertex is `b`; rays are `normalized[a] - normalized[b]` and
`normalized[c] - normalized[b]`. The result is radians from
`acos(clip(dot(v1, v2) / (norm(v1) * norm(v2)), -1, 1))`.
If either ray length is `<= 1e-12`, the result is exact `0.0`.
This cutoff is a prototype numerical threshold in feature coordinates.

### 9 distances

Euclidean distances in frozen order, using `FINGER_TIPS` directly:

```text
4 -> palm_center, 8 -> palm_center, 12 -> palm_center,
16 -> palm_center, 20 -> palm_center,
4 <-> 8, 8 <-> 12, 12 <-> 16, 16 <-> 20
```

### Palm center and normal

`palm_center = mean(normalized[list(PALM_POINTS)], axis=0)`, where
`PALM_POINTS = (0, 5, 9, 13, 17)`.

`normal = cross(normalized[5] - normalized[0], normalized[17] - normalized[0])`.
If its length is `> 1e-12`, return `normal / length`; otherwise return the
exact zero vector `[0.0, 0.0, 0.0]`. No handedness-based sign flipping occurs.

### Preserved input fields

Timestamp and handedness come from `frame`. Normalized landmarks,
wrist position, wrist velocity and any present acceleration are equal
independent copies. Absent acceleration remains None. Raw landmarks and
all frame/motion arrays remain unchanged during extraction.

## Coordinate semantics

Features are computed in the existing v0.1 normalized image-landmark
feature space and are NOT metric anatomical 3D measurements.

The accepted normalization is `(raw_landmarks - wrist) / distance(0, 9)`.
Raw x and y use image-width and image-height normalization respectively;
z is relative depth. The extractor consumes the supplied normalized array
without aspect-ratio compensation, image dimensions, world landmarks or
renormalization. Positive and negative z values are ordinary feature
coordinates. Joint angles are deterministic feature-space geometry, with
no claim of exact anatomical 3D angles or absolute camera distance.

## TDD evidence

RED was run before `features.py` existed:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_features.py -q
```

Actual exit code: 1. Actual failure:

```text
___________________ ERROR collecting tests/test_features.py ___________________
tests\test_features.py:6: in <module>
    from musicpower.vision.features import extract_features
E   ModuleNotFoundError: No module named 'musicpower.vision.features'
ERROR tests/test_features.py
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.26s
```

No unrelated import was deliberately broken.

GREEN after implementation:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_features.py -q
```

Actual exit code: 0. Actual result: `60 passed in 0.16s`.

The synthetic tests cover shapes/dtypes, finite arrays, independent copies,
both acceleration states, all 21 ordered edge vectors, all ten ordered
angle vertices, pi/pi/2/same-direction angles, zero and near-zero rays,
cosine rounding at both bounds, all nine ordered distances, nonzero palm
center, unit and degenerate normals, cross-product orientation regardless
of handedness, input preservation, repeated-call determinism, fresh input
on later calls, NumPy-only input without image dimensions, and signed z.
No physical camera, model file or network is used by feature tests.

## Full suite

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Actual exit code: 0. Actual result: `227 passed in 1.03s`.
This is the observed 167 baseline tests plus 60 new feature cases.

## Static checks

```powershell
.\.venv\Scripts\python.exe -m compileall src tests
.\.venv\Scripts\python.exe -c "from musicpower.vision.features import extract_features; print('features import OK')"
```

Both commands exited 0. Compilation reported no errors. Import smoke
printed exactly `features import OK`.

`git diff --cached --check` and `git diff --check main...HEAD` passed.
New-file diffs were reviewed before commit, followed by the requested
`git diff main...HEAD -- src/musicpower/vision/features.py tests/test_features.py`
after source commit. No defect or contract change was found in self-review.
TypeScript/ESLint: not applicable to this Python task.

## Git

- Source commit: `476939e2718989c3542148f638dea049a8566103`
- Source commit message: `feat(vision): add deterministic hand geometry features`
- Remote task branch SHA verified after source push:
  `476939e2718989c3542148f638dea049a8566103`
- Remote main SHA verified after fetch and source push:
  `ea3c08379f77df0dafeb7ec39003bd4821463daf`
- Source push: normal `git push -u origin agent-b/geometry-features`, successful.

This report is committed separately with `docs: record geometry feature task`.
Its commit SHA and final remote branch SHA are verified after creation in the
final chat handoff. Before that push, origin/main must still match the approved
baseline and the remote task branch must still equal the source commit above.
No reset, clean, rebase, amend, force push, merge or PR was performed.

## Integrity

All 17 pre-existing tracked/non-ignored files retained exact SHA256 values
at the source-commit gate. These include all shared source/tests/configuration,
authoritative documents, prior reports and both pre-existing untracked DOCX.
The two DOCX were neither changed nor staged. The protected hash manifest is
checked again for the report commit and final postflight.

At source publication, tracked working changes, staged entries and unmerged
entries were all zero. Only the two original DOCX remained untracked.
Generated Python/pytest caches may be refreshed by the authorized checks.
DB/Prisma/Elasticsearch/Redis mutations: none. Dependencies were not changed.

READY_FOR_INTEGRATION: YES, limited to this task branch and its three paths;
coordinator acceptance and any later merge remain separate operations.

## Concerns

- none
