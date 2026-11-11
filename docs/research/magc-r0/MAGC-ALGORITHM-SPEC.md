# MAGC — формальная экспериментальная спецификация R0

Версия `MAGC-R0-PROPOSAL-1`. Не implementation. Все новые параметры — заранее фиксируемые предложения для пилота. Авторитет исходных контрактов: [research contract](MAGC-RESEARCH-CONTRACT.md); сравнение и scoring: [protocol](MAGC-EXPERIMENT-PROTOCOL.md).

## 1. Место в pipeline и формальные входы

`fixed recognizer → A/B/C/D confirmer → unchanged AIR action mapper/controller → common safety arbiter → silent log / audio executor`.

Общий input envelope `O_i=(stream_id, sequence_i, t_i, r_i, prediction_i, hands_i)`:

- `prediction=(label, score, fingers)` — существующий `GesturePrediction`, без дополнительных классов и logits.
- `t_i` — camera observation timestamp_s; `r_i` — monotonic arrival/processing-availability time. В live это одна monotonic clock domain; replay воспроизводит оба относительно общего origin, не выдаёт время выполнения ускоренного replay за arrival.
- `sequence` строго возрастает после общего ingress; `stream_id` отличает перезапуски. Пропуски sequence допустимы. Повторные/старые sequence отбрасываются для всех variants, не продвигают часы evidence или watchdog.
- `hands` — одинаковый validated `RoutedHands`; quality MediaPipe handedness не считается gesture probability. Отсутствие Play-hand даёт `UNKNOWN` на новом реальном кадре.
- Отсутствие нового кадра — **нет O_i**. Есть отдельный `tick(r)` safety arbiter. Tick не создаёт UNKNOWN и не подтверждает жест.
- Контекст `z=(is_playing, active_note, instrument, pitch_mode)` предоставляется собственным renderer каждого variant **до** текущего решения; fixed mapping M одинаков у всех. Никакой ground truth, будущий кадр, cue или test label в online input не попадает.

Validation: label из enum, finite score [0,1], finite t/r, non-decreasing t/r, coherent stream origin; при нарушении fail closed через общий safety path с записью ошибки. Ticks и observations с одним arrival time допустимы, порядок — tick/deadline перед observation. Исходный core B сам допускает любые конечные начала t; stricter live timestamp/age guards относятся только к явно объявленной общей оболочке.

Equal t у разных новых sequence передаётся всем policies. Для C/D оно может сменить/отменить pending candidate, но не добавляет duration или distinct-time count. Heartbeat watchdog обновляется только кадром с `t_i > last_progress_t` (первый кадр тоже устанавливает heartbeat). Поэтому зависшие timestamps не создают вечной свежести.

## 2. Выходы и состояние C/D

Выход на O_i: существующий `GestureUpdate(t_i, raw=prediction_i, stable_label=s, event=e_or_None)` плюс отдельная audit record. `event.timestamp_s=t_i`, не backdated deadline. ENTER/CHANGE/EXIT полностью сохраняют исходное значение. UNKNOWN никогда не маппится в новую музыкальную action. HOLD → `event=None`.

Audit: `policy_version, stream_id, sequence, t, r, s_before, s_after, candidate, candidate_start, distinct_times, S, Q, tau_s, action_family, context_penalty, personal_offset, decision_reason, safety_epoch`. Audit не меняет production DTO.

Состояние:

- `s∈G∪{UNKNOWN}`, первоначально UNKNOWN;
- pending `c`, `t_start`, `n` различных timestamp этого непрерывного candidate run; run quality integral и duration;
- time-window history H: intervals с effective label; последние W=0.200 s, не кадры фиксированного количества;
- last t, last sequence, stream/epoch; release start для UNKNOWN реализуется тем же candidate state;
- D: frozen personal offsets; C: все offsets=0.

