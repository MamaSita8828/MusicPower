# MusicPower — MAGC-R0: исследовательский контракт

Дата: 2026-11-01, Asia/Bishkek. Статус документа: PROPOSED, для утверждения владельцем. Это результат R0, а не разрешение R1.

## Результат и границы

Исходные контракты проверены по текущим файлам и 665 focused-тестам. Предложены детерминированный алгоритм и воспроизводимый протокол сравнения. Эффективность MAGC не измерялась. Все числа нового алгоритма и критерии приемлемости ниже — проектные решения для пилота, не научно установленные нормы.

Работа READ-ONLY по репозиторию: разрешена запись только в этот каталог результатов. Нет реализации, установки зависимостей, Git mutations, изменения v1.0, запуска камеры/синтезатора, сбора участников или обучения. Gesture Pad, его polyphony/repeat/NoteScheduler и исправления v1.1 не входят в MAGC-R0/R1 по этому предложению.

## Проверяемый baseline

| Поле | Факт |
|---|---|
| Repository | `${MUSICPOWER_ROOT}`, origin `https://github.com/MamaSita8828/MusicPower.git` |
| Branch / HEAD | `main` / `b4a7685c6a7ef31e3d7fbb456249bf12645459df` |
| HEAD subject | `feat(v1.1): implement gesture pad, configurable mappings, and profile editor` |
| v1.0 tag target | `27e576db735df75f1ad7451704e0784cb7192562` |
| v1.1 tag target | `b4a7685c6a7ef31e3d7fbb456249bf12645459df` (тот же commit, что HEAD) |
| Tracked / index diff при начале | Оба пустые; 47 существующих untracked-файлов |
| Снимок | `evidence/source-before.json`: 251 tracked + nonignored untracked файлов, реальные SHA-256 байтов |
| File-map fingerprint | `f907c5bc22d12b856111ad28d5f803a9c6b12ce0ec6fcbe190a7d90e0474b698` |

Fingerprint: SHA-256 UTF-8 конкатенации отсортированных записей `relative_path + NUL + sha256 + LF`. Полные refs и worktrees сохранены в evidence. Игнорируемые `.venv`, caches, внешние модели и SoundFont в этот fingerprint не входят; byte-for-byte неизменность всего диска не заявляется. Remote не обновлялся, актуальность GitHub/main не утверждается.

`git diff v1.0 HEAD -- src/musicpower/gesture` пуст: исследуемое ядро распознавания/стабилизации сохранилось с v1.0. Текущий music/controller/session уже содержит v1.1; это нельзя называть целиком runtime v1.0.

Доступны handoff B1, B2, B3, C1 и `docs/agent-reports/musicpower-v1.1-final/RELEASE_CANDIDATE_v1.1.md`. Они исторические. Указанный в них worktree `${USER_HOME}\.codex\worktrees\musicpower-v1-1-b1\MusicPower` сейчас отсутствует и не зарегистрирован; локальной одноимённой ветки нет. Текущий HEAD содержит v1.1 исходники. Это не доказательство hardware acceptance B3.

Проверено пять frozen manifests: B1 23, B2 23, B3 18, C1 6, final 76 entries. Raw byte mismatches: 9/7/5/5/27 соответственно. Все перечисленные entry совпадают с текущими файлами либо побайтно, либо только после преобразования LF↔CRLF; содержательных несовпадений не найдено. Это **CONTENT_MATCH_AFTER_EOL_NORMALIZATION**, не RAW_MANIFEST_PASS. Текущие raw hashes зафиксированы отдельно. См. `evidence/*manifest-check.json`, `manifest-content-comparison.json`.

Итоговый исторический отчёт содержит неточные описания местоположения scheduler/channel pool относительно текущего source; техническая истина берётся из файлов. Ни исторические 2271/2292 PASS, ни новый focused PASS не означают полной приёмки B3 или GUI.

## Фактические source contracts

Ссылки далее относительно repository root; line-numbered копии ключевых файлов находятся в `evidence/`.

