"""Russian participant copy and rendering, using synthetic frames only."""

from dataclasses import FrozenInstanceError
import importlib
from pathlib import Path
import tomllib
from types import SimpleNamespace

import numpy as np
from PIL import ImageDraw, ImageFont
import pytest

from musicpower import collect_dataset as cli
from musicpower.gesture import GestureLabel
from musicpower.gesture_ml.collector import (
    CollectionBlock, CollectorController, CollectorState, default_collection_plan,
)
from musicpower.gesture_ml.models import KNOWN_CONDITIONS, UNKNOWN_CONDITIONS


def arguments():
    return SimpleNamespace(participant="P01", session="S01")


def control(label=GestureLabel.OPEN_PALM, condition="NEAR_FRONT",
            state=CollectorState.IDLE_BLOCK, accepted=0, total=0):
    block = None if state is CollectorState.SESSION_COMPLETE else CollectionBlock(
        label, condition, 10 if label is GestureLabel.UNKNOWN else 6,
    )
    return SimpleNamespace(current_block=block, state=state, accepted_count=accepted,
                           total_accepted=total, total_target=150)


def copy_text(current):
    return "\n".join(cli._build_ui_copy(arguments(), current).lines)


@pytest.mark.parametrize("label,display", [
    (GestureLabel.OPEN_PALM, "ОТКРЫТАЯ ЛАДОНЬ"),
    (GestureLabel.FIST, "КУЛАК"),
    (GestureLabel.VICTORY, "ЗНАК «V»"),
    (GestureLabel.INDEX_UP, "УКАЗАТЕЛЬНЫЙ ПАЛЕЦ ВВЕРХ"),
    (GestureLabel.UNKNOWN, "ДРУГОЙ ЖЕСТ"),
])
def test_all_gestures_have_russian_display_names(label, display):
    condition = "THREE_FINGERS" if label is GestureLabel.UNKNOWN else "MID_FRONT"
    assert f"Жест: {display}" in copy_text(control(label, condition))


@pytest.mark.parametrize("condition,position,rotation,instruction", [
    ("NEAR_FRONT", "БЛИЗКО К КАМЕРЕ", "ПРЯМО К КАМЕРЕ",
     "Поднесите руку ближе к камере. Вся кисть и пальцы должны оставаться видны."),
    ("MID_FRONT", "СРЕДНЕЕ РАССТОЯНИЕ", "ПРЯМО К КАМЕРЕ",
     "Держите руку на удобном среднем расстоянии."),
    ("FAR_FRONT", "ДАЛЬШЕ ОТ КАМЕРЫ", "ПРЯМО К КАМЕРЕ",
     "Отведите руку дальше, но оставьте всю кисть в кадре."),
    ("MID_LEFT", "СРЕДНЕЕ РАССТОЯНИЕ", "СЛЕГКА ВЛЕВО",
     "Поверните саму кисть влево, а не переносите руку в левую часть кадра."),
    ("MID_RIGHT", "СРЕДНЕЕ РАССТОЯНИЕ", "СЛЕГКА ВПРАВО",
     "Поверните саму кисть вправо, а не переносите руку в правую часть кадра."),
    ("THREE_FINGERS", None, None, "Покажите любые три вытянутых пальца."),
    ("MIDDLE_ONLY", None, None, "Оставьте вытянутым только средний палец."),
    ("OTHER_UNSUPPORTED", None, None,
     "Покажите любой другой жест, кроме четырёх основных жестов MusicPower."),
])
def test_all_conditions_explain_requested_action(condition, position, rotation, instruction):
    label = GestureLabel.UNKNOWN if position is None else GestureLabel.FIST
    text = copy_text(control(label, condition))
    assert instruction in text
    if position is not None:
        assert f"Положение: {position}" in text
        assert f"Поворот кисти: {rotation}" in text


@pytest.mark.parametrize("block", default_collection_plan())
def test_protocol_codes_stay_internal_for_every_block(block):
    text = copy_text(control(block.label, block.condition))
    for code in tuple(label.value for label in GestureLabel) + KNOWN_CONDITIONS + UNKNOWN_CONDITIONS:
        assert code not in text
    for obsolete in ("Participant:", "Session:", "Gesture:", "Condition:", "Status:"):
        assert obsolete not in text
    assert "cm" not in text and "degrees" not in text


def test_initial_copy_has_identity_progress_and_readiness():
    text = copy_text(CollectorController())
    for expected in ("Участник: P01", "Сессия: S01", "ОТКРЫТАЯ ЛАДОНЬ",
                     "БЛИЗКО", "ПРЯМО", "Записано: 0 / 6", "Всего: 0 / 150",
                     "ЧТО НУЖНО СДЕЛАТЬ", "Нажмите ENTER, когда будете готовы.",
                     "ENTER — начать запись", "Q / Esc — выйти"):
        assert expected in text
    assert "Space" not in text