Reset очищает history, candidate, часы и ставит s=UNKNOWN без обычного gesture event. Reset во время звучания никогда не вызывается без предварительного Note Off через safety/controller. Смена profile, stream, **session mode AIR/PAD** или `MANUAL_SESSION_STOP` требует нового safe epoch; carried-over state запрещён. PAD не реализуется этим экспериментом, попытка его выбрать завершает AIR trial. Обычные gesture actions `STOP_ALL` (FIST), `TOGGLE_PITCH_MODE` (INDEX_UP), instrument switch и normal UNKNOWN EXIT **не reset-ят confirmer/epoch**, не являются terminal stop и сохраняют held-label dedup. Поэтому FIST→OPEN_PALM возобновляет игру обычным новым event, а удержание INDEX_UP не переключает mode повторно.

## 3. Effective label и quality

`g_i = label_i`, если label known и `score_i ≥ 0.50`; иначе UNKNOWN. Для no-hand принудительно UNKNOWN. Это тот же ingress score cutoff, что у B; порог 0.50 не персонализируется.

`q_i = clip(2·score_i − 1, 0, 1)` для known, иначе 0. Это **безразмерный geometry margin**, не likelihood и не оценка P(correct). Персональная калибровка D ниже калибрует dwell, а не вероятность.

Распознаватель возвращает один label: margin между top-1/top-2, entropy posterior и вероятностное суммирование здесь недоступны. Резкая геометрическая неоднозначность уже превращается в UNKNOWN.

## 4. Временная устойчивость

При новом timestamp `t_i>t_(i−1)` interval `[t_(i−1),t_i)` получает effective label **предыдущего** наблюдения (causal zero-order hold). Хранится только часть после `max(epoch_start,t_i−W)`. В конце stream неизвестное будущее не дополняется фиктивными наблюдениями.

Если `t_i−t_(i−1)>GAP_RESET=0.100 s`, весь неизвестный интервал не считается evidence: очистить H и pending; начать новый epoch history в t_i, сохранив confirmed s. Common safety deadline обслуживается **перед** обработкой вернувшегося кадра; если он истёк, применяется safety reset с s=UNKNOWN. Равенство 0.100 допустимо. Gap reset — дополнительное свойство C/D; B остаётся frozen, разница проверяется ablation.

Для current known candidate c:

`S_c(t) = duration{u∈[max(epoch_start,t−W),t): H(u)=c} / duration(window)`.

Если denominator=0, `S=0`. UNKNOWN и прочие known входят в denominator как несогласие. Это доля **наблюдаемой истории**, а не вероятность и не доля правильных жестов. Interval label меняется только с текущего t, ранее накопленные intervals не переписываются при equal timestamp.

`Q_c = Σ Δt_j · min(q_(j−1),q_j) / (t−t_start)` по последовательным strictly-increasing timestamps текущего непрерывного c-run. Первая точка: Q=q_i, но duration=0. Equal t не добавляет вес и не меняет уже накопленный integral. Если effective label меняется, quality integral и run start обнуляются. При equal-time замене меняется только правый endpoint для следующего interval.

Условия подтверждения known: current effective g=c≠s; непрерывный run, `n≥3` различных timestamps, `t>t_start`, `T=t−t_start ≥ τ_a(S,Q,z)`. Между точками интерполяция будущих labels не применяется. Другой g, включая UNKNOWN, прерывает run. Это консервативное ограничение выбранной версии, а не HMM/majority vote.

## 5. Music-aware threshold

Семейство определяется action `M(c)`, **не названием жеста**. В primary эксперименте mapping фиксирован default AIR. Любые custom mapping tests остаются отдельными fixtures.

`τ_a = clip(b_a + δ_(p,a) + α_a(1−S) + β_a(1−Q) + γ_a·I[z.is_playing and a∈{INSTRUMENT,MODE}], L_a,U_a)`.

Единица всех b/δ/α/β/γ/L/U — секунды; S,Q dimensionless. Пока кандидат не подтвердился, τ пересчитывается causal на каждом O_i и может уменьшиться; это не выдаёт событие задним числом. Повышение τ не отменяет уже отправленное событие.

