# Agent C — Motion / Stability / Capture Task 3 Report

## Status

STATUS: DONE
DECISION: CR-001 APPLIED
READY_FOR_INTEGRATION: YES, limited to Task 3.

Date: 2026-10-01 (Asia/Bishkek).
Project root: `C:\Users\isari\Cursor\MusicPower`.

Motion, stability and explicit capture are implemented and verified.
Coordinator Ruling CR-001 resolves the previously confirmed plan defect by
selecting a real pose medoid. The accepted Agent A/B contracts remain unchanged.
This report is updated after the source commit, as requested.

Git publication is the final separate step after this report commit; its exact
report-commit and remote HEAD SHAs are verified in the final chat handoff.

## Parent baseline

`f9f1f1d0751489d75ec71cd3c3cbbe587481641a`

The initial requested fetch verified exact equality of local and remote
`agent-b/geometry-features` with this SHA. The branch was created directly
from that parent. Initial regression: `227 passed in 1.54s`.

CR-001 preflight performed a fresh fetch, verified the same parent and current
branch, and compared all 29 existing tracked/non-ignored file hashes against
the blocked handoff: no drift. The existing implementation/report was preserved.
No reset, discard or replacement checkout was used.

## Branch

`agent-c/motion-stability-capture`

Source commit: `bb21cb0b80c20cfae061a951ada8a2ddac295d8b`.
Its sole parent is the accepted B SHA above.

## Changed paths

Source commit contains exactly these eight paths:

- `src/musicpower/vision/motion.py`
- `src/musicpower/vision/stability.py`
- `src/musicpower/vision/capture.py`
- `tests/test_motion.py`
- `tests/test_stability.py`
- `tests/test_capture.py`
- `docs/2026-10-01-musicpower-vision-core-v0.1-design.md`
- `docs/2026-10-01-musicpower-vision-core-v0.1-implementation.md`

The separate report commit contains only
`docs/agent-reports/agent-c-motion-capture-task3.md`.

UNEXPECTED_CHANGED_PATHS: none.
CR-001 modified only capture.py, test_capture.py and the two newly authorized
documents before the source commit; motion/stability and their tests retained
their exact prior candidate hashes.

Source-commit file SHA256 values:

| Path | SHA256 |
| --- | --- |
| `src/musicpower/vision/motion.py` | `93799b1f47af9f62440aae0c903b7a658efd53c81efab13cccc9c7470fa4e2bc` |
| `src/musicpower/vision/stability.py` | `d2d5e8ad2850ff8be0b7a623b8de1d1196549aa26f3c9d217ae01732b07b0d11` |
| `src/musicpower/vision/capture.py` | `deda31ed72f47e4a577bda3bb5da350c8a93184b5bd3471bb0dfbe9920c0c5bd` |
| `tests/test_motion.py` | `fdd6c88be622d64f1518a2a47be0cd023252facca3a2a3c5c9d893e24b433b1e` |
| `tests/test_stability.py` | `cb9f011ac4f1f3b45c1bebe30b77eb8607bb7d4d664bdaae17768f02e2e5b8c2` |
| `tests/test_capture.py` | `1361eb358ab0939c359c327bfda5b7fddb203b9a36d43d9fb9cafdc681535b5f` |
| `docs/2026-10-01-musicpower-vision-core-v0.1-design.md` | `587b2ecc0456a253db1a4ce04e604ffe539e8d635b4f785a9d0714926c0b8335` |
| `docs/2026-10-01-musicpower-vision-core-v0.1-implementation.md` | `a1bbbbf0497eab75f1aaa33ccd2410a43d3a21eea0461f76d89b525b09802866` |

## Public interfaces

```python
MotionEstimator(max_gap_s: float = 0.25)
MotionEstimator.update(frame: HandFrame) -> MotionState
MotionEstimator.reset() -> None

StabilityConfig(
    window_s=0.5,
    min_valid_frames=10,
    min_valid_fraction=0.80,
    max_wrist_radius=0.035,
    max_pose_rms=0.060,
)
assess_stability(
    valid_frames: Sequence[HandFeatures],
    total_observations: int,
    duration_s: float,
    config: StabilityConfig,
) -> StabilityMetrics

CaptureController(config: StabilityConfig = StabilityConfig())
CaptureController.state -> CaptureState
CaptureController.request(label: str, timestamp_s: float) -> None
CaptureController.update(
    features: HandFeatures | None, timestamp_s: float,
) -> CapturedSample | None
```