@pytest.mark.parametrize("state,total,status,hint", [
    (CollectorState.IDLE_BLOCK, 0, "ПАУЗА — ПОДГОТОВЬТЕСЬ К ЗАПИСИ",
     "Нажмите ENTER, когда будете готовы."),
    (CollectorState.IDLE_BLOCK, 6, "ПРЕДЫДУЩИЙ БЛОК ЗАВЕРШЁН",
     "Нажмите ENTER, когда будете готовы."),
    (CollectorState.COLLECTING_WINDOW, 0, "ИДЁТ ЗАПИСЬ",
     "Держите указанный жест. Можно слегка менять положение кисти, но не двигайте рукой слишком резко."),
    (CollectorState.COOLDOWN, 1, "ОБРАЗЕЦ СОХРАНЁН — ПОДОЖДИТЕ", None),
    (CollectorState.REJECTED_NO_HAND, 0, "КИСТЬ ПЛОХО ВИДНА",
     "Покажите кисть полностью и не закрывайте пальцы."),
    (CollectorState.REJECTED_UNSTABLE, 0, "СЛИШКОМ СИЛЬНОЕ ДВИЖЕНИЕ",
     "Двигайте кистью медленнее и плавнее."),
    (CollectorState.SESSION_COMPLETE, 150, "СЕССИЯ ЗАВЕРШЕНА",
     "Все необходимые образцы записаны."),
])
def test_state_copy_is_russian_and_actionable(state, total, status, hint):
    view = cli._build_ui_copy(arguments(), control(state=state, total=total))
    assert view.status == status
    assert view.hint == hint
    if state is not CollectorState.IDLE_BLOCK:
        assert "Нажмите ENTER, когда будете готовы." not in view.lines


def test_copy_is_immutable_and_does_not_change_protocol_or_controller():
    current = CollectorController()
    before = (current.state, current.current_block, current.block_counts, current.total_target)
    view = cli._build_ui_copy(arguments(), current)
    assert cli._build_ui_copy(arguments(), current) == view
    with pytest.raises(FrozenInstanceError):
        view.status = "changed"
    assert (current.state, current.current_block, current.block_counts, current.total_target) == before
    assert current.current_block.label.value == "OPEN_PALM"
    assert current.current_block.condition == "NEAR_FRONT"
    assert len(default_collection_plan()) == 23 and current.total_target == 150


@pytest.fixture
def fonts():
    return cli._load_ui_fonts()


def test_pillow_is_a_direct_bounded_dependency():
    project = Path(cli.__file__).resolve().parents[2] / "pyproject.toml"
    config = tomllib.loads(project.read_text(encoding="utf-8"))
    assert "Pillow>=11,<13" in config["project"]["dependencies"]


def test_render_preserves_camera_pixels_channels_and_input(fonts):
    y, x = np.indices((120, 640))
    bgr = np.stack((x % 256, y % 256, (x + 2 * y + 97) % 256), axis=-1).astype(np.uint8)
    before = bgr.copy()
    image = cli._render_overlay(bgr, arguments(), CollectorController(), fonts)
    assert image.dtype == np.uint8 and image.ndim == 3 and image.shape[2] == 3
    assert image.shape[1] == 640 and image.shape[0] > 120
    np.testing.assert_array_equal(image[:120], before)
    np.testing.assert_array_equal(bgr, before)
    assert not np.shares_memory(image, bgr)
    np.testing.assert_array_equal(cli._render_overlay(bgr, arguments(), CollectorController(), fonts), image)


