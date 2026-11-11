# Регламент (SOP) параллельной разработки с использованием Git Worktree в проекте MusicPower (Windows 11)

**Статус:** Утверждено к исполнению (Архитектурный стандарт)
**Область действия:** Параллельные сессии Cursor-агентов, CI/CD скрипты, локальная разработка
**Канонический репозиторий:** `${MUSICPOWER_ROOT}`
**Корневая директория воркдеревьев:** `${USER_HOME}\.codex\worktrees\`
**Интерпретатор Python:** `${MUSICPOWER_ROOT}\.venv\Scripts\python.exe`
**Операционная система:** Windows 11 (NTFS)

---

## 1. Введение и цели регламента

Проект **MusicPower** объединяет мультимодальные подсистемы компьютерного зрения (MediaPipe, OpenCV), синтеза звука (FluidSynth, pyFluidSynth), машинного обучения (MLPClassifier, scikit-learn) и графического интерфейса (PySide6 / Qt).

При масштабировании разработки на несколько одновременных Cursor-агентов ключевыми рисками являются:
1. **Файловые коллизии NTFS / Win32:** Блокировки дескрипторов файлов при конкурентной записи кэшей, байткода и метаданных Git.
2. **Засорение и гонки в Git:** Повреждение `.git/index`, конкурентная запись в общую базу объектов или случайное параллельное изменение одной и той же ветки.
3. **Гонки в Python и pytest:** Конфликты в `.pytest_cache`, падения при компиляции `.pyc` в `__pycache__`, взаимное блокирование динамических библиотек (`.dll`, `.pyd`) в общем `.venv`.
4. **Аппаратные конфликты мультимедиа:** Конкуренция за аудиодрайвер Windows (WASAPI / DirectSound) и оконный фокус рабочего стола (PySide6 GUI event loop).
5. **Фиктивная работа (Ghost Progress):** Несогласованные интерфейсы, когда два агента пишут несовместимый код из-за отсутствия предварительно замороженного контракта (Freeze Contract).

Данный регламент устанавливает строгие правила изоляции, настройки окружения, матрицу разделения задач и последовательный протокол слияния (Sequential Gated Integration).

---

## 2. Архитектурная схема параллельного пайплайна Worktree

```mermaid
flowchart TD
    subgraph CanonicalRepo["Канонический репозиторий: ${MUSICPOWER_ROOT}"]
        GitDir[".git каталог (Objects, Refs, Config, Commondir)"]
        BaseVenv[".venv виртуальное окружение (READ-ONLY)"]
        MainBranch["Защищенные ветки (main, v1.0, b1)"]
    end

    subgraph WorktreesArea["Базовая директория воркдеревьев: ${USER_HOME}\\.codex\\worktrees\\"]
        subgraph WT1["Worktree 1: musicpower-feat-audio"]
            WT1_Git[".git файл -> .git/worktrees/musicpower-feat-audio"]
            WT1_Src["src/musicpower/music/... (Domain B)"]
            WT1_Tests["tests/test_music_*.py"]
            WT1_Env["Env: PYTHONDONTWRITEBYTECODE=1, QT_QPA=offscreen"]
            WT1_Agent["Cursor Window 1 (Agent B: Music Core)"]
        end

        subgraph WT2["Worktree 2: musicpower-feat-gui"]
            WT2_Git[".git файл -> .git/worktrees/musicpower-feat-gui"]
            WT2_Src["src/musicpower/gui/... (Domain D)"]
            WT2_Tests["tests/test_gui_*.py"]
            WT2_Env["Env: PYTHONDONTWRITEBYTECODE=1, QT_QPA=offscreen"]
            WT2_Agent["Cursor Window 2 (Agent D: GUI Worker)"]
        end

        subgraph WT_Spike["Worktree Spike: musicpower-spike-ml"]
            WT_Spike_Git[".git файл -> .git/worktrees/musicpower-spike-ml"]
            WT_Spike_Src["docs/research/ & scratch/ (Spike)"]
            WT_Spike_Agent["Cursor Window 3 (Research / Spike Agent)"]
        end
    end

    subgraph IntegrationArea["Координация и Слияние"]
        WT_Integ["Worktree Integration: musicpower-integration"]
        Integrator["Агент-Интегратор (Agent I / E)"]
        GatedVerification["Последовательный шлюз (Gate 1 -> Gate 2 -> E2E)"]
    end

    GitDir -->|Метаданные| WT1_Git
    GitDir -->|Метаданные| WT2_Git
    GitDir -->|Метаданные| WT_Spike_Git
    GitDir -->|Метаданные| WT_Integ

    BaseVenv -.->|Python.exe & Site-Packages READ-ONLY| WT1_Env
    BaseVenv -.->|Python.exe & Site-Packages READ-ONLY| WT2_Env
    BaseVenv -.->|Python.exe & Site-Packages READ-ONLY| WT_Integ

    WT1_Agent -->|Evidence Report + Branch PR| Integrator
    WT2_Agent -->|Evidence Report + Branch PR| Integrator
    Integrator --> GatedVerification
    GatedVerification -->|Чистый Merge| MainBranch