StabilityConfig, StabilityMetrics and CapturedSample are frozen dataclasses.
StabilityMetrics fields are frame_count, valid_fraction, duration_s,
wrist_radius, pose_rms and is_stable.
CapturedSample fields are schema_version, label, capture_timestamp_s,
handedness, features and stability; schema_version is "0.1".
CaptureState string values match READY, CAPTURING, ACCEPTED,
REJECTED_UNSTABLE and REJECTED_NO_HAND.

## Motion behavior

First/reset frame: float32 zero velocity, None acceleration, source timestamp.
For 0 < dt <= max_gap_s, velocity = wrist displacement / actual dt.
Acceleration begins only when a preceding measured velocity exists, and uses
(velocity_now - previous_velocity) / current dt.

Equal/decreasing timestamps and gaps strictly greater than max_gap_s restart
history at the current frame. Equality at the maximum remains valid.
reset() clears all history and repeated reset is safe.

History contains independent position/velocity copies. Inputs and emitted
arrays cannot rewrite it. Intermediate arithmetic uses float64; the existing
MotionState contract validates/copies float32 outputs and rejects derivatives
that cannot be represented finitely rather than emitting NaN/Inf.

## Stability formulas and boundary semantics

frame_count = len(valid_frames).
valid_fraction = frame_count / total_observations when positive, else 0.
Negative/impossible counts reject with ValueError; counts must be integers.
Duration must be finite and nonnegative.

Wrist radius is maximum Euclidean XY distance from the coordinate-wise median
global wrist XY. Wrist Z is excluded.

Pose RMS is the deterministic NumPy 95th percentile, method="linear", of
per-frame RMS residuals from the median normalized pose across all 63 XYZ
coordinates. Empty valid frames produce zero geometry.
Wide arithmetic avoids overflow in norms/squares of finite float32 input.

All five comparisons include equality:
duration >= window; count >= minimum; fraction >= minimum;
wrist_radius <= maximum; pose_rms <= maximum. No tolerance was added.

Exact wrist equality tests use the actual stored float32 representation of
0.035 as the configured maximum. Default 0.060 pose acceptance and exact
representable 0.0625 equality are tested separately. Exceeding a configured
maximum by one float64 step rejects.

Config validation enforces the specified finite/positive window, integer
minimum frames >= 1, finite fraction in (0,1], and finite nonnegative geometry
limits. CR-001 did not change any formula or threshold. max_pose_rms=0.2 and
larger finite configured thresholds remain legal.

## Capture state machine

A valid request strips outer label whitespace, requires a nonempty string and
finite timestamp, and starts a clean window. During CAPTURING, a request leaves
the original label, timer and observations intact.

Every valid-time capturing update counts one observation, including None.
Valid features are copied through the accepted dataclass so later caller array
changes cannot rewrite the window. Earlier-than-request/non-finite timestamps
and non-finite elapsed time reject before counting. Repeated timestamps count
separate observations without invented elapsed time.

The controller waits until actual elapsed time >= configured window.
Insufficient valid frames/fraction, including zero frames, takes precedence:
REJECTED_NO_HAND. Sufficient data with failed geometry: REJECTED_UNSTABLE.
Stable data produces exactly one CapturedSample and ACCEPTED; subsequent
updates return None. Terminal state persists until a fresh request.

No file writes, storage paths, camera access, UI or application integration
are present in the implementation.

## Representative aggregation

CR-001 supersedes independent median aggregation of numerical feature arrays.

The controller stacks normalized poses in capture order using float64,
computes the coordinate-wise median as a selection reference, and calculates
each frame's sqrt(mean(squared residual)) across all 63 coordinates.
NumPy argmin selects the smallest score and first occurrence on ties.

The new representative is constructed from the selected real HandFeatures
using dataclasses.replace. The unchanged accepted constructor creates
independent float32 copies of all nine numerical arrays. No numerical feature
is median-aggregated or recomputed; palm_normal is copied exactly and optional
acceleration preserves the selected source value or None.

