# MAGC R1 — isolated virtual replay

Это экспериментальный AIR-only прототип `MAGC-R0-PROPOSAL-1` от exact commit
`b4a7685c6a7ef31e3d7fbb456249bf12645459df`. Production не импортирует этот каталог.
Все результаты synthetic/software-only. Нет participant data, камеры, аудио
backend, установки зависимостей, test tuning или live integration.

## Пересчёт

Из корня экспериментального worktree, PowerShell:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = "$PWD\src;$PWD"
$pythonMagc = '${MUSICPOWER_ROOT}\.venv\Scripts\python.exe'
& $pythonMagc -B -m experiments.magc.replay experiments/magc/fixtures/nominal.json --output docs/agent-reports/magc-r1/replay/nominal
& $pythonMagc -B -m experiments.magc.replay experiments/magc/fixtures/faults.json --output docs/agent-reports/magc-r1/replay/faults
& $pythonMagc -B -m experiments.magc.replay experiments/magc/fixtures/low_fps.json --output docs/agent-reports/magc-r1/replay/low_fps
& $pythonMagc -B -m pytest -q -p no:cacheprovider tests/test_magc_policies.py tests/test_magc_runtime.py tests/test_magc_replay.py
```

Каждый запуск создаёт отдельные `A.json`…`D.json` и `summary.json` с SHA-256
входа/результатов. JSON сериализуется UTF-8, sorted keys, без NaN и wall-clock
времени исполнения. Повторный запуск с тем же входом и конфигурацией даёт те же
байты. CLI exit 2 означает validation/runtime/dispatch error или safety overrun.
Количество synthetic событий не является метрикой эффективности MAGC.

## Контракты и компоненты

`contracts.py`: `Observation(stream_id, epoch, sequence, t, r, prediction, hands)`.
`epoch` входа обозначает capture/start generation. Независимый safety epoch
штампует каждый dispatch batch и увеличивается при timeout/stop/error.
Новая capture generation разрешается только через explicit `start` с ранее не
использованной парой stream_id/epoch. Epoch не позволяет позднему payload
самостоятельно перезапустить trial.

Общий ingress валидирует finite clocks/score, enum/fingers/sequence/epoch,
`0 <= t <= r`, non-decreasing accepted t/r, hands. Старые sequence/epochs и
age `r-t > .200` отбрасываются. На границе age=.200 кадр допустим. Отброшенные
кадры не кормят confirmer и heartbeat; независимое arrival time продолжает идти.
HandFrame заново проверяется и копируется с readonly arrays, поскольку production
DTO содержит mutable NumPy arrays. Invalid landmarks/no-hand превращаются в
наблюдаемое UNKNOWN без usable Play-hand; ошибочный label/clock — terminal error.
Equal observation t может изменить candidate/endpoint, но не duration/count/history.

`policies.py`: A RAW transition-only, B импортирует unchanged production
`GestureStabilizer()` с defaults .12/.18/.50. C/D реализуют R0 W=.200,
gap>.100 reset, time-weighted S, conservative Q, strict contiguous run и ≥3
distinct timestamps для known. UNKNOWN release=.180 без адаптации/персонализации.
Audit сохраняет candidate до очистки, S/Q/threshold/family/offset/context и reason.
Формула выбирается по action family; standalone custom-binding tests отделены
от primary default AIR renderer. Реальный controller/mapper неизменён.

D принимает **уже замороженный** immutable `Offsets` с каждым значением в
[-.020,+.020] s, только PLAY/STOP/INSTRUMENT/MODE. При `Offsets()` результаты
полностью совпадают с C, кроме имени policy. Пример software API:

```python
from experiments.magc.replay import load_fixture, run_all
from experiments.magc.policies import Offsets
results = run_all(load_fixture('experiments/magc/fixtures/nominal.json'),
                  offsets=Offsets(play=.01, instrument=.005))
