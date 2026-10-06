# MusicPower R1 Architecture and Technology Reconciliation

Дата: 2026-10-06, Asia/Bishkek. Роль: Agent R1, analysis only.

STATUS: DONE. MAIN: `d5a269fbb0b0b329072cb988a8e245a84a19efd9`. ACTUAL ARCHITECTURE: PASS как установленная фактическая карта. ACTUAL STACK: PASS как извлечённые декларации и версии. Эти PASS не являются новым hardware/экспериментальным acceptance.

Принятый MusicPower — локальный монофонический AIR_INSTRUMENT: MediaPipe Hand Landmarker определяет ключевые точки, геометрические rules распознают четыре известные позы, temporal stabilizer управляет событиями, AirInstrumentController формирует команды pyFluidSynth. PySide6 GUI и legacy music CLI используют один MusicSession. Коадаптивное обучение, MobileNet/BiLSTM-классификаторы жестов и серверная подсистема отсутствуют в принятом main. Отдельный v0.3 содержит код sklearn MLP, но не входит в main и не имеет завершённой real-data validation.

## Authority и граница работы

`git fetch origin --prune` выполнен по прямому требованию задания; затем main и origin/main совпали с ожидаемым SHA. HEAD/branch: main, тот же SHA. Tracked source чистый; существующие untracked documents/report artifacts сохранены. Манифест всех tracked/nonignored untracked файлов — `evidence/preflight.json`; внешние модель/SoundFont — `evidence/live-environment.json`. Product source/tests/pyproject main совпадают с принятым v0.5 code head `f9dda581739a59601e73f75337d64dbaf3a9a36b` по пустому Git diff.

Задание, локальный reconciliation spec и реальные DOCX прочитаны. Две копии description/methodology в Downloads побайтно совпадают с docs. Порядок параграфов/таблиц извлечён из OOXML; встроенные рисунки НИР 1–6 просмотрены. `Pxxxx` и `TxxxRxxx` ниже — воспроизводимые позиции в `evidence/docN-extracted.txt`, не номера страниц. Page-layout/render acceptance DOCX не проводился; полный DOCX renderer в bundled dependencies не найден. Техническое сопоставление не требует утверждения о качестве верстки.

Source/test/docs изменено 0. Камера, аудио и GUI не запускались; тесты/benchmarks не повторялись. Версии Python packages проверены read-only через metadata проектной .venv, Qt через qVersion без QApplication. Исходники исследованы без импорта приложения. Все аналитические outputs находятся вне repo.


| Источник | Путь | SHA256 |
| --- | --- | --- |
| doc1 | C:\Users\isari\Cursor\MusicPower\docs\Коадаптивная_музыкальная_система_описание.docx | `e4545ffd2c0f500a2d7843c9edcffea0a78e614eb17aa3e78fffc58c80ce67bd` |
| doc2 | C:\Users\isari\Cursor\MusicPower\docs\Методология_эксперимента_шаблон.docx | `1e9a39a9e0af31b42b00f79818d1b60aeef85793aa16dc8ee952265d5235c78b` |
| doc3 | C:\Users\isari\Downloads\Telegram Desktop\НИР_Примова_Муктарканова_КоадаптивныеМузСистемы_final.docx | `32ab2632d7e5eb63e853352a4bcaa8844449bdb038b881aa40186a96e540216e` |

Локальный untracked spec: `docs/2026-10-06-musicpower-reconciliation-design.md`, SHA256 `b192acafb7ae91f3a26beeb3dfe113804c36f7c41998b166c720111980192f39`, статус Draft for user review. Использован как предоставленная reconciliation authority, без превращения его draft-утверждений в доказательство исходников.

## Фактическая архитектура

```text
RGB Webcam
→ OpenCV VideoCapture / LatestFrameCamera [capture Thread; one latest slot]
→ TwoHandTracker / MediaPipe Tasks Hand Landmarker VIDEO [full RGB, external .task, up to2 hands]
→ HandFrame [raw21×3 + normalized21×3]
→ HandRoleRouter
   ├─ Play → MotionEstimator → extract_features → geometric Gesture Engine
   │        → GestureStabilizer → stable label + ENTER/CHANGE/EXIT
   ├─ Play raw palm Y → vertical mapping / pitch smoothing
   └─ Expression raw palm Y → vertical mapping / expression smoothing / loss hold-fade
→ AirInstrumentController [monophonic SCALE or CONTINUOUS; fixed profiles]
→ MusicCommands → execute_music_commands → FluidSynthAudioEngine / pyFluidSynth
→ native FluidSynth synth + audio driver [external GM SoundFont .sf2 input] → audio output

MusicSession [owns shared pipeline + terminal lifecycle]
├─ musicpower.music_app → Pillow Russian HUD + OpenCV window/key loop
└─ MusicSessionWorker [QObject/QThread/QTimer] → queued signals → PySide6 MainWindow
   settings via QSettings; pixels via QImage/QPixmap; state cards in GUI thread

Separate main diagnostic branch:
LatestFrameCamera → HandTracker(1) → HandFeatures/motion → rules/stabilizer → OpenCV debug UI
                             └─ explicit Space → stability .5s → pose medoid → JSON+NPZ

Separate experimental Git branch, outside main:
stored matched samples → 82-D vector → StandardScaler → sklearn MLP(64,32)
→ four known classes + UNKNOWN threshold; same S02 records → rules/ML comparison
```

SoundFont — внешний вход native synth, а не стадия после синтеза. Проверка стабильности позы для захвата образца, capture и JSON/NPZ storage относятся к отдельной диагностической ветви; музыкальный путь использует temporal GestureStabilizer. MediaPipe содержит pretrained ML внутри landmark detector, поэтому утверждение «вообще нет ML» было бы неверным: rules относятся к семантическому Gesture Engine.

## Карта модулей

### LatestFrameCamera

OpenCV VideoCapture в отдельном Python Thread; один перезаписываемый слот CameraFrame, sequence и monotonic timestamp; копирование кадров, two-phase close.

Evidence: src/musicpower/vision/tracker.py:110-228.

### HandTracker

Одноручный диагностический адаптер MediaPipe Tasks Hand Landmarker VIDEO; внешний .task, BGR→RGB; исходное время сохраняется, внутренние ms строго возрастают.

Evidence: src/musicpower/vision/tracker.py:23-107.

### TwoHandTracker

Музыкальный адаптер Hand Landmarker VIDEO, до двух рук; каждый результат превращается в отдельный HandFrame; роли не назначает.

MusicSession uses this adapter in both TWO_HAND and ONE_HAND; ONE_HAND is routing semantics.

Evidence: src/musicpower/vision/two_hand_tracker.py:17-106.

### HandFrame / normalization

float32 raw_landmarks и normalized_landmarks (21,3), wrist_position (3), timestamp_s, handedness. Нормализация (raw−raw[0])/norm(raw[9]−raw[0]); finite/scale validation.

Relative image/depth quantities; no metric 3D, rotation/aspect-ratio/handedness correction. Frozen dataclass arrays remain writable copies.

Evidence: src/musicpower/vision/models.py:39-147.

### Geometric features

HandFeatures: normalized landmarks, 21 bone vectors, 10 bend angles, 9 fingertip distances, palm center/normal, wrist position/velocity/optional acceleration.

Evidence: src/musicpower/vision/features.py:15-74.

### MotionEstimator

Finite differences of raw wrist coordinates on 0<dt≤0.25 s; invalid/equal/large interval returns zero velocity and no measured acceleration.

Evidence: src/musicpower/vision/motion.py:16-58.

### Stability / CaptureController

Явный Space capture в diagnostic app: окно 0.5 s, минимум 10 валидных наблюдений и 80%; max XY wrist radius .035, p95 pose RMS .060; real pose medoid.

Capture stability is not a gating stage in the musical runtime and not continual learning.

Evidence: src/musicpower/vision/capture.py:39-125.

### JSON/NPZ sample storage

Локальные explicit samples schema 0.1; NPZ публикуется первым, JSON последним как marker, hard-link no-overwrite, fsync; np.load allow_pickle=False.

Requires hard-link-capable filesystem; not SQLite profiles; no automatic music-session logging. OS crash may leave orphan NPZ.

Evidence: src/musicpower/vision/storage.py:120-270.

### Geometric Gesture Engine

Четыре точные rules по index/middle/ring/pinky; thumb не discriminator. EXTENDED≥2.60 rad, CURLED≤2.20 rad, иначе AMBIGUOUS. Score weakest heuristic margin, not probability.

