# MusicPower протокол сбора v0.3 на 7 октября 2026 года

Версия протокола R3 от 6 октября. Минимум: **один реальный участник P01, две новые camera sessions S01/S02, 300 принятых образцов**. Если это разработчик — pilot / developer validation. Протокол подготовлен, но collection/training/evaluation ещё не выполнены.

Команды рассчитаны на Windows PowerShell и проверенную ветку v0.3. Выполнять разделы последовательно в одном окне PowerShell. Команды создания/сбора ниже предназначены для завтрашнего оператора; R3 их не запускал. Trusted reconciliation baseline main — `98d3e1bcf002b6bc12af1b911bc4cd6090d161a9`: он содержит опубликованный reconciliation authority, но не содержит experimental Gesture ML implementation. Документация main может продвигаться после baseline при неизменных product/test/config paths; фактический current main SHA сохраняется в metadata эксперимента. Исполняемый worktree: `C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-i`, branch `agent-i/gesture-ml-v0.3-integration`, HEAD `fc7545fd18968dd8b3a18f6c6e63562c44fb6803`. v0.3 исполняется из отдельного worktree через PYTHONPATH; Git integration для эксперимента не требуется. Не переключать ветки и не интегрировать для этого опыта.

## 1 Выбор объёма до съёмки

| План | Participants | Total S01+S02 | Final S02 | Честная интерпретация |
|---|---|---:|---:|---|
| MINIMUM | P01 | 300 | 150 | Одно лицо, session-transfer pilot |
| RECOMMENDED | P01,P02 | 600 | 300 | Small local two-person pilot |
| FULL | P01,P02,P03 | 900 | 450 | Original local plan; population study не получается |

Default ниже — MINIMUM. До создания root можно вместо строки `$mpParticipants = @('P01')` выбрать ровно `@('P01','P02')` или `@('P01','P02','P03')` и использовать соответственно root `C:\Users\isari\MusicPower-private\2026-10-07-v03-recommended` или `C:\Users\isari\MusicPower-private\2026-10-07-v03-full`. После первого capture участников и план не менять ради результата. Не создавать дополнительные IDs для повторов одного человека.

Получить действительное согласие на сохранение полного JPG, landmarks/features и offline comparison. Снимок может включать лицо/комнату. Предлагаемый срок хранения частных кадров — до **6 ноября 2026 года**, только локально, без публичной передачи; согласовать этот срок до записи и зафиксировать реальное решение. Эта рекомендация не запускает удаление. Collector сам пишет `consent_confirmed=True` и не спрашивает согласие. Pxx — pseudonym, не анонимизация фотографии.

В журнале до запуска записать: planned IDs, фактический developer/non-developer, используемую руку (одна и та же для обеих сессий), помещение/фон/освещение словами, camera index 0, дату/время Asia/Bishkek, согласие и срок хранения. Не вписывать выдуманные lx, сантиметры, возраст или опыт. Camera модель/разрешение, если неизвестны, честно NOT_RECORDED; код не задаёт измеряемый distance/rotation или освещённость.

## 2 Preflight и изоляция данных

```powershell
$mpWorktree = 'C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-i'
$mpMain = 'C:\Users\isari\Cursor\MusicPower'
$mpPython = 'C:\Users\isari\Cursor\MusicPower\.venv\Scripts\python.exe'
$mpModel = 'C:\Users\isari\Cursor\MusicPower\models\hand_landmarker.task'
$mpParticipants = @('P01')
$mpRun = 'C:\Users\isari\MusicPower-private\2026-10-07-v03-pilot'
$mpAuthority = Join-Path $mpMain `
  'docs\reconciliation\2026-10-06-r3-v03-authority.json'
$mpData = Join-Path $mpRun 'dataset'
$mpLogs = Join-Path $mpRun 'logs'
$mpArtifact = Join-Path $mpRun 'gesture_mlp.joblib'

