# Music Engine v0.4 — Agent D Report

Date: 2026-10-05 (Asia/Bishkek).

## Status and authority

RESULT: DONE for the scoped runtime/HUD implementation and deterministic verification.
Independent Agent E: PASS; no Critical, Important or Minor findings.
This does not constitute hardware or whole-v0.4 acceptance.

- Accepted foundation: `b4fd4225f037313f099878b3e8042539e2a66eb3`.
- Foundation ref: `origin/agent-i/music-v0.4-foundation`; verified before work and again before source commit.
- Branch: `agent-d/music-v0.4-runtime`.
- Isolated worktree: `C:/Users/isari/Cursor/MusicPower-worktrees/music-v0.4-d`.
- HEAD at source/verification freeze: `4c5331e521b7a696603701488118ba3a834310ed` (source commit).
- Source commit: `feat: add Air Instrument runtime`.
- This report is committed separately. Final HEAD and the matching remote SHA are recorded in the untracked review evidence and final handoff.
- Frozen design and implementation plan were read completely; actual accepted component APIs were inspected before mutation.
- Foundation reproduced: **1502 passed in 15.40s**; baseline pip check passed.
- Primary checkout remains at `a71e4059e8dd808a2d8e3d2cb193991b26c40797`; its 72 tracked/nonignored raw-file hashes were unchanged at the pre-commit audit.

## Exact changed paths

1. `src/musicpower/music/hud.py` — new stateless Russian HUD.
2. `src/musicpower/music_app.py` — new separate musical runtime.
3. `tests/test_music_hud.py` — deterministic font/display tests.
4. `tests/test_music_runtime.py` — orchestration/lifecycle tests with fake IO and accepted algorithms.
5. `pyproject.toml` — only the direct dependency `Pillow>=11,<13`.
6. `docs/agent-reports/music-engine-v0.4-agent-d.md` — this report.

No package export change was needed. Foundation source, existing tests, authoritative docs, README and .gitignore remain unchanged. No merge, main publication, final Agent I, native installation or resource download.

## Public runtime and CLI

Run `python -m musicpower.music_app`. Importing the runtime/HUD creates no camera, tracker, audio engine, window, font load or filesystem write.

| Option | Exact default / choices |
| --- | --- |
| `--model PATH` | `models/hand_landmarker.task` |
| `--soundfont PATH` | `soundfonts/default.sf2` |
| `--camera INT` | `0` |
| `--hand-mode {two,one}` | `two` |
| `--hand-roles {normal,swapped}` | `normal` |

`build_parser() -> argparse.ArgumentParser` and `main(argv: Sequence[str] | None = None) -> int` are provided.
The runtime has no capture, storage, Space action, ML backend, recording, drum pad or looper.

## Startup and ownership

Actual order:

1. Parse CLI; require existing regular model/SoundFont files with case-insensitive `.task` / `.sf2` suffixes.
2. Resolve and load the Cyrillic font bundle.
3. Construct accepted `FluidSynthAudioEngine`, then `audio.start(soundfont)`.
4. Construct accepted `TwoHandTracker(model)`.
5. Construct `MusicControllerConfig` with only mapped hand mode/roles, and one router, Play MotionEstimator, GestureStabilizer and controller.
6. Call `controller.bootstrap()` once and execute its original command tuple once.
7. Construct accepted `LatestFrameCamera(camera_index)`, call `start()`, then enter the loop.

Missing/invalid external files, unavailable fonts, audio startup and tracker construction errors occur before camera construction. Owned earlier resources are still closed after any later failure. Startup diagnostics include the relevant path/index and original cause; no automatic download occurs.

There is exactly one instance of each tracker, camera, router, MotionEstimator, GestureStabilizer, controller, audio engine and font bundle per session. All accepted controller defaults besides CLI mode/roles remain untouched.

## Fonts and Russian HUD

`MusicHudFonts` is a frozen bundle of normal/bold/small Pillow font objects.
`load_music_fonts(...)` checks Windows Segoe UI, then Arial, then Calibri under `%WINDIR%/Fonts`; a missing bold variant can use the same family's regular file.
Every selected font must provide the full Russian alphabet before startup proceeds.
No bundled font or production raster-font fallback is used; candidate resolution and font loading happen once per session.

`render_music_frame(frame_bgr, routed_hands, state, fonts) -> np.ndarray` copies the BGR source, draws accepted HAND_CONNECTIONS for both roles in distinct colors, clamps raw XY before pixel conversion, and returns independent uint8 BGR output.
The camera area is preserved above a separate lower information panel. Text wraps within two columns; no Russian Hershey text and no per-frame font loading.