Evidence: src/musicpower/gesture/recognizer.py:17-99.

### GestureStabilizer

Observation-time dwell .12 s activation, .18 s UNKNOWN release, score floor .50; ENTER/CHANGE/EXIT; equal timestamps valid, no elapsed advance; decreasing rejected.

Evidence: src/musicpower/gesture/stabilizer.py:18-75.

### HandRoleRouter

NORMAL Right=Play/Left=Expression; SWAPPED inverse. ONE_HAND only Play. Unique handedness first; ambiguous observations may use uniquely nearest prior wrist XY≤.25; ties unresolved.

Not a screen-left/right rule; no automatic TWO_HAND→ONE_HAND fallback and no hand reuse across roles.

Evidence: src/musicpower/music/hand_control.py:62-121.

### Raw palm control / smoothing

Mean raw Y of landmarks 0,5,9,13,17. clamp((.85−Y)/.70,0,1); upward increases value; time exponential smoother tau=.12 s.

Evidence: src/musicpower/music/hand_control.py:12-49.

### AirInstrumentController

Pure monophonic state machine; OPEN_PALM ENTER/CHANGE starts; FIST/EXIT stops; VICTORY cycles profiles; INDEX_UP toggles pitch mode. Switches stop old note/reset bend and require new OPEN_PALM.

Evidence: src/musicpower/music/controller.py:20-172.

### SCALE / CONTINUOUS

SCALE: 22 C Major notes MIDI48–84 with hysteresis. CONTINUOUS: one anchor MIDI66/F#4, ±18 semitone pitch-bend, no repeated note attacks during pitch movement.

Evidence: src/musicpower/music/pitch.py:8-69.

### Expression

TWO_HAND Expression raw palm Y→smoothed MIDI CC11 [0,127]; initial zero. Missing ≤.18 s holds, next .35 s linear fade to zero; return smoothing resumes from faded value. ONE_HAND fixed100.

CC11 zero does not itself perform Note Off; is_playing may remain true. Timers advance only on fresh frame observations.

Evidence: src/musicpower/music/controller.py:133-157.

### Instrument profiles

Zero-based GM programs: Piano0/SCALE, Violin40/CONTINUOUS, Acoustic Guitar Steel25/SCALE, Flute73/CONTINUOUS, Cello42/CONTINUOUS.

Evidence: src/musicpower/music/models.py:32-54.

### MusicCommand / FluidSynthAudioEngine

Validated command tuple→ordered direct pyFluidSynth calls; native synth on channel0/bank0; external sf2; CC7=100, CC11 expression, CC123 all-notes-off, RPN bend range18. Bend [0,16383] translated to signed binding value.

No pretty_midi or generated MIDI file; native audio driver owns synthesis/output. Synth() defaults; product does not fix 512 samples/44100Hz or a Python audio-render thread.

Evidence: src/musicpower/music/audio.py:81-243.

### MusicSession

Shared terminal sequential lifecycle NEW→STARTING→RUNNING→STOPPING→STOPPED; owns audio/tracker/camera/router/motion/stabilizer/controller; accepts only newer sequence; emits undrawn BGR copy plus RoutedHands/MusicState.

process_latest propagates ordinary processing errors; its caller must stop. GUI and music CLI do so.

Evidence: src/musicpower/music/session.py:81-199.

### Diagnostic CLI musicpower.app

One-hand pipeline, debug OpenCV window, raw/stable gestures and geometric score; explicit .5 s capture to JSON/NPZ. No music or ML selector on main.

Evidence: src/musicpower/app.py:31-159.

### Music CLI musicpower.music_app

File/font preflight→shared MusicSession→Pillow Russian HUD/OpenCV imshow/waitKey; Q/q/Esc; finally session.stop and destroyAllWindows.

Evidence: src/musicpower/music_app.py:25-110.

### MusicSessionWorker

QObject moved to QThread; creates MusicSession only on start slot; worker QTimer10ms polls; render role overlay and emits copied frames/state; stop/error stops timer and session before error/stopped/finished.

Evidence: src/musicpower/gui/worker.py:9-90.

### PySide6 MainWindow / gui_app

One RU Light Soft Modern desktop window; live embedded preview, right settings, seven bottom state cards, gesture help; UI updates in main Qt thread with queued signals; READY/STARTING/RUNNING/STOPPING.

GUI skeleton is green Play/#22C55E and blue Expression/#3B82F6; no probability/confidence color coding or confidence panel. CLI HUD uses different role colors.

Evidence: src/musicpower/gui/main_window.py:43-519.

### SettingsStore / QSettings

MusicPower/MusicPower stores camera index, hand mode/roles, initial instrument, SoundFont path and geometry; sync on save; not user model/personalization.

Runtime note/pitch mode/expression/playing/live instrument changes are not saved. No QSettings writes were made during R1.

Evidence: src/musicpower/gui/settings.py:64-122.

### Rules offline evaluator

Main static independent samples: accuracy, UNKNOWN rate/per-class results, 4×5 matrix; ground truth four known labels only; no temporal filter and no main macro-F1 evaluator.

Evidence: src/musicpower/gesture/evaluation.py:15-109.

## Technology stack

| Компонент | Декларация main / отдельной ветки | Live .venv |
| --- | --- | --- |
| Python | >=3.11,<3.12 | 3.11.16 |
| mediapipe | ==0.10.35 | 0.10.35 |
| opencv-contrib-python | >=4,<5 | 4.14.0.94 |
| numpy | unpinned | 2.4.6 |
| pytest | unpinned; optional dev | 9.1.1 |
| pyFluidSynth | ==1.4.0 | 1.4.0 |
| Pillow | >=11,<13 | 12.3.0 |
| PySide6 | ==6.11.2 | 6.11.2 |
| Qt | bundled by PySide6; no separate pyproject pin | 6.11.2 |
| scikit-learn | not declared in main; ==1.9.1 in v0.3 branch | 1.9.1 |
| joblib | not declared in main; ==1.6.0 in v0.3 branch | 1.6.0 |

Native FluidSynth 2.6.1 x64 и GeneralUser GS 2.0.3 установлены в принятом H1/H2 evidence; native version не перепроверялась запуском синтеза в R1. pyFluidSynth — Python binding, внешняя DLL и .sf2 нужны отдельно. Main не задаёт sample rate44100, buffer512 или отдельный Python audio-render thread; Synth()/start() используют native defaults. OpenCV import version4.14.0 документирован в принятом v0.2/v0.3 evidence, distribution version4.14.0.94 проверен metadata сейчас.

NumPy и pytest не pinned. Нельзя представлять snapshot installed versions как lockfile. scikit-learn1.9.1/joblib1.6.0 установлены в общей .venv, но отсутствуют в main dependency declaration/import path; отдельная v0.3 ветка pin-ит их. PyTorch, ONNX Runtime, pretty_midi и PyQt6 metadata в .venv не найдены, и source не использует их. Наличие stdlib sqlite/OpenCV MOG2 API не означает реализацию personalization/preprocessing.

`pyproject.toml` всё ещё содержит package version0.1.0/description Vision Core; v0.5 — accepted milestone, отдельный идентификатор. R1 не меняет version metadata и не объявляет это product blocker.

## Экспериментальный v0.3


Live local/origin branch: `agent-i/gesture-ml-v0.3-integration` = `fc7545fd18968dd8b3a18f6c6e63562c44fb6803`; не ancestor main; Gesture ML/collector/trainer/comparison paths отсутствуют в main tree. Снимки relevant branch blobs извлечены через git show в `evidence/v03`, без checkout/merge.

- guided local collector P01/P02/P03, S01/S02; 23 blocks/150 target accepted samples per session, .5s stability window, .8s cooldown
- matched medoid BGR JPG + JSON metadata + NPZ feature records, no raw video database
- 82-D float32 vector:63 normalized row-major XYZ +10 angles +9 distances; motion excluded
- S01 known records stratified80/20 random_state42; scaler fit on known training only
- MLPClassifier(64,32), relu, adam, random_state42, max_iter500; trained IDs0..3
- S01 UNKNOWN only validation; threshold .40..90 step.05 maximizing five-label macro-F1, lowest threshold wins ties
- trusted local joblib artifact; not ONNX; loading serialized objects requires trusted artifacts
- S02 only final evaluation; same stored features to rules and MLP;5×5 matrices, Accuracy, Macro-F1, per-class/UNKNOWN accuracy; no winner fabrication
- separate one-hand app --recognizer rules|ml, --gesture-model; rules default; no ML option in main/music GUI