@pytest.mark.parametrize("condition", KNOWN_CONDITIONS + UNKNOWN_CONDITIONS)
def test_pillow_receives_cyrillic_and_wraps_in_panel_without_opencv_text(monkeypatch, fonts, condition):
    drawn = []
    actual_text = ImageDraw.ImageDraw.text

    def spy(draw, xy, text, *args, **kwargs):
        drawn.append((xy, text, draw.textbbox(xy, text, font=kwargs["font"], anchor=kwargs["anchor"])))
        return actual_text(draw, xy, text, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("Participant Cyrillic must not be rendered with cv2.putText")

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    monkeypatch.setattr(cli.cv2, "putText", forbidden)
    label = GestureLabel.UNKNOWN if condition in UNKNOWN_CONDITIONS else GestureLabel.INDEX_UP
    current = control(label, condition, CollectorState.COLLECTING_WINDOW)
    bgr = np.full((100, 320, 3), (7, 53, 221), np.uint8)
    output = cli._render_overlay(bgr, arguments(), current, fonts)
    assert output.shape[1] == 320 and drawn
    assert "ЧТО НУЖНО СДЕЛАТЬ" in "\n".join(text for _, text, _ in drawn)
    assert any(any("А" <= char <= "я" or char in "Ёё" for char in text) for _, text, _ in drawn)
    for (x, y), text, (left, top, right, bottom) in drawn:
        assert y >= bgr.shape[0], text
        assert 0 <= left <= right <= output.shape[1], text
        assert bgr.shape[0] <= top <= bottom <= output.shape[0], text
    np.testing.assert_array_equal(output[:100], bgr)


def test_rendering_multiple_frames_never_loads_fonts(monkeypatch, fonts):
    def forbidden(*args, **kwargs):
        pytest.fail("Font loading belongs to session preflight, not frame rendering")

    monkeypatch.setattr(ImageFont, "truetype", forbidden)
    for marker in range(3):
        cli._render_overlay(np.full((100, 640, 3), marker, np.uint8), arguments(), control(), fonts)


def test_font_candidates_follow_windows_order_and_bold_falls_back(monkeypatch, fonts, tmp_path):
    calls = []

    def load(path, size):
        calls.append(Path(path).name)
        if Path(path).name in ("segoeui.ttf", "segoeuib.ttf"):
            raise OSError("synthetic unavailable font")
        return fonts.normal

    monkeypatch.setenv("WINDIR", str(tmp_path))
    monkeypatch.setattr(ImageFont, "truetype", load)
    resolved = cli._load_ui_fonts()
    assert calls[:2] == ["segoeui.ttf", "arial.ttf"]
    assert "calibri.ttf" not in calls and "segoeuib.ttf" in calls
    assert resolved.normal is resolved.emphasis is resolved.title is fonts.normal


def test_font_candidates_reject_missing_cyrillic_glyphs(monkeypatch, fonts):
    # A font that gives the same replacement glyph for every character is
    # loadable but cannot render Russian. No platform font file is modified.
    unsupported = SimpleNamespace(getmask=lambda text: fonts.normal.getmask("?"))
    monkeypatch.setattr(ImageFont, "truetype", lambda *args, **kwargs: unsupported)
    with pytest.raises(cli._CollectorError, match="шрифт.*кириллицы"):
        cli._load_ui_fonts()


def test_missing_font_fails_cleanly_before_camera_or_tracker(monkeypatch, tmp_path, capsys):
    from test_gesture_ml_collector import runtime

    probe = runtime(monkeypatch, tmp_path, [], [])

    def unavailable(*args, **kwargs):
        raise OSError("synthetic missing Windows fonts")

    monkeypatch.setattr(ImageFont, "truetype", unavailable)
    assert cli.main(probe.argv) != 0
    assert "Не найден системный шрифт с поддержкой кириллицы." in capsys.readouterr().err
    assert probe.camera_constructed == probe.tracker_constructed == probe.camera_started == 0
    assert probe.destroyed == 1


def test_font_resources_loaded_once_before_camera_and_reused_by_runtime(monkeypatch, tmp_path):
    from test_gesture_ml_collector import runtime

    actual_render, actual_loader = cli._render_overlay, cli._load_ui_fonts
    probe = runtime(monkeypatch, tmp_path, [None, None, None], [-1, -1, 27])
    events, rendered, font_calls = [], [], []
    actual_truetype = ImageFont.truetype

    def load_font(*args, **kwargs):
        font_calls.append(args)
        return actual_truetype(*args, **kwargs)

    def resources():
        events.append("fonts")
        result = actual_loader()
        probe.font_count_at_start = len(font_calls)
        return result

    actual_camera = cli.LatestFrameCamera

    def camera(index):
        events.append("camera")
        return actual_camera(index)

    def render(bgr, args, current, resources):
        rendered.append(resources)
        return actual_render(bgr, args, current, resources)

    monkeypatch.setattr(ImageFont, "truetype", load_font)
    monkeypatch.setattr(cli, "_load_ui_fonts", resources)
    monkeypatch.setattr(cli, "LatestFrameCamera", camera)
    monkeypatch.setattr(cli, "_render_overlay", render)
    assert cli.main(probe.argv) == 0
    assert events == ["fonts", "camera"]
    assert len(font_calls) == probe.font_count_at_start > 0
    assert len(rendered) == 3 and all(item is rendered[0] for item in rendered)
    assert probe.camera_closed == probe.tracker_closed == probe.destroyed == 1


def test_import_loads_no_fonts(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Import must not allocate font resources")

    monkeypatch.setattr(ImageFont, "truetype", forbidden)
    importlib.reload(cli)
