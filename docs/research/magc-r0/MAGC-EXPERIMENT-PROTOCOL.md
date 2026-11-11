# MAGC — протокол эксперимента R0

Версия `MAGC-R0-PROTOCOL-1`, 2026-11-01. Проект preregistration, ещё не утверждён. Данных, участников и результатов MAGC в R0 нет. Все размеры выборки, margins и budgets ниже — предложения, а не значения из литературы.

## 1. Вопрос и исходы

Primary question: уменьшает ли C false musical actions/min относительно frozen B при ограниченном росте missed actions и gesture-event latency? Primary inference делается по одинаковому recorded observation stream в AIR_INSTRUMENT. D vs C — заранее объявленный secondary test персональной dwell calibration. A показывает цену отсутствия temporal confirmation. Новизна и превосходство над всеми существующими методами не проверяются этим сравнением.

Основной результат — participant-level paired разница `FMA_rate_C−FMA_rate_B`; отрицательное значение лучше. Участник — единица статистического вывода, не кадр и не искусственная replay-копия. B — текущий `GestureStabilizer` .12/.18/.50 с unchanged source внутри одинаковой safety-оболочки; B_native без неё — отдельный silent diagnostic.

## 2. Freeze до сбора test

После утверждения R0, до первого test recording, зарегистрировать:

1. Exact source SHA, raw file hashes, MAGC policy version/config, replay ingress/clock semantics, AIR mapping, audio/SoundFont/model hashes и environment lock snapshot. Никаких обновлений зависимостей в процессе эксперимента.
2. Утверждённые endpoints, matching windows, primary contrast, gates, analysis code version, sample size, exclusions, ablations, seeds, outcome tables. R1 должен обеспечить dry-run checks на synthetic/dev data, не использовать test для debug/tuning.
3. Group manifest с participant/session/block/episode и назначением development, calibration-A, calibration-B, test-1, test-2. Hash manifest и audit trail любых последующих исправлений.
4. Решение о clock synchronization и способе physical measurement. Если физическая задержка недоступна, заранее ограничить выводы software/event timing.

Изменение алгоритма после просмотра test outcome создаёт новую версию и новый независимый test cohort. Старые результаты остаются exploratory; нельзя «починить» hyperparameters и повторно назвать те же test данные confirmatory.

## 3. Два этапа и выборка

**Development pilot:** 8 отдельных участников, не включаемых в confirmatory cohort. Проверить выполнимость записи, разметку, safety и диапазон частоты ошибок. При необходимости изменить proposed coefficients/margins, зафиксировав rationale до confirmatory data. Пилот не доказывает H1.

**Основной cohort:** фиксированное предложение N=24 завершивших участника, минимум 12 с регулярной музыкальной практикой и 12 без неё, разнообразие размеров рук/лево- и праворукости по доступности. Это feasibility design, не power-certified sample. До регистрации окончательного N выполнить simulation-based power/precision analysis по participant dispersion pilot: повторно сэмплировать целые participant/session, моделировать paired FMA/min и prevalence misses; задать practically meaningful target 20% относительного снижения FMA и 80% power как предложение. Если N=24 не даёт достаточной мощности, увеличить **заранее**, либо честно назвать исследование exploratory. В R0 расчёта power нет.

Нельзя увеличивать N по наблюдаемому p-value/эффекту основного cohort. Набор замены возможен только по заранее заданной утрате данных/withdrawal до раскрытия condition outcomes. Все enrolled participants, attrition и причины публикуются; partial data сохраняются в sensitivity analysis. Выводы ограничены изученной популяцией и сенсором.

## 4. Независимые сессии и предотвращение leakage

У каждого target participant:

- Visit C: одинаковое practice для всех, затем две calibration-A recording blocks и отдельный calibration-B block после перерыва/переустановки руки. Минимум 10 пригодных intended episodes на action family в A; предпочтительно 20. B имеет минимум 10/family. Если недостаточно, соответствующий personal offset=0, без исключения участника из D.
- Visit T1: test recording не раньше чем через 24 часа после calibration visit.
- Visit T2: вторая независимая test session не раньше чем через 24 часа после T1, с повторной установкой камеры и записью условий освещения/дистанции. Не адаптировать D по T1 перед T2.

