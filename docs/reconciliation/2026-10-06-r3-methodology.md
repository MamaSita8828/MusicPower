# MusicPower согласование экспериментальной методологии

Дата анализа: 6 октября 2026 года. План сбора: 7 октября 2026 года, Asia/Bishkek. Роль: Agent R3, анализ источников без изменения продукта. Эксперимент, обучение на реальных данных и измерение качества не проводились.

Минимальный протокол готов для отдельной реализации v0.3: один действительный участник, S01 и S02, 300 целевых образцов. Если участник — разработчик, результат называется **pilot / developer validation**. Это описательная проверка переноса между сессиями того же человека. Вывод о новых пользователях, популяции или превосходстве ML заранее не задаётся.

## Authority и существенное расхождение

| Объект | Проверено 6 октября |
|---|---|
| Основной checkout | `C:\Users\isari\Cursor\MusicPower`, branch `main` |
| Ожидаемый и фактический HEAD/main | `d5a269fbb0b0b329072cb988a8e245a84a19efd9` |
| Реализация эксперимента v0.3 | `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-i` |
| Branch / HEAD v0.3 | `agent-i/gesture-ml-v0.3-integration` / `fc7545fd18968dd8b3a18f6c6e63562c44fb6803` |
| main | Содержит дизайн v0.3, но не `gesture_ml`, collector, training и comparison |
| Связь веток | v0.3 HEAD не является предком текущего main; интеграция не выполнялась |
| Tracked / staged / unmerged | В обоих checkout нет tracked-изменений, staged и unmerged |
| Untracked | Существующие 11 файлов на main и 4 review-файла v0.3 сохранены |
| Частные JSON-записи | В `data/gesture_ml` обоих проверенных checkout: 0 |

**ACTUAL V0.3 CONTRACT = PASS для проверенной отдельной ветки.** Это не PASS внедрения v0.3 на main и не acceptance реального collector. Последний отчёт ветки явно оставляет hardware UI retest, real collection, real training и S02 metrics открытыми. При дрейфе SHA, исходников или окружения завтра остановиться и выполнить focused reconciliation. Git-интеграция не нужна для исполнения приведённых команд в существующем worktree; разрешение на неё не запрашивается и не подразумевается.

Протокол использует общий проверенный interpreter main, но command-local `PYTHONPATH` принудительно выбирает исходники worktree v0.3. Обычный запуск команды из main без этого выбора не воспроизводит эксперимент.

## Прочитанные источники

1. `C:\Users\isari\Cursor\MusicPower\docs\Методология_эксперимента_шаблон.docx`, SHA256 `1e9a39a9e0af31b42b00f79818d1b60aeef85793aa16dc8ee952265d5235c78b`.
2. `C:\Users\isari\Downloads\Telegram Desktop\НИР_Примова_Муктарканова_КоадаптивныеМузСистемы_final.docx`, SHA256 `32ab2632d7e5eb63e853352a4bcaa8844449bdb038b881aa40186a96e540216e`.
3. `C:\Users\isari\Cursor\MusicPower\docs\Коадаптивная_музыкальная_система_описание.docx`, SHA256 `e4545ffd2c0f500a2d7843c9edcffea0a78e614eb17aa3e78fffc58c80ce67bd`.
4. `docs/2026-10-06-musicpower-reconciliation-design.md` на main: authority hierarchy, sections 5.1, 6.3, 9, R3.
5. Дизайн/implementation v0.3, русский guide, отчёт CR004 integration и исходники отдельного worktree.

DOCX прочитаны как OOXML-текст; layout/redline/figure audit не заявляется. `evidence/doc1-extracted.txt`, `doc2-extracted.txt`, `doc3-extracted.txt` сохраняют номера `Pxxxx` всех исходных параграфов, включая ячейки таблиц. Номера не являются номерами страниц. Документы не редактировались. Числа из обзора литературы не проверялись по первоисточникам и не перенесены в новые результаты.

## Фактический ML contract