```

### Принцип разделения хранилища Git:
- **Общий `.git/objects`:** Все воркдеревья используют единую базу объектов Git через механизм `commondir`. Это экономит дисковое пространство и исключает дублирование истории.
- **Изолированный `index`:** Каждое воркдерево имеет собственный файл индекса `.git/worktrees/<name>/index`. Команды `git add`, `git commit` и `git status` работают в собственном пространстве и **не блокируют** соседние воркдеревья.
- **Файл-указатель `.git`:** Внутри рабочей папки воркдерева создается текстовый файл `.git` (не каталог!), содержащий строку вида:
  ```text
  gitdir: ${MUSICPOWER_ROOT}/.git/worktrees/<name>
  ```

---

## 3. Анализ рисков и механизмы файловых блокировок Windows (NTFS)

### 3.1. Поведение Git и блокировки `.git`
| Операция Git | Затрагиваемые файлы | Риск коллизии | Меры предотвращения |
| :--- | :--- | :--- | :--- |
| `git status`, `git diff` | `.git/worktrees/<name>/index` | Отсутствует | Полная изоляция индексов между воркдеревьями. |
| `git add`, `git commit` | `.../<name>/index.lock`, `.git/objects/` | Минимальный | Индексы изолированы. Запись объектов атомарна. |
| `git checkout <branch>` | `.git/HEAD`, `.git/refs/` | **КРИТИЧЕСКИЙ** | **Запрещен одновременный checkout одной ветки** в двух воркдеревьях. Git выбросит `fatal: '<branch>' is already checked out`. |
| `git gc`, `git prune` | `.git/objects/*`, `packed-refs` | **КАТАСТРОФИЧЕСКИЙ** | Запрещен запуск сжатия и очистки базы Git во время параллельной работы. Автосжатие отключается: `git config gc.auto 0`. |
| `git worktree remove` | `.git/worktrees/<name>` | **ВЫСОКИЙ** | На Windows открытые дескрипторы (Cursor, PowerShell, индексатор) вызывают `WinError 32: sharing violation`. Перед удалением обязательно закрыть окно Cursor. |

### 3.2. Файловые блокировки NTFS на бинарные ассеты
В Windows ядро Win32 использует обязательную модель блокировок (`dwShareMode`).
- **SoundFonts (`soundfonts/*.sf2`):** Бинарные банки сэмплов могут открываться си-библиотекой FluidSynth монопольно, если не передан флаг совместного чтения.
- **MediaPipe модели (`models/*.task`):** Нейросетевые графы MediaPipe.
- **Медиафайлы (`data/samples/`, тестовые `.wav`, `.mp4`):**

**Правила защиты от WinError 32:**
1. Все общие бинарные ассеты трактуются как **СТРОГО READ-ONLY**. Никакой агент не имеет права перезаписывать или перемещать общие ассеты в процессе работы.
2. Тесты, требующие модификации файлов, **обязаны** использовать фикстуру pytest `tmp_path` (изолированный каталог в `%TEMP%`).
3. При обращении к статическим файлам из Python обязательно использовать менеджер контекста `with open(..., 'rb') as f:`, предотвращая утечки дескрипторов файлов.

---

## 4. Изоляция Python и тестовой инфраструктуры

### 4.1. Общее виртуальное окружение (`.venv`)
Интерпретатор `${MUSICPOWER_ROOT}\.venv\Scripts\python.exe` разделяется между всеми воркдеревьями.
- **Безопасность параллельного чтения:** Параллельный запуск процессов `python.exe` для чтения пакетов из `Lib/site-packages` **полностью безопасен** в Windows.
- **СТРОЖАЙШИЙ ЗАПРЕТ НА МОДИФИКАЦИЮ:** Категорически запрещено выполнять `pip install`, `pip uninstall`, `pip install -e .` или сборку пакетов (`hatchling build`) во время параллельных сессий. На Windows запущенный процесс блокирует используемые `.pyd`/`.dll` файлы (например, `cv2.pyd`, `PySide6.QtCore.pyd`), попытка перезаписать их в `.venv` приводит к `PermissionError: [WinError 5] Access is denied` и разрушению окружения.

### 4.2. Конфликты генерации байткода (`__pycache__` / `.pyc`)
По умолчанию интерпретатор компилирует исходники в `.pyc` файлы в каталогах `__pycache__`.
- При параллельном запуске тестов двумя процессами возможна гонка: Process 1 начинает писать `.pyc`, Process 2 пытается его открыть/прочитать -> падение с `PermissionError: [WinError 32]`.
- **Решение:** Во всех терминалах воркдеревьев принудительно активируется:
  ```powershell
  $env:PYTHONDONTWRITEBYTECODE = "1"
  ```
  Это гарантирует нулевую генерацию `.pyc` и 100% отсутствие блокировок байткода.

### 4.3. Изоляция кэша pytest (`.pytest_cache`)
По умолчанию `pytest` сохраняет метаданные прогона (`v/cache/lastfailed`, `stepwise`) в директорию `.pytest_cache`.
- Если pytest запускается из воркдерева, он по умолчанию создает локальный `.pytest_cache` внутри корня воркдерева.
- Для предотвращения любых сбоев и ускорения верификации применяется конфигурационный флаг:
  ```powershell
  $env:PYTEST_ADDOPTS = "-o cache_dir=.pytest_cache -p no:cacheprovider"
  ```
  Флаг `-p no:cacheprovider` полностью отключает дисковую запись кэша повторных падений, устраняя дисковый I/O оверхед на Windows.

### 4.4. Гарантия правильного пути импорта (`PYTHONPATH`)
Чтобы агент в воркдереве тестировал именно свой локальный код, а не код из канонического репозитория или старый кэш:
```powershell
$env:PYTHONPATH = "$PWD\src"
```

### 4.5. Изоляция аудио (FluidSynth) и GUI (PySide6)
1. **Аудиодрайвер FluidSynth:**
   - На Windows аудиодрайверы (WASAPI, DirectSound) не поддерживают одновременный монопольный захват аудиоустройства несколькими процессами. Попытка параллельно запустить реальный `FluidSynthAudioEngine` приведет к сбою инициализации аудиоподсистемы (`fluid_synth_start` returns -1).
   - **Стандарт MusicPower:** Все параллельные тесты используют контрактный мок `FakeSynth` (см. `tests/test_music_audio.py`). Физический вывод звука в динамики в параллельных ветках отключен.
2. **PySide6 / Qt GUI:**
   - Параллельный запуск реальных GUI-окон на Windows вызывает конфликт очередей сообщений Windows, перехват фокуса (focus stealing) и искажение результатов тестов `QTest.mouseClick` / `keyClick`.
   - **Обязательные переменные для тестов GUI:**
     ```powershell
     $env:QT_QPA_PLATFORM = "offscreen"
     $env:QT_QPA_FONTDIR = "$env:WINDIR\Fonts"
     ```
     В режиме `offscreen` рендеринг происходит в оперативную память без обращения к оконному серверу Windows, что обеспечивает полную изоляцию и потокобезопасность тестов.

---

## 5. Чек-лист предварительной настройки нового Worktree

Каждый раз при создании нового воркдерева для агента должен быть выполнен следующий протокол:

### Шаг 1. Создание воркдерева (выполняется из канонического репозитория)
```powershell
# В терминале ${MUSICPOWER_ROOT}:
$TASK_NAME = "musicpower-feat-audio"
$BRANCH_NAME = "agent-b/music-audio-filter"
$BASE_COMMIT = "main"  # или конкретный commit SHA

git worktree add "${USER_HOME}\.codex\worktrees\$TASK_NAME\MusicPower" -b $BRANCH_NAME $BASE_COMMIT
```

### Шаг 2. Инициализация терминала в воркдереве
В открытом окне Cursor / PowerShell для созданного воркдерева выполнить скрипт настройки окружения:
```powershell
# Переход в корень воркдерева
Set-Location "${USER_HOME}\.codex\worktrees\$TASK_NAME\MusicPower"

# 1. Запрет компиляции байткода (защита от гонок NTFS)
$env:PYTHONDONTWRITEBYTECODE = "1"

# 2. Приоритетный путь импорта к текущему воркдереву
$env:PYTHONPATH = "$PWD\src"

# 3. Offscreen режим для тестов PySide6
$env:QT_QPA_PLATFORM = "offscreen"
$env:QT_QPA_FONTDIR = "$env:WINDIR\Fonts"

# 4. Изоляция и отключение кэша pytest
$env:PYTEST_ADDOPTS = "-o cache_dir=.pytest_cache -p no:cacheprovider"

# Путь к каноническому интерпретатору
$PYTHON = "${MUSICPOWER_ROOT}\.venv\Scripts\python.exe"
```

### Шаг 3. Pre-Flight верификация изолированного окружения
```powershell
# Проверка: Python должен импортировать исходники именно из этого воркдерева!
& $PYTHON -c "import musicpower; print('Import source:', musicpower.__file__)"

# Экспресс-прогон базовых тестов
& $PYTHON -m pytest -q tests/test_packaging.py tests/test_models.py
```
*Критерий успеха:* `Import source` указывает строго на текущее воркдерево, тесты завершаются с кодом 0.

---

## 6. Правила запуска нескольких сессий Cursor

Для эффективной работы без конкуренции между IDE-процессами:

1. **Раздельные окна (Individual Workspaces):**
   - Каждое окно Cursor открывает **только** свою директорию воркдерева:
     `File -> Open Folder -> ${USER_HOME}\.codex\worktrees\<task-name>\MusicPower`.
   - Запрещено открывать корневую директорию `${USER_HOME}\.codex\worktrees\` как единый workspace (это перегрузит Language Server и вызовет путаницу в git-интеграции).

2. **Настройки рабочей области воркдерева (`.vscode/settings.json`):**
   В каждом воркдереве рекомендуется зафиксировать интерпретатор:
   ```json
   {
     "python.defaultInterpreterPath": "${MUSICPOWER_ROOT}\\.venv\\Scripts\\python.exe",
     "python.terminal.activateEnvironment": false,
     "python.analysis.extraPaths": ["./src"],
     "git.detectSubmodules": false
   }
   ```

3. **Изоляция встроенных терминалов:**
   - Все команды запускаются строго через встроенный терминал данного окна Cursor, в котором выполнен скрипт из Шага 2.
   - Запрещено выполнять команды для Worktree 1 из терминала Worktree 2.

4. **Процедура освобождения дескрипторов перед завершением:**
   - Перед удалением воркдерева необходимо:
     1. Закрыть все процессы Python и тестов в окне.
     2. Закрыть само окно Cursor (`File -> Close Window`).
     3. Выполнить удаление из канонического репозитория:
        ```powershell
        git worktree remove "${USER_HOME}\.codex\worktrees\$TASK_NAME\MusicPower"
        ```

---

## 7. Матрица разделения задач (Strict Domain Boundary)

Для исключения «фиктивной работы» и тупиковых конфликтов слияния вводится строгая матрица доменных границ:

| Домен проекта | Зона ответственности (Пути) | Зависимости | Правила параллелизма |
| :--- | :--- | :--- | :--- |
| **Domain A: Vision** | `src/musicpower/vision/`<br>`tests/test_tracker.py`, `test_capture.py` | MediaPipe, OpenCV | **Независимый домен.** Можно разрабатывать параллельно с аудио/GUI при неизменном формате кадров/координат. |
| **Domain B: Audio Engine** | `src/musicpower/music/`<br>`tests/test_music_*.py` | pyFluidSynth, NumPy | **Независимый домен.** Реализация синтезаторов, ладов, контроллеров. Требует моков `FakeSynth`. |
| **Domain C: Gesture / ML** | `src/musicpower/gesture/`<br>`tests/test_gesture_*.py` | scikit-learn | **Полузависимый домен.** Принимает координаты из Vision, выдает команды в Audio. Разрабатывается против зафиксированных структур данных. |
| **Domain D: GUI / Presentation** | `src/musicpower/gui/`<br>`tests/test_gui_*.py` | PySide6 | **Потребитель интерфейсов.** Зависит от моделей данных. Разрабатывается ТОЛЬКО против замороженного контракта. |
| **Domain E: Infra / Docs / Scripts** | `docs/`, `scripts/`, `pyproject.toml` | Инструменты сборки | **Вспомогательный домен.** Документация и исследовательские скрипты параллелятся всегда. `pyproject.toml` — только через координатора. |

### 7.1. Классификация сценариев

#### ❌ КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО (Anti-Patterns):
1. **Одновременная правка контракта и потребителя:** Агент 1 меняет сигнатуры в `src/musicpower/music/models.py`, а Агент 2 параллельно пишет GUI в `src/musicpower/gui/main_window.py`.
   *Последствие:* 100% несовместимость, фиктивная работа Агента 2, срыв интеграции.
2. **Параллельная модификация общих конфигураций:** Одновременная правка `pyproject.toml` или `.gitignore` двумя агентами.
3. **Параллельное редактирование общего файла тестов:** Например, одновременное добавление разных тестов в `tests/test_music_runtime.py`.

####  РАЗРЕШЕНО И РЕКОМЕНДОВАНО:
1. **Независимые фичи (Disjoint Domains):**
   - Агент B в `worktree-1`: разработка аудиофильтра в `src/musicpower/music/audio.py`.
   - Агент E в `worktree-2`: подготовка документации курсовой работы / регламентов в `docs/`.
2. **Разработка против замороженного контракта (Freeze Contract):**
   - На этапе подготовки Координатор фиксирует коммит с неизменяемым интерфейсом (Dataclasses, сигнатуры методов) в `src/musicpower/music/models.py`.
   - Агент B в `worktree-1`: реализует внутреннюю логику генерации звука.
   - Агент D в `worktree-2`: реализует виджет отображения нот в GUI, используя зафиксированные модели.
3. **Параллельный исследовательский прототип (Spike Agent):**
   - Исследовательский агент в `worktree-spike` создает прототип в `scratch/` или отчет в `docs/research/`, пока рабочий агент реализует утвержденный бэкенд.

---

## 8. Протокол координации и слияния (Merge & QA Protocol)

### 8.1. Процедура сдачи артефактов (Evidence Reports)
Каждый агент по завершении работы фиксирует результаты в уникальном изолированном отчете.
- **Путь отчета:** `docs/agent-reports/<milestone>-agent-<id>-<task>.md`
  *(Пример: `docs/agent-reports/v1.1-agent-b-audio-filter.md`)*
- **Запрет на перезапись:** Агенты **не имеют права** редактировать файлы отчетов других агентов или общий файл `acceptance.md`.
- **Содержимое обязательного отчета:**
  1. Статус задачи (`DONE`).
  2. Хеш коммита реализации (HEAD SHA).
  3. Полный вывод тестового шлюза (`pytest -q`): количество пройденных тестов и время выполнения.
  4. Список измененных/добавленных файлов.
  5. SHA256 контрольные суммы ключевых файлов артефактов.

### 8.2. Порядок валидации и слияния (Sequential Gated Integration)
Слияние параллельных веток выполняет **только Агент-Интегратор (Agent I / E)** или Технический Координатор. Прямой `merge` разработчиками строго запрещен.

Слияние выполняется **строго последовательно** по следующему пошаговому алгоритму:

```mermaid
sequenceDiagram
    autonumber
    actor C as Координатор / Интегратор (Agent I)
    participant B as Ветка Feature B (Agent B)
    participant D as Ветка Feature D (Agent D)
    participant Gate as Верификационный шлюз (Pytest)
    participant Target as Интеграционная ветка / Main

    C->>Target: Создание интеграционной ветки (agent-i/v1.1-integration)
    C->>B: Анализ отчета Agent B и SHA коммита
    C->>Target: git merge --no-ff <Commit_B>
    C->>Gate: Прогон шлюза Gate 1 (Регрессия B)
    alt Gate 1 FAILED
        C->>B: Откат мерджа, возврат на доработку Агенту B
    else Gate 1 PASSED
        C->>D: Анализ отчета Agent D и SHA коммита
        C->>Target: git merge --no-ff <Commit_D>
        C->>Gate: Прогон шлюза Gate 2 (Интеграционная регрессия B + D)
        alt Gate 2 FAILED
            C->>D: Локализация конфликта, возврат Агенту D
        else Gate 2 PASSED
            C->>Target: Фиксация Acceptance Report
            C->>Target: Merge в релизную ветку
        end
    end
```

### 8.3. Пошаговые команды интегратора для слияния двух веток

```powershell
# Выполняется в выделенном воркдереве интегратора:
Set-Location "${USER_HOME}\.codex\worktrees\musicpower-integration\MusicPower"

# 1. Синхронизация и создание интеграционной ветки от baseline
git fetch origin
git checkout -b agent-i/v1.1-integration origin/main

# 2. Интеграция первой ветки (например, бэкенд Audio)
git merge --no-ff agent-b/music-audio-filter -m "merge: integrate Audio Filter feature from Agent B"

# 3. Запуск шлюза Gate 1
$env:PYTHONDONTWRITEBYTECODE="1"; $env:PYTHONPATH="$PWD\src"; $env:QT_QPA_PLATFORM="offscreen"
& "${MUSICPOWER_ROOT}\.venv\Scripts\python.exe" -m pytest -q

# 4. Если Gate 1 успешен, интеграция второй ветки (например, GUI)
git merge --no-ff agent-d/music-gui-controls -m "merge: integrate GUI Controls from Agent D"

# 5. Запуск комплексного шлюза Gate 2
& "${MUSICPOWER_ROOT}\.venv\Scripts\python.exe" -m pytest -q
& "${MUSICPOWER_ROOT}\.venv\Scripts\python.exe" -m pip check

# 6. Формирование финального отчета acceptance и публикация
git commit --allow-empty -m "chore: accept v1.1 integration milestone"
git push origin agent-i/v1.1-integration
```

---

## 9. Список строгих запретов (Red Flags)

Нарушение любого из следующих правил приводит к немедленной остановке работы и аннулированию результатов агента:

1. ❌ **RED FLAG 1: Модификация общего `.venv`**
   Запуск `pip install`, `pip uninstall`, `pip install -e .` из воркдерева. Разрушает окружение для всех параллельных сессий.
2. ❌ **RED FLAG 2: Прямой пуш или мерж в защищенные ветки**
   Любые прямые операции слияния (`git merge`) в `main`, `v1.0`, `b1` минуя протокол интегратора.
3. ❌ **RED FLAG 3: Одновременный checkout одной ветки**
   Попытка переключиться на ветку, уже открытую в другом воркдереве.
4. ❌ **RED FLAG 4: Запуск тяжелых операций обслуживания Git**
   Выполнение `git gc`, `git prune`, `git repack` во время параллельной работы.
5. ❌ **RED FLAG 5: Запуск GUI-тестов без Offscreen платформы**
   Прогон тестов PySide6 без `$env:QT_QPA_PLATFORM = "offscreen"`. Приводит к focus stealing и сбоям UI-тестов.
6. ❌ **RED FLAG 6: Перезапись чужих evidence-отчетов**
   Редактирование файлов отчетов других агентов в `docs/agent-reports/`.
7. ❌ **RED FLAG 7: Ручное удаление папки воркдерева через Проводник**
   Удаление папки без команды `git worktree remove` оставляет поврежденные метаданные в `.git/worktrees/`.
8. ❌ **RED FLAG 8: Работа без переменной `PYTHONDONTWRITEBYTECODE=1`**
   Приводит к скрытым ошибкам `WinError 32` при конкурентной компиляции `.pyc`.

---

## 10. Аппаратный лимит одновременных агентов (Concurrency Capacity)

На типовой рабочей станции Windows 11:
- Процесс Cursor (IDE, Electron, Language Server, File Watcher): ~1.5 ГБ RAM на экземпляр.
- Процесс тестирования MusicPower (Python, PySide6, MediaPipe, OpenCV): ~0.8–1.2 ГБ RAM на сессию.
- Дисковая подсистема NTFS: высокая нагрузка при одновременном поиске и чтении файлов.

**Рекомендуемый одновременный лимит:**
**Максимум 3–4 одновременных активных агента**:
- 2 агента разработки независимых фич (например, Audio + GUI).
- 1 исследовательский / вспомогательный агент (Spike / Docs / CI).
- 1 координатор / интегратор (Acceptance / Gated Merge).

Превышение лимита в 4 одновременных агента приводит к деградации отзывчивости Windows, троттлингу ввода-вывода и риску превышения лимитов памяти.