C population config выбирается только на development participants; target calibration никогда не меняет C. D выбирает offsets на calibration-A данного target, проверяет один раз на calibration-B и замораживается. Правила grid/shrinkage/fallback заданы в algorithm spec. Fallback participants остаются в анализе D. Остальные варианты получают такое же время знакомства и не используют calibration labels для своих решений.

Разделение по целым recordings/visits, а не random frames или overlapping windows. Ни соседние кадры одного жеста, ни augmented/dropout копии, ни один recording under another filename не пересекают границы split. Hash источника и parent-recording ID выявляют дубликаты. Test labels доступны только annotators/scorer после freeze; policies их никогда не читают. Отсутствующие/плохие test эпизоды не переносятся в calibration.

Персональная D предназначена для **возвращающегося участника с отдельной calibration**, а не для zero-shot unseen-person generalization. Для C это participant-disjoint перенос с development cohort. Эти два claims нельзя смешивать.

## 5. Оборудование и непрерывная запись

Зафиксировать camera model, configured/measured FPS, разрешение, OS, Python/packages, CPU/GPU, lighting, distance, hand roles, hand_mode, recognizer config. Nominal task target — 30 FPS; фактические arrival/source intervals всегда записываются. Не исключать silently low-FPS participants; стратифицировать и показать нарушения latency gates. Начальные instrument и pitch mode сбрасывать перед каждым recording одинаково.

В primary tasks ладонь удерживается около фиксированной высоты, expression фиксирована, hand mode ONE_HAND. Это изолирует PLAY/STOP/INSTRUMENT/MODE confirmations от continuous pitch/expression. Secondary continuous-control block выполняется с тем же confirmer и отдельно анализируется; не приписывать MAGC улучшение pitch mapping.

Сохранять continuous timestamped landmarks/features/predictions + доступные raw video при информированном согласии. Для проверки формы предпочтительно video без output overlay; без видео объективная разметка gesture onset ограничена. Face/background minimization, pseudonymous IDs, локальный доступ и срок удаления согласовать при сборе. Отказ от видео не превращает запись в latency ground truth: анализировать доступный объём отдельно.

Минимальный observation log:

`participant_id, session_id, block_id, stream_id, sequence, t_capture_proxy, r_available, t_recognizer_start/end, label, score, fingers, play_present, routed_hand_id, source_gap, frame_age, validity_reason, model/config/hash`.

Записывать отсутствие новых frames отдельными clock/tick events и explicit frame-sequence repeats, не вставлять fake UNKNOWN. Camera timestamp в текущем коде ставится после `capture.read()`, это **proxy**, не hardware exposure time; его нельзя называть моментом физического жеста.

После обработки каждого variant дописывать policy audit, event, controller action, commands ordered, safety interventions, command dispatch attempt/success/failure times и epoch. В R1 нужен новый recorder/replay harness: текущая static sample evaluation имеет 4×5 confusion matrix, не непрерывные sequence events. Имеющиеся benchmark CSV и статистические скрипты не принимаются как MAGC dataset/results.

## 6. Задания

Каждая test session содержит одинаковый заранее зафиксированный типовой набор; порядок блоков randomized по participant seed.

