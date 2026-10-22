# B2 — план контролируемой реализации

Authority: пользовательский B2 prompt; frozen B1 HANDOFF/manifests и release
27e576db735df75f1ad7451704e0784cb7192562. Существующий worktree/branch сохраняются.
Исполнение Agent B в текущем чате. B1, release и non-owned source не меняются.

## Архитектура и решения

- Новый music/actions.py: GestureActionMapper, immutable MappedGestureUpdate,
  validate_air_profile, air_controller_config. Использовать существующие B1
  ProfileConfig/actions/gestures; не вводить новые recognition classes.
- B2 capability authority разрешает ровно PLAY_AIR, STOP_ALL, NEXT_INSTRUMENT,
  TOGGLE_PITCH_MODE, SET_INSTRUMENT, NONE в AIR_INSTRUMENT. Прежний B1 gate остаётся
  проверкой v1.0. Для проверки остальных settings использовать legacy projection
  с четырьмя стандартными bindings; projection не изменяет исходный профиль и не
  считается разрешением custom bindings. Их отдельно проверяет B2 allowlist.
- Mapper принимает GestureUpdate и опциональное monotonic timestamp_s. Выход:
  actions tuple, playing_gate, gate_opened/gate_released, transition, safety_stop.
  ENTER/CHANGE выдают действие один раз; hold не выдаёт действие; EXIT/UNKNOWN
  закрывают gate. Отсутствующий binding эквивалентен безопасному NONE. Повторная
  доставка того же последнего события не повторяет действие; новое событие с
  другим timestamp считается новым. Ошибки входа не меняют mapper state.
- PLAY_AIR -> PLAY_AIR сохраняет текущую ноту без лишнего Note On; переход к NONE
  или отсутствующему binding прекращает текущую ноту. NEXT/SET/TOGGLE/STOP сначала
  завершают ноту и сбрасывают bend; точный существующий порядок сохраняется.
- Контроллер сохраняет update(timestamp_s,hands,gesture), bootstrap/shutdown и
  старый positional MusicControllerConfig. Новый keyword-only profile активирует
  custom bindings; одновременное задание config и profile запрещено. Mapper
  импортируется при создании контроллера, чтобы избежать config/music import cycle.
- PLAY_AIR gate означает жестовое разрешение, а не факт звучания. ENTER без Play
  Hand не создаёт ноту; возврат руки на hold без нового события не начинает звук.
  Уже звучащая нота при краткой потере руки сохраняется до настоящего stabilized
  EXIT, как в v1.0. Raw UNKNOWN не обходит принятые activation/release dwell.
- session.py, GUI, recognition, pitch/hand/audio algorithms не меняются. Загрузка
  профиля через MusicSession/GUI остаётся будущей отдельно разрешаемой интеграцией.

## Scope

Create src/musicpower/music/actions.py и tests/test_action_mapping.py.
Modify только src/musicpower/music/controller.py и append-only новые тесты в
tests/test_music_controller.py. Дополнительные файлы — только evidence в этой
новой директории. Никаких изменений dependencies/B1/manifests/release/ассетов.

## Последовательность

- [x] Проверить SHA/branch, все B1 хэши, preimages, 10 документов и 28 EOL paths;
  независимо повторить полный B1 baseline (ожидается 2153 PASS).
- [x] Добавить mapper/controller тесты и проверить ожидаемый RED до реализации.
- [x] Реализовать mapper/capability gate и минимальную интеграцию controller.
- [x] Focused GREEN; неизменённые legacy/B1 tests без ослабления assertions.
- [x] Сравнить полные команды и состояния с controller.py из verified v1.0 SHA:
  реальные stabilization/router sequences, все 20 instrument/hand/role комбинаций,
  включая transient loss, UNKNOWN, jitter, scale/bend, cycle/toggle и expression.
- [x] Полная регрессия, syntax/import checks, независимый bounded review.
- [x] Postflight/hash manifest, русский handoff и точные old/new traces.

## Review focus

Проверить gate на custom gestures; PLAY->NONE и PLAY->PLAY; ENTER без руки;
loss/return с реальным stabilizer; повторённые/equal-time события; timestamp
transactionality; SET same instrument; constructor ambiguity; circular imports;
unchanged B1 capability rejection; ровно owned source delta.

## Stop

Любой CONTRACT_GAP, legacy compatibility FAIL, неожиданная mutation, dependency
или non-owned файл требует остановки. Не создавать второй worktree. Не делать
commit/push/merge, B3, Agent C, hardware или performance/accuracy experiments.

## Execution ledger

- Preflight PASS; frozen B1 и release byte integrity PASS; baseline 2153 PASS.
- Mapper RED: 54 failed, missing module. Initial B2-selected RED: 47 failed,
  missing actions/profile API. Existing assertions untouched.
- Implementation focused: 285 PASS + 1 newly written test expectation error.
  Ruling: expect bend16381 after 1s, not16383, because existing tau0.12 smoothing
  remains active. Cost if wrong: wrong new assertion; independent release trace
  comparison separately confirms the unchanged algorithm. No production pitch fix.
- Focused GREEN 290 PASS, full regression2250 PASS (2153 existing +97 new).
- Actual Git v1.0 reference comparison:20 cases/560 paired outputs/0 mismatches.
- Agent E independent review PASS, focused290 PASS; no actionable findings.
- B2 capability authority added separately as explicitly permitted by B1 future
  authority wording and current B2 six-action scope; frozen B1 behavior unchanged.
- Only two approved existing files modified, two product files added. All other
  additions are B2 evidence. No shared integration source expansion needed.
- Postflight PASS; no source edits after review freeze. No B3/Agent C/Git action.
