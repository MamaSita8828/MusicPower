# MAGC R2-A — offline automatic D calibration

Только offline software implementation. R1 остаётся побайтно прежним, включая
A/B/C/D, common safety, replay и 85 тестов. Используется фактический незакоммиченный
R1 candidate с postimage manifest SHA256
`8cc6c90fb8d0cdb50d66b6fe551184137756409c096dec8649f6f1b27a0f2e47`.
Калибровка проверяет этот manifest и все 40 entries перед поиском. Historical
HEAD сам по себе недостаточен. Production и зависимости не меняются.

## Запуск и пересчёт

Из существующего R1 worktree, PowerShell:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = "$PWD\src;$PWD"
$pythonMagc = '${MUSICPOWER_ROOT}\.venv\Scripts\python.exe'
& $pythonMagc -B -m experiments.magc.calibration.synthetic --output docs/agent-reports/magc-r2-a/synthetic-input.json
& $pythonMagc -B -m experiments.magc.calibration docs/agent-reports/magc-r2-a/synthetic-input.json --output docs/agent-reports/magc-r2-a/synthetic-result
& $pythonMagc -B -m pytest -q -p no:cacheprovider tests/test_magc_calibration_data.py tests/test_magc_calibration_scoring.py tests/test_magc_calibration_search.py tests/test_magc_calibration_cli.py
```

Synthetic example — проверка реализации, не участник/эксперимент/доказательство
персональной пользы. Он содержит 10 эпизодов/family на A (два блока по 5) и 10
на отдельном B. Variants не читают annotations. R1 recognizer/cutoff и population
parameters не обучаются. Переданные predictions являются cached inputs.

CLI выдаёт `report.json`, `offsets.json`, `D-<recording_id>.json` и `summary.json`
с hashes всех выходов. Invalid dataset → exit 2 и отсутствие частичного output.
Допустимый dataset с fallback → exit 0, но report status `FALLBACK` или
`PARTIAL_SUPPORT`; это не calibration PASS. Все данные валидируются до A search.
Результаты собираются до записи файлов; каждый файл заменяется атомарно.
Для чистого сравнения повторов используйте отдельные output directories.

Python API:

```python
from experiments.magc.calibration.data import load_dataset
from experiments.magc.calibration.search import calibrate
from experiments.magc.replay import run_all