1. **Intended transitions:** все 12 направленных переходов между четырьмя known gestures, по 3 повторения =36; плюс UNKNOWN/rest→каждый known и каждый known→UNKNOWN, по 3=24. Всего 60 transition opportunities/session. Hold intended pose 1.5–3 s по заранее sampled schedule; primary onset trials не короче 1 s. Между отдельными trials reset state предписан, внутри directed-transition trial state сохраняется.
2. **Long holds:** 8 эпизодов по 10 s, по 2 на label; проверить повторные переключения/атаки. Форма и palm height сохраняются, но естественная дрожь остаётся.
3. **Rest and everyday motion:** 3 min no-command activity: опустить/вернуть руку, переходные формы, поправить позу, неподдержанные hand shapes. Все false actions в этом времени считаются. Intent label REST может иметь recognizable pose; это отдельная проверка намерения, которое геометрия не обязана угадывать.
4. **Occlusion/loss:** 12 испытаний: 4 transient occlusions 50/100 ms, 4 sustained 300/600 ms, 4 camera-flow stalls 250/1000 ms; поровну silence и active PLAY, по заранее заданному schedule. Для controlled faults применять одинаковое deterministic edit одного stream всем variants, не отдельную случайную порчу каждому. Original и fault derivative имеют общий parent ID; это repeated measure, не новые участники. Безопасное recovery/late packet проверяется отдельно.
5. **Fast commands secondary:** held poses 100/200/400 ms, по 2 каждого label каждой длительности =24 opportunities; не удалять misses. Отдельно от primary sustainable commands: bounded dwell может оказаться непригоден для такого темпа.
6. **Continuous AIR secondary:** 2 min заданных вертикальных траекторий при PLAY и сменах mode, отдельные annotations expected pitch/gesture; primary FMA estimate изолированных команд с этим не объединяется.

Cue означает задание, не истинный onset. Ошибка выполнения участником остаётся в intention-level результате и отдельно отмечается pose-quality stratification. Никто не размечает ground truth по output MAGC или recognizer.

## 7. Разметка и ground truth

Два независимых annotator, ослеплённых к A–D outputs и hypothesis direction, размечают все onset/offset и intended action episodes по cue log и video/landmarks. При споре третий adjudicator разрешает до запуска primary scoring; raw disagreements остаются. Разметка отдельно:

- `intent_episode`: что участник должен был/подтвердил намерение сделать; PLAY/STOP/NEXT/TOGGLE/NONE и active-note intent interval.
- `pose_label`: observed four known, UNKNOWN/unsupported, NO_HAND; transition interval и полностью сформированная поза.
- `onset_lower/onset_upper`, `offset`, occlusion type, expected safety release, unusable interval reason.

Gesture-event latency origin — первая аннотированная полностью сформированная intended pose, а не первое правильное предсказание. Cue-to-event — отдельная human+system task response. Для ambiguous onset main estimate использует midpoint interval; sensitivity uses both endpoints. Если half-width>50 ms, эпизод исключается только из onset timing, остаётся в action-error analysis. Отчёт: inter-rater label agreement, медиана/p95 onset difference, доля adjudication и исключённого времени. Если synchronization error>10 ms, physical latency inference останавливается до исправления; software replay analysis может оставаться.

При instructed occlusion while holding note pose NO_HAND не обязательно означает желание STOP. Safety-induced Note Off в таком trial классифицируется как interruption и считается в музыкальных false stops, а safety success фиксируется отдельно. В sustained loss tasks явно помечаются expected release и recovery intervals. Нельзя выдать forced safety stop за одновременно выполненное музыкальное намерение.

## 8. Одинаковые входы и порядок условий

**Primary open-loop replay:** один непрерывный stream каждого recording прогоняется A–D независимо, с fresh state и одинаковыми bootstrap, config, hand routing, tick/arrival schedule и synthetic faults. Predictions вычисляются один раз frozen recognizer и кешируются с hashes. Policy не получает состояние другого variant. Audio output silent; исходное движение не зависит от конкретной policy feedback. Разница собственной musical state допустима и является последствием policy, это не разные входные данные.

Execution order A–D для wall-clock CPU timing — balanced Latin square/Williams order, seed записан; warm-up на отдельном dev segment, затем 5 replay repeats на participant/session, никогда не считать repeats независимыми samples для эффективности. Simulated event latency не зависит от скорости ускоренного replay. Проверить deterministic outputs across repeats; CPU p50/p95 брать по реальным monotonic/perf_counter intervals каждого измерения.