| Контракт | Реализация и source locator в worktree v0.3 |
|---|---|
| Вход | `HandFeatures`; `gesture_ml/features.py:11` |
| Вектор | float32, 82 конечных значения: 63 normalized landmarks row-major + 10 angles + 9 distances; без wrist position/velocity/acceleration |
| Метки обучения | OPEN_PALM, FIST, VICTORY, INDEX_UP; `gesture_ml/models.py:21` |
| UNKNOWN | Не пятый обучаемый класс; максимум `predict_proba` ниже порога → UNKNOWN. Равенство порогу сохраняет known label; `training.py:65`, `recognizer.py:16` |
| Модель | StandardScaler → sklearn MLPClassifier, `(64,32)`, relu, adam, seed 42, max_iter 500; `training.py:149` |
| Fit | Только 80% известных S01; scaler и classifier fit на одном train subset; `training.py:136` |
| Validation | Оставшиеся 20% известных S01 плюс **все** UNKNOWN S01; `training.py:158` |
| Порог | 0.40–0.90 с шагом 0.05, максимум five-label validation Macro-F1, при точном равенстве — меньший порог; `training.py:88` |
| После выбора порога | Артефакт содержит эту уже обученную модель; повторного fit на всех S01 нет |
| Final | Только S02; `comparison.py:47`, `comparison.py:114` |
| Baseline | Frozen geometric Rules; source `gesture/recognizer.py` одинаков на main и v0.3 |
| Сопоставимость | Оба метода получают один и тот же сохранённый объект HandFeatures; `comparison.py:101` |
| Что сравнивается | Статическая классификация принятых capture samples; без временного stabilizer, камеры и аудио в final comparison |
| Метрики CLI | Accuracy, Macro-F1 по 5 labels, UNKNOWN accuracy, две 5×5 matrices; `compare_gesture_recognizers.py:41` |
| Метрики API | Дополнительно total/correct и per-class support/correct/accuracy. `per_class_accuracy` означает recall данного true class; это не precision |
| Score | Не гарантированно калиброванная вероятность; нельзя интерпретировать как вероятность ошибки пользователя |

Все source locators выше относительны к `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-i\src\musicpower`. Константы, plan, parsers, версии и module origins подтверждены live read-only probe, а не только старым отчётом.

## H1–H7 и старые эксперименты

| ID | Старая гипотеза | Primary disposition | Замена или причина |
|---|---|---|---|
| H1 | Accuracy/Macro-F1 ≥92.4%, CNN/BiLSTM/fusion | REWRITE | M1–M3: локальный MLP и Rules; прогноз 92.4% не является критерием или результатом |
| H2 | Сквозная gesture→sound p95 <50 ms | REWRITE | Отдельный план R4: различать software latency и physical end-to-end; завтра v0.3 её не измеряет |
| H3 | >90% при 50–2000 lx | DEFER | Нет люксметрического lighting study; обычное освещение для capture не доказывает H3 |
| H4 | ≥95% после 50 сессий персонализации | DEFER | DEFER_FUTURE: персонализация/EWC/replay не реализованы |
| H5 | Forgetting ≤2 pp и rollback <0.90 | DEFER | DEFER_FUTURE: нет online update, holdout-forgetting experiment и rollback |
| H6 | Feedback сокращает ошибки ≥25%, SUS/NASA-TLX | DEFER | Нет контролируемого пользовательского исследования и сравниваемых режимов |
| H7 | ≥30 FPS, CPU≤35%, RAM≤700 MB, без деградации при background learning | REWRITE | M4/R4: измерить фактический runtime отдельно; background-learning часть исключить из текущего эксперимента |

Всего 7: KEEP 0; REWRITE 3; DEFER 4; REMOVE_FROM_CURRENT_EXPERIMENT 0. Это **primary классификация гипотез**. Удаляемые процедуры не считаются восьмой гипотезой: MobileNet/BiLSTM/fusion из Э1, обязательные пять seeds, EWC ablations/50 sessions/rollback из Э4, profile size и before/during/after background retraining из Э6 исключаются из исполняемой текущей методики. Принципы воспроизводимости, сохранения сырых данных, протоколирования отклонений и разделения development/test — KEEP.