$mpTrustedMainBaseline = '98d3e1bcf002b6bc12af1b911bc4cd6090d161a9'
git --no-optional-locks -C $mpMain merge-base --is-ancestor `
  $mpTrustedMainBaseline HEAD
if ($LASTEXITCODE -ne 0) { throw 'Trusted reconciliation baseline is not an ancestor of current main' }
$mpProductDrift = @(
  git --no-optional-locks -C $mpMain diff --name-only `
    "${mpTrustedMainBaseline}..HEAD" -- src tests pyproject.toml .gitignore
)
if ($LASTEXITCODE -ne 0) { throw 'Cannot verify protected product/test/config paths' }
if ($mpProductDrift.Count -ne 0) { throw "Product/test/config drift since trusted baseline: $($mpProductDrift -join ', ')" }
$mpMainPublicationPaths = @(
  git --no-optional-locks -C $mpMain diff --name-only "${mpTrustedMainBaseline}..HEAD"
)
if ($LASTEXITCODE -ne 0) { throw 'Cannot verify main documentation lineage' }
$mpDisallowedMainPaths = @($mpMainPublicationPaths | Where-Object {
  $_ -notlike 'docs/reconciliation/*' -and
  $_ -ne 'docs/agent-reports/musicpower-cr-r3-01.md' -and
  $_ -notlike 'docs/agent-reports/musicpower-reconciliation-*.md' -and
  $_ -ne 'docs/2026-10-06-musicpower-reconciliation-design.md'
})
if ($mpDisallowedMainPaths.Count -ne 0) { throw "Non-reconciliation drift since trusted baseline: $($mpDisallowedMainPaths -join ', ')" }
$mpCurrentMain = (git --no-optional-locks -C $mpMain rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Cannot record current main SHA' }
if ((git --no-optional-locks -C $mpWorktree rev-parse HEAD).Trim() -ne 'fc7545fd18968dd8b3a18f6c6e63562c44fb6803') { throw 'v0.3 HEAD drift' }
if ((git --no-optional-locks -C $mpWorktree branch --show-current).Trim() -ne 'agent-i/gesture-ml-v0.3-integration') { throw 'Wrong branch' }
$mpSnapshot = Get-Content -LiteralPath $mpAuthority -Raw | ConvertFrom-Json
$mpFiles = $mpSnapshot.roots.$mpWorktree.files_sha256
foreach ($mpEntry in $mpFiles.PSObject.Properties) {
    $mpPath = Join-Path $mpWorktree $mpEntry.Name
    if (!(Test-Path -LiteralPath $mpPath -PathType Leaf)) { throw "Missing authority file: $mpPath" }
    if ((Get-FileHash -LiteralPath $mpPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $mpEntry.Value) { throw "Source drift: $mpPath" }
}
git --no-optional-locks -C $mpWorktree status --porcelain=v2 --branch
if (git --no-optional-locks -C $mpWorktree diff --name-only) { throw 'Tracked drift' }
if (git --no-optional-locks -C $mpWorktree diff --cached --name-only) { throw 'Staged drift' }
if (git --no-optional-locks -C $mpWorktree ls-files -u) { throw 'Unmerged state' }
if ((Get-FileHash -LiteralPath $mpModel -Algorithm SHA256).Hash.ToLowerInvariant() -ne 'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1') { throw 'MediaPipe model drift' }
if (Test-Path -LiteralPath $mpRun) { throw 'Existing run root: preserve it; do not append or overwrite' }
New-Item -ItemType Directory -Path $mpData -Force | Out-Null
New-Item -ItemType Directory -Path $mpLogs -Force | Out-Null
$mpCurrentMain | Set-Content -LiteralPath (Join-Path $mpLogs 'current-main-sha.txt') -Encoding UTF8
$mpParticipants -join ',' | Set-Content -LiteralPath (Join-Path $mpRun 'planned-participants.txt') -Encoding UTF8
$env:PYTHONPATH = Join-Path $mpWorktree 'src'
$env:PYTHONDONTWRITEBYTECODE = '1'
Set-Location -LiteralPath $mpWorktree
git --no-optional-locks status --porcelain=v2 --branch | Set-Content -LiteralPath (Join-Path $mpLogs 'source-preflight.txt') -Encoding UTF8
@'
import importlib, importlib.metadata as md, json, sys
from pathlib import Path
from musicpower.collect_dataset import _load_ui_fonts
from musicpower.gesture_ml.collector import default_collection_plan
root=Path(r'C:\Users\isari\Cursor\MusicPower-worktrees\gesture-ml-i\src').resolve()
names=('collect_dataset','train_gesture_ml','compare_gesture_recognizers')
origins={n:importlib.import_module('musicpower.'+n).__file__ for n in names}
assert all(Path(p).resolve().is_relative_to(root) for p in origins.values())
packages=('mediapipe','numpy','opencv-contrib-python','scikit-learn','joblib','Pillow')
versions={n:md.version(n) for n in packages}
assert versions == {'mediapipe':'0.10.35','numpy':'2.4.6','opencv-contrib-python':'4.14.0.94','scikit-learn':'1.9.1','joblib':'1.6.0','Pillow':'12.3.0'}
assert sys.version_info[:3] == (3,11,16)
plan=default_collection_plan()
assert len(plan)==23 and sum(b.target_count for b in plan)==150
_load_ui_fonts()
print(json.dumps({'python':sys.version,'executable':sys.executable,'versions':versions,'origins':origins,'blocks':23,'target':150,'font':'PASS','camera_opened':False},indent=2))
'@ | & $mpPython -B - 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'environment.txt')
if ($LASTEXITCODE -ne 0) { throw 'Environment preflight failed; no collection' }
& $mpPython -B -m musicpower.collect_dataset --help
& $mpPython -B -m musicpower.train_gesture_ml --help
& $mpPython -B -m musicpower.compare_gesture_recognizers --help
```

Main preflight допускает после trusted baseline только `docs/reconciliation/`, reconciliation acceptance/publication reports и reconciliation design; README не используется как experimental source authority. Product/runtime/test/config drift требует остановки. Для v0.3 branch, HEAD и frozen file hashes остаются exact, без ослабления. Новый untracked файл в `src`/package/конфигурации также требует остановки; четыре уже имеющихся review txt сохранены. Не исправлять environment через install/upgrade в ходе измерения. Нет network/DB/audio/runtime startup на этапе preflight. Все будущие данные/логи/model помещаются вне репозитория в новый root на C:; не смешивать с `main/data/gesture_ml` и старыми попытками.

## 3 Порядок и смысл 23 блоков

Каждый known gesture проходит **NEAR_FRONT → MID_FRONT → FAR_FRONT → MID_LEFT → MID_RIGHT**. Near/mid/far — относительное расстояние. MID_LEFT/MID_RIGHT — лёгкий **поворот самой кисти**, не перенос её по экрану. Вся кисть и кончики видимы. Использовать одну руку, вторую держать вне кадра.

| Блоки | Жест | Counts |
|---|---|---:|
| 1–5 | OPEN_PALM: выпрямить четыре пальца, ладонь открыта | 6 на condition = 30 |
| 6–10 | FIST: четыре пальца согнуты в кулак | 6 на condition = 30 |
| 11–15 | VICTORY: указательный+средний прямые, безымянный+мизинец согнуты | 6 на condition = 30 |
| 16–20 | INDEX_UP: только указательный прямой, остальные три согнуты | 6 на condition = 30 |
| 21 | UNKNOWN / THREE_FINGERS | 10 |
| 22 | UNKNOWN / MIDDLE_ONLY | 10 |
| 23 | UNKNOWN / OTHER_UNSUPPORTED | 10 |

Фиксируем до первой записи одинаковые UNKNOWN poses для S01/S02:

- THREE_FINGERS: указательный, средний и безымянный выпрямлены, мизинец согнут; большой палец естественно расслаблен.
- MIDDLE_ONLY: средний выпрямлен; указательный, безымянный и мизинец согнуты.
- OTHER_UNSUPPORTED: только безымянный выпрямлен, указательный/средний/мизинец согнуты.

Rules основывается на четырёх пальцах без большого; вариант «три пальца = большой+указательный+средний» совпал бы с VICTORY semantics. Поэтому не использовать его в UNKNOWN. Эти конкретизации совместимы с существующими condition codes и не требуют code change. Перед каждым ENTER оператор визуально подтверждает requested pose, не запускает Rules/ML для назначения ground truth. Даже неверно классифицированная recognizer поза остаётся в test set, если соответствует заранее заданному ground truth.

UNKNOWN не обучается как пятый класс. Здесь он означает неподдерживаемые **видимые статические позы**, не исчезновение руки. Отказ камеры/детектора не превращать в UNKNOWN record.

## 4 Сбор S01

```powershell
if (Test-Path -LiteralPath (Join-Path $mpData 'P01\S01')) { throw 'P01/S01 already exists; no restart into this folder' }
& $mpPython -B -u -m musicpower.collect_dataset --participant P01 --session S01 --data-dir $mpData --model $mpModel --camera 0 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'P01-S01-collector.txt')
if ($LASTEXITCODE -ne 0) { throw 'Collector failed: preserve logs/data and stop' }
```

Сначала, пока collector IDLE и ENTER ещё не нажат, проверить живую камеру, полную кисть, читаемый русский panel, правильные P01/S01 и первый gesture/condition. Это первый физический startup check, не уже доказанный R3 hardware PASS. Если окно/камера/подсказки не работают, завершить Q/Esc без записи и описать causal finding.

Для каждого блока:

1. Пока IDLE, прочитать подсказку, подготовить нужную позу/условие. Убедиться, что оператор видит правильный жест. Нажать **ENTER один раз**.
2. Сохранение автоматическое, Space не нужен. Держать естественную позу; небольшие изменения между windows допустимы, резкое движение — нет.
3. Accepted sample использует устойчивое окно ≥0.5 s, ≥10 valid frames, valid fraction ≥0.80, wrist radius≤0.035, pose RMS≤0.060. Сохраняется medoid исходного наблюдения, matching full JPG, JSON, NPZ. Между accepts cooldown минимум 0.8 s плюс следующее окно; это не независимость наблюдений.
4. При «КИСТЬ ПЛОХО ВИДНА»/«СЛИШКОМ СИЛЬНОЕ ДВИЖЕНИЕ» исправить видимость/движение и продолжить **тот же** блок. Rejected window не создаёт запись, controller повторяет окно автоматически; ENTER для каждого rejected sample не требуется.
5. На завершении блока counter останавливается, следующий IDLE ждёт ENTER. Проверить count 6 или 10. Отдохнуть 10–30 s при необходимости; после блоков 5,10,15,20 — примерно 1 min в IDLE. Нельзя завершать Q ради короткого перерыва: resume отсутствует. Если надо прерваться внутри блока, безопасно Q/Esc, но run становится неполным.
6. На `СЕССИЯ ЗАВЕРШЕНА`, total 150/150, сохранить запись этого факта в журнале и закрыть Q/Esc. Процесс возвращается в PowerShell. Exit 0 сам по себе **не доказывает полноту**, ведь Q в середине тоже даёт 0.

При ошибочно сохранённой позе, file error или прерывании не удалять/перемаркировать файлы и не запускать того же Pxx/Sxx в этом root: append начнёт все block counters с нуля. Сохранить отклонение и INCOMPLETE/INVALID_PROTOCOL. Для новой полной попытки использовать новый **`C:\Users\isari\MusicPower-private\2026-10-07-v03-pilot-attempt02`** и полностью новую S01/S02 пару; исходную попытку оставить неизменной. Для recommended/full аналогично суффикс `-attempt02` их roots. Не объединять попытки по удачному score. Если времени нет, закончить отчётом INCOMPLETE_PILOT.

## 5 Проверка файлов после каждой сессии

Определить функцию один раз. Она только читает collection, проверяет schema/features/JPG и пишет отдельный manifest/log в `$mpLogs`; она не вызывает recognizer, не обучает и не меняет samples.

```powershell
function Confirm-MpSession {
    param([string]$Participant, [string]$Session)
    @'
import collections, hashlib, json, sys
from pathlib import Path
from PIL import Image
from musicpower.gesture_ml.collector import default_collection_plan
from musicpower.gesture_ml.dataset import discover_dataset, load_dataset_sample
from musicpower.gesture_ml.features import extract_ml_vector
root,participant,session,logs=sys.argv[1:]
root,logs=Path(root),Path(logs)
paths=discover_dataset(root,participants=(participant,),sessions=(session,))
assert len(paths)==150, f'Expected 150 records, got {len(paths)}'
observed=collections.Counter()
files=set()
ids=set()
manifest={}
for path in paths:
    sample=load_dataset_sample(path)
    m=sample.metadata
    assert m.participant_id==participant and m.session_id==session and m.consent_confirmed
    assert m.sample_id not in ids
    ids.add(m.sample_id)
    observed[(m.label.value,m.condition)]+=1
    extract_ml_vector(sample.features)
    with Image.open(sample.image_path) as image:
        image.verify()
    for p in (path,path.parent/m.numeric_file,sample.image_path):
        files.add(p.name)
        manifest[p.relative_to(root).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
expected={(b.label.value,b.condition):b.target_count for b in default_collection_plan()}
assert dict(observed)==expected, f'Block count mismatch: {dict(observed)}'
folder=root/participant/session
assert {p.name for p in folder.iterdir() if p.is_file()}==files, 'Extra/orphan/temporary file: investigate'
assert len(files)==450
report={'participant':participant,'session':session,'records':len(paths),'sample_files':len(files),
        'blocks':[{'label':label,'condition':condition,'count':count} for (label,condition),count in observed.items()],
        'files_sha256':manifest,'prediction_used_for_qc':False}
(logs/f'{participant}-{session}-verified.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='files_sha256'},indent=2))
'@ | & $mpPython -B - $mpData $Participant $Session $mpLogs 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs "$Participant-$Session-verification.txt")
    if ($LASTEXITCODE -ne 0) { throw "Invalid $Participant/${Session}: preserve and stop" }
}
Confirm-MpSession -Participant P01 -Session S01
```

Оператор также просматривает все 150 JPG локально, сверяя только requested pose/condition с заранее фиксированным описанием (никаких prediction scores). Это semantic QC: loader проверяет формат, но не истинность label. Записать QC outcome/ошибки в журнале. Не cherry-pick captures по правильности recognizer. При протокольной разметочной ошибке остановить попытку и сохранить её; новая попытка по правилу выше. Hardware recognition yield/rejection count не выдумывать: collector не пишет автоматический журнал каждого rejected window.

RECOMMENDED: собрать также P02/S01 **до training**. FULL: также P03/S01. Запускать только строки выбранного заранее tier и после согласия соответствующего человека:

```powershell
& $mpPython -B -u -m musicpower.collect_dataset --participant P02 --session S01 --data-dir $mpData --model $mpModel --camera 0 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'P02-S01-collector.txt')
if ($LASTEXITCODE -ne 0) { throw 'P02/S01 collector failed' }
Confirm-MpSession -Participant P02 -Session S01
& $mpPython -B -u -m musicpower.collect_dataset --participant P03 --session S01 --data-dir $mpData --model $mpModel --camera 0 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'P03-S01-collector.txt')
if ($LASTEXITCODE -ne 0) { throw 'P03/S01 collector failed' }
Confirm-MpSession -Participant P03 -Session S01
```

Первый блок рекомендованного участника также должен быть пустым folder; не перезапускать в существующий folder. Обе дополнительные команды не исполнять для MINIMUM.

## 6 Training и freeze до final session

```powershell
if (Test-Path -LiteralPath $mpArtifact) { throw 'Existing artifact: no overwrite' }
foreach ($mpParticipant in $mpParticipants) {
    Confirm-MpSession -Participant $mpParticipant -Session S01
    if (Test-Path -LiteralPath (Join-Path $mpData "$mpParticipant\S02")) { throw 'Unexpected S02 before protocol freeze' }
}
if (@(Get-ChildItem -LiteralPath $mpData -Directory).Count -ne $mpParticipants.Count) { throw 'Unexpected participant folder' }
Get-ChildItem -LiteralPath $mpData -File -Recurse | Get-FileHash -Algorithm SHA256 | Export-Csv -LiteralPath (Join-Path $mpLogs 'S01-frozen-sha256.csv') -NoTypeInformation -Encoding UTF8
& $mpPython -B -u -m musicpower.train_gesture_ml --data-dir $mpData --output $mpArtifact 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'training.txt')
if ($LASTEXITCODE -ne 0) { throw 'Training failed; no final comparison' }
$mpFrozenArtifactHash = (Get-FileHash -LiteralPath $mpArtifact -Algorithm SHA256).Hash
$mpFrozenArtifactHash | Set-Content -LiteralPath (Join-Path $mpLogs 'model-frozen-sha256.txt') -Encoding UTF8
@'
import json, sys
from pathlib import Path
from musicpower.gesture_ml.artifact import load_artifact
artifact=load_artifact(Path(sys.argv[1]))
print(json.dumps(dict(artifact.training_summary),indent=2))
'@ | & $mpPython -B - $mpArtifact 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'training-summary.json')
if ($LASTEXITCODE -ne 0) { throw 'Artifact validation failed' }
Copy-Item -LiteralPath 'C:\Users\isari\.codex\reports\musicpower-r3-2026-10-06-01a11242\tomorrow-v03-protocol.md' -Destination (Join-Path $mpRun 'protocol-frozen.md')
```

Expected MINIMUM: S01 known=120, UNKNOWN=30, train known=96, validation known=24; threshold pool 24+30=54. RECOMMENDED: 240/60, train192, validation48+60=108. FULL: 360/90, train288, validation72+90=162. Проверить actual stdout/summary, не подставлять эти targets в результаты автоматически.

Настройки фиксированы: `(64,32)`, relu, adam, seed42, max_iter500. Seed search не проводить. All S01 UNKNOWN выбирают threshold по five-label validation Macro-F1 среди 0.40–0.90; known validation не fit scaler. Порог отобран на validation, поэтому validation score не является независимым итогом. ConvergenceWarning сохранить и раскрыть в отчёте; не менять max_iter после S02. Если warning/ошибка требует изменения метода — новую development design/attempt фиксировать до final evaluation. Артефакт trusted local joblib, загружать только собственный.

## 7 Новая S02

Закрыть collector после S01, дать руке отдохнуть не менее 10 min (согласованная процедура, не научная константа), убрать/заново поставить руку и сесть перед камерой. Та же рука, обычное освещение/камера, те же pose definitions/order. Не копировать S01 и не воспроизводить его кадры. Если обе сессии в один день — так и написать; это within-day between-session pilot, не longitudinal study.

```powershell
if (Test-Path -LiteralPath (Join-Path $mpData 'P01\S02')) { throw 'P01/S02 already exists; no unsafe resume' }
& $mpPython -B -u -m musicpower.collect_dataset --participant P01 --session S02 --data-dir $mpData --model $mpModel --camera 0 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'P01-S02-collector.txt')
if ($LASTEXITCODE -ne 0) { throw 'P01/S02 collector failed' }
Confirm-MpSession -Participant P01 -Session S02
```

Тот же workflow ENTER, IDLE breaks, automatic rejection retries. Завершение только после 150/150 и SESSION_COMPLETE; Q/Esc. Semantic JPG QC до comparison без Rules/ML scores. S02 не использовать для threshold tuning/retaining best attempt. RECOMMENDED/FULL используют ниже соответствующие additional sessions:

```powershell
& $mpPython -B -u -m musicpower.collect_dataset --participant P02 --session S02 --data-dir $mpData --model $mpModel --camera 0 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'P02-S02-collector.txt')
if ($LASTEXITCODE -ne 0) { throw 'P02/S02 collector failed' }
Confirm-MpSession -Participant P02 -Session S02
& $mpPython -B -u -m musicpower.collect_dataset --participant P03 --session S02 --data-dir $mpData --model $mpModel --camera 0 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'P03-S02-collector.txt')
if ($LASTEXITCODE -ne 0) { throw 'P03/S02 collector failed' }
Confirm-MpSession -Participant P03 -Session S02
```

## 8 Freeze dataset и один final comparison

```powershell
foreach ($mpParticipant in $mpParticipants) { Confirm-MpSession -Participant $mpParticipant -Session S02 }
foreach ($mpEntry in (Import-Csv -LiteralPath (Join-Path $mpLogs 'S01-frozen-sha256.csv'))) {
    if ((Get-FileHash -LiteralPath $mpEntry.Path -Algorithm SHA256).Hash -ne $mpEntry.Hash) { throw 'S01 bytes changed' }
}
if ((Get-FileHash -LiteralPath $mpArtifact -Algorithm SHA256).Hash -ne $mpFrozenArtifactHash) { throw 'Model changed' }
Get-ChildItem -LiteralPath $mpData -File -Recurse | Get-FileHash -Algorithm SHA256 | Export-Csv -LiteralPath (Join-Path $mpLogs 'dataset-frozen-sha256.csv') -NoTypeInformation -Encoding UTF8
& $mpPython -B -m musicpower.compare_gesture_recognizers --data-dir $mpData --session S02 --gesture-model $mpArtifact 2>&1 | Tee-Object -FilePath (Join-Path $mpLogs 'comparison-S02.txt')
if ($LASTEXITCODE -ne 0) { throw 'Final comparison failed: preserve cause, no result claim' }
if ((Get-FileHash -LiteralPath $mpArtifact -Algorithm SHA256).Hash -ne $mpFrozenArtifactHash) { throw 'Model drift during comparison' }
```

В final оба recognizer получают один stored HandFeatures. Predictions не проходят temporal stabilizer; не выдавать offline Accuracy за runtime music-command accuracy. Native CLI принимает только S02, не печатает structured JSON/per-class precision/F1 и не выбирает winner. Сохранить stdout с двумя matrices, не переписывать четырёхзначные CLI scores более точными предположениями.

## 9 Точный экспорт из уже измеренных matrices

Следующий analysis snippet только читает сохранённый CLI log, не вызывает модели повторно. Он пишет observed `measured-results.json` в частный run root. Ошибочный/неполный log не превращается в заполненные результаты.

```powershell
@'
import hashlib, json, re, sys
from pathlib import Path
run=Path(sys.argv[1])
participants=sys.argv[2:]
raw=(run/'logs/comparison-S02.txt').read_bytes()
text=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
labels=['OPEN_PALM','FIST','VICTORY','INDEX_UP','UNKNOWN']
def read_matrix(name):
    tail=text.split(name+' confusion matrix:',1)[1]
    rows=[]
    for line in tail.splitlines():
        if not line.strip():
            continue
        if not re.fullmatch(r'\d+(?:\s+\d+){4}',line.strip()):
            break
        rows.append([int(v) for v in line.split()])
        if len(rows)==5:
            break
    assert len(rows)==5
    return rows