**Silent executor contract:** после safety arbiter каждый допустимый command batch принимает общий детерминированный virtual executor: атомарно проверяет тип/значения/channel/epoch, применяет ordered commands к per-variant virtual note/instrument/mode ledger и логирует `VIRTUAL_ACCEPTED` в replay arrival time r. Backend/audio API не вызывается, dispatch delay в primary logical model=0; это одинаковая явно объявленная модель для A–D. Invalid batch → `VIRTUAL_REJECTED`, ledger неизменен, trial error; не молчаливый пропуск. Corrupt/partial dispatch проверяется отдельными fault fixtures, не встраивается выборочно в primary streams. Подсчёт primary FMA использует только после-arbiter VIRTUAL_ACCEPTED эффекты; suppressed planned commands записываются отдельно, не объявляются прозвучавшими. Renderer execution miss означает intended PLAY event без virtual NOTE_ON при валидной присутствующей Play-hand либо отказ virtual executor. В live аналогичные поля имеют `HARDWARE_DISPATCHED/FAILED/INDETERMINATE`; эти результаты не объединяются с primary virtual FMA. Virtual acceptance не доказывает звук, audio reliability или физическую Note Off safety.

**Secondary live crossover** допускается только после safety acceptance R1: порядок условий ABCD/BDAC/CADB/DCBA, назначение поровну в cohort; одинаковые scripts, practice, перерыв ≥2 min, session reset. Одинаковое physical движение здесь недостижимо — это отдельный closed-loop usability study, не paired-input proof H1. Не объединять replay FMA и live crossover FMA в одну primary estimate. Оценки perceived responsiveness/workload нужны для определения приемлемости, не заменяются software p95.

## 9. Event/action matching и метрики

До test зафиксировать scorer. Для каждого annotated intent transition задать eligibility interval `[t_onset, min(t_onset+.500 s, next_intent_onset))`. Для STOP включить actual active-note release expectation; STOP в уже тихом состоянии оценивается по semantic STOP event, не требует выдуманного NOTE_OFF. Grace window .500 s едина для всех, не расширяется под медленный variant; absolute acceptance caps ниже строже.

Matching causal и one-to-one: в порядке reference onsets найти earliest ещё не использованный output соответствующей semantic action в его interval, с правильным instrument/mode destination при switch и правильным epoch. Ранние actions не матчить задним числом. По одному correct match на opportunity; все лишние repeats — FP. Неверное действие → FP, unmatched intended target → FN (оба счёта допустимы, замена стоит две ошибки). Late output после interval → FP + target FN; отдельно late category. После wrong switch state может разойтись: subsequent NEXT считается correct только если достигнут intended destination, иначе state-contamination error. Показывать также command-identity-only secondary view, не скрывать cascade.

Reference action stream из annotations и фиксированного mapping; oracle controller с GT labels и теми же routed-hands trajectory/renderer может проверять Note On/Off ordering, но не заменяет human intent label. Первичное semantic action событие на уровне mapper; итоговое звучание/commands сверяются отдельно. `PLAY_AIR` без реального NOTE_ON при присутствующей валидной руке отмечается execution miss, даже если gesture event matched.