Displayed fields:

- Режим рук: ДВЕ РУКИ / ОДНА РУКА.
- Инструмент: accepted Russian profile display name for all five instruments.
- Режим высоты: ГАММА / ПЛАВНЫЙ.
- Нота: controller `display_note`, optional signed rounded `cents_offset` in continuous mode, or —.
- Громкость: display-only `round(expression_value * 100 / 127)`, clamped to 0..100%; ONE_HAND adds фиксированная.
- PLAY HAND / EXPRESSION HAND: authoritative controller detection state; ONE_HAND Expression says не используется.
- Состояние: ИГРАЕТ / ТИШИНА.
- Q / Esc — выйти.

No note, pitch, instrument, expression control or music decision is recomputed in HUD.
Deterministic tests cover 640x480, 1280x720 and smaller BGR inputs.
A separate real-system-font/synthetic-frame smoke passed with `C:/WINDOWS/Fonts/segoeui.ttf` and `segoeuib.ttf`: 640x480 input produced a readable 640x746 BGR camera-plus-panel output. The synthetic preview was visually inspected; this is not real-camera evidence.

## Roles and Play-only gesture integration

All 0..2 returned hands go to the persistent accepted router with configured mode/roles.
NORMAL routes Right to Play and Left to Expression; SWAPPED reverses these configured roles.
ONE_HAND consumes only the configured Play role and retains controller-owned expression 100.
No list-order role inference, handedness overwrite, custom continuity algorithm or TWO_HAND-to-ONE_HAND fallback exists.

Only `routed.play` reaches MotionEstimator, feature extraction and deterministic v0.2 recognition.
Absent Play resets motion and supplies `unknown_prediction()`.
The single GestureStabilizer updates with the actual new-frame timestamp even when Play is absent.
Accepted release dwell determines EXIT; the runtime never fabricates EXIT or immediately stops on a single missed hand.

An accepted `InvalidLandmarksError` observation becomes `hands = ()` and the session continues.
Other unexpected tracker errors terminate through safe shutdown.

## New-frame and command semantics

Keep `last_sequence = -1`; only a frame with a strictly higher sequence is processed.
Replayed/older/None frames do not call tracker, router, motion, stabilizer or controller, do not advance expression fade, and do not fabricate time.
Idle polls sleep 0.01 s and still check the keyboard.
A new higher sequence with an equal timestamp is processed without smoothing/fade time progression.

Each new frame calls:

```python
controller.update(timestamp_s=frame.timestamp_s, hands=routed, gesture=gesture_update)
execute_music_commands(audio, music_update.commands)
```

Original ordered command tuples pass unchanged to the accepted executor; no sorting, deduplication or manual duplicate bootstrap messages.
HUD receives `music_update.state` as authoritative state.
Command execution failure ends the session to avoid backend/controller divergence.

## Shutdown and errors

Normal q/Q/Esc returns 0 after cleanup; ordinary startup/runtime/cleanup errors return 1 with `MusicPower error: ...` and no ordinary raw traceback.

Cleanup attempts, in order:

1. `controller.shutdown()`, when owned.
2. Best-effort execution of its Note Off / All Notes Off / pitch-center commands.
3. `audio.close()` (including accepted backend fail-safe cleanup).
4. `tracker.close()`.
5. `camera.close()`.
6. `cv2.destroyAllWindows()`.

A failure in any safety command/close does not skip later cleanup.
An existing primary exception retains its identity and receives cleanup notes.
On otherwise normal exit, cleanup errors become a clear application error.
KeyboardInterrupt also traverses cleanup.
Accepted CR-003 camera close is called directly; its two-phase implementation is untouched.

## Dependency evidence

Direct runtime dependencies are exactly:

```text
mediapipe==0.10.35
numpy
opencv-contrib-python>=4,<5
pyFluidSynth==1.4.0
Pillow>=11,<13
```

Verified environment: Python 3.11.16; MediaPipe 0.10.35; NumPy 2.4.6; opencv-contrib-python 4.14.0.94; pyFluidSynth 1.4.0; Pillow 12.3.0; pytest 9.1.1.
Only opencv-contrib-python supplies cv2; other GUI/headless cv2 providers are absent.
Pillow already satisfied the direct bound; no environment install was needed.
No scikit-learn/joblib dependency or ML runtime integration was added.

## TDD and fresh verification

All commands used `C:/Users/isari/Cursor/MusicPower/.venv/Scripts/python.exe` in this isolated worktree, with command-local `PYTHONPATH=<worktree>/src` to prevent the shared editable install from selecting the primary checkout.