Формулировка для новой методологии: «Персонализация, EWC, replay buffer, онлайн-дообучение и контроль забывания не реализованы и не оценивались в текущем прототипе. Они рассматриваются как направления дальнейшей работы». Отсутствие измерения не кодируется числом 0 или отрицательным результатом.

## Новые вопросы и таблица 1

Ниже операционные вопросы эксперимента. Числовой acceptance threshold не принят. Статус после корректного измерения — RESULT_MEASURED, независимо от того, какой метод получил большее значение. Статус MEASURED не означает автоматически «гипотеза подтверждена».

| ID | Проверяемый вопрос | Данные | Основные outputs |
|---|---|---|---|
| M1 | Как MLP распознаёт четыре известных жеста в другой сессии? | Known true labels S02 | Accuracy known subset; Macro-F1 четырёх known labels; reject-as-UNKNOWN считается ошибкой |
| M2 | Насколько часто MLP отвергает заданные неподдерживаемые позы? | UNKNOWN S02 | UNKNOWN accuracy = UNKNOWN recall/rejection rate; support и false accepts |
| M3 | Как различаются Rules и ML на одинаковом final set? | Все S02, 5 labels | Accuracy, five-label Macro-F1, две 5×5 matrices; signed ML−Rules delta описательно |
| M4 | Каковы runtime performance и latency текущей музыкальной системы? | Отдельный accepted-main runtime | OPTIONAL/NOT_MEASURED; FPS/CPU/RAM/startup/software latency по отдельному R4 протоколу |

Ни одна строка не требует, чтобы ML превосходил Rules. Можно получить низкое качество UNKNOWN или более высокий Rules score и честно завершить измерение. Новое инженерное требование качества принимается отдельно **до** просмотра результатов; здесь оно не предлагается ради PASS.

## Минимальный набор и таблица данных

Collector имеет фиксированный CLI plan, уменьшить count/block через флаг нельзя. Минимум уменьшает число участников, сохраняя одну полную пару сессий. Участники P02/P03 в design — план, а не доказательство их существования или согласия. Dataset discovery и training допускают subset предусмотренных IDs.

| Tier | Действительные участники | Сессии / блоки | Целевой total | S01 known / UNKNOWN | Train known | Validation known + UNKNOWN | Final S02 |
|---|---|---|---:|---:|---:|---:|---:|
| MINIMUM | P01 | 2 / 46 | 300 | 120 / 30 | 96 | 24 + 30 = 54 | 150 |
| RECOMMENDED | P01,P02 | 4 / 92 | 600 | 240 / 60 | 192 | 48 + 60 = 108 | 300 |
| FULL original local plan | P01,P02,P03 | 6 / 138 | 900 | 360 / 90 | 288 | 72 + 90 = 162 | 450 |

За блок: known 6; UNKNOWN 10. За known class/session: 5×6=30. За UNKNOWN/session: 3×10=30. За session: 4×30+30=150. За participant: 2×150=300. За запись: JSON+NPZ+JPG; 150 записей означают 450 файлов образцов, не 150 файлов.

Ни один tier не является популяционным исследованием. RECOMMENDED добавляет второго действительно согласившегося человека и небольшое разнообразие; FULL восстанавливает исходный локальный план, но не доказывает unseen-user generalization. Заявленные guide 20–30 минут на сессию — резерв времени, не измеренная длительность: минимум 40–60 минут collection плюс перерывы/verification/training; recommended 80–120; full 120–180. Неполные сессии не пополнять повторным запуском с тем же ID: collector append-only, счётчики сбрасываются. При невозможности закончить — сохранить честный INCOMPLETE_PILOT, без assumed counts.

## Split и угрозы валидности