UNKNOWN не пятая trained class: rejection по максимуму четырёх score; equality threshold сохраняет known label. S01 UNKNOWN — для threshold validation. S02 не используется для scaler/classifier/threshold fitting. Joblib загружается только как trusted local serialized artifact.

Branch CR004 reintegration report:1707 current/clean tests;681 ML tests;synthetic no-leakage/train/compare checks. Not real participant accuracy. Accepted roadmap explicitly says optional/deferred, not v0.4/v0.5/v1.0 blocker; no main merge requested.

Real participant corpus/model/S02 accuracy и вывод о преимуществе MLP остаются pending. Main rules evaluator выдаёт4×5 matrix и не принимает UNKNOWN ground truth; отдельный v0.3 comparison выдаёт5×5 включая UNKNOWN и Macro-F1. Эти инструменты не смешаны.

## Точные runtime flows A–H

### A TWO_HAND NORMAL

1. LatestFrameCamera newer sequence → full BGR→RGB TwoHandTracker (up to2 HandFrame).
2. Router uniquely labeled Right→Play, Left→Expression; ambiguous labels only continuity rule, never screen ordering.
3. Play→MotionEstimator→extract_features→recognize_gesture→GestureStabilizer.
4. Play raw global palm Y plus GestureUpdate and Expression raw global palm Y→controller.
5. Stable OPEN_PALM event→Note On; SCALE note changes Off→On, CONTINUOUS anchor/bend updates. Expression→CC11 independent of pitch.
6. Ordered MusicCommands→audio adapter; MusicState/RoutedHands/frame copy→CLI HUD or Qt worker/UI.

Evidence: src/musicpower/music/session.py:145-167, src/musicpower/music/hand_control.py:69-117, tests/test_music_session.py:303-321.

### B ONE_HAND

1. MusicSession still constructs TwoHandTracker num_hands=2.
2. Router role_count=1: configured Play Right NORMAL / Left SWAPPED; Expression=None even if another hand exists.
3. Same Play geometry/recognizer/stabilizer/pitch pipeline.
4. Bootstrap expression100/127; _expression returns immediately, no loss fade or expression-hand fallback.
5. Mode selected explicitly before Start; hand disappearance never switches TWO_HAND to ONE_HAND.

Evidence: src/musicpower/music/session.py:114-129, src/musicpower/music/hand_control.py:79-117, src/musicpower/music/controller.py:21-31, tests/test_music_controller.py:228-234.

### C SWAPPED

1. Configuration hand_roles=SWAPPED before Start.
2. Expected Play=Left, Expression=Right; ONE_HAND still only Left Play.
3. Gesture and pitch remain Play-only; Expression CC11 remains other hand.
4. Router may reverse stored physical-hand continuity on role configuration change; ordinary GUI settings locked while active.

Evidence: src/musicpower/music/hand_control.py:69-86, tests/test_music_hand_control.py:190-209, src/musicpower/gui/main_window.py:333-338.

### D no Play hand

1. On each fresh frame with Play=None: motion.reset(); unknown_prediction(), no feature/known-gesture classification.
2. Stabilizer retains previous stable label until UNKNOWN release dwell .18s from first effective UNKNOWN observation; needs another advancing observation.
3. Before EXIT, existing active note stays and pitch is not updated without Play.
4. EXIT→controller._stop→NOTE_OFF if active, PITCH_BEND8192, clear pitch/playing. Expression branch continues independently.
5. No fresh frame→process_latest returns None; no stabilizer/controller time advance or autonomous watchdog. InvalidLandmarksError discards the tracker batch into no-hands path.

Evidence: src/musicpower/music/session.py:145-166, src/musicpower/gesture/stabilizer.py:35-64, src/musicpower/music/controller.py:69-98, tests/test_music_session.py:275-299.

### E no Expression hand

1. TWO_HAND starts at expression0; if no Expression was ever seen it remains0; Play can be active but inaudible.
2. After last valid Expression at t0, hold value through elapsed .18s, then linear fade for .35s; by a new observation at elapsed≥.53s value0.
3. Emit EXPRESSION only if rounded value changes; fading alone does not Note Off or clear is_playing.
4. Return resumes smoother from faded position/time. ONE_HAND ignores absence and remains100.
5. All elapsed comparisons use fresh CameraFrame.timestamp_s, not a separate loss timer.

Evidence: src/musicpower/music/controller.py:133-157, tests/test_music_controller.py:194-234.

### F Start

1. GUI launch constructs widgets/preferences only; camera/audio inactive READY. Start locks settings and changes STARTING before worker construction.
2. Build config, create fresh MusicSessionWorker and QThread, move worker; thread.started→worker.start_session.
3. MusicSession NEW→STARTING; verify regular .task and .sf2 paths.
4. Create/start FluidSynthAudioEngine (load binding/native module, Synth/start, sfload, channel0 program0, CC7=100, RPN ±18 bend range, center reset).
5. Create TwoHandTracker; router, motion, stabilizer, controller with selected initial instrument.
6. Controller bootstrap PROGRAM_CHANGE→PITCH_BEND8192→EXPRESSION0(TWO_HAND)/100(ONE_HAND), execute before camera.
7. Create/start camera, set last_sequence=-1, session RUNNING. Worker creates QTimer10ms, emits session_started(initial), starts polling; MainWindow RUNNING.
8. Legacy music CLI does file/font preflight then same session startup; diagnostic app has its separate camera-first one-hand startup.

Evidence: src/musicpower/music/session.py:99-143, src/musicpower/music/audio.py:106-163, src/musicpower/gui/main_window.py:361-406, tests/test_music_session.py:99-135.

### G Stop

1. GUI Stop RUNNING→STOPPING immediately clears preview and queues exactly one worker stop. Active X/Q/Esc uses same path and defers closing until thread finish.
2. Worker stops/deletes QTimer first, then MusicSession.stop.
3. Session STOPPING: controller.shutdown→NOTE_OFF(if active), ALL_NOTES_OFF, PITCH_BEND8192→execute.
4. Close resources in exact order audio→tracker→camera, attempting every owned resource even after an error.
5. Audio.close additionally attempts CC123, pitch center, delete native Synth. Camera.close stop flag→.5s graceful join→release+2s forced join if required→clear slot or report stubborn thread.
6. Clear session ownership, terminal STOPPED. Worker emits stopped/finished; thread quits/deletes; thread.finished clears window references→READY/unlock/reset cards. Restart creates fresh worker/thread/session.
7. CLI Q/q/Esc exits loop; finally same stop then cv2.destroyAllWindows.

Evidence: src/musicpower/music/session.py:169-199, src/musicpower/gui/worker.py:67-90, src/musicpower/gui/main_window.py:469-519, tests/test_music_session.py:389-458.

### H error cleanup

1. Startup file failure creates no device; partial startup failure catches BaseException and calls session.stop before rethrowing primary; cleanup diagnostics are exception notes. Native startup deletes partial synth and clears ownership.
2. Running process_latest error propagates unchanged; MusicSession itself remains RUNNING until caller invokes stop. GUI worker catches and completes; CLI finally stops.
3. Worker render/session failure stops timer/session first, then emits primary error text→stopped→finished. Cleanup-only failure is reported; a secondary cleanup error does not replace primary GUI error text.
4. GUI changes STOPPING on error, ignores late frames/states, waits thread.finished, returns READY, then displays QMessageBox; later Start permitted.
5. Session attempts all safety/resource operations; clears ownership and marks STOPPED before raising combined MusicSessionError. This is best-effort cleanup, not a guarantee that a failed device actually released.

Evidence: src/musicpower/music/session.py:138-143, src/musicpower/music/session.py:169-199, src/musicpower/gui/worker.py:70-90, tests/test_music_session.py:376-386, tests/test_gui_worker.py:260-269.

## Old architecture reconciliation

Проверено 52 уникальных архитектурных утверждения, повторения в трёх документах дедуплицированы. Литературный обзор и достоверность внешних публикаций не переисследовались; их числа не признаны MusicPower results. Primary disposition ровно один на claim; IMPLEMENT_BEFORE_V1:0.

| Класс | Количество |
| --- | --- |
| MATCH | 6 |
| EXTENDED | 6 |
| REPLACED | 13 |
| NOT_IMPLEMENTED | 9 |
| EXPERIMENTAL_ONLY | 1 |
| DEFERRED_FUTURE | 17 |