```

CLI намеренно использует D-zero fallback. Grid search 81 комбинаций, shrinkage,
annotation/matching/scoring и calibration-A/B screening из R0 здесь не выполнены
и не объявляются validated calibration. Положительные offsets в API-примере —
synthetic параметры, не параметры человека. Перед применением к участнику нужен
отдельный frozen calibration artifact и разрешённая последующая работа.

`runtime.py`: каждая Trial владеет своей policy, production AIR controller,
ingress, Safety, VirtualExecutor и журналами. Sensor=.200 по arrival с последнего
strict source-time progress, hand-loss=.180 с первого missing arrival. Tick
никогда не генерирует GestureUpdate. Deadline проверяется перед кадром и повторно
перед dispatch. Cleanup использует accepted note ledger: NOTE_OFF → ALL_NOTES_OFF
→ bend center. Terminal stop/error запрещает команды до explicit start. Timeout
разрешает fresh confirmation в новом safety epoch и сохраняет instrument/mode;
для восстановления mode новый controller проходит silent public-API priming
toggle + UNKNOWN при закрытом gate. Это восстановление контекста, не пользовательское
событие и не virtual MIDI acceptance. Gesture FIST/STOP_ALL, instrument/pitch
actions не reset-ят epoch; held NEXT/TOGGLE не повторяются.

`executor.py`: атомарная проверка целого batch (MusicCommand, payload, channel 0,
epoch, arrival, identity, NOTE_OFF ordering), затем `VIRTUAL_ACCEPTED`. Rejected
batch не меняет note/program/mode ledger. В отдельном fault API `fail_next='reject'`
или `'partial'` симулирует dispatch failure. Partial навсегда отмечает
`indeterminate=True`, trial завершается с попыткой cleanup. Это fault model,
а не измерение audio backend. Bootstrap явно логируется отдельно от policy events.

## Fixtures и независимые ожидания

Формат `MAGC_SYNTHETIC_V1`: явные start/tick/observation/stop/mode/profile rows.
Observation содержит stream_id/epoch/sequence/t/r/label/score/play_y и optional
четыре finger states. `play_y` — только удобный codec synthetic fixtures: он
строит одну руку с palm_y и nonzero 0→9 scale, не изображает запись сенсора или
правильную форму жеста. Реальный ingestion API принимает validated RoutedHands.
Ни intent, ни annotation, ни future output в policy не передаются.

`nominal.json`: шаг кадров .040, переходы OPEN@0, FIST@.24, VICTORY@.48,
INDEX@.80, постоянная palm_y=.5, explicit ticks .010. Accepted core events:

| Policy | ENTER PLAY | CHANGE STOP | CHANGE INSTRUMENT | CHANGE MODE |
|---|---:|---:|---:|---:|
| A | 0 | .24 | .48 | .80 |
| B | .12 | .36 | .60 | .92 |
| C / D-zero | .08 | .32 | .68 | 1.00 |

Значения вычисляются с учётом истории, а не только base dwell: у STOP в .28
T=.04, S=.2, Q=1 → tau=.056, поэтому подтверждение только .32. У switch в .64
T=.16, S=.8 → tau=.17; следующая точка .68 проходит. Аналогично MODE в .96
ещё не проходит, 1.00 проходит. Отдельные core tests воспроизводят чистую историю
R0: PLAY 0/.04/.08; STOP 0/.02/.04; switch .16 silence/.20 playing.

`faults.json`: sequence duplicate, frozen t, sensor timeout, stale packet,
fresh recovery и sustained hand loss. `low_fps.json`: .150 между кадрами;
common watchdog ещё не истёк, frozen B может подтвердить, C/D reset-ят run и
остаются без event. Это пропуск на sparse input, а не принудительное принятие
при верхней границе tau. No future evidence/интерполяция не добавляется.

В тестах есть отдельно отмеченная одинаковая принудительная active-note
opportunity A–D (note 60), чтобы отличия policies не убрали safety denominator.
Её результат не объединяется с natural synthetic replay opportunities.
Используются реальные production AIR команды; fixed palm_y=.5 в начальном
PIANO/SCALE даёт MIDI 67. NOTE_OFF-before-switch проверяется executor, переключения
под активной нотой отдельно покрыты runtime fault tests.

## Ограничения watchdog и будущий live timer

Реализован virtual watchdog, вызываемый явными replay ticks; live timer/thread
не создан. Логический dispatch delay=0. События в fixtures имеют целевой шаг
10 ms; если вызывающий код опоздал, журнал хранит фактический r/deadline и
отмечает превышение tick+scheduling budget .030 s. Replay CPU speed не заменяет r.

Для будущего live нужен независимый от camera polling/recognition monotonic
timer с целевым периодом ≤10 ms, синхронизация origin t/r, сериализованный
arbiter/stop с revoke gate до cleanup и проверкой epoch непосредственно перед
backend вызовом. Нужны race/queue cancellation tests и измерения реального
scheduling/dispatch budget ≤20 ms. Предлагаемые границы software release
.230 sensor/.210 no-hand требуют измерений на целевой машине.

Внутрипроцессный watchdog не гарантирует выключение аппаратуры при зависшем
backend, остановке процесса/OS, потере MIDI connection или аппаратной ошибке.
В live partial/blocked dispatch должен оставить INDETERMINATE и потребовать
отдельного recovery, а не только обновления Python state. Virtual acceptance,
закрытый ledger и NOTE_OFF не доказывают acoustic silence: SoundFont attack/release,
реальный звук и physical action-to-sound здесь **UNMEASURED**.

## Pilot, sample size и event support

Нет данных для H1/H2, power или преимуществ MAGC. R0 N=8 pilot/N=24 основной
cohort — proposals; до confirmatory data нужны simulation-based power/precision
и проверка rare-event support по pilot, без повышения N по основному p-value.
Replay repeats/frames не являются независимыми участниками. Для D calibration
нужны ≥10 correct matches/family на обоих split и episode-based shrinkage;
недостаток support даёт frozen fallback без повторного подбора на test. Для
confirmatory latency gate R0 требует ≥20 correct matches/family/participant в
T1+T2 у обоих conditions; недостаток support означает INCONCLUSIVE. Автоматизация
выбора offsets/анализа и сбор участников не входят в выполненный R1.

## Дополнительный prior art

- Jeyaraj, Subramanian, Gangadharan, Paul. **Gesture2Music: A Low-Latency Real-Time
  Framework for Continuous Gesture-Driven Music Generation**, CVPR Workshops 2026,
  pp.3913–3922. [CVF primary proceedings/abstract](https://openaccess.thecvf.com/content/CVPR2026W/IPA/html/Jeyaraj_Gesture2Music_A_Low-Latency_Real-Time_Framework_for_Continuous_Gesture-Driven_Music_Generation_CVPRW_2026_paper.html).
  По первичной indexed abstract: causal temporal processing webcam landmarks и
  музыкальные control events. Это близкий music/temporal prior art, другой
  recognizer и renderer; его reported latency/gains не переносятся на MAGC.
  Direct fetch в этой проверке вернул 403; full-text replication не выполнена.
- Renault, Bondu, Cornuejols, Lemaire. **Early Classification of Time Series:
  A Survey and Benchmark**, TMLR 2025. [Primary paper](https://openreview.net/pdf/0976c8df243524de52c0b36f573adb8b306d5c24.pdf).
  Первичный indexed text/abstract описывает разделение prediction/decision и
  cost trade-off между earliness и misclassification. Это обосновывает сравнение
  decision policies и error/latency trade-off; не доказывает оптимальность
  эвристического geometry score, коэффициентов MAGC или мировую новизну.

Это дополнение к неизменённой MAGC-R0 literature matrix. Улучшение MAGC,
музыкальная пригодность и превосходство над prior art остаются UNVERIFIED.