1. S01 known делятся stratified **по sample**, 80/20 seed 42. Только train известные fit scaler/MLP. All S01 UNKNOWN и known validation выбирают rejection threshold. Validation metrics оптимистичны для chosen threshold и не являются final results.
2. S02 не используется для fitting, architecture/seed/threshold selection, выбора удачного участника, новых UNKNOWN prompts или retuning. Сначала freeze модели и S01 manifest; затем S02 collect/QC по заранее фиксированным правилам без просмотра predictions; затем один final comparison.
3. Никогда не копировать кадры/NPZ S01 в S02 и не переименовывать session_id ради split. Новая camera session и новые наблюдения обязательны. UUID и session checks предотвращают часть ошибок формата, но не гарантируют честное происхождение вручную подменённых записей.
4. **Participant holdout не реализован:** одни и те же Pxx присутствуют в обеих сессиях. Это заранее выбранная within-participant проверка, а не independent-subject split. Не писать «participant leakage полностью предотвращена» или «качество на новых людях».
5. **Group holdout внутри S01 не реализован:** близкие позы одного блока могут попасть в train и validation. Spacing 0.8 s снижает соседство кадров, но не делает 6 повторов независимыми. S02 session boundary является основным final holdout.
6. Fixed order, один стенд, small N, same-session dependence, operator labels и selection по стабильности ограничивают вывод. Accuracy относится к **принятым видимым стабильным образцам**, не ко всем кадрам и не к успешности всей камеры. No-hand collector отвергает, это не UNKNOWN test sample.
7. UNKNOWN охватывает три заранее заданных типа, которые также присутствуют в S01 threshold validation. Это перенос этих unsupported types между сессиями, не доказательство rejection произвольного unseen/OOD жеста.
8. Не вычислять sample-level t/Wilcoxon/bootstrap CI как если бы сотни capture samples означали сотни независимых людей. Для N=1–3 использовать описательные pooled counts и, при N>1, participant counts; статистическое превосходство и population CI в минимальный протокол не входят.

## Software stack replacement

| Компонент | v0.3: pin / live version | Назначение |
|---|---|---|
| Python | >=3.11,<3.12 / 3.11.16 | CLI и обработка |
| MediaPipe | 0.10.35 / 0.10.35 | Hand Landmarker, full frame |
| NumPy | unpinned / 2.4.6 | Features и NPZ |
| OpenCV provider | opencv-contrib-python>=4,<5 / 4.14.0.94, cv2 4.14.0 | Camera/OpenCV collector |
| scikit-learn | 1.9.1 / 1.9.1 | Scaler/MLP/split/metrics |
| joblib | 1.6.0 / 1.6.0 | Trusted local model artifact |
| Pillow | >=11,<13 / 12.3.0 | Russian collector text |
| Windows font | Segoe UI resolved live | Cyrillic participant instructions |
| MediaPipe asset | 7,819,105 bytes; SHA256 `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1` | External `.task`, main path passed explicitly |

Это стек эксперимента в ветке v0.3. Main musical GUI использует pyFluidSynth/PySide6, но они не участвуют в offline MLP evaluation. PyTorch, ONNX Runtime, pretty_midi, PyQt6, SQLite profile не являются стеком этого эксперимента. Полную actual-main таблицу архитектуры оставить R1; версии native audio не выдавать за проверенные этим заданием.

## Replacement experiment plan

| Шаг | Процедура | Заменяет |
|---|---|---|
| 1 | Read-only SHA/source/environment/model preflight, реальное согласие | Старый стенд без обязательной CPU/GPU пары |
| 2 | Одна полная S01 на каждого planned real participant | Э1 development data вместо HaGRID/BiLSTM |
| 3 | QC без recognizer labels, counts/integrity/S01 manifest | Общие требования reproducibility |
| 4 | Один fixed training, сохранить stdout/stderr/artifact/hash/summary | Э1, без multiple seeds/post-test selection |
| 5 | Freeze design/participants/poses/model; отдельная новая S02 | Честный final holdout |
| 6 | Blinded-to-predictions S02 QC, сохранить manifest/exclusions | Угрозы разметки и file integrity |
| 7 | Rules-vs-ML CLI на тех же S02, сохранить stdout и integer matrices | M1–M3 |
| 8 | Заполнить результаты реально измеренными числами и ограничениями | Старые результаты/выводы |
| Отдельно | R4 performance/latency; lighting/UX/continual learning deferred | Э2–Э6 не запускать завтра автоматически |