raw = load_dataset(open('calibration.json', encoding='utf-8').read())
result = calibrate(raw)
frozen_offsets = result.offsets
# Only unlabelled event rows reach the unchanged replay/policies:
outputs = run_all(raw['recordings'][0]['events'], offsets=frozen_offsets)
```

`CalibrationResult` хранит immutable Offsets и canonical report bytes. Свойство
report возвращает новую копию. Validated recordings хранят JSON bytes; мутации
исходного input или возвращённых copies не меняют уже принятый snapshot.

## Dataset MAGC_CALIBRATION_V1

Новый экспериментальный формат, public DTO/profile schema не затрагивается.
Top-level keys: `schema`, `participant_id`, `seed` (nonnegative integer),
`provenance` (`SYNTHETIC`/`RECORDED_OFFLINE`), `recordings`.
Неизвестные поля, duplicate JSON keys, NaN/Inf и числовой overflow отклоняются.

Каждый recording содержит:

- `recording_id`, `participant_id`, `session_id`, `block_id`, `split`;
- `parent_recording_ids`: полный nonempty lineage источника, включая root;
- `source_sha256`: заявленный hash исходного recording;
- `events`: complete unchanged R1 start/observation/tick/stop rows;
- `episodes`: заранее adjudicated intended semantic action point-onsets.

ID — pseudonymous ASCII alphanumeric/underscore/hyphen/dot, 1–128 символов.
Exactly two whole calibration-A recordings и один независимый calibration-B.
Это конкретизация двух A blocks/одного B block из R0. Session может совпадать
между A/B: R0 допускает одну calibration visit с перерывом. Block identity внутри
session, recording ID, source hash и lineage не могут пересекаться. Все записи
относятся одному participant. T1/T2/development/другие splits отклоняются по
заголовкам до чтения их payload. Нет API random-frame splitting или test tuning.

Для duplicate detection дополнительно считается независимый fingerprint всех
event rows без stream/sequence/epoch names, с clocks относительно первого arrival.
Только в этом guard относительное время округляется до 1 ns; policy/scoring
timestamps не округляются. Выявляются переименованные/сдвинутые копии независимо
от изменений annotations. Нарушения приводят к отказу всего dataset, а не к
молчаливому удалению recordings. Dataset manifest содержит исходные declared hashes,
собственные exact hashes events/episodes и normalized observation fingerprint.
Это проверка предоставленного provenance; она не доказывает подлинность сенсора
или независимость недостоверно описанных исходных файлов.

Observation использует R1 codec с `label/score/play_y/fingers`; валидируются все
строки, включая duplicates и строки после stop. Complete segments обязательны;
late packets после stop считаются некорректным calibration recording. Реальные
recorders, видео, source-file collection, consent и annotation UI не добавлены.

Episode keys: `episode_id`, `family` (PLAY/STOP/INSTRUMENT/MODE), `onset` в общей
monotonic t/r domain, `epoch` (expected safety epoch, не capture generation),
`destination` (InstrumentId для INSTRUMENT, PitchMode для MODE, null иначе).
Onsets finite, строго возрастают и находятся внутри recording. Повреждённые
эпизоды не исключаются из denominator. Пустой intended split недопустим.
Неуверенные onset intervals/adjudication должны быть разрешены до этого scorer.

## Scorer и objective

Независимо воспроизводятся собственные Trial C и D через unchanged R1. Semantic
outputs берутся из POLICY transitions, соединённых с VIRTUAL_ACCEPTED frame batch.
PLAY требует NOTE_ON; отсутствие исполнения регистрируется как execution miss.
STOP в silence остаётся semantic STOP; instrument/mode destination берётся из
accepted state/PROGRAM_CHANGE. UNKNOWN EXIT не превращается в FIST/STOP action.

Reference эпизоды сопоставляются chronological earliest one-to-one в
`[onset, min(onset+.500, next_intent_onset))` с правильной family/destination/epoch.
Ранние/поздние/неверные/повторные actions — FP, unmatched intended — FN. Неверный
switch destination может дать cascade errors в следующих NEXT; они не скрываются.
Raw events до acceptance и suppressed batches не считаются выполненными actions.

Calibration J строго R0 §8:

`sum(w_FP*FP+w_FN*FN)/N_intended + .1*mean(capped_latency)/.500`.

Новая calibration-арифметика трактует canonical JSON numbers по shortest decimal
tokens. Вычитание clocks, matching windows, J и inclusive screening используют
фиксированный Decimal context (precision 768, независимо от ambient context).
Нет epsilon/округления thresholds: настоящий nextafter(.150,+inf) по-прежнему
отклоняется. R1 observation timing и policy calculations не изменяются.
Miss increase сравнивается точно по целым FN/N cross-products с 1/20, чтобы
отображаемые repeating fractions не меняли решение на inclusive +5 pp.

FP weights PLAY/STOP/INSTRUMENT/MODE = 2/2/4/4, FN = 2/4/1/1.
Matched arrival latency ограничена .500; каждый unmatched intended получает .500.
Это semantic-action utility для выбора, не FMA/min и не posterior risk. Полный
FMA scorer, active-note intent intervals, expected vs unintended safety
interruptions, physical latency, CI/bootstrap и H1/H2 не реализуются в R2-A.
Safety screening отдельно проверяет logical cleanup/dispatch/overrun violations;
успешный watchdog сам по себе не доказывает правильность музыкального намерения.

## Search, support и fallback

На A всегда аудируются все 81 raw Cartesian points из {-0.020,0,+0.020} s.
Для каждой family `rho=n_A/(n_A+20)` по annotated intended episodes, не frames.
При n_A<10 или C correct matches<10 family принудительно замораживается в 0.
Если candidate-D имеет <10 matches в family, её offset также обнуляется и
пересчитывается. Этот monotone support guard завершается максимум за четыре
добавления family и не является поиском по B. Cache одинаковых effective offsets
не удаляет исходные grid points из audit.

A screening использует только point estimates: ≥10 correct matches у C/D,
inverse empirical CDF p95, caps STOP .150 / PLAY .250 / switches .400,
relative p95 increase ≤.050 s/family, overall miss increase ≤.05, logical safety.
Low-support A families имеют явный zero-offset fallback и не объявляются PASS.
Среди eligible candidates минимизируется J, затем L1 effective offsets, затем
lexicographic family PLAY/STOP/INSTRUMENT/MODE с preference 0,+.020,-.020.
Нет epsilon, bootstrap, ≥20 test-match rule или forced acceptance.

После A selection только один раз считаются C и selected D на B. Любой недостаток
support на B, нарушение screening или J_D>J_C даёт global δ=0. Повторного выбора
по B нет; rejected selected offsets и B results сохраняются рядом с final offsets.
Если ни один A candidate не eligible — δ=0 и явный fallback. Нулевой candidate,
победивший при достаточной support, может быть VALIDATED без персонального сдвига.
Seed хранится как provenance; exhaustive grid не использует случайность.

Final D traces экспортируются отдельным replay без labels/scoring. Это не второй
B selection/validation. Report содержит dataset manifest, proposed/final offsets,
rho/support, все A candidates, A/B objectives/screens, reasons и source/config hashes.
Canonical JSON не содержит runtime timestamp/CPU duration и воспроизводим побайтно.

## Граница результата

Ни одного participant recording здесь не собиралось. Synthetic оптимум показывает
работу кода, а не уменьшение реальных ошибок. Нужны отдельный разрешённый pilot,
power/rare-event support assessment и независимые T1/T2, чтобы обсуждать эффект.
No READY_FOR_LIVE: нет независимого live timer, hardware dispatch/acoustic tests
или исправлений production AIR. R2-B не запускается автоматически.
