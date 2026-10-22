# Запрошенное разрешение: единственная дополнительная граница B3

STATUS = PROPOSED / NOT APPROVED / NOT IMPLEMENTED

## Причина остановки

Пользователь требует одновременно использовать существующий B2
GestureActionMapper и не изменять frozen B2 mapper/controller. Принятый mapper
предоставляет только конструктор `GestureActionMapper(profile)` и внутри
безусловно вызывает `validate_air_profile(profile)`.

Точная зависимость в `src/musicpower/music/actions.py`:

- строки 19–22: allowlist содержит шесть Air-действий, без PLAY_NOTE;
- строки 34–35: validator отклоняет любой mode, кроме AIR_INSTRUMENT;
- строки 68–72: публичный конструктор всегда использует этот validator.

Валидный B1 GESTURE_PAD/PLAY_NOTE профиль воспроизводимо отклоняется с
`$.mode: unsupported by B2 Air runtime`. Это штатное ограничение B2, не regression.
B1 schema выражает требуемую ноту, инструмент, duration/repeat и не нуждается
в изменении для этого случая.

## Минимальная рекомендуемая amendment

Разрешить additive opt-in изменение только
`src/musicpower/music/actions.py` в существующем worktree:

```python
from typing import Callable

class GestureActionMapper:
    def __init__(
        self,
        profile: ProfileConfig,
        *,
        capability_validator: Callable[[ProfileConfig], ProfileConfig] = validate_air_profile,
    ) -> None:
        self._profile = capability_validator(profile)
        self._bindings = {binding.gesture: binding.action for binding in profile.bindings}
        self.reset()
```

Это предложение для review, не применённая правка. Новый Pad runtime в разрешённом
`pad.py` передавал бы собственный строгий capability validator. Профиль JSON не
может выбирать callback или выдавать себе capabilities. Validator обязан проверить
B1 structural/semantic validity и только реально реализованные B3 capabilities.

Default constructor, validate_air_profile, Air allowlist, update/reset и поведение
Air остаются прежними. Поле mapped playing_gate сохраняет существующий смысл Air;
Pad controller владеет собственными голосами/GATE/repeat по actions/transition и
временным deadlines. Frozen B1, B2 controller и старые assertions не меняются.

## Проверки после отдельного разрешения

- Исходные B1/B2 tests и command-trace comparisons сохраняются без изменений.
- Новые tests в разрешённых B3 test files проверяют opt-in Pad validator,
  до-Start rejection неподдерживаемых действий и сохранение default Air rejection.
- Прежний B2 manifest остаётся историческим frozen input. Одобренный actions.py
  delta фиксируется отдельно в B3 authority/manifest с точным preimage/postimage;
  старый B2 manifest и отчёты не перезаписываются.
- Затем продолжается исходный B3 scope: channels, pad, scheduler, session, CLI и
  полный safety/compatibility regression. Никакого автоматического расширения.

NEXT_ACTION = Координатор разрешает или корректирует эту точную amendment.