HandFeatures.timestamp_s retains the selected source observation timestamp.
CapturedSample.capture_timestamp_s records capture completion.

Window-level handedness excludes None, chooses the most frequent label, and
uses the first encountered tied winning label. All None produces None.
The resolved value is used in both records and may override the selected
source frame's metadata without modifying that source frame.

## Coordinate semantics

Velocity XY is normalized image-coordinate units per second.
Velocity Z is relative MediaPipe depth-coordinate movement per second.
Acceleration uses corresponding feature coordinates per second squared.

These are feature/image coordinates, not meters/s or centimeters/s, and do
not express absolute distance from the camera. Coordinate systems, normalization
and Agent B feature extraction were preserved.

## Coordinator Ruling CR-001 — Representative pose medoid

### Original reproduction and root cause

Ten producer-compatible source poses were built through the accepted
normalize_landmarks -> HandFrame -> extract_features pipeline. Raw point9.y
was -0.1 for five observations and +0.1 for five; wrist was zero. Every
normalized source pose had point0=zero and norm(point9-point0)=1.

With StabilityConfig(max_pose_rms=0.2), the actual window metrics were:
frame_count=10, valid_fraction=1.0, duration_s=0.5, wrist_radius=0.0,
pose_rms=0.12598815766974242, is_stable=True.

The synthetic coordinate-wise median had point0=point9=zero. Before CR-001,
constructing HandFeatures from that median raised InvalidLandmarksError and
left the controller CAPTURING. Agent E independently reproduced the same
producer-compatible conflict and the earlier directly constructed fixture.
The initial handoff correctly stopped before any source/report commit.

Component-wise medians are not closed under the source normalization
invariant. HandFeatures validation correctly rejected the invalid synthetic
pose. CR-001 resolves the representative algorithm rather than weakening
validation or disguising a stable window as unstable.

### Focused RED/GREEN evidence

Exact regression:

`test_pose_medoid_accepts_stable_window_with_degenerate_median_pose`

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_capture.py::test_pose_medoid_accepts_stable_window_with_degenerate_median_pose -q
```

The test was added before changing capture.py. It independently verifies the
source normalization invariant, degenerate median reference and passing
stability, then expects successful capture.

Actual RED: exit 1, `1 failed in 0.27s`.

```text
FAILED tests/test_capture.py::test_pose_medoid_accepts_stable_window_with_degenerate_median_pose
musicpower.vision.models.InvalidLandmarksError:
normalized_landmarks has unsafe 0->9 scale (must exceed 1e-06)
```

After implementing the medoid, the same unchanged regression:
exit 0, `1 passed in 0.12s`.

It verifies ACCEPTED, a single sample, exact real source arrays, preserved
valid 0->9 scale, independent copies, source feature timestamp, completion
capture timestamp, no duplicate emission and a working subsequent request.

Stale median-array tests were replaced with medoid tests while preserving
state-machine/no-hand/boundary/input-mutation coverage. Added coverage proves
a non-first nearest frame, a synthetic center absent from source frames,
all arrays belonging to that selected observation, capture-order ties,
Z-sensitive RMS selection, optional acceleration source semantics, exact
palm normal, source versus completion timestamps, majority handedness
overriding selected metadata, and repeated deterministic selection.

### Documentation and protected contracts

Design section 8.1 now defines median reference -> nearest real pose medoid,
and the capture test requirement names deterministic medoid selection.
Implementation Task 3 specifies all nine source-array copies, the score,
tie rule, both timestamps, handedness and required regression.

Only related representative-contract wording was changed. Agent A/B source,
tests, package configuration and shared model validation retain their exact
preflight hashes. No max_pose_rms cap, exception suppression, object-validation
bypass, synthetic pose substitution or added rejection policy was introduced.

### Review disposition

The original independent Agent E finding is resolved by the coordinator's
explicit CR-001 contract decision and focused regression RED/GREEN.
The final authorized correction was self-reviewed against the CR-001 criteria;
no second broad audit or claim of a new Agent E acceptance was made.

## TDD evidence

Original subsystem test-first sequence was preserved:

| Subsystem | Initial RED before module existed | Initial GREEN |
| --- | --- | --- |
| Motion | Exit 1, missing musicpower.vision.motion, 1 collection error in 0.19s | 24 passed in 0.12s |
| Stability | Exit 1, missing musicpower.vision.stability, 1 collection error in 0.18s | 55 passed in 0.16s |
| Capture | Exit 1, missing musicpower.vision.capture, 1 collection error in 0.19s | 67 passed in 0.23s |

Those initial RED runs did not deliberately break an unrelated import.
Before CR-001, the task suite was 146 passed and full suite 373 passed; these
historical counts did not close the confirmed contract finding.

CR-001 focused RED/GREEN is recorded above. Current capture suite:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_capture.py -q
```

