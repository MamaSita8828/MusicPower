"""Deterministic Russian HUD and font preflight; no bundled/system font required."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import cv2
import numpy as np
from PIL import ImageDraw, ImageFont
import pytest

from musicpower.music import hud
from musicpower.music.hud import MusicHudFonts, load_music_fonts, render_music_frame
from musicpower.music.models import (
    HandMode, HandRoles, INSTRUMENT_PROFILES, InstrumentId, MusicState, PitchMode,
    RoutedHands,
)
from musicpower.vision.models import HandFrame, normalize_landmarks


def state(**changes):
    baseline = MusicState(HandMode.TWO_HAND, HandRoles.NORMAL, InstrumentId.PIANO,
                          PitchMode.SCALE, False, None, None, None, 100, False, False)
    return replace(baseline, **changes)


def hand(x=0.3, *, outside=False):
    raw = np.zeros((21, 3), np.float32)
    raw[:, :2] = (x, 0.4)
    raw[9, 1] = 0.5
    if outside:
        raw[0, :2], raw[9, :2] = (-100, 100), (100, -100)
    return HandFrame(0.0, "Right", raw, normalize_landmarks(raw), raw[0])


@pytest.fixture
def fonts():
    # A deterministic Pillow raster font is only a test drawing resource.
    # Production preflight independently requires a Cyrillic Windows TTF.
    return MusicHudFonts(ImageFont.load_default(size=20), ImageFont.load_default(size=22),
                         ImageFont.load_default(size=18))


@pytest.fixture
def text_calls(monkeypatch):
    calls = []
    original = ImageDraw.ImageDraw.text

    def draw(self, xy, text, *args, **kwargs):
        calls.append((xy, text, kwargs.get("font")))
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", draw)
    return calls


def rendered_text(fonts, text_calls, **changes):
    render_music_frame(np.zeros((480, 640, 3), np.uint8), RoutedHands(None, None),
                       state(**changes), fonts)
    return " ".join(text for _, text, _ in text_calls)


class Mask(bytes):
    size = (10, 10)


class CyrillicFont:
    def __init__(self, path, size, *, cyrillic=True):
        self.path, self.size, self.cyrillic = path, size, cyrillic

    def getmask(self, text):
        return Mask(text.encode("utf-8") if self.cyrillic and text != "\u0378" else b"missing")


def fake_loader(calls, *, failing=(), cyrillic=True):
    def load(path, size):
        calls.append((Path(path).name, size))
        if Path(path).name in failing:
            raise OSError("unusable test font")
        return CyrillicFont(path, size, cyrillic=cyrillic)
    return load


def write_fonts(folder, names):
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_bytes(b"test font placeholder; injected loader only")


def test_font_bundle_is_frozen(fonts):
    with pytest.raises(FrozenInstanceError):
        fonts.normal = fonts.small


def test_font_preflight_prefers_segoe_and_loads_only_one_bundle(tmp_path):
    names = ("segoeui.ttf", "segoeuib.ttf", "arial.ttf", "arialbd.ttf", "calibri.ttf", "calibrib.ttf")
    write_fonts(tmp_path, names)
    calls = []
    bundle = load_music_fonts(tmp_path, font_loader=fake_loader(calls))
    assert isinstance(bundle, MusicHudFonts)
    assert [name for name, _ in calls] == ["segoeui.ttf", "segoeuib.ttf", "segoeui.ttf"]
    assert len({id(bundle.normal), id(bundle.bold), id(bundle.small)}) == 3


@pytest.mark.parametrize("regular,bold", [("arial.ttf", "arialbd.ttf"), ("calibri.ttf", "calibrib.ttf")])
def test_font_preflight_falls_back_to_next_windows_family(tmp_path, regular, bold):
    write_fonts(tmp_path, ("segoeui.ttf", "segoeuib.ttf", regular, bold))
    calls = []
    bundle = load_music_fonts(tmp_path, font_loader=fake_loader(calls, failing=("segoeui.ttf",)))
    assert Path(bundle.normal.path).name == regular
    assert Path(bundle.bold.path).name == bold
    assert [name for name, _ in calls][-3:] == [regular, bold, regular]


def test_missing_bold_variant_can_use_regular_family(tmp_path):
    write_fonts(tmp_path, ("arial.ttf",))
    calls = []
    bundle = load_music_fonts(tmp_path, font_loader=fake_loader(calls))
    assert Path(bundle.bold.path).name == "arial.ttf" and len(calls) == 3


def test_default_font_root_uses_windir_once(tmp_path, monkeypatch):
    folder = tmp_path / "Windows/Fonts"
    write_fonts(folder, ("segoeui.ttf", "segoeuib.ttf"))
    monkeypatch.setenv("WINDIR", str(tmp_path / "Windows"))
    calls = []
    bundle = load_music_fonts(font_loader=fake_loader(calls))
    assert Path(bundle.normal.path).parent == folder
    assert len(calls) == 3


@pytest.mark.parametrize("problem", ["missing", "broken", "no_cyrillic"])
def test_no_usable_cyrillic_font_has_actionable_error(tmp_path, problem):
    if problem != "missing":
        write_fonts(tmp_path, ("segoeui.ttf", "segoeuib.ttf"))
    calls = []
    loader = fake_loader(calls, failing=("segoeui.ttf",) if problem == "broken" else (),
                         cyrillic=problem != "no_cyrillic")
    with pytest.raises(RuntimeError) as error:
        load_music_fonts(tmp_path, font_loader=loader)
    text = str(error.value).lower()
    assert str(tmp_path).lower() in text
    assert "cyrillic" in text or "кирил" in text
    assert "segoe" in text and "arial" in text and "calibri" in text


def test_two_hand_russian_copy(fonts, text_calls):
    text = rendered_text(fonts, text_calls)
    for required in ("Режим рук: ДВЕ РУКИ", "Инструмент: ФОРТЕПИАНО", "Режим высоты: ГАММА",
                     "Нота: —", "Громкость: 79%", "PLAY HAND: не обнаружена",
                     "EXPRESSION HAND: не обнаружена", "Состояние: ТИШИНА", "Q / Esc — выйти"):
        assert required in text
    assert all(word not in text for word in ("TWO_HAND", "NORMAL", "SCALE", "PIANO"))


def test_one_hand_russian_copy_and_fixed_expression(fonts, text_calls):
    text = rendered_text(fonts, text_calls, hand_mode=HandMode.ONE_HAND,
                         expression_hand_detected=True)
    assert "Режим рук: ОДНА РУКА" in text
    assert "Громкость: 79% (фиксированная)" in text
    assert "EXPRESSION HAND: не используется" in text
    assert "ONE_HAND" not in text


@pytest.mark.parametrize("profile", INSTRUMENT_PROFILES, ids=lambda profile: profile.id.value)
def test_all_accepted_russian_instrument_names_render(fonts, text_calls, profile):
    assert "Инструмент: " + profile.display_name_ru in rendered_text(
        fonts, text_calls, instrument=profile.id,
    )


@pytest.mark.parametrize("playing,text", [(True, "ИГРАЕТ"), (False, "ТИШИНА")])
def test_playing_state_comes_from_controller(fonts, text_calls, playing, text):
    assert "Состояние: " + text in rendered_text(fonts, text_calls, is_playing=playing)


@pytest.mark.parametrize("play,expression", [(True, True), (True, False), (False, True), (False, False)])
def test_detection_copy_uses_authoritative_state(fonts, text_calls, play, expression):
    text = rendered_text(fonts, text_calls, play_hand_detected=play, expression_hand_detected=expression)
    assert "PLAY HAND: " + ("обнаружена" if play else "не обнаружена") in text
    assert "EXPRESSION HAND: " + ("обнаружена" if expression else "не обнаружена") in text


@pytest.mark.parametrize("value,percent", [(0, 0), (100, 79), (127, 100), (-10, 0), (200, 100)])
def test_expression_display_converts_and_clamps_only_for_hud(fonts, text_calls, value, percent):
    assert f"Громкость: {percent}%" in rendered_text(fonts, text_calls, expression_value=value)


def test_scale_note_uses_display_note_without_pitch_derivation(fonts, text_calls, monkeypatch):
    import musicpower.music.pitch as pitch
    monkeypatch.setattr(pitch, "midi_note_name", lambda *args: pytest.fail("HUD recalculated a note"))
    text = rendered_text(fonts, text_calls, display_note="E4", active_note=84, cents_offset=32.4)
    assert "Нота: E4" in text and "cents" not in text


@pytest.mark.parametrize("cents,display", [(32.4, "+32"), (-18.4, "-18"), (0.0, "+0")])
def test_continuous_note_uses_controller_cents(fonts, text_calls, cents, display):
    text = rendered_text(fonts, text_calls, pitch_mode=PitchMode.CONTINUOUS,
                         display_note="G4", cents_offset=cents)
    assert "Режим высоты: ПЛАВНЫЙ" in text
    assert f"Нота: G4 {display} cents" in text
    assert "CONTINUOUS" not in text


def test_skeletons_use_raw_xy_and_distinct_role_colors(fonts, monkeypatch):
    from musicpower.vision.topology import HAND_CONNECTIONS
    lines, circles = [], []
    original_line, original_circle = cv2.line, cv2.circle

    def line(image, start, end, color, *args, **kwargs):
        lines.append((start, end, color))
        return original_line(image, start, end, color, *args, **kwargs)

    def circle(image, center, radius, color, *args, **kwargs):
        circles.append((center, color))
        return original_circle(image, center, radius, color, *args, **kwargs)

    monkeypatch.setattr(cv2, "line", line)
    monkeypatch.setattr(cv2, "circle", circle)
    play, expression = hand(0.2, outside=True), hand(0.8, outside=True)
    source = np.zeros((480, 640, 3), np.uint8)
    before = source.copy()
    result = render_music_frame(source, RoutedHands(play, expression), state(), fonts)
    assert len(lines) == 2 * len(HAND_CONNECTIONS) and len(circles) == 42
    play_color, expression_color = lines[0][2], lines[len(HAND_CONNECTIONS)][2]
    assert play_color != expression_color
    expected = np.rint(np.clip(play.raw_landmarks[:, :2], 0, 1) * (639, 479)).astype(int)
    assert [(start, end) for start, end, _ in lines[:len(HAND_CONNECTIONS)]] == [
        (tuple(expected[a]), tuple(expected[b])) for a, b in HAND_CONNECTIONS
    ]
    assert all(0 <= x <= 639 and 0 <= y <= 479 for center, _ in circles for x, y in [center])
    np.testing.assert_array_equal(source, before)
    assert not np.shares_memory(source, result)


@pytest.mark.parametrize("width,height", [(640, 480), (1280, 720), (320, 240)])
def test_output_is_independent_bgr_and_camera_area_is_preserved(fonts, width, height):
    source = np.full((height, width, 3), (17, 49, 93), np.uint8)
    result = render_music_frame(source, RoutedHands(None, None), state(), fonts)
    assert result.dtype == np.uint8 and result.ndim == 3 and result.shape[2] == 3
    assert result.shape[0] > height and result.shape[1] >= width
    np.testing.assert_array_equal(result[:height, :width], source)
    result[0, 0] = 0
    np.testing.assert_array_equal(source[0, 0], (17, 49, 93))


def test_render_reuses_supplied_fonts_without_loading_per_frame(fonts, monkeypatch):
    monkeypatch.setattr(ImageFont, "truetype", lambda *args, **kwargs: pytest.fail("font reloaded"))
    monkeypatch.setattr(hud, "load_music_fonts", lambda *args: pytest.fail("font bundle reloaded"))
    for _ in range(3):
        render_music_frame(np.zeros((480, 640, 3), np.uint8), RoutedHands(None, None), state(), fonts)