| Контракт | Проверенный источник | Следствие для MAGC |
|---|---|---|
| Labels | `src/musicpower/gesture/models.py:9`: OPEN_PALM, FIST, VICTORY, INDEX_UP, UNKNOWN | Vocabulary не расширяется |
| Recognizer | `gesture/recognizer.py:71`, функция `recognize_gesture`, а не класс GestureRecognizer | Pure geometric rule classifier; ML v0.3 не подмешивается |
| Geometry | `recognizer.py:23,45`; PIP/DIP четырёх пальцев, EXTENDED ≥2.60 rad, CURLED ≤2.20 rad; segment cutoff 1e-4 | Thumb не участвует; промежуточные/неподдержанные комбинации → UNKNOWN |
| Score | `recognizer.py:67,87`: минимум по четырём required finger scores, score = 0.5 + 0.5·clipped margin | Known обычно 0.5…1; UNKNOWN=0. Это не posterior, softmax, вероятность ошибки или MediaPipe confidence |
| Stabilizer defaults | `gesture/models.py:73`: activation=0.12 s, release=0.18 s, min_known_score=0.50 | B использует именно этот frozen core с defaults |
| Candidate | `gesture/stabilizer.py:39`: непрерывный effective label, новый кандидат обнуляет его начало | Возврат stable label отменяет pending change/release |
| Clock | `stabilizer.py:29,54`: конечные non-decreasing timestamps, inclusive deadline, positive elapsed для positive dwell | Equal timestamps разрешены, времени не добавляют, но могут заменить/отменить candidate; decreasing rejected до mutation |
| Sparse observations | `tests/test_gesture_stabilizer.py:163` | Два одинаковых наблюдения 0 и 10 s могут дать ENTER; baseline не требует промежуточных кадров |
| Events | `models.py:88`: ENTER UNKNOWN→known; CHANGE known→другой known; EXIT known→UNKNOWN | HOLD — отсутствие event, а не четвёртый enum |
| Observation DTO | `models.py:107`: фактически `GestureUpdate(timestamp_s, raw, stable_label, event)` | `GestureObservation` в src/tests не найден; proposed envelope ниже — новый экспериментальный контракт |
| Session dataflow | `music/session.py:169–191`: latest frame → tracker → role router → motion/features → recognizer → stabilizer → controller → commands | Play-hand selection и музыкальный renderer одинаковы для A–D |
| Missing hand | `session.py:181–188`: motion reset, `unknown_prediction`, реальный frame timestamp | Это наблюдение UNKNOWN, не отсутствие наблюдения |
| No new frame / replay | `session.py:172–175` | None/sequence≤last → return None; dwell, controller и audio не обновляются |
| Tracker clock | `vision/two_hand_tracker.py:50–68` | MediaPipe milliseconds продвигаются искусственно при округлении; gesture dwell использует исходные секунды, не эти ms |
| Default musical mapping | `config/models.py:337–347` | OPEN_PALM→PLAY_AIR, FIST→STOP_ALL, VICTORY→NEXT_INSTRUMENT, INDEX_UP→TOGGLE_PITCH_MODE |
| Mapping | `music/actions.py:98–178` | Actions по принятым events; event dedup, stable UNKNOWN закрывает gate; raw UNKNOWN не обходит стабилизатор |
| AIR controller | `music/controller.py:72–138` | Switch/mode change останавливает ноту; pitch changes внутри PLAY могут порождать NOTE_OFF/NOTE_ON независимо от gesture transitions |
| Held gesture | `actions.py:148–169`; controller tests | Нет повторного NEXT/TOGGLE/PLAY retrigger по одинаковому удержанию |
| Note Off | `controller.py:141–146,186–198`; `session.py:203–235` | NOTE_OFF перед новым NOTE_ON/PROGRAM_CHANGE; shutdown с ALL_NOTES_OFF, bend reset; stop идемпотентен |

Focused suite: `test_gesture_models`, `test_gesture_recognizer`, `test_gesture_stabilizer`, `test_gesture_pipeline`, `test_action_mapping`, `test_music_controller`, `test_music_session`, `test_music_runtime`: **665 passed in 7.69 s**, exit=0. Это тесты существующего baseline, не MAGC. Полная команда/env сохранены в `evidence/focused-tests-metadata.json`; stdout — `focused-tests.txt`.

## Найденная проблема и исследовательский пробел

Фиксированный dwell одинаков для PLAY, STOP и потенциально дорогих переключений. Качество геометрии выше 0.50 и история нестабильности не меняют время подтверждения. **Это характеристика baseline, ещё не доказанный недостаток для пользователя.**

Отдельный подтверждённый safety gap: отсутствие новых кадров не вызывает AIR release/Note Off. `service_pending()` обслуживает только контроллер, который предоставляет такой метод; AIR его не предоставляет. При замершей камере текущий AIR может удерживать ноту до явного stop. Причина известна: early return в session плюс отсутствие независимого AIR watchdog. Это не исправляется в R0 и не заимствуется из Pad scheduler.