Actual exit 0: `87 passed in 0.38s`.

## Full suite

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_motion.py tests/test_stability.py tests/test_capture.py -q
.\.venv\Scripts\python.exe -m pytest -q
```

Actual task suite: exit 0, `166 passed in 0.32s`.
Actual full suite: exit 0, `393 passed in 1.41s`.

The observed accepted parent was 227 passed; the current Task 3 files contain
166 passing cases (motion 24, stability 55, capture 87).

## Static checks

```powershell
.\.venv\Scripts\python.exe -m compileall src tests
.\.venv\Scripts\python.exe -c "from musicpower.vision.motion import MotionEstimator; from musicpower.vision.stability import assess_stability; from musicpower.vision.capture import CaptureController; print('task3 imports OK')"
```

Both exited 0. Compilation reported no errors; smoke printed
`task3 imports OK`.

git diff --cached --check passed at the explicit eight-path source commit
gate. The full requested eight-path diff from the accepted parent was reviewed,
including selected source copies, timestamp separation, handedness resolution,
unchanged stability and absence of synthetic HandFeatures construction.
The report is checked and staged separately.

TypeScript/ESLint: not applicable to this Python task.

## Git

- Parent baseline: `f9f1f1d0751489d75ec71cd3c3cbbe587481641a`.
- Branch: `agent-c/motion-stability-capture`.
- Source SHA: `bb21cb0b80c20cfae061a951ada8a2ddac295d8b`.
- Source message: `feat(vision): add motion stability and capture`.
- Source paths: exactly the eight listed above; report excluded.
- Report message: `docs: record motion and capture task`.
- Report SHA: this report's separate commit, verified in the final chat handoff.
- Remote task branch at report preparation: absent, verified by live git ls-remote.
- Remote accepted B parent at report preparation:
  `f9f1f1d0751489d75ec71cd3c3cbbe587481641a`.
- Local/remote main: `ea3c08379f77df0dafeb7ec39003bd4821463daf`, unchanged.

Per CR-001, source and report commits are prepared before one normal
`git push -u origin agent-c/motion-stability-capture`. Immediately before
publication, git fetch origin must confirm the accepted parent still equals
the required SHA; otherwise STOP. The published remote branch SHA is verified
after push and recorded in the final chat handoff.

No merge, PR, reset, clean, rebase, amend, force operation or destructive
cleanup was performed. No storage/UI work or Agent D task was started.

## Integrity

Original Task 3 preflight preserved all 22 existing tracked/non-ignored file
hashes. CR-001 explicitly authorizes two of those design/plan documents;
the remaining 20 protected files retain their exact hashes.

The four original untracked files remain preserved and are never staged:

- `docs/agent-reports/agent-b-task2-diff.txt`
- `docs/agent-reports/agent-b-task2-review.sha256.txt`
- `docs/Коадаптивная_музыкальная_система_описание.docx`
- `docs/Методология_эксперимента_шаблон.docx`

Agent A/B contracts, source/tests and pyproject.toml are unchanged.
Source commit staging was explicitly allowlisted and contained no unexpected
path. Postflight verifies frozen source hashes, protected files, parent/main
refs, clean tracked state, zero staged/unmerged entries and remote HEAD.

Authorized pytest/compileall may refresh ignored Python/pytest caches.
DB/Prisma/Elasticsearch/Redis mutations: none. Dependencies were not changed.

## Concerns

- none