Пошаговые команды, все 23 блока, verification и отказ от unsafe resume: [tomorrow-v03-protocol.md](tomorrow-v03-protocol.md).

## Replacement results tables

Таблица 6: `method | actual participants | S02 support | Accuracy_5 | Macro-F1_5 | UNKNOWN support | UNKNOWN accuracy | artifact/log reference`. Две строки Rules и ML. Все numeric results сейчас NOT_MEASURED.

Таблица 6a: `method | known S02 support | known-subset Accuracy | known-subset Macro-F1_4 | known→UNKNOWN count`. M1 ML обязательна; Rules полезна для сопоставления.

Матрицы: отдельные Rules и ML, rows=true, columns=predicted, порядок OPEN_PALM,FIST,VICTORY,INDEX_UP,UNKNOWN; raw integer counts. Отдельная таблица `class | support | correct | recall | precision | F1` по каждому методу. Precision/recall/F1 выводятся из matrices, CLI непосредственно печатает только основные metrics/matrices. Защититься от zero support: обозначить отсутствие данных, не утверждать 0% measured accuracy на отсутствующем классе.

UNKNOWN accuracy = C[UNKNOWN,UNKNOWN] / сумма строки UNKNOWN. Это rejection recall, не precision UNKNOWN. Добавить known false rejection count C[known,UNKNOWN] и false accept count сумма C[UNKNOWN,known].

M1 известная accuracy = сумма четырёх known диагоналей / сумма первых четырёх **полных** строк 5×5. Для Macro-F1_4 на known-only subset: TP=Cii, FN=сумма всей строки i−TP (включая predicted UNKNOWN), FP=сумма столбца i только по known rows−TP, F1=2TP/(2TP+FP+FN), zero_division=0, затем среднее по 4 labels. Не просто удалять UNKNOWN column: иначе отказы ошибочно исчезнут.

Five-label Macro-F1 — среднее F1 по всем пяти labels, zero_division=0; scale всех accuracy/F1 в JSON 0..1, проценты в тексте получают умножением на 100. Сохранить matrices для точного пересчёта: CLI отображает scores с четырьмя десятичными знаками.

Таблицы 7 и 13: отдельные runtime results с точной measurement boundary/units, статус NOT_MEASURED до R4. Таблицы 8–12 и 14: DEFER_FUTURE или NOT_EVALUATED, без пустых ячеек, напоминающих пропущенные результаты проведённого опыта. Процедуры EWC/rollback удаляются из исполняемого плана.

Таблица 15: `M ID | dataset boundary | measured metrics | evidence | RESULT_MEASURED/NOT_MEASURED/INVALID_PROTOCOL/DEFERRED | limitation`. Старые H1–H7 dispositions сохраняются отдельной mapping table. Не считать число «подтверждённых из 7», когда четыре не оценивались.

Таблица 16: не воспроизводить старые неподтверждённые accuracy/latency аналогов и «после 50 сессий». Литературное сравнение требует отдельной проверки первоисточников и сопоставимости; завтра достаточно Rules baseline на тех же данных.

## Replacement project versus prototype table 17