NOT_IMPLEMENTED включает отсутствие реализации или подтверждения конкретного setting/result/license claim; точная причина указана отдельно. DEFERRED_FUTURE не означает source defect. MEASURE_VALIDATE разрешает только классификацию потребности в evidence в R1, не запуск измерений или изменение scope.

| ID / область | Класс | Disposition | Priority |
| --- | --- | --- | --- |
| R1-01 RGB camera input | MATCH | KEEP_ACTUAL_UPDATE_DOCS | LOW |
| R1-02 FIFO depth3 | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-03 MOG2 preprocessing | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-04 Hand ROI cropping | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-05 Number of hands | EXTENDED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-06 21 landmarks | MATCH | KEEP_ACTUAL_UPDATE_DOCS | LOW |
| R1-07 Wrist and palm-scale normalization | MATCH | KEEP_ACTUAL_UPDATE_DOCS | LOW |
| R1-08 63-value representation | EXTENDED | KEEP_ACTUAL_UPDATE_DOCS | MEDIUM |
| R1-09 MediaPipe confidence0.7 | NOT_IMPLEMENTED | KEEP_ACTUAL_UPDATE_DOCS | MEDIUM |
| R1-10 Guaranteed720p≥30fps | NOT_IMPLEMENTED | MEASURE_VALIDATE | MEDIUM |
| R1-11 Static MobileNet classifier | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-12 Gesture vocabulary18/50 | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-13 Dynamic BiLSTM | DEFERRED_FUTURE | DEFER_FUTURE | HIGH |
| R1-14 CNN/BiLSTM fusion | DEFERRED_FUTURE | DEFER_FUTURE | HIGH |
| R1-15 PyTorch/ONNX inference | NOT_IMPLEMENTED | DEFER_FUTURE | HIGH |
| R1-16 Actual experimental ML | EXPERIMENTAL_ONLY | MEASURE_VALIDATE | HIGH |
| R1-17 HaGRID pretraining | NOT_IMPLEMENTED | DEFER_FUTURE | HIGH |
| R1-18 EWC/Fisher regularization | DEFERRED_FUTURE | DEFER_FUTURE | HIGH |
| R1-19 Replay buffer5000 | DEFERRED_FUTURE | DEFER_FUTURE | HIGH |
| R1-20 SQLite personal profiles | DEFERRED_FUTURE | DEFER_FUTURE | HIGH |
| R1-21 Background update every50 sessions | DEFERRED_FUTURE | DEFER_FUTURE | HIGH |
| R1-22 Accuracy rollback0.90 | DEFERRED_FUTURE | DEFER_FUTURE | HIGH |
| R1-23 Audio synthesis stack | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-24 Audio512/44100/11.6ms | NOT_IMPLEMENTED | MEASURE_VALIDATE | HIGH |
| R1-25 GUI framework | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-26 CPU/GPU/audio threading | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-27 Client/server architecture | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-28 OPEN_PALM pitch control | EXTENDED | KEEP_ACTUAL_UPDATE_DOCS | MEDIUM |
| R1-29 FIST stop | MATCH | KEEP_ACTUAL_UPDATE_DOCS | LOW |
| R1-30 VICTORY instrument | EXTENDED | KEEP_ACTUAL_UPDATE_DOCS | MEDIUM |
| R1-31 INDEX_UP volume | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-32 Horizontal tempo/BPM | DEFERRED_FUTURE | DEFER_FUTURE | MEDIUM |
| R1-33 Finger-spread reverb | DEFERRED_FUTURE | DEFER_FUTURE | MEDIUM |
| R1-34 Wrist pan | DEFERRED_FUTURE | DEFER_FUTURE | MEDIUM |
| R1-35 Editable JSON mapping | DEFERRED_FUTURE | DEFER_FUTURE | HIGH |
| R1-36 Pitch range | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-37 Pitch modes | EXTENDED | KEEP_ACTUAL_UPDATE_DOCS | MEDIUM |
| R1-38 Confidence feedback colors | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-39 Textual feedback | EXTENDED | KEEP_ACTUAL_UPDATE_DOCS | MEDIUM |
| R1-40 Dedicated confirmation tone | DEFERRED_FUTURE | DEFER_FUTURE | MEDIUM |
| R1-41 Three-zone UI layout | REPLACED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-42 First-run onboarding | DEFERRED_FUTURE | DEFER_FUTURE | MEDIUM |
| R1-43 Accuracy92.4% | NOT_IMPLEMENTED | MEASURE_VALIDATE | HIGH |
| R1-44 Personalized95% after50 | DEFERRED_FUTURE | DEFER_FUTURE | HIGH |
| R1-45 Physical latency<48/<50ms | NOT_IMPLEMENTED | MEASURE_VALIDATE | HIGH |
| R1-46 CPU/RAM/FPS/cold-start metrics | NOT_IMPLEMENTED | MEASURE_VALIDATE | MEDIUM |
| R1-47 Lighting robustness | DEFERRED_FUTURE | DEFER_FUTURE | MEDIUM |
| R1-48 UX reduction/SUS/NASA-TLX | DEFERRED_FUTURE | DEFER_FUTURE | MEDIUM |
| R1-49 MIT/open-source licensing | NOT_IMPLEMENTED | KEEP_ACTUAL_UPDATE_DOCS | HIGH |
| R1-50 Plugin API | DEFERRED_FUTURE | DEFER_FUTURE | MEDIUM |
| R1-51 Modular contracts | MATCH | KEEP_ACTUAL_UPDATE_DOCS | LOW |
| R1-52 Forecast versus actual evidence | MATCH | KEEP_ACTUAL_UPDATE_DOCS | LOW |
## Точный documentation change map

HIGH: 30 distinct corrections, 81 document locations. Всего 117 location entries. HIGH означает, что оставленный current-fact текст существенно исказит реализованный прототип. JSON содержит каждую file/section/anchor отдельно; ниже сгруппировано по claim.

### HIGH

**R1-02 FIFO depth3**

OLD CLAIM: The camera thread publishes a FIFO queue of three frames, preserving delayed frames.

FILE/SECTION: doc1 §2 [P0013]; doc3 §6.1 [P0104].

WHY OUTDATED: A queue-preserving design misstates the accepted latency/backpressure architecture.

ACTUAL REPLACEMENT: One latest CameraFrame slot is overwritten, consumed only for a newer sequence.

Evidence: src/musicpower/vision/tracker.py:110-193.

**R1-03 MOG2 preprocessing**

OLD CLAIM: MOG2 removes background before hand detection.

FILE/SECTION: doc1 §2 [P0014]; doc3 §5.1 / 6.1 / Figure4 [P0088,P0104,P0100]; doc2 §5.3 [P0054].

WHY OUTDATED: No background-subtractor call exists in accepted source.

ACTUAL REPLACEMENT: Full frame BGR→RGB→MediaPipe Tasks Hand Landmarker; no MOG2.

Evidence: src/musicpower/vision/two_hand_tracker.py:34-87.

**R1-04 Hand ROI cropping**

OLD CLAIM: Only the hand ROI with a 20 px margin is passed, reducing detection time by 30%.

FILE/SECTION: doc1 §2 [P0015]; doc3 §6.1 [P0104]; doc2 §5.1 [P0050].

WHY OUTDATED: Documented preprocessing and its quantitative benefit are unsupported.

ACTUAL REPLACEMENT: Full frame goes to Hand Landmarker; no product ROI crop or measured30% improvement.

Evidence: src/musicpower/vision/two_hand_tracker.py:60-63.

**R1-05 Number of hands**

OLD CLAIM: Mostly single-hand pipeline; multi-hand semantics future work.

FILE/SECTION: doc1 §1–2 [P0003,P0011–P0019]; doc3 §6.1 / conclusion [P0103–P0105,P0181].

WHY OUTDATED: Multi-hand control is accepted now, not merely a future direction.

ACTUAL REPLACEMENT: Diagnostic1 hand; MusicSession up to2 with TWO_HAND/ONE_HAND and NORMAL/SWAPPED Play/Expression roles.

Evidence: src/musicpower/vision/tracker.py:30-35, src/musicpower/music/session.py:114-127, src/musicpower/music/hand_control.py:69-117.

**R1-11 Static MobileNet classifier**