| a | Default binding | b | α | β | γ | L…U |
|---|---|---:|---:|---:|---:|---:|
| PLAY | OPEN_PALM / PLAY_AIR | .080 | .040 | .060 | 0 | .060… .180 |
| STOP | FIST / STOP_ALL | .040 | .020 | .020 | 0 | .030… .080 |
| INSTRUMENT | VICTORY / NEXT_INSTRUMENT, SET_INSTRUMENT fixtures | .160 | .050 | .060 | .030 | .120… .300 |
| MODE | INDEX_UP / TOGGLE_PITCH_MODE | .160 | .050 | .060 | .030 | .120… .300 |
| NONE | Unbound / NONE fixtures | .120 | .040 | .040 | 0 | .080… .220 |

γ отражает дополнительное последствие ложного переключения во время звучания: остановка + изменение persistent state. Высокий FP cost switch, короткий STOP и конечный upper bound — инженерная асимметрия. Формула не минимизирует Bayes risk и не претендует на статистическую оптимальность. STOP тоже может быть ошибочным обрывом ноты, он учитывается в false musical actions.

Длительности L/U относятся к decision evidence, **не к физическому звуку**. Гарантия conditional: если run не прерывается, n≥3 и межкадровый интервал ≤100 ms, подтверждение произойдёт не позднее первой точки с `T≥U`. Следовательно верхняя граница от первой candidate observation ≤`max(U,2·Δ_max)+Δ_max` (консервативная оценка), не безусловно U. При частых UNKNOWN, score<.50 или исчезновении кадров событие может не возникнуть; это missed/rejected, а не бесконечно «подтверждаемая» команда. В nominal 30 Hz режиме минимальные 3 точки сами занимают около 67 ms, поэтому STOP .030 не обещает 30 ms фактической задержки.

## 6. Переходы и удержание

| Условие | State / event |
|---|---|
| g=s | Очистить pending, сохранить s, event=None |
| g≠s и g≠c | c=g, start=t, n=1, T=0; без event |
| g=c≠s, known, conditions не выполнены | Обновить run/history, без event |
| known c подтверждён, s=UNKNOWN | s=c, ENTER(previous=UNKNOWN,current=c), pending cleared |
| known c подтверждён, s known | s=c, CHANGE(previous=old,current=c), pending cleared |
| UNKNOWN непрерывно ≥.180 s при s known | s=UNKNOWN, EXIT(previous=old,current=UNKNOWN), pending cleared |
| s=UNKNOWN и g=UNKNOWN | Ничего не активируется |

Для UNKNOWN нет q-адаптации, personalization и n≥3 requirement: как в B требуется первая UNKNOWN точка и последующая strictly-later точка на/после inclusive .180 deadline. Возврат s отменяет exit. Смена на другой known начинает его run заново; время UNKNOWN не засчитывается known и наоборот. Реальный tick safety работает независимо, см. §7.

После подтверждения c удержание того же g не повторяет ENTER/CHANGE. После смены на другой подтверждённый label повторный жест может снова дать CHANGE — это новый эпизод. Автоматического repeat, catch-up events и программного превращения удержания в повторный NEXT/TOGGLE нет. Event replay отбрасывается mapper; общий arbiter также хранит stream/epoch/event identity. Контроллер может менять pitch при движении руки: это не повтор gesture action и не подавляется MAGC.

При переключении renderer сначала отправляет NOTE_OFF активной ноты, bend reset, затем PROGRAM_CHANGE/смену pitch mode. Новый PLAY возможен только через новое подтверждённое событие, а не возврат geometry на следующем кадре без event.

## 7. Общая оболочка безопасности A–D (новое требование)

Это экспериментальный safety arbiter, **не существующая возможность AIR и не Pad NoteScheduler**. Его применение одинаково ко всем A–D обязательно для live; primary replay воспроизводит тот же arbiter. Native B без оболочки проверяется только silent как отдельный diagnostic.