| Показатель | Определение / denominator |
|---|---|
| False musical actions (FMA) | Unintended NOTE_ON/STOP (обрыв active intended note)/instrument or pitch-mode changes, успешно принятые executor. В primary это virtual effects, потенциальные musical errors; в live — dispatch-нутые эффекты, ещё не acoustic proof. FP attacks, false stops, switches отдельно. В fixed-height task одна семантическая action транзакция считается один раз: switch с обязательным NOTE_OFF не считается двойной FMA; составляющие MIDI commands сохраняются. STOP в silence без unintended effect — semantic FP diagnostic, но не FMA |
| FMA rate | FMA / минуту заранее заданного полного valid task time, включая rest, holds и fault intervals; одинаковый denominator A–D. Не делить только на время, когда variant «играл». Также FP /100 intended opportunities |
| Missed actions | Unmatched intended semantic actions / N_intended; плюс executed-action misses и PLAY note-on misses. Zero-output policy получает FN для всех intended actions |
| Gesture-event latency | Matched GestureEvent decision time минус annotated pose onset; logical observation latency и arrival latency отдельно. Ранний event — FP, а не отрицательная «хорошая» latency |
| Note Off safety | По note/channel ledger: доля opportunities с successful executor acceptance до declared deadline; deadline overruns, max lateness, stuck/unresolved notes, late NOTE_ON after stop, NOTE_OFF-before-new-NOTE_ON ordering. Primary replay даёт только logical safety; реальный scheduling/dispatch/audio проверяется отдельно. Нота, не запущенная вариантом, не считается успешно выключенной; denominator его active-note opportunities плюс общие synthetic active-note fixtures |
| Unintended switching | Wrong/repeated PROGRAM_CHANGE или pitch-mode transitions / min и /100 intended switches, доля long-hold episodes с extra switch |
| Macro-F1 raw | По четырём known labels + UNKNOWN на uniform 10 ms scoring grid, с time-weighted hold из реальных observations; NO_HAND относится UNKNOWN. Missing sensor time отдельно flagged. Классификатор один, raw Macro-F1 должен совпасть A–D |
| Macro-F1 confirmed | Тот же GT/grid для stable label каждого variant; не сдвигать временные ряды для «компенсации задержки». Transition intervals отдельная sensitivity; intent REST и recognizable pose не смешивать с pose GT |
| Action-event Macro-F1 | По PLAY/STOP/INSTRUMENT/MODE из TP/FP/FN matching; показывать support и per-class precision/recall. Undefined class без GT и output — NA, не идеальный F1; planned cohort имеет все четыре |
| p50/p95 timing | По action family и participant: event latency, recognition CPU, confirmation CPU, mapper/controller CPU, dispatch queue delay. Не одна общая цифра на все процессы |
| Availability / safety side effects | Unusable time, fallback-D count, safety intervention count/reason, interrupted intended sustains, recovered attacks |

В непрерывном pitch block каждое NOTE_ON от смены scale degree нельзя автоматически назвать false gesture action: reference trajectory должна разрешать ожидаемые pitch changes. Этот block secondary и исключён из primary FMA. Safety commands, которые не создали unintended interruption, не добавляются к FMA; но safety success никогда не вычитается из FP.

Latency selection bias: p50/p95 matched-only всегда публикуются вместе с miss rate и coverage-at-80/120/180/300/500 ms. Дополнительно для всех intended opportunities считать capped response cost `min(response_latency,.500)`, assigning .500 to unmatched/wrong-only opportunities; это decision cost, не измеренная latency пропущенного события. Если matches<20 в participant/family, p95 пометить unstable/NA, без молчаливого pooling; отсутствие достаточных данных не проходит confirmatory latency gate.

## 10. Software против physical action-to-sound

Событийное observation время: `L_obs=t_event−t_pose_onset`. Учитывает sampling и dwell, но не весь runtime. `L_available=r_event−t_pose_onset` включает camera/recognizer availability и scheduling. Confirmation CPU `perf_end−perf_start` не включает dwell, это compute overhead.

Для software action-to-dispatch: timestamp successful command call минус annotated onset в синхронизированной clock domain; breakdown capture proxy→recognizer→confirmation→mapper/controller→queue/dispatch. Сумма p95 компонентов **не равна** p95 общей задержки, измерять total напрямую. `t_capture_proxy` сам не exposure onset.

Physical `L_sound=t_audio_onset−t_physical_pose_onset` требует синхронизированного external capture: общий DAQ/высокоскоростное video с sync marker плюс audio loopback/микрофон; фиксировать sample rate, distance/acoustic travel, threshold и SoundFont attack. Порог audio onset задаётся заранее относительно noise floor (например +20 dB, sustained ≥5 ms) и проверяется вручную слепо на subset. Калибровать video/audio clock offset и drift до/после session. Audio API call/success не является acoustic onset. SoundFont release time отделяется от NOTE_OFF dispatch; при физическом safety тесте сравнивать release tail с эталонным непосредственным NOTE_OFF того же патча.

