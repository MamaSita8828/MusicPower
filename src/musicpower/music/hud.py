"""Stateless Russian music display with session-owned Windows font resources."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from musicpower.vision.topology import HAND_CONNECTIONS
from .models import HandMode, INSTRUMENT_PROFILES, MusicState, PitchMode, RoutedHands


_PLAY_COLOR = (90, 220, 75)  # BGR; deliberately distinct from Expression.
_EXPRESSION_COLOR = (230, 140, 240)
_FONT_FAMILIES = (("segoeui.ttf", "segoeuib.ttf"), ("arial.ttf", "arialbd.ttf"),
                  ("calibri.ttf", "calibrib.ttf"))
_RUSSIAN_ALPHABET = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"


@dataclass(frozen=True)
class MusicHudFonts:
    normal: ImageFont.FreeTypeFont
    bold: ImageFont.FreeTypeFont
    small: ImageFont.FreeTypeFont


def _require_cyrillic(font: ImageFont.FreeTypeFont) -> None:
    missing = font.getmask("\u0378")  # Unassigned Unicode code point: missing-glyph signature.
    signature = (missing.size, bytes(missing))
    for letter in _RUSSIAN_ALPHABET:
        mask = font.getmask(letter)
        pixels = bytes(mask)
        if not any(pixels) or (mask.size, pixels) == signature:
            raise ValueError("font does not provide the Russian Cyrillic alphabet")


def load_music_fonts(
    font_dir: Path | None = None, *,
    font_loader: Callable[..., ImageFont.FreeTypeFont] | None = None,
) -> MusicHudFonts:
    """Load one Cyrillic-capable system font bundle before opening the camera.

    Prefer Segoe UI, then Arial, then Calibri. An absent bold variant uses the
    same family's regular file. No bundled/default raster-font fallback exists.
    """
    directory = (Path(font_dir) if font_dir is not None
                 else Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts")
    loader = ImageFont.truetype if font_loader is None else font_loader
    failures = []
    for normal_name, bold_name in _FONT_FAMILIES:
        normal_path, bold_path = directory / normal_name, directory / bold_name
        if not normal_path.is_file():
            continue
        if not bold_path.is_file():
            bold_path = normal_path
        try:
            bundle = MusicHudFonts(loader(str(normal_path), 20), loader(str(bold_path), 22),
                                   loader(str(normal_path), 18))
            for font in (bundle.normal, bundle.bold, bundle.small):
                _require_cyrillic(font)
        except (OSError, ValueError) as cause:
            failures.append(f"{normal_name}: {cause}")
            continue
        return bundle
    detail = "; ".join(failures) if failures else "no candidate TTF files found"
    raise RuntimeError(
        f"No usable Cyrillic HUD font in {directory}. Make Windows Segoe UI, Arial "
        f"or Calibri system fonts available before starting the camera: {detail}"
    )


def _draw_hand(image: np.ndarray, hand, color: tuple[int, int, int]) -> None:
    if hand is None:
        return
    height, width = image.shape[:2]
    clipped = np.clip(hand.raw_landmarks[:, :2], 0.0, 1.0).astype(np.float64)
    points = np.rint(clipped * (width - 1, height - 1)).astype(int)
    pixels = [tuple(int(value) for value in point) for point in points]
    for start, end in HAND_CONNECTIONS:
        cv2.line(image, pixels[start], pixels[end], color, 2, cv2.LINE_AA)
    for point in pixels:
        cv2.circle(image, point, 3, color, -1, cv2.LINE_AA)


def _note_text(state: MusicState) -> str:
    if state.display_note is None:
        return "Нота: —"
    note = state.display_note
    if state.pitch_mode is PitchMode.CONTINUOUS and state.cents_offset is not None:
        note += f" {round(state.cents_offset):+d} cents"
    return "Нота: " + note


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        candidate = (line + " " + word).strip()
        if line and font.getlength(candidate) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    return [*lines, line]


def render_music_frame(
    frame_bgr: np.ndarray, routed_hands: RoutedHands, state: MusicState, fonts: MusicHudFonts,
) -> np.ndarray:
    """Draw both roles and a separate lower panel; never make musical decisions."""
    if (not isinstance(frame_bgr, np.ndarray) or frame_bgr.ndim != 3
            or frame_bgr.shape[2] != 3 or min(frame_bgr.shape[:2]) == 0
            or frame_bgr.dtype != np.uint8):
        raise ValueError("frame_bgr must be a nonempty uint8 BGR image with shape (H, W, 3)")
    camera = frame_bgr.copy()
    _draw_hand(camera, routed_hands.play, _PLAY_COLOR)
    _draw_hand(camera, routed_hands.expression, _EXPRESSION_COLOR)
    height, width = camera.shape[:2]
    panel_width = max(width, 640)
    margin, gap = 16, 24
    column_width = (panel_width - margin * 2 - gap) // 2
    one_hand = state.hand_mode is HandMode.ONE_HAND
    profile = next(profile for profile in INSTRUMENT_PROFILES if profile.id is state.instrument)
    percent = min(100, max(0, round(state.expression_value * 100 / 127)))
    fixed = " (фиксированная)" if one_hand else ""
    text_color = (232, 237, 244)
    left = [
        ("Режим рук: " + ("ОДНА РУКА" if one_hand else "ДВЕ РУКИ"), fonts.normal, text_color),
        ("Инструмент: " + profile.display_name_ru, fonts.bold, text_color),
        ("Режим высоты: " + ("ГАММА" if state.pitch_mode is PitchMode.SCALE else "ПЛАВНЫЙ"),
         fonts.normal, text_color),
        (_note_text(state), fonts.normal, text_color),
        (f"Громкость: {percent}%{fixed}", fonts.normal, text_color),
    ]
    expression = ("не используется" if one_hand else
                  "обнаружена" if state.expression_hand_detected else "не обнаружена")
    right = [
        ("PLAY HAND: " + ("обнаружена" if state.play_hand_detected else "не обнаружена"),
         fonts.normal, _PLAY_COLOR[::-1]),
        ("EXPRESSION HAND: " + expression, fonts.normal, _EXPRESSION_COLOR[::-1]),
        ("Состояние: " + ("ИГРАЕТ" if state.is_playing else "ТИШИНА"), fonts.bold, text_color),
    ]

    def prepare(entries):
        rows = []
        for text, font, color in entries:
            line_height = font.getbbox("Аg")[3] + 6
            rows.extend((line, font, color, line_height) for line in _wrap(text, font, column_width))
        return rows

    columns = (prepare(left), prepare(right))
    footer_height = fonts.small.getbbox("Аg")[3] + 8
    panel_height = max(sum(row[3] for row in column) for column in columns) + margin * 2 + footer_height
    image = Image.new("RGB", (panel_width, height + panel_height), (21, 26, 34))
    image.paste(Image.fromarray(cv2.cvtColor(camera, cv2.COLOR_BGR2RGB)), (0, 0))
    draw = ImageDraw.Draw(image)
    draw.line((0, height, panel_width - 1, height), fill=(65, 78, 94), width=2)
    for x, rows in zip((margin, margin + column_width + gap), columns):
        y = height + margin
        for text, font, color, line_height in rows:
            draw.text((x, y), text, font=font, fill=color, anchor="lt")
            y += line_height
    draw.text((margin, image.height - margin - footer_height), "Q / Esc — выйти",
              font=fonts.small, fill=(169, 181, 198), anchor="lt")
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