OLD CLAIM: The static recognizer is MobileNetV3-Small with 1.5 million parameters and 56 MOP per inference.

FILE/SECTION: doc1 §3 [P0024–P0026]; doc3 §5.1 / 6.2 / Figure4 [P0087,P0108,P0100]; doc2 §5.1 / 9.1 [P0050,T006R002].

WHY OUTDATED: No MobileNet gesture classifier is implemented or trained in current main.

ACTUAL REPLACEMENT: Main gesture recognizer is deterministic four-finger geometry; MediaPipe landmark detection is the upstream pretrained component.

Evidence: src/musicpower/gesture/recognizer.py:17-89, src/musicpower/music/session.py:157-164.

**R1-12 Gesture vocabulary18/50**

OLD CLAIM: There are 18 static classes, expandable to 50 with transfer learning.

FILE/SECTION: doc1 §3 / 9–10 [P0026,T003R004,T004R004]; doc3 §6.2 / 7.4–7.5 [P0108,T004R004,T005R004]; doc2 §3.1 / 9.9 [T005R002,T017R005].

WHY OUTDATED: The implemented vocabulary and UNKNOWN semantics differ materially.

ACTUAL REPLACEMENT: OPEN_PALM/FIST/VICTORY/INDEX_UP plus UNKNOWN; four known rules and four trained experimental IDs only.

Evidence: src/musicpower/gesture/models.py:9-14, src/musicpower/gesture/recognizer.py:24-33.

**R1-13 Dynamic BiLSTM**

OLD CLAIM: A two-layer BiLSTM with 128 units per layer recognizes eight dynamic classes from 30-frame sequences lasting 0.5–2 s.

FILE/SECTION: doc1 §3 [P0027–P0030]; doc3 §6.2 / 7.5 [P0109,T005R005]; doc2 §3.1 / 5.1 / 9.1 [T005R003,P0050,T006R003].

WHY OUTDATED: Spec§4 explicitly defers BiLSTM/dynamic architecture; no implementation required beforev1.

ACTUAL REPLACEMENT: No dynamic gesture recognizer; motion features and temporal dwell are not dynamic semantic classification.

Evidence: src/musicpower/gesture/recognizer.py:71-89, frozen untracked spec:docs/2026-10-06-musicpower-reconciliation-design.md:1-384.

**R1-14 CNN/BiLSTM fusion**

OLD CLAIM: Dynamic-priority fusion overrides the CNN when BiLSTM confidence exceeds 0.65.

FILE/SECTION: doc1 §3 [P0031–P0033]; doc3 §6.2 [P0110]; doc2 §5.1 / 9.1 [P0050,T006R004].

WHY OUTDATED: Activation/release dwell is not the proposed CNN/BiLSTM confidence fusion.

ACTUAL REPLACEMENT: Single geometric prediction→temporal stabilizer; no two-model fusion.

Evidence: src/musicpower/gesture/stabilizer.py:26-69.

**R1-15 PyTorch/ONNX inference**

OLD CLAIM: PyTorch training and ONNX Runtime exported gesture-model inference are actual stack components.

FILE/SECTION: doc1 §3 / 8 [P0034,P0080]; doc3 §5.2 / 6.2 [P0093,P0111]; doc2 §2.2 [T003R005–T003R006].

WHY OUTDATED: Spec§4 explicitly excludes this old inference path from required pre-v1 implementation.

ACTUAL REPLACEMENT: Neither main dependencies/imports nor experimental MLP use them; sklearn/joblib are separate branch technologies.

Evidence: pyproject.toml:1-28, src/musicpower/gesture/recognizer.py:1-14.

**R1-16 Actual experimental ML**

OLD CLAIM: Trainable gesture recognition is the prototype MobileNet/BiLSTM path.

FILE/SECTION: doc1 §3 / 7 [P0024–P0034,P0069–P0076]; doc3 §5.1 / 6.2 / 7.2 [P0087,P0108–P0111,P0141–P0147]; doc2 §5.1 [P0050].

WHY OUTDATED: Code-complete synthetic engineering evidence does not establish an accepted/empirically superior ML prototype.

ACTUAL REPLACEMENT: Separate v0.3 branch:82-D→StandardScaler→MLP(64,32)→four classes+UNKNOWN threshold; not onmain or music runtime; real-data validation deferred.

Evidence: v0.3@fc7545fd1896:src/musicpower/gesture_ml/features.py:11-24, v0.3@fc7545fd1896:src/musicpower/gesture_ml/training.py:110-178.

**R1-17 HaGRID pretraining**

OLD CLAIM: The gesture network was pretrained on 552,000 HaGRID images; Fisher computation took 40 minutes on Tesla T4 and a 6 MB artifact was distributed.

FILE/SECTION: doc1 §3 / 7 [P0026,P0070–P0072]; doc3 §6.2 / 7.2 / Figure6 [P0108,P0145,P0143]; doc2 §3.1 [T005R002].

WHY OUTDATED: MediaPipe model provenance does not prove MusicPower HaGRID training or Fisher measurements.

ACTUAL REPLACEMENT: No such trained gesture network/Fisher artifact in accepted main; external MediaPipe .task is distinct; v0.3 local feature data protocol, public data optional.

Evidence: src/musicpower/vision/two_hand_tracker.py:24-30, docs/2026-10-02-musicpower-roadmap-v1.0.md:1-454.

**R1-18 EWC/Fisher regularization**

OLD CLAIM: EWC/Fisher protects weights; lambda 400 is implemented and configurable.

FILE/SECTION: doc1 §4 / 7 [P0039,P0062–P0067,P0071–P0078,T002R002]; doc3 §5.1 / 6.3 / 7 / conclusion [P0087,P0114,P0135–P0151,P0179]; doc2 §5.4 [P0056–P0057].

WHY OUTDATED: Neither deterministic main nor offline MLP training implements continual weight protection.

ACTUAL REPLACEMENT: No continual-learning/EWC subsystem; concept remains explicitly future research.

Evidence: docs/2026-10-02-musicpower-roadmap-v1.0.md:1-454, v0.3@fc7545fd1896:src/musicpower/gesture_ml/training.py:139-173.

**R1-19 Replay buffer5000**

OLD CLAIM: A 5000-example replay ring supplies a 50/50 historical/current training mixture.

FILE/SECTION: doc1 §4 / 7 [P0038,P0074]; doc3 §6.3 / 7.2 / Figure6 [P0114,P0146,P0143]; doc2 §5.4 / 9.4 [P0056,T009R001–T009R007].

WHY OUTDATED: A latest camera slot or capture observation list cannot be labeled an ML replay subsystem.

ACTUAL REPLACEMENT: No training replay buffer; explicit temporary capture windows serve sample quality only.

Evidence: src/musicpower/vision/capture.py:54-125, src/musicpower/vision/tracker.py:110-129.

**R1-20 SQLite personal profiles**

OLD CLAIM: A SQLite + JSON profile stores personal model weights, Fisher matrix and session metadata.

FILE/SECTION: doc1 §4 [P0040]; doc3 §6.3 / Figure4 [P0114,P0100]; doc2 §2.4 / 5.6 / 9.6 [P0029,P0061,T013R008].

WHY OUTDATED: Persisting preferences is not ML personalization storage.

ACTUAL REPLACEMENT: JSON+NPZ explicit diagnostic samples and Qt QSettings configuration/geometry; no learned user profile.

Evidence: src/musicpower/vision/storage.py:120-153, src/musicpower/gui/settings.py:64-122.

**R1-21 Background update every50 sessions**

OLD CLAIM: Automatic background model update after 50 sessions, while the user continues playing.

FILE/SECTION: doc1 §1 / 4 / 7 [P0005,P0042,P0073]; doc3 §6.3 / 7.2 [P0115,P0141]; doc2 §5.4 / 5.6 [P0056,P0061].

WHY OUTDATED: Runtime worker threading does not establish the proposed learning feature.

ACTUAL REPLACEMENT: No online updater or session learning scheduler exists. The QThread worker processes a music session rather than training.

Evidence: src/musicpower/gui/worker.py:29-90, src/musicpower/music/session.py:145-167.

**R1-22 Accuracy rollback0.90**

OLD CLAIM: Checkpoint and automatic model rollback when replay accuracy falls below 0.90.

FILE/SECTION: doc1 §4 / 7 [P0043–P0044,P0076,T002R003]; doc3 §6.3 / 7.2 / Figure6 [P0115,P0147,P0143]; doc2 §H5 / 5.4 / 9.4 [T001R006,P0057,T011R001–T011R005].