Без такого стенда PHYSICAL_LATENCY=UNMEASURED. Нельзя сравнить proposed dwell 60–300 ms с 10 ms audio-hardware guideline как будто это один показатель. Даже успешный software experiment не доказывает пригодность для ритмически точной атаки. Низкая/стабильная action-to-sound latency значима для musical interfaces, но предел зависит от действия и контекста: [McPherson, Jack & Moro 2016](https://www.nime.org/proceedings/2016/nime2016_paper0005.pdf).

## 11. Decision gates и статистика

Предлагаемый H1 success требует **одновременно**:

1. Верхняя граница paired two-sided 95% **percentile cluster-bootstrap CI** для participant-mean `virtual FMA/min_C−B` <0; при почти нулевом B эффект не установлен. Относительное снижение с CI показывать secondary, denominator zero → NA.
2. Верхняя граница one-sided 95% **percentile cluster-bootstrap CI** для participant-mean overall miss-rate difference C−B ≤+.05. Latency gate: для каждой action family оценить `q95(F_C,a)−q95(F_B,a)`, где F — arrival-based latency distribution matched events, каждому participant присвоен одинаковый суммарный вес. Верхняя one-sided 95% percentile cluster-bootstrap граница каждой разницы ≤+.050 s. Это **difference of quantiles of participant-equal mixtures**, не mean индивидуальных p95 и не observation-clock latency. Индивидуальные p95 и observation latency публикуются descriptively, без подмены gate estimand.
3. У C observed p95 arrival-based gesture-event latency по participant-equal mixture не выше STOP .150 s, PLAY .250 s, INSTRUMENT/MODE .400 s; в каждой family минимум достаточного support. Дополнительно показывать сколько участников превышают cap; общий p95 не скрывает их. Это trial acceptance budgets, не доказанная комфортность.
4. Ни одного missed/overdue Note Off, late NOTE_ON after terminal stop, unresolved note или нарушенного ordering в deterministic safety fixtures. В recorded fault opportunities все deviations показываются; любой safety violation блокирует live readiness и общий claim success до новой версии/независимой проверки.

H1 failure: явное нарушение gates. **INCONCLUSIVE:** CI включает и улучшение, и отсутствие эффекта либо недостаточен timing support. Ни в одном случае не маркировать MAGC improved. H2 заменяет в этих же формулах C→D, B→C: требуется именно снижение virtual FMA/min и прохождение всех miss/latency/safety gates, а не latency-only выигрыш. D не обязан победить для проверки H1.

Основной CI: **percentile**, не BCa/basic; cluster bootstrap 10,000 resamples, seed 20261101, resampling целых participant с обеими test sessions и всеми A–D, одинаковыми индексами у conditions. Two-sided 95% bounds — empirical quantiles .025/.975 bootstrap estimates; one-sided 95% upper — quantile .95; во всех quantile операциях inverse empirical CDF `inf{x:F(x)≥q}` без interpolation. В каждом participant сначала суммировать count/time по T1/T2 для rate, затем cohort mean с равным весом людей. Для latency mixture каждому participant/family дать суммарный вес 1 независимо от match count; bootstrap duplicate participant получает кратный вес. Gate требует ≥20 correct matches/family/participant в объединённых T1+T2 у обоих сравниваемых conditions; missing support не устраняется удалением участника: latency gate INCONCLUSIVE, p95 available subset — secondary. Bootstrap не ресэмплирует отдельные frames как независимые. Per-participant/session raw outcomes публиковать рядом. Calibration screening D использует отдельное правило ≥10 matches и point estimates из algorithm spec §8, не эти confirmatory CI/support gates.

**Единственная primary decision rule — четыре CI/absolute/safety gates выше; дополнительный p-value для успеха не требуется.** H1 superiority + все noninferiority/absolute gates — intersection-union criterion, каждое условие должно выполниться. Confirmatory H2 тестируется только если H1 прошла, в fixed sequence H1→H2 на тех же уровнях; иначе D−C описывается exploratory. Остальные pairwise, B_dev и ablations exploratory с effect sizes/CI, без claims об adjusted significance. Это ограничивает confirmatory family двумя заранее упорядоченными гипотезами.

Sign-flip test по participant differences (100,000 draws, seed 20261102) допускается только как **sensitivity diagnostic** с явно указанным предположением symmetric/exchangeable paired differences under null. Детерминированный replay не содержит randomized treatment assignment, поэтому называть его design-based randomization test нельзя. Если symmetry неправдоподобна при skew/zero-heavy counts, diagnostic не интерпретировать. Его p-value ни заменяет, ни дополняет обязательные gates. При небольшом N percentile bootstrap имеет ограниченную точность; это отражается в ограничениях, не исправляется выбором более выгодного CI после test.

Sensitivity: paired negative-binomial mixed model counts с log exposure offset, participant random intercept, fixed condition/session и music-experience stratum, если модель сходится. Если нет, показать failure, оставить primary bootstrap. Никакой подмены primary analysis из-за более красивого p-value. Для safety zero observed failures сообщать count и bound: exact binomial upper 95% `1−.05^(1/n)` только для действительно независимых trial opportunities; при correlated trials использовать participant clustering и отметить ограничение. Zero failures не доказывает нулевой риск.

## 12. Ablation и контроль объяснения эффекта

Все ablations на тех же test streams после freeze, safety одинаков, никаких test tuning:

| Variant | Изменение относительно C | Что проверяет |
|---|---|---|
| C-flat | b=.12, α=β=γ=δ=0, bounds .12/.12 для всех known; остальные n/gap правила C | Вклад action-specific dwell; не называть этим исходный B |
| C-no-S | α=0 | История agreement сверх contiguous run |
| C-no-Q | β=0 | Geometry score сверх cutoff .50 |
| C-no-context | γ=0 | Дополнительная цена switch при звучании |
| C-no-gap | Отключить GAP_RESET history/candidate reset; общая safety сохраняется | Вклад запрета переносить dwell через неизвестный промежуток |
| C-two-points | n≥2 вместо ≥3 | Вклад sampling/observation-count guard |
| D-zero | δ=0 | Должен совпасть с C; sanity для personalization |
| Fixed grid | Frozen B при known dwell .08/.12/.16/.20/.30; release .18, cutoff .50 | Не объясняется ли эффект просто выбором иного fixed dwell |

Fixed-grid Pareto (FMA, miss, latency) строится целиком, нельзя выбирать best test fixed point и называть его заранее выбранным baseline. Дополнительно выбрать один best fixed dwell **только по development pilot**, freeze и сравнить как secondary baseline B_dev. Если C не даёт выигрыша относительно development-tuned fixed dwell, формулировка ограничивается «лучше B .12 в этом тесте», а не «адаптация лучше фиксированного подхода». Контролировать суммарную latency trade-off, не только число FP.

## 13. Fault acceptance до live

R1 должен дать silent deterministic tests: active note + no frames, held equal timestamps, delayed old epoch, decreasing/NaN timestamp, sequence duplicates, gaps around .100, UNKNOWN boundaries .180, watchdog .200, HAND_LOSS .180, simultaneous deadline/frame, stale r−t>.200, repeated terminal stop, failed/partial dispatch. Synthetic expected outputs не являются эмпирическими результатами эффективности.

Отдельный fixture принудительно создаёт одинаковую активную AIR ноту во всех A–D, затем воспроизводит faults: обеспечивает safety denominator, даже если policy в natural recordings не активировала ноту. Число этих fixtures и recorded active-note opportunities публикуется раздельно. Никакой hardware/live stage до проверки таймеров и command-order invariants.

## 14. Ограничения и итоговый отчёт будущего эксперимента

Сохранить preregistration, source/data/split manifests, consent-compatible data dictionary, annotator agreement/adjudication, all hyperparameters, personal offsets/fallback, per-participant/session outcomes, aggregate effects/CI, safety ledger, timing histograms и attrition. Публиковать отрицательные/неопределённые результаты и все preregistered ablations. Не заполнять таблицы выдуманными измерениями.

Основные угрозы: малая выборка, correlated temporal errors, annotation uncertainty, low FPS, intentional/recognizable pose mismatch, rare false switches, ceiling baseline, sessions/domain drift, D overfit, selection bias matched-only latency, software/audio clock mismatch и лабораторная экологичность. Четыре статических жеста, один camera/model/AIR mapping не обосновывают общий музыкальный интеллект или международную новизну. Perceptual приемлемость dwell требует live feedback study и согласования пользователем.