| Показатель | Старый проект | Реальный объект/статус | Disposition |
|---|---|---|---|
| Gesture recognizer | MobileNetV3 + BiLSTM + fusion | Main Rules; отдельный эксперимент v0.3 Scaler+MLP 82→64→32→4 | KEEP_ACTUAL_UPDATE_DOCS |
| Gesture classes | 18 static / 8 dynamic, расширение 50/25 | 4 known; UNKNOWN output/rejection; dynamic classifier отсутствует | Update / DEFER_FUTURE |
| Accuracy | 92.4% | NOT_MEASURED; final S02 protocol | MEASURE_VALIDATE |
| Personalized accuracy | ≥95% после 50 сессий | Не реализовано/не оценивалось | DEFER_FUTURE |
| Forgetting/rollback | ≤2 pp / 0.90 | Не реализовано/не оценивалось | DEFER_FUTURE |
| Latency | <48/<50 ms | R3 не измерял software или physical path | MEASURE_VALIDATE отдельно R4 |
| Lighting | >90%, 50–2000 lx | Не оценивалось | DEFER_FUTURE |
| Feedback UX | −25%, SUS/NASA-TLX | Не оценивалось | DEFER_FUTURE |
| FPS/CPU/RAM | ≥30/≤35%/≤700 MB | Не измерялось этим заданием | MEASURE_VALIDATE отдельно R4 |

## Participant honesty и сохранение данных

Согласие получить **до запуска**. Collector автоматически записывает `consent_confirmed=True`; это техническое поле, не процедура получения согласия. Полный JPG может содержать лицо и комнату. Хранить только локально, без публичного архива/репозитория; pseudonymous Pxx не делает изображение анонимным. В заметках указать действительное N, developer/non-developer, используемую руку, условия, дату, отклонения, место хранения и согласованный с участником срок хранения. Не придумывать возраст, опыт, освещённость в lx или измеренное расстояние, которых не собирали.

Точный срок хранения не задан свежим authority. В протоколе предложено хранить частные кадры до 6 ноября 2026 года: согласовать срок с участником до съёмки и записать реальное решение. Это рекомендация, а не автоматическое удаление. MINIMUM developer validation требует того же осознанного решения о хранении собственной записи. Никакого молчаливого claim о 3 или 12 участниках.

## Verification и disposition открытых gates

- READ-ONLY live probes: source origins, parser help, exact constants/plan 23/150, Windows Cyrillic font, package versions, external model path/hash. Камера не открывалась.
- Fresh SHA/main и v0.3 worktree inventory; tracked/untracked/data/model/SoundFont byte manifests, index hash, refs/status/staged/unmerged сохранены в `evidence/preflight.json`. Postflight сравнивает их без восстановления/cleanup.
- Ранее сообщённые 1707 tests — историческая deterministic evidence; в R3 полный suite не повторялся. Current contract PASS опирается на source read/live pure probes, не на новый hardware acceptance.
- Methodology outputs проверены: три JSON читаются; counts/dispositions согласованы; четыре Python-вставки AST parse PASS; десять PowerShell-блоков native parser PASS. Schema проверена структурно (local refs/required keys), без внешнего metaschema validator. `evidence/deliverable-verification.json` сохраняет результат. Навык verification-before-completion применяется к этим deliverables.
- Postflight PASS: 123 файла основного checkout и 95 файлов v0.3, все три исходных DOCX, HEAD/branches, refs, Git index, status/staged/unmerged идентичны preflight. `evidence/postflight.json` и `evidence/preflight.json` дают побайтовую проверку; `git diff --check` PASS в обоих checkout.
- Hardware collector retest: PENDING; первый запуск S01 начать в IDLE без ENTER, убедиться в камере/русских подсказках/правильном Pxx/Sxx, затем начать реальную запись. При ошибке focused collector finding, без объявления product defect из-за одного инструмента.
- Actual real training / final S02: NOT_RUN / NOT_MEASURED. Main ML availability: ветка отдельно; явная operational boundary протокола.
- Participant-independent claims, lighting, SUS/NASA-TLX, EWC/replay/forgetting: не оценивались.

RESULT: DONE. DECISION: READY_FOR_V03_PILOT_IN_VERIFIED_EXISTING_WORKTREE; NO_DOCX_EDIT; NO_GIT_INTEGRATION. Code/source mutations 0; existing document mutations 0; Git mutations 0; fabricated results NO. Новые пять deliverables и supporting evidence созданы вне репозитория.