WHY OUTDATED: Two distinct meanings of recovery must not be conflated.

ACTUAL REPLACEMENT: No adaptation checkpoint/accuracy rollback. Runtime stop/error recovery is device/session cleanup.

Evidence: src/musicpower/music/session.py:169-199, src/musicpower/gui/worker.py:70-90.

**R1-23 Audio synthesis stack**

OLD CLAIM: MIDI generation/rendering uses pretty_midi → FluidSynth 2.3.

FILE/SECTION: doc1 §5 / 8 [P0048,P0080]; doc3 §6.4 / Figure5 [P0117,P0119]; doc2 §2.2 [T003R007–T003R008].

WHY OUTDATED: No pretty_midi/MIDI-file stage; binding/native/SoundFont are separate requirements.

ACTUAL REPLACEMENT: MusicCommands dispatch directly through pyFluidSynth 1.4.0 to external native FluidSynth 2.x, accepted at 2.6.1 x64, with an external GM SoundFont.

Evidence: src/musicpower/music/audio.py:106-163, src/musicpower/music/audio.py:225-243.

**R1-24 Audio512/44100/11.6ms**

OLD CLAIM: A dedicated audio thread uses 512 samples at 44100 Hz and guarantees 11.6 ms rendering latency.

FILE/SECTION: doc1 §5 [P0048]; doc3 §5.2 / 6.4 / Figure5 [P0094,P0121,P0119]; doc2 §9.2 [T007R004].

WHY OUTDATED: The 512/44100 calculation does not prove actual audio-device or physical latency.

ACTUAL REPLACEMENT: The source creates Synth() and calls start() with native defaults. It fixes no buffer, rate or Python audio thread and supplies no measured rendering latency.

Evidence: src/musicpower/music/audio.py:130-150.

**R1-25 GUI framework**

OLD CLAIM: PyQt6 is GUI technology.

FILE/SECTION: doc1 §8 [P0080]; doc3 §5.2 [P0093]; doc2 §2.2 [T003R008].

WHY OUTDATED: PySide6 is the actual import/dependency/API surface.

ACTUAL REPLACEMENT: PySide6 6.11.2 and Qt 6.11.2 provide QApplication, QMainWindow, QThread and queued signals.

Evidence: pyproject.toml:9-17, src/musicpower/gui_app.py:6-19.

**R1-26 CPU/GPU/audio threading**

OLD CLAIM: Three-stage CPU capture→GPU/NPU neural inference→Python audio-render thread.

FILE/SECTION: doc1 §8 [P0081–P0084]; doc3 §5.2 [P0094]; doc2 §2.1 / 5.6 [P0020,P0061].

WHY OUTDATED: No product GPU/NPU delegate selection or separate Python audio-render loop is configured; library internals not inferred.

ACTUAL REPLACEMENT: A camera Python Thread captures frames. MediaPipe, geometry and music dispatch run sequentially in the CLI calling thread or GUI MusicSessionWorker/QThread. Qt has the main UI thread; the native synth driver handles output.

Evidence: src/musicpower/vision/tracker.py:144-150, src/musicpower/music/session.py:145-167, src/musicpower/gui/main_window.py:384-397.

**R1-27 Client/server architecture**

OLD CLAIM: Client capture/audio/UI and server recognition/learning/profile, in separate processes or over a network.

FILE/SECTION: doc2 §2.4 / Table4 [P0029,T004R001–T004R007].

WHY OUTDATED: Methodology network-stage measurement and server-profile boundaries do not describe accepted source.

ACTUAL REPLACEMENT: A local Python desktop prototype uses shared MusicSession and local thread boundaries, with no network service or client/server split.

Evidence: src/musicpower/gui_app.py:12-19, src/musicpower/gui/worker.py:29-64, src/musicpower/music/session.py:145-167.

**R1-31 INDEX_UP volume**

OLD CLAIM: Index-up controls volume/velocity from 0 to 127.

FILE/SECTION: doc1 §5 [T001R005]; doc3 §6.4 Table3 [T003R005].

WHY OUTDATED: Old table maps the actual gesture to the wrong function and confuses velocity with live expression.

ACTUAL REPLACEMENT: INDEX_UP toggles SCALE/CONTINUOUS and stops the note. Expression hand Y controls CC11. Default Note On velocity is 100; ONE_HAND CC11 is fixed at 100.

Evidence: src/musicpower/music/controller.py:84-98, src/musicpower/music/controller.py:133-157.

**R1-35 Editable JSON mapping**

OLD CLAIM: All gesture-to-parameter mappings reside in JSON and can be remapped through the GUI.

FILE/SECTION: doc1 §5 [P0049]; doc3 §6.4 / Figure5 [P0126,P0119].

WHY OUTDATED: JSON sample metadata and QSettings are not remapping configuration/editors.

ACTUAL REPLACEMENT: Mappings and profile constants are frozen Python controller/model code. The GUI selects existing settings only.

Evidence: src/musicpower/music/controller.py:69-98, src/musicpower/gui/main_window.py:143-198.

**R1-36 Pitch range**

OLD CLAIM: Pitch MIDI36–84.

FILE/SECTION: doc1 §5 [T001R002]; doc3 §6.4 Table3 [T003R002].

WHY OUTDATED: Lower endpoint differs by one octave.

ACTUAL REPLACEMENT: C3–C6, MIDI48–84; CONTINUOUS usesanchor66 with±18bend.

Evidence: src/musicpower/music/pitch.py:8-18.

**R1-38 Confidence feedback colors**

OLD CLAIM: Green skeleton on correct recognition; red when confidence is below 0.65.

FILE/SECTION: doc1 §6 [P0054]; doc3 §6.5 / Figure4 [P0129,P0100].

WHY OUTDATED: Role visualization is not neural confidence, and a heuristic score is not a probability.

ACTUAL REPLACEMENT: GUI role colors are green for Play and blue for Expression, without confidence visualization. The diagnostic CLI shows a numeric geometric heuristic score. The legacy music HUD has its own distinct role colors.

Evidence: src/musicpower/gui/preview.py:33-45, src/musicpower/gui/theme.py:19-20, src/musicpower/vision/debug_view.py:58-68.

**R1-41 Three-zone UI layout**

OLD CLAIM: Central video, left confidence/personalization status and right gesture dictionary.

FILE/SECTION: doc1 §6 [P0057]; doc3 §6.5 [P0130].

WHY OUTDATED: The accepted GUI structure and available controls differ.

ACTUAL REPLACEMENT: One Light Soft Modern window: a large left preview, right session settings, seven bottom cards and gesture help. No personalization progress or confidence pane.

Evidence: src/musicpower/gui/main_window.py:115-240.

**R1-43 Accuracy92.4%**

OLD CLAIM: The current prototype/base network achieves 92.4% recognition accuracy.

FILE/SECTION: doc1 §3 / 9–10 [P0034,T003R002,T004R002]; doc3 §abstract / 6.2 / 7.4–7.5 / conclusion [P0009,P0110,T004R002,T005R002,P0180]; doc2 §H1 / 9.1 / 9.7 / 9.9 [T001R002,T006R004,T015R002,T017R002].

WHY OUTDATED: NIR expected/forecast labels are valid, but section 6.2 result wording must not be read as a measurement.

ACTUAL REPLACEMENT: No measured current-corpus accuracy of 92.4% is available. Manual gesture PASS is functional evidence. Main rules evaluation and separate ML comparison tools exist, without final real-data results.

Evidence: src/musicpower/gesture/evaluation.py:41-92, docs/2026-10-02-musicpower-roadmap-v1.0.md:1-454.

**R1-44 Personalized95% after50**

OLD CLAIM: Personalization reaches at least 95% accuracy after 50 sessions.

FILE/SECTION: doc1 §4 / 9–10 [P0046,T003R002,T004R002]; doc3 §6.3 / 7.4–7.5 / Figure6 [P0115,T004R002,T005R002,P0143]; doc2 §H4 / 9.4 / 9.9 [T001R005,T009R001–T009R007,T017R003].

WHY OUTDATED: The absent subsystem makes this a deferred claim rather than a current acceptance threshold.

ACTUAL REPLACEMENT: There is no personalized classifier/adaptation or measured result. Retain only as an explicitly marked original hypothesis/future work.

Evidence: frozen untracked spec:docs/2026-10-06-musicpower-reconciliation-design.md:1-384.