Научный пробел локален: неизвестно, улучшит ли для этих четырёх жестов и AIR mapping сочетание action-aware bounded dwell, истории согласованности и geometry quality соотношение false musical actions/latency. Публикации уже описывают temporal processing, adaptive dwell и personalized selection; мировая новизна не установлена. Литературная карта: [MAGC-LITERATURE-MATRIX.md](MAGC-LITERATURE-MATRIX.md).

## Гипотезы и способы опровержения

H1 (primary): C уменьшает participant-level false musical actions/min относительно B при одинаковом входе, missed-action rate увеличивается не более чем на 5 процентных пунктов и p95 event latency не ухудшается более чем на 50 ms в каждой action family. Дополнительные абсолютные latency caps и safety gates заданы в протоколе. Числа 5 pp/50 ms — предлагаемые engineering margins.

H1 опровергнута в операционном смысле, если paired CI не поддерживает уменьшение ошибок, нарушен любой margin/cap или safety gate. Широкие CI дают **INCONCLUSIVE**, а не доказательство эквивалентности. MAGC не выигрывает за счёт молчания: пропущенные/поздние события и false stops считаются.

H2 (secondary): D относительно C уменьшает FMA/min на независимых сессиях того же участника без нарушения тех же miss/latency/safety gates. Улучшение только latency при неизменных ошибках остаётся exploratory, не H2 success. Персонализация может не помочь или ухудшить результат; это публикуемый отрицательный результат.

## Рассмотренные подходы

1. **Bounded adaptive dwell, рекомендован для проверки:** небольшой state machine поверх unchanged predictions; прозрачные параметры, causal replay, ablations; не требует вероятностей. Ограничение: heuristics и скачки threshold могут не дать выигрыша.
2. Bayesian/sequential decision с expected cost: принципиально привлекателен, но потребует calibrated multiclass probabilities и модели temporal dependence. Текущий top-label geometry score для likelihood ratio непригоден. В R0 не выбран.
3. HMM/learned temporal recognizer: может моделировать переходы, но меняет больше факторов, требует корпуса и раздельного обучения; сложнее приписать эффект MAGC confirmation. За пределами этого эксперимента.

Ни один вариант не утверждён пользователем. Рекомендуемый вариант формально задан в [MAGC-ALGORITHM-SPEC.md](MAGC-ALGORITHM-SPEC.md).

## Контракты независимости и готовности

Эксперимент использует отдельный replay adapter и AIR-only fixtures, не правит production `GestureStabilizer`, profile schema, GUI или public DTO. Граница A–D — только confirmation policy. Safety shell общий, его вмешательства логируются отдельно; baseline-native дополнительно измеряется в silent replay, но не смешивается с primary B.

Перед R1 требуется утверждение этого контракта, алгоритма, safety shell и экспериментальных margins владельцем. R1 сможет создать отдельный isolated worktree от exact approved SHA, не использовать исчезнувшую ветку из handoff и не менять v1.0. При дрейфе baseline потребуется targeted reconciliation, не автоматический перенос старого PASS.

READY_FOR_MAGC_R1 = YES, как пакет для утверждения и планирования. IMPLEMENTATION_AUTHORIZED = NO. R0 не доказывает operational readiness, музыкальную пригодность или safety на железе.

## Карта проверок R0

| Check | Evidence / статус |
|---|---|
| Source contracts verified | Current source + focused 665 PASS |
| Algorithm formally specified | State, equations, clocks, limits, transitions и acceptance cases в spec; ещё не исполнены |
| Falsifiable hypothesis | H1/H2 + decision gates протокола |
| Baselines comparable | Frozen observation stream, fixed AIR mapping, common safety shell |
| No data leakage | Grouped development/calibration/test boundaries специфицированы; данных R0 нет |
| Safety preserved | Existing ordering/guards сохранены; новое safety требование описано, не реализовано |
| Literature traceable | Primary URLs/DOI, уровни доступа и ограничения в matrix |
| Source mutations | Финальная сверка в `evidence/source-integrity-check.json` |

Непроверено: MAGC correctness/runtime overhead, реальные false actions, CI, физическая action-to-sound latency, приемлемость границ пользователями, воспроизводимость B3 на hardware, исчерпывающий novelty search.