1. `tick(r)` независим от камеры, целевой период 10 ms; при одновременности дедлайна и кадра сначала deadline. Clock/scheduler events записываются в общий replay stream.
2. Если с последнего кадра с новым sequence и строго продвинувшимся t прошло ≥.200 s, `SENSOR_TIMEOUT`. Если приходят новые no-Play-hand/invalid-landmarks frames непрерывно ≥.180 s по arrival clock, `HAND_LOSS_TIMEOUT`; валидная Play-hand отменяет именно hand-loss timer. Невалидные labels/score/timestamps — fail-closed runtime error. Дубликаты, старые/слишком старые frames (`r−t>.200 s` после синхронизации origins) не продлевают heartbeat и не могут инициировать NOTE_ON/PROGRAM_CHANGE.
3. Timeout/`MANUAL_SESSION_STOP`/runtime error → немедленно revoke gate, подавить текущий и ожидающий NOTE_ON, выдать NOTE_OFF активного note/channel, ALL_NOTES_OFF и bend center в прежнем порядке, очистить confirmer+mapper musical gate, перейти в новый epoch с s=UNKNOWN. Normal timeout сохраняет выбранные instrument/mode и reset-ит active note/smoothers; для terminal error/`MANUAL_SESSION_STOP` дальнейшие команды запрещены до явного нового старта. Gesture `STOP_ALL` идёт только по обычному controller action path §6: закрывает playing gate/ноту без terminal stop и без confirmer reset.
4. После **nonterminal timeout** возобновление разрешено только на последующих fresh observations с заново подтверждённым ENTER. Первый кадр, пришедший в момент сработавшего timeout, можно лишь сделать первой точкой нового run; он не наследует dwell. Для RAW ENTER может быть немедленным, для B/C/D нужны их условия. Задержанные events старого epoch никогда не открывают gate.
5. Arbiter учитывает note/channel ledger только после успешного executor acceptance. В primary silent replay это явно **virtual** acceptance/ledger по общему контракту протокола §8, без вызовов audio backend; в live это successful dispatch, ещё не доказательство физического звука. Если live dispatch не удался/частичен, записать indeterminate audio state, попытаться all-notes-off/закрытие backend, остановить trial; не объявлять ноту выключенной только по обновлённому Python state. Audio backend block/hardware failure и остановка OS не покрываются математической гарантией.

Это дополнительная общая защита, не преимущество C/D. Считать отдельно: native core decisions, safety interventions, итоговые executed actions. Фраза «B v1.0» в primary означает frozen confirmer **внутри общей оболочки**; это не byte-identical historical end-to-end runtime.

Целевые safety command-dispatch limits: no-frame ≤.200+.010+.020=.230 s от последнего heartbeat arrival; sustained observed no-hand ≤.180+.010+.020=.210 s от первого missing arrival. .020 — предлагаемый dispatch/scheduling budget; любое превышение фиксируется failure. UNKNOWN при наличии руки может дать обычный EXIT на очередном frame; wall-clock bound тут не обещается. Долгая acoustic release envelope SoundFont не равна stuck MIDI note; физическое звучание проверяется отдельно.

## 8. Варианты и персональная калибровка

**A RAW:** тот же prediction stream и cutoff .50; effective label становится stable немедленно, emits ENTER/CHANGE/EXIT только на изменениях. Каждый кадр не превращается в новый musical event. Это ровно отсутствие temporal stabilization; mapping, renderer, safety/dedup те же.

**B:** текущий неизменённый `GestureStabilizer(GestureStabilizerConfig(.12,.18,.50))`. Нет backport gap reset, adaptive threshold, n≥3 или personal offset. Equal timestamp semantics остаются исходными. Core hashes сверяются перед экспериментом.

**C:** §1–7, δ=0, population parameters frozen до target participants.

**D:** C плюс frozen `δ_(p,a)` для PLAY/STOP/INSTRUMENT/MODE. Geometry recognizer, cutoff, UNKNOWN .180, gap/safety timers и latency caps не обучаются. Для NONE offset=0. Для каждого участника calibration A/B выполняется до любых test sessions; все варианты имеют одинаковое practice time.

Кандидаты offsets — Cartesian grid `d_a∈{−.020,0,+.020} s`, всего 81 комбинация; фактически применяемый `δ_a=ρ_a d_a`, `ρ_a=n_a/(n_a+20)`, где n_a — число пригодных размеченных **эпизодов**, а не кадров данной action family в calibration A. При n_a<10 offset=0. Смена label binding не меняет семейство действия.