**R1-45 Physical latency<48/<50ms**

OLD CLAIM: Acquisition at most 12 ms, inference at most 18/28 ms, audio 11.6 ms, and physical gesture-to-sound latency below 48/50 ms.

FILE/SECTION: doc1 §2–3 / 5 / 9–10 [P0020,P0034,P0050,T003R003,T004R003]; doc3 §5.2 / Figure4 / 6.1–6.4 / 7.5 [P0094,P0100,P0105,P0110–P0111,P0121,T005R003]; doc2 §H2 / 5.2 / 9.2 [T001R003,P0052,T007R002–T007R005].

WHY OUTDATED: Hardware functional PASS and a sum of assumed stage durations do not prove quantitative latency.

ACTUAL REPLACEMENT: No rigorous measurement is supplied. Monotonic frame timestamps and a Qt 10 ms poll interval do not measure physical end-to-end latency. Keep internal software and external physical measurements separate.

Evidence: src/musicpower/vision/tracker.py:171-175, src/musicpower/gui/worker.py:37-43, README.md:275-305.

**R1-49 MIT/open-source licensing**

OLD CLAIM: MusicPower has an MIT license and is a fully reproducible open platform.

FILE/SECTION: doc1 §8 / 9 [P0080,T003R006]; doc3 §7.4 / 8 [T004R006,P0169]; doc2 §10.1 [T018R004].

WHY OUTDATED: A Git remote or dependency licenses do not prove MusicPower licensing/public access. R1 makes no legal conclusion.

ACTUAL REPLACEMENT: A Git repository/remote exists; main has no tracked LICENSE file or project license metadata. MIT licensing is unverified; external model, SoundFont and native dependencies remain separate.

Evidence: pyproject.toml:5-24, README.md:31-77.

### MEDIUM

**R1-08 63-value representation**

OLD CLAIM: Capture output is only a63-value normalized vector.

FILE/SECTION: doc1 §2 [P0019]; doc3 §6.1 [P0105].

WHY OUTDATED: 63 coordinates survive, but no longer describe the complete module contract or experimental ML input.

ACTUAL REPLACEMENT: Raw and normalized21×3 plus HandFeatures geometry/motion; optional experimental vector82-D.

Evidence: src/musicpower/vision/models.py:85-147, src/musicpower/vision/features.py:46-74.

**R1-09 MediaPipe confidence0.7**

OLD CLAIM: Hand detector has explicitly configured confidence threshold0.7.

FILE/SECTION: doc1 §2 [P0016]; doc3 §6.1 [P0105].

WHY OUTDATED: No product source sets0.7; do not invent the exact default numerical values.

ACTUAL REPLACEMENT: Adapters set model_asset_path, VIDEO and num_hands only; detection/presence/tracking confidence options retain library defaults.

Evidence: src/musicpower/vision/tracker.py:30-35, src/musicpower/vision/two_hand_tracker.py:24-29.

**R1-10 Guaranteed720p≥30fps**

OLD CLAIM: The runtime acquires at least 30 fps at 720p.

FILE/SECTION: doc1 §2 [P0011]; doc3 §6.1 [P0103]; doc2 §1.3 / 2.1 [T001R008,T002R005].

WHY OUTDATED: Hardware requirements/projections are not measured pipeline guarantees.

ACTUAL REPLACEMENT: VideoCapture(camera_index) has no source resolution/FPS request or enforcement; diagnostic processing FPS is an observed reciprocal interval.

Evidence: src/musicpower/vision/tracker.py:131-150, src/musicpower/app.py:117-125.

**R1-28 OPEN_PALM pitch control**

OLD CLAIM: Open-palm height controls pitch.

FILE/SECTION: doc1 §5 [T001R002]; doc3 §6.4 Table3 [T003R002].

WHY OUTDATED: The height relationship survives, but event gate, hand role and coordinate semantics must be added.

ACTUAL REPLACEMENT: Stable OPEN_PALM ENTER/CHANGE gates playing. Global raw Play palm Y controls pitch separately with smoothing. Brief loss is filtered; the instrument is monophonic.

Evidence: src/musicpower/music/controller.py:69-119.

**R1-30 VICTORY instrument**

OLD CLAIM: V selects one of N instruments.

FILE/SECTION: doc1 §5 [T001R008]; doc3 §6.4 Table3 [T003R008].

WHY OUTDATED: Selection intent matches; fixed cycle/defaults/lifecycle are newly concrete.

ACTUAL REPLACEMENT: A one-shot stable event cycles Piano → Violin → Steel Guitar → Flute → Cello, stops the old note, resets bend and selects the profile default mode. The GUI can select the initial instrument.

Evidence: src/musicpower/music/controller.py:77-83, src/musicpower/music/models.py:48-54.

**R1-32 Horizontal tempo/BPM**

OLD CLAIM: Right/left movement sets tempo from 60 to 180 BPM.

FILE/SECTION: doc1 §5 [T001R004]; doc3 §6.4 Table3 [T003R004].

WHY OUTDATED: Motion exists as features but is not a BPM command.

ACTUAL REPLACEMENT: No tempo/sequencer-controlled subsystem; current runtime is an air instrument.

Evidence: src/musicpower/music/models.py:74-80, src/musicpower/music/controller.py:69-98.

**R1-33 Finger-spread reverb**

OLD CLAIM: Finger spread controls reverb from 0 to 100%.

FILE/SECTION: doc1 §5 [T001R006]; doc3 §6.4 Table3 [T003R006].

WHY OUTDATED: Backend capabilities do not prove a controller feature.

ACTUAL REPLACEMENT: No gesture-to-reverb control or MusicCommand exists. The native synth may have effects, but the product does not map gestures to them.

Evidence: src/musicpower/music/models.py:74-80, src/musicpower/music/audio.py:225-243.

**R1-34 Wrist pan**

OLD CLAIM: Wrist rotation controls stereo pan from left through center to right.

FILE/SECTION: doc1 §5 [T001R007]; doc3 §6.4 Table3 [T003R007].

WHY OUTDATED: Palm normal feature is not evidence of a musical pan function.

ACTUAL REPLACEMENT: No gesture-to-pan mapping or command exists in the controller/audio adapter.

Evidence: src/musicpower/music/models.py:74-80, src/musicpower/music/controller.py:69-98.

**R1-37 Pitch modes**

OLD CLAIM: A single static pitch mapping concept.

FILE/SECTION: doc1 §5 [T001R002]; doc3 §6.4 Table3 [T003R002].

WHY OUTDATED: Music controller now exposes two accepted modes that old table omits.

ACTUAL REPLACEMENT: SCALE uses 22 C Major notes with hysteresis; CONTINUOUS uses pitch bend over the same range, with instrument-specific defaults.

Evidence: src/musicpower/music/pitch.py:8-69, src/musicpower/music/models.py:48-54.

**R1-39 Textual feedback**

OLD CLAIM: On-screen gesture and parameter annotations.

FILE/SECTION: doc1 §6 [P0056]; doc3 §6.5 [P0129].

WHY OUTDATED: Text feedback remains, but each shell displays different fields. The diagnostic overlay is not embedded in the music GUI.

ACTUAL REPLACEMENT: The diagnostic CLI shows raw/stable gestures, score, finger states and events. The music HUD and GUI show musical state/cards and static gesture help. The GUI has no raw/stable gesture or confidence card.

Evidence: src/musicpower/vision/debug_view.py:58-73, src/musicpower/gui/main_window.py:202-240, src/musicpower/gui/main_window.py:413-436.

**R1-40 Dedicated confirmation tone**

OLD CLAIM: A short tonal beep confirms an instrument/mode switch.

FILE/SECTION: doc1 §6 [P0055]; doc3 §6.5 [P0129].

WHY OUTDATED: A new timbre during later playing is not a dedicated confirmation tone.

ACTUAL REPLACEMENT: The controller switches program/mode with stop/reset; no dedicated confirmation note/beep pathway exists.

Evidence: src/musicpower/music/controller.py:77-88.

**R1-42 First-run onboarding**

OLD CLAIM: An interactive landmark pose tutorial saves personal samples on first launch.

FILE/SECTION: doc1 §6 [P0058]; doc3 §6.5 [P0130].

WHY OUTDATED: The dataset collector is not automatic music GUI onboarding or personalization.

ACTUAL REPLACEMENT: There is no first-run tutorial. The main GUI offers settings and Start; the optional v0.3 guided collector is a separately launched experiment.