def metrics(c):
    support=[sum(row) for row in c]
    assert all(n==30*len(participants) for n in support), support
    col=[sum(c[i][j] for i in range(5)) for j in range(5)]
    f1=[2*c[i][i]/(support[i]+col[i]) if support[i]+col[i] else 0.0 for i in range(5)]
    per_class=[{'label':labels[i],'support':support[i],'correct':c[i][i],
                'precision':c[i][i]/col[i] if col[i] else 0.0,
                'recall':c[i][i]/support[i], 'f1':f1[i]} for i in range(5)]
    kf=[]
    for i in range(4):
        tp=c[i][i]
        fp=sum(c[r][i] for r in range(4))-tp
        fn=support[i]-tp
        kf.append(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0)
    return {'support':sum(support),'accuracy_5':sum(c[i][i] for i in range(5))/sum(support),
            'macro_f1_5':sum(f1)/5,'unknown_support':support[4],'unknown_accuracy':c[4][4]/support[4],
            'known_support':sum(support[:4]),'known_accuracy':sum(c[i][i] for i in range(4))/sum(support[:4]),
            'known_macro_f1_4':sum(kf)/4,'known_false_rejections':sum(c[i][4] for i in range(4)),
            'unknown_false_accepts':sum(c[4][:4]),'confusion_matrix':c,'per_class':per_class}
