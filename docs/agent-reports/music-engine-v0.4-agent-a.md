# Music Engine v0.4 — Agent A Report

## Status

DONE — deterministic adapter code gate.

## Baseline / branch / worktree

- Authoritative baseline: `a71e4059e8dd808a2d8e3d2cb193991b26c40797`.
- Branch: `agent-a/music-v0.4-two-hand-vision`.
- Worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\music-v0.4-a`.
- `git fetch origin --prune` succeeded; origin/main matched the exact baseline.
- The new branch/worktree was created from that SHA; initial HEAD matched it.
- `git merge-base --is-ancestor a71e4059e8dd808a2d8e3d2cb193991b26c40797 HEAD` returned exit 0.
- Both v0.4 documents were read completely, along with accepted tracker/models,
  normalization, tracker/model tests and relevant CR-002 gesture timestamp tests.

The documents' `77105c1...` stable-product SHA predates documentation freeze;
the authoritative task baseline is the post-documentation commit above.
The design's conceptual TrackedHands view is represented at this adapter boundary
by the exact tuple API in implementation-plan Task A and the task prompt.

## Final HEAD

The final feature HEAD is the commit resolved by
`agent-a/music-v0.4-two-hand-vision^{commit}`.

The report is part of that same feature commit. Its full SHA is recorded after
commit in the review ZIP's `evidence/git-head.txt`, the external SHA256 manifest
header, and the final chat handoff. This avoids embedding a commit's own hash
inside its committed report.

Commit message: `feat: add two-hand vision adapter`.
Only this feature branch is published; main is not merged or updated.

## Files changed

Exactly three tracked paths:

- src/musicpower/vision/two_hand_tracker.py
- tests/test_two_hand_tracker.py
- docs/agent-reports/music-engine-v0.4-agent-a.md

The review ZIP and SHA256 manifest remain untracked. Additional evidence text is
stored inside the ZIP; no extra source/test/configuration files are created.

## Public API

Module: `musicpower.vision.two_hand_tracker`.

```python
class TwoHandTracker:
    def __init__(self, model_path: str | PathLike[str]) -> None: ...
    def process_bgr(self, frame_bgr: np.ndarray, timestamp_s: float) -> tuple[HandFrame, ...]: ...
    def close(self) -> None: ...
    def __enter__(self) -> Self: ...
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...
```

The PathLike/fspath and context-manager annotation style matches accepted
HandTracker. No accepted package export file is changed.

## MediaPipe configuration / output

A separate MediaPipe Tasks HandLandmarker receives the caller's model path,
VIDEO running mode and num_hands=2. The adapter passes the same BaseOptions and
confidence defaults as accepted HandTracker, with no threshold tuning.

Output is (), one HandFrame, or two HandFrames, preserving MediaPipe result
order. More than two returned hands is an explicit ValueError, rather than
truncation or an oversized tuple. No musical roles or gesture classes are assigned.

For each hand, image-space x/y/z become an independent float32 (21,3) raw array.
The accepted `musicpower.vision.models.normalize_landmarks` is called directly;
accepted HandFrame validation remains intact. wrist_position is copied from raw
index 0. Raw, normalized and wrist arrays are independent between hands, from
MediaPipe objects and from previous returned observations. World landmarks are
not used. Invalid landmark shape/count, finite-value or scale invariants
propagate InvalidLandmarksError; no partial result is returned.

## Timestamp contract

The validated conversion follows accepted HandTracker exactly:

- Original observation timestamp_s is retained in every returned HandFrame.
- Equal adjacent seconds are valid; internal MediaPipe milliseconds still advance.
- Seconds are rounded to integer milliseconds; a value <= the preceding internal
  timestamp becomes previous_timestamp_ms + 1.
- NaN, +/-inf, negative timestamps, multiplication overflow and values beyond the
  signed-int64 MediaPipe microsecond range are rejected before inference.
- The monotonic increment is also range-checked.
- A rejected input does not consume internal time; an attempted inference does.

Accepted HandTracker also preserves a lower finite nonnegative caller timestamp
while monotonicizing internal MediaPipe time. This adapter preserves that
accepted behavior. Observation ordering for Music Core is validated separately
by the controller (implementation-plan B13); no new clock policy is introduced
at this adapter boundary.

Equal timestamps therefore retain CR-002 behavior without inventing public time.

## Handedness contract

Each hand uses the first category at its own result index. category_name is
preferred; display_name supplies the label when category_name is unavailable.
Strings, including empty/unknown/non-normalized category values, are preserved.
Absent metadata, empty categories or missing per-hand entries yield None.
Neither Left/Right normalization nor role inference is performed.

## Lifecycle / frame validation

Construction owns only the landmarker and never opens a camera. Import creates
no image, landmarker or camera resource. Calls are sequential, matching the old
tracker's ownership pattern.

close is terminal and idempotent. Processing or entering a closed tracker raises
RuntimeError. Context exit closes on normal completion and consumer exceptions.
Inference errors propagate, with cleanup available through the context manager.

BGR validation exactly follows HandTracker: NumPy uint8, nonempty H/W, rank 3,
exactly three channels. Valid input is converted with OpenCV BGR2RGB without
mutating the supplied pixels.

## Environment / test invocation

All Python commands used:
`C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe`.

Python 3.11.16; observed dependency distributions: MediaPipe 0.10.35,
opencv-contrib-python 4.14.0.94, NumPy 2.4.6 and pytest 9.1.1.
No dependencies, pyproject.toml or system environment were changed.

Commands ran from the isolated worktree with process-local:
`PYTHONPATH=C:\Users\isari\Cursor\MusicPower-worktrees\music-v0.4-a\src`.

For readability, `$py` below is the exact executable above.

| Actual command (`& $py ...`) | Actual result |
| --- | --- |
| `-m pytest -q` before additions | 1026 passed in 9.52s; exit 0 |
| `-m pytest tests/test_two_hand_tracker.py -q` RED | Missing musicpower.vision.two_hand_tracker; 1 collection error in 0.32s; exit 1 |
| Same new-test command GREEN | 62 passed in 0.60s; exit 0 |
| `-m pytest tests/test_tracker.py -q` | 47 passed in 0.64s; exit 0 |
| `-m pytest tests/test_two_hand_tracker.py tests/test_tracker.py -q` | 109 passed in 0.70s; exit 0 |
| `-m pytest -q` final | 1088 passed in 8.28s; exit 0 |
| `-m pip check` | No broken requirements found.; exit 0 |
| `-m compileall src tests` | PASS; exit 0 |

Import smoke, exit 0:

```powershell
$env:PYTHONPATH = 'C:\Users\isari\Cursor\MusicPower-worktrees\music-v0.4-a\src'
& 'C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe' -c "import musicpower; import musicpower.vision.tracker; import musicpower.vision.two_hand_tracker; import musicpower.app; print('Agent A v0.4 imports OK'); print(musicpower.__file__); print(musicpower.vision.tracker.__file__); print(musicpower.vision.two_hand_tracker.__file__); print(musicpower.app.__file__)"
```

Output: `Agent A v0.4 imports OK`; all four module paths resolve to this
worktree/src. All actual test/verification outputs are included in the review ZIP.

Tests substitute the entire used MediaPipe API (options/image/factory/inference)
with controlled fakes. OpenCV color conversion and accepted normalization/models
remain real. The import test reloads the module under the fake MediaPipe module
and a camera constructor that fails if called. No test requires a model file,
webcam, network, random sleep, native audio or hardware inference.

## Scope / review audit

PASS:

- Independent arrays and handedness for both hands; result order retained.
- No hand roles, gesture changes, Music Core, FluidSynth, HUD, music_app or ML.
- Equal public timestamps accepted and safe strict internal ms progression.
- Existing HandTracker and complete LatestFrameCamera/CR-003 implementation untouched.
- All 62 baseline tracked files were byte-for-byte SHA256-identical after changes.
- Primary checkout's existing tracked and untracked files were preserved.
- Only the three allowed files are staged/committed; review artifacts untracked.

Accepted tracker.py SHA256:
`601eac71f9f6d0a5c544dfe61adf1d786c17e94950b411508ce741add4bbd467`.

Accepted models.py SHA256:
`a4cd186e3c3e9240cdb2081e524315532dcd37da89852d785d665a9394e86587`.

## Known limitations / concerns

No unresolved code, scope or contract blocker.

Sequential use is required, as with accepted HandTracker. Hand identity continuity
and musical-role routing belong to downstream components. Raw coordinates retain
accepted image-relative semantics without metric-depth or anatomical claims.

Real MediaPipe inference, model accuracy and two-hand webcam behavior are NOT RUN.
No physical camera, .task file, audio device or SoundFont was used. Unit-test PASS
does not represent hardware or complete Music Engine acceptance.

No other agent was launched. No main merge, force push, rebase or unrelated
worktree/file mutation was performed.