Evidence: src/musicpower/gui/main_window.py:46-78, v0.3@fc7545fd1896:src/musicpower/gesture_ml/collector.py:64-68.

**R1-46 CPU/RAM/FPS/cold-start metrics**

OLD CLAIM: CPU 30–35%, RAM 600–700 MB, at least 30 fps and no degradation during background training.

FILE/SECTION: doc1 §10 [T004R006–T004R007,P0087]; doc3 §7.5 [T005R006–T005R007,P0165]; doc2 §H7 / 5.6 / 9.6 [T001R008,P0061,T013R002–T013R008,T014R001–T014R006].

WHY OUTDATED: Projected budgets must remain PROJECTED; formal measurements are pending and must reflect latest-frame semantics.

ACTUAL REPLACEMENT: The diagnostic processing FPS display exists. No formal CPU/RAM/cold start/performance study or background training workload is available.

Evidence: src/musicpower/app.py:117-125, frozen untracked spec:docs/2026-10-06-musicpower-reconciliation-design.md:1-384.

**R1-47 Lighting robustness**

OLD CLAIM: Skeleton representation improves lighting robustness by 15–20%, with accuracy above 90% at 50–2000 lux.

FILE/SECTION: doc1 §2 / 9 [P0020,T003R005]; doc3 §6.1 / 7.4 [P0105,T004R005]; doc2 §H3 / 5.3 / 9.3 [T001R004,P0054,T008R002–T008R007].

WHY OUTDATED: Numbers remain forecasts or attributed literature values until actual protocol/results exist.

ACTUAL REPLACEMENT: No such robustness study is available. Skeleton representation does not prove an empirical gain. The spec permits a deferred study/pilot.

Evidence: frozen untracked spec:docs/2026-10-06-musicpower-reconciliation-design.md:1-384.

**R1-48 UX reduction/SUS/NASA-TLX**

OLD CLAIM: Multimodal feedback reduces errors by 25%; a SUS/NASA-TLX study is planned.

FILE/SECTION: doc1 §6 / 9 [P0059,T003R007]; doc3 §6.5 / 7.4 [P0131,T004R007]; doc2 §H6 / metrics / 5.5 / 9.5 [T001R007,P0046,P0059,T012R001–T012R005].

WHY OUTDATED: H3 manual functionality 22/22 is not a controlled study or quantitative UX/performance metric.

ACTUAL REPLACEMENT: The GUI/audio/overlay functionality is accepted. No controlled user study or measured 25% effect, SUS or NASA-TLX result is available.

Evidence: docs/agent-reports/final-ui-v0.5-acceptance.md:1-91.

**R1-50 Plugin API**

OLD CLAIM: An explicit plugin API provides extensibility.

FILE/SECTION: doc1 §8 / 9 [P0080,T003R006]; doc3 §7.4 [T004R006].

WHY OUTDATED: Spec section 4 defers the plugin API; no expansion is recommended.

ACTUAL REPLACEMENT: There is no plugin registration, discovery or extension contract. Python packages/interfaces alone do not establish a plugin subsystem.

Evidence: src/musicpower/music/audio.py:26-35, frozen untracked spec:docs/2026-10-06-musicpower-reconciliation-design.md:1-384.

### Сохраняемые части и формулировки

MATCH-положения о RGB input,21 landmarks, wrist/palm-scale normalization и modular contracts можно сохранить с указанной границей. НИР title/abstract/§3/§6 heading описывают концепцию/предлагаемую архитектуру; §7.4 P0158 явно говорит о прогнозе, §7.5 и conclusion — об ожидаемых характеристиках. Это не fabricated results само по себе. Требуется устранить неоднозначность: §5.1 говорит «онлайн-адаптация реализована», §6.2 «сеть обучена»/«точность92.4%» и другие passages выглядят как implementation facts. Рисунки4/5/6 также должны либо быть помечены original proposal, либо заменены фактическим графом. Литературные claims сохранить только с attribution, без приписывания прототипу.

Методология является незаполненным шаблоном: fields/results остаются пустыми. Сохраняются reproducibility/version recording, holdout/no leakage, Accuracy/Macro-F1/confusion matrix, percentile latency, external physical measurement и deviations/protocol principles. MobileNet/BiLSTM/fusion rows заменить на main rules + separate optional MLP experiment. EWC/replay/50-session Э4/H4/H5/таблицы9–11/14 — явно deferred; не заполнять synthetic данными. Server/client §2.4/таблица4 заменить local runtime boundaries. Performance Э6 исключает несуществующее background training. Details experimental protocol/schedule не замораживаются R1 — это отдельный reconciliation work package.

### Уточнения reconciliation spec

Spec§3 experimental ML row содержит сразу KEEP_ACTUAL_UPDATE_DOCS+MEASURE_VALIDATE, хотя §2 требует один primary. Для R1 primary — MEASURE_VALIDATE; truthful separate-branch status — вторичная пометка. Spec «no confidence visualization» справедлив для музыкального GUI, но diagnosticCLI показывает numeric geometric score. Фразы tomorrow/today не повышают v0.3 до required release dependency: accepted roadmap прямо оставляет empirical validation optional/deferred. Не предложено реализовать старые подсистемы; IMPLEMENT_BEFORE_V1:0.

## Accepted evidence и границы вывода

| Milestone | Доказанное в сохранённом acceptance | Ограничение |
| --- | --- | --- |
| v0.1 | ACCEPTED;581 automated; user6/6camera/capture | Историческое evidence, не свежий hardware rerun |
| v0.2 | ACCEPTED;1026current/clean; user10/10;CR002/CR003 | Геометрические жесты, не measured accuracy |
| v0.4 | ACCEPTED;1599current/clean;H1audible;H2user18/18 | Не physicallatency metric |
| v0.5 | ACCEPTED;1964current/clean;H3user22/22 | Source/tests/config main match accepted codehead; не userstudy/performance result |
| v0.3 | CODE COMPLETE/VALIDATION DEFERRED, separate branch | Synthetic1707 engineering tests не actualS02 metrics; не ACCEPTED |

Reports прочитаны напрямую из main/ветки, memory не использовалась вместо source authority. Тесты были просмотрены для подтверждения Start order, rolerouting, stale/equalframe handling, handloss, commandlifecycle, shutdown/errorrecovery. Они не запускались заново и не названы fresh PASS. No user session required для R1.

Данные, которые нельзя считать доказанными:92.4%/95%accuracy, <48/<50msphysical latency, lightingrobustness, CPU/RAM/FPSbudgets,25%UXgain,SUS/NASA-TLX, MIT licensing. Native version подтверждена acceptance report, не свежимnativeprobe. Current source establishes contracts; hardware/functionality follows recorded user evidence for accepted lineage.

## Integrity и handoff

Postflight и output validation сохраняются в `evidence/postflight.json` и `evidence/validation.json`; хеши deliverables — `evidence/output-manifest.json`. Проверяются main/origin/HEAD/branch, raw Git status, staged/unmerged, refs и все 121 исходных tracked/nonignored-untracked hashes, три DOCX и external .task/.sf2. Все исходные байты и защищённые Git refs (branches/remotes/tags и остальные refs вне namespace Codex) сохранились. Полный набор refs изменился в служебном `refs/codex/turn-diffs`: удалены capture refs и добавлены checkpoint refs. Exact delta сохранена в `evidence/ref-audit.json`; она не скрыта и не отменена. R1 не вызывал операции записи refs/commits/index/worktrees или publication. «GIT MUTATIONS: 0» означает отсутствие таких действий R1; обязательный authorized fetch и наблюдаемые служебные изменения Codex указаны отдельно.

Первичная проверка сохранена в `evidence/validation-initial.json`. Два FAIL были ошибками границы проверочного harness: сравнение всех refs включало служебные snapshots приложения, а текстовый поиск Replay Buffer сработал на комментарии `app.py:128` о повторной обработке наблюдения камеры. Final validation требует неизменности всех неслужебных refs; исходный полный ref delta сохраняется. Negative source audit проверяет AST code/imports/calls/strings без комментариев и сохраняет исходный lexical hit в `evidence/source-audit.json`. Изменена только внешняя проверка анализа, production source не изменён.

RESULT: DONE. DECISION: factual architecture documented; preserve accepted implementation, update outdated documents only after coordinator's documentation-edit scope. No product recommendation or implementation launched. Concerns are exact documentation/evidence gaps above, not newly established product defects.