rules=metrics(read_matrix('Rules'))
ml=metrics(read_matrix('ML'))
result={'schema_version':1,'status':'RESULT_MEASURED','study_type':'DEVELOPER_VALIDATION_OR_LOCAL_PILOT',
        'actual_participants':participants,'actual_n':len(participants),'session':'S02','labels':labels,
        'model_sha256':hashlib.sha256((run/'gesture_mlp.joblib').read_bytes()).hexdigest(),
        'evidence':{'comparison_log':str(run/'logs/comparison-S02.txt'),
                    'dataset_manifest':str(run/'logs/dataset-frozen-sha256.csv')},
        'rules':rules,'ml':ml,'delta_ml_minus_rules':{
            'accuracy_5':ml['accuracy_5']-rules['accuracy_5'],
            'macro_f1_5':ml['macro_f1_5']-rules['macro_f1_5']},
        'interpretation':'Descriptive within-participant between-session result; no population or superiority inference.'}
dest=run/'measured-results.json'
assert not dest.exists(), 'Preserve existing measured results'
dest.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(dest)
'@ | & $mpPython -B - $mpRun $mpParticipants
if ($LASTEXITCODE -ne 0) { throw 'Export failed: preserve raw log, no fabricated JSON' }
```

Actual developer/non-developer distinction записывается в session journal и итоговом тексте. Generic study_type не заменяет этот факт. Schema для экспорта: `C:\Users\isari\.codex\reports\musicpower-r3-2026-10-06-01a11242\results-table-schema.json`.

## 10 Что сохранить и как завершить

Сохранить dataset/Pxx/Sxx/*.json/*.npz/*.jpg, session journal и deviations, выбранный tier/actual N, protocol-frozen.md, source/environment preflight, collector/verification logs, training stdout/stderr и summary, trusted gesture_mlp.joblib и его hash, S01 и final manifests, comparison-S02.txt, measured-results.json. Фотографии остаются private; публичный coursework report содержит обезличенные counts/metrics/ограничения и source SHA без private images.

После завершения:

```powershell
git --no-optional-locks -C $mpWorktree diff --check
git --no-optional-locks -C $mpWorktree status --porcelain=v2 --branch | Set-Content -LiteralPath (Join-Path $mpLogs 'source-postflight.txt') -Encoding UTF8
git --no-optional-locks -C $mpWorktree diff --cached --name-only
git --no-optional-locks -C $mpWorktree ls-files -u
$mpCollectors = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'musicpower\.collect_dataset' })
Write-Output "Remaining collector processes: $($mpCollectors.Count)"
```

Завершить собственное окно Q/Esc, проверить возврат в shell и отсутствие собственного collector процесса. Не останавливать чужие процессы. Source/status должен совпадать с preflight; source/DB/Git изменения для опыта не требуются. Никаких commit/push/PR или cleanup существующих данных.

Статус научного результата: RESULT_MEASURED при полном проверенном dataset и сохранённых outputs; NOT_MEASURED при отсутствии измерений; INVALID_PROTOCOL при leakage/разметочной ошибке; INCOMPLETE_PILOT при прерывании. Нет автоматического PASS по 92.4%. Lighting/UX/EWC/forgetting не оценивались; software/physical latency и performance требуют отдельного R4 измерения. N=1–3 и sample-level development split ограничивают выводы; не писать unseen-user generalization.