- Genuine RED, before either production module existed: `python -m pytest -q tests/test_music_hud.py tests/test_music_runtime.py` — exit 1, **2 collection errors in 1.55s**, missing `hud` and `music_app` imports.
- Initial GREEN for the same command: **97 passed in 4.90s**.
- Final D focused after removal of extra EOF blank lines: **97 passed in 4.27s**.
- Combined accepted A/B/C plus D: `python -m pytest -q tests/test_two_hand_tracker.py tests/test_music_models.py tests/test_music_hand_control.py tests/test_music_pitch.py tests/test_music_controller.py tests/test_music_audio.py tests/test_music_hud.py tests/test_music_runtime.py` — **573 passed in 7.95s**.
- Full regression: `python -m pytest -q` — **1599 passed in 26.78s**, including unchanged existing app pipelines.
- `python -m pip check` — **No broken requirements found**.
- `python -m compileall src tests` — exit 0, including the final D test bytes.
- Six-module import smoke: `musicpower`, `musicpower.app`, `musicpower.music_app`, `musicpower.music`, `musicpower.music.hud`, `musicpower.music.audio` — exit 0, no startup.
- `git diff --cached --check` and no unstaged/unmerged delta at source freeze — PASS.

Tests use fake IO and real accepted routing, motion, feature, rule, stabilizer, controller and command-executor behavior. They require no real model, SoundFont, native FluidSynth, webcam or audio hardware.

## Independent review and integrity

Fresh-context Agent E read all five source/test/dependency changes against the complete human request, frozen docs and accepted APIs.
RESULT: PASS; no findings requiring correction or deferred minors.
Its in-memory fake-IO diagnostics verified failure after a sounding note, partial native Note On effect followed by failure, and decreasing observation time: primary error preserved, controller silent, Note Off → All Notes Off → pitch center, all resources closed.
It did not mutate files, index, HEAD or refs.

Old `src/musicpower/app.py` raw SHA256, equal in primary checkout and foundation/D worktree:

```text
ae14588ada497ab43ddf37f6f376e3b547d918f1c42dd97825bc1b0f67063006
```

The pre-commit 79-file foundation snapshot showed exactly one changed baseline file, `pyproject.toml`, and four authorized new source/test paths; all protected bytes matched. The report is the only additional committed path.
Final branch ancestry, scope, remote SHA, status and package integrity are recorded in review evidence.

## Review artifacts and remaining gates

Untracked artifacts are generated after this report commit:

- `docs/agent-reports/music-engine-v0.4-agent-d-review.zip`.
- `docs/agent-reports/music-engine-v0.4-agent-d-review.sha256.txt`.
- `docs/agent-reports/music-engine-v0.4-agent-d-diff.txt`.
- `docs/agent-reports/music-engine-v0.4-agent-d-evidence.txt`.

The explicit package allowlist includes D files/report, accepted source/test context, frozen v0.4 docs, A/B/C/I-foundation reports and command evidence. It excludes model/SoundFont/native libraries/fonts/data/venv/caches/older ZIPs/v0.3 artifacts. The ZIP/manifest are not committed.

TWO-HAND REAL CAMERA: NOT RUN.
NATIVE FLUIDSYNTH: NOT RUN.
SOUNDFONT: NOT RUN.
AUDIO HARDWARE: NOT RUN.
Clean-environment and whole-v0.4 acceptance remain later gates.
No source concerns are outstanding; no latency, sound-fidelity or hardware acceptance claim is made.

## Execution rulings

- Ruling: execute the supplied authoritative design/plan without repeated design approval — the user explicitly authorized this scoped implementation — cost if wrong: a later design correction, not implicit expansion of scope.
- Ruling: omit extra skill workspace/plan files and preserve the ledger in session evidence plus this authorized report — the mutation allowlist is explicit — cost if wrong: recovery depends on the saved evidence/report rather than extra helper files.
- Ruling: do not install Pillow — installed 12.3.0 already satisfies >=11,<13 and the direct dependency is now declared — cost if wrong: a clean-environment compatibility issue remains detectable by later acceptance.
- Final Ruling: native/device behavior remains NOT RUN — the user explicitly defers those gates — cost if wrong: native/device compatibility is unverified until physical acceptance.
- Final Ruling: preserve advertised Q/q/Esc exit and observation-only progression; OS close-button/prolonged starvation behavior was not exercised — the scoped contract and accepted camera/time algorithms define this boundary — cost if wrong: the session may await a fresh frame or keyboard exit.
- Final Ruling: final clean-environment/whole-stack acceptance is deferred — D branch review is bounded and final Agent I is prohibited — cost if wrong: platform/whole-stack compatibility remains unverified.