Выбор: на calibration A (две целые recording blocks) replay всех 81 наборов; минимизировать `J=Σ_a(w_FP,a·FP_a+w_FN,a·FN_a)/N_intended + 0.1·mean(min(latency,.500))/.500`. Недетектированные intended actions получают FN и latency=.500 в J; latency здесь arrival-based, только для корректных matched actions, остальные .500. Предлагаемые веса FP: PLAY=2, STOP=2, INSTRUMENT=4, MODE=4; FN: PLAY=2, STOP=4, INSTRUMENT=1, MODE=1. Все суммы по одному участнику; N_intended>0. Это utility для **выбора**, не primary outcome и не expected risk из probability.

Calibration screening, **не confirmatory inference**: использовать point estimates по одному participant, empirical arrival-latency p95 (inverse empirical CDF) и минимум 10 correct matches/family и у C, и у candidate-D на каждом calibration split. Для family без такого support offset принудительно 0 до поиска/проверки; если это обнаружено на B, все offsets сбрасываются в 0 без повторного поиска. Не применять bootstrap CI или правило ≥20 test matches на calibration. Наборы с logical safety violation, p95 выше absolute caps STOP .150 / PLAY .250 / switches .400 s, >.050 s p95 increase/family или >5 pp overall miss increase относительно C на calibration A исключаются. Если ни один не подходит — δ=0. Tie-break: меньшая L1 norm offsets, затем порядок PLAY, STOP, INSTRUMENT, MODE с preference 0, +.020, −.020. Затем один раз проверить выбранный набор на независимом calibration B по этим же **calibration point-estimate** правилам: если не проходит или J_D>J_C, fallback δ=0 без повторного поиска. Низкий support при offset=0 — документированный fallback, не calibration PASS. Причина fallback и n_a сохраняются. Нет online learning, оптимизации на test и выбора по лучшей test session. D с fallback остаётся в D intention-to-evaluate analysis, не удаляется как «не персонализированный».

## 9. Acceptance scenarios для будущего R1

Это требуемые проверки, **не выполненные MAGC tests**:

- .50 включительно known; below .50 effective UNKNOWN; score=1 не отменяет минимальный run/dwell.
- Три OPEN наблюдения с t=0,.040,.080, score=1 и началом history в 0 → S=Q=1, τ=.080, ENTER в .080; hold .120 → no event.
- FIST от UNKNOWN при t=0,.020,.040, score=1 → ENTER STOP в .040. На 30 Hz три точки позже — документировать sampling cost.
- Тот же switch score=1, непрерывный run: τ=.160 в silence, .190 при playing; на сетке .040 первая допустимая точка .160/.200. NOTE_OFF предшествует switch.
- Interleaved VICTORY/INDEX_UP/UNKNOWN reset candidate; никаких borrowed .12 seconds.
- Новые sequences с equal t не повышают T/n; могут сменить candidate; old sequence не меняет ничего.
- Gap .100 допустим; >.100 сбрасывает pending/history C/D; returning frame после safety deadline не подтверждает старый candidate.
- UNKNOWN release ровно .180 inclusive; transient UNKNOWN отменяется при возврате stable; no-frame tick не генерирует EXIT от имени core.
- No-hand и camera stall: deadline работает без новых O_i; shutdown/late events не допускают NOTE_ON; duplicate timeout не повторяет switch.
- HOLD VICTORY/INDEX_UP 10 s → ровно одно переключение на эпизод; safety reset+fresh ENTER отдельно отмечается новым epoch.
- Partial audio-dispatch failure → error/cleanup, не ложный safety PASS.
- D использует только calibration, fallback идентичен C при δ=0; одинаковые O_i + ticks + config → одинаковые outputs побайтно.
- U не превращается в forced acceptance: при недостатке evidence остаётся miss/unknown; lower error за счёт отказа выявляется miss/latency gates.

## 10. Ограничения

Алгоритм не исправляет неверный устойчивый known label, не калибрует распознаватель, не различает намерение по одному score, не обещает перкуссионную точность. Пороговые коэффициенты и quality correlations могут оказаться бесполезными; concurrent continuous pitch/expression вне primary эффекта. Срок подтверждения отсчитывается от наблюдаемой формы, не от неизвестного момента субъективного намерения. Производительность, race-free safety integration и perceptual acceptability ещё требуют проверки в R1 и последующих этапах после утверждения.
