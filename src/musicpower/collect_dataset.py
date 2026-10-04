"""Guided local dataset collection; importing creates no runtime resources.

Each run appends records and starts block counts at zero. Condition names are
protocol prompts, not measured distances or angles. ENTER starts each block;
stable windows are saved automatically without Space.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .gesture import GestureLabel
from .gesture_ml.collector import (
    CollectorConfig, CollectorController, CollectorState, default_collection_plan,
)
from .gesture_ml.dataset import save_dataset_sample
from .gesture_ml.models import PARTICIPANT_IDS, SESSION_IDS
from .vision.features import extract_features
from .vision.models import InvalidLandmarksError
from .vision.motion import MotionEstimator
from .vision.tracker import HandTracker, LatestFrameCamera


_WINDOW_TITLE = "MusicPower Guided Dataset Collector"
_GESTURE_NAMES = {
    GestureLabel.OPEN_PALM: "ОТКРЫТАЯ ЛАДОНЬ",
    GestureLabel.FIST: "КУЛАК",
    GestureLabel.VICTORY: "ЗНАК «V»",
    GestureLabel.INDEX_UP: "УКАЗАТЕЛЬНЫЙ ПАЛЕЦ ВВЕРХ",
    GestureLabel.UNKNOWN: "ДРУГОЙ ЖЕСТ",
}
_CONDITION_COPY = {
    "NEAR_FRONT": ("БЛИЗКО К КАМЕРЕ", "ПРЯМО К КАМЕРЕ",
                   "Поднесите руку ближе к камере. Вся кисть и пальцы должны оставаться видны."),
    "MID_FRONT": ("СРЕДНЕЕ РАССТОЯНИЕ", "ПРЯМО К КАМЕРЕ",
                  "Держите руку на удобном среднем расстоянии."),
    "FAR_FRONT": ("ДАЛЬШЕ ОТ КАМЕРЫ", "ПРЯМО К КАМЕРЕ",
                  "Отведите руку дальше, но оставьте всю кисть в кадре."),
    "MID_LEFT": ("СРЕДНЕЕ РАССТОЯНИЕ", "СЛЕГКА ВЛЕВО",
                 "Поверните саму кисть влево, а не переносите руку в левую часть кадра."),
    "MID_RIGHT": ("СРЕДНЕЕ РАССТОЯНИЕ", "СЛЕГКА ВПРАВО",
                  "Поверните саму кисть вправо, а не переносите руку в правую часть кадра."),
    "THREE_FINGERS": (None, None, "Покажите любые три вытянутых пальца."),
    "MIDDLE_ONLY": (None, None, "Оставьте вытянутым только средний палец."),
    "OTHER_UNSUPPORTED": (None, None,
                          "Покажите любой другой жест, кроме четырёх основных жестов MusicPower."),
}


class _CollectorError(RuntimeError):
    """An actionable startup or dataset persistence failure."""


@dataclass(frozen=True)
class _UiCopy:
    statistics: tuple[str, ...]
    gesture: str | None
    condition: tuple[str, ...]
    instruction: str | None
    status: str
    hint: str | None
    controls: str

    @property
    def lines(self) -> tuple[str, ...]:
        content = (self.gesture, "ЧТО НУЖНО СДЕЛАТЬ", *self.condition,
                   self.instruction, self.status, self.hint, self.controls)
        return self.statistics + tuple(line for line in content if line is not None)


def _build_ui_copy(args: argparse.Namespace, control: CollectorController) -> _UiCopy:
    """Translate protocol values for display without changing collection state."""
    state, block = control.state, control.current_block
    status, hint = {
        CollectorState.IDLE_BLOCK: (
            "ПРЕДЫДУЩИЙ БЛОК ЗАВЕРШЁН" if control.total_accepted else "ПАУЗА — ПОДГОТОВЬТЕСЬ К ЗАПИСИ",
            "Нажмите ENTER, когда будете готовы.",
        ),
        CollectorState.COLLECTING_WINDOW: (
            "ИДЁТ ЗАПИСЬ",
            "Держите указанный жест. Можно слегка менять положение кисти, но не двигайте рукой слишком резко.",
        ),
        CollectorState.COOLDOWN: ("ОБРАЗЕЦ СОХРАНЁН — ПОДОЖДИТЕ", None),
        CollectorState.REJECTED_NO_HAND: (
            "КИСТЬ ПЛОХО ВИДНА", "Покажите кисть полностью и не закрывайте пальцы.",
        ),
        CollectorState.REJECTED_UNSTABLE: (
            "СЛИШКОМ СИЛЬНОЕ ДВИЖЕНИЕ", "Двигайте кистью медленнее и плавнее.",
        ),
        CollectorState.SESSION_COMPLETE: ("СЕССИЯ ЗАВЕРШЕНА", "Все необходимые образцы записаны."),
    }[state]
    statistics = (f"Участник: {args.participant}     Сессия: {args.session}",)
    progress = f"Всего: {control.total_accepted} / {control.total_target}"
    gesture, condition, instruction = None, (), None
    if block is not None:
        statistics += (f"Записано: {control.accepted_count} / {block.target_count}     {progress}",)
        gesture = f"Жест: {_GESTURE_NAMES[block.label]}"
        position, rotation, instruction = _CONDITION_COPY[block.condition]
        if position is not None:
            condition = (f"Положение: {position}", f"Поворот кисти: {rotation}")
    else:
        statistics += (progress,)
    controls = "Q / Esc — выйти"
    if state is CollectorState.IDLE_BLOCK:
        controls = "ENTER — начать запись     " + controls
    return _UiCopy(statistics, gesture, condition, instruction, status, hint, controls)


@dataclass(frozen=True)
class _UiFonts:
    normal: ImageFont.FreeTypeFont
    emphasis: ImageFont.FreeTypeFont
    title: ImageFont.FreeTypeFont


def _cyrillic_font(path: Path, size: int) -> ImageFont.FreeTypeFont | None:
    try:
        font = ImageFont.truetype(str(path), size)
    except OSError:
        return None
    missing = font.getmask("\U0010ffff")
    missing_glyph = (missing.size, bytes(missing))
    alphabet = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
    for character in alphabet + alphabet.lower():
        glyph = font.getmask(character)
        if glyph.getbbox() is None or (glyph.size, bytes(glyph)) == missing_glyph:
            return None
    return font


def _load_ui_fonts() -> _UiFonts:
    """Resolve system fonts once, before any camera or tracker is constructed."""
    directory = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    error = "Не найден системный шрифт с поддержкой кириллицы."
    for name in ("segoeui.ttf", "arial.ttf", "calibri.ttf"):
        regular = directory / name
        normal = _cyrillic_font(regular, 15)
        if normal is not None:
            break
    else:
        raise _CollectorError(error)
    bold = directory / "segoeuib.ttf"
    emphasis = _cyrillic_font(bold, 16) or _cyrillic_font(regular, 16)
    title = _cyrillic_font(bold, 20) or _cyrillic_font(regular, 20)
    if emphasis is None or title is None:
        raise _CollectorError(error)
    return _UiFonts(normal, emphasis, title)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="MusicPower guided automatic dataset collector")
    parser.add_argument("--participant", required=True, choices=PARTICIPANT_IDS)
    parser.add_argument("--session", required=True, choices=SESSION_IDS)
    parser.add_argument("--data-dir", type=Path, default=Path("data/gesture_ml"),
                        help="Private local dataset directory; append without resuming counts")
    parser.add_argument("--model", type=Path, default=Path("models/hand_landmarker.task"),
                        help="External MediaPipe Hand Landmarker .task file")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    return parser


def _preflight(args: argparse.Namespace) -> None:
    if not args.model.is_file() or args.model.suffix != ".task":
        raise _CollectorError(f"Model must exist and be a regular .task file: {args.model}")
    try:
        args.data_dir.mkdir(parents=True, exist_ok=True)
        # A real temporary write checks usability on Windows too. It leaves no
        # dataset record and is closed/deleted before any camera is constructed.
        with tempfile.TemporaryFile(dir=args.data_dir):
            pass
    except OSError as cause:
        raise _CollectorError(f"Cannot use data directory {args.data_dir}: {cause}") from cause


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, width: int) -> tuple[str, ...]:
    """Wrap by measured glyph width; also split words on narrow camera frames."""
    lines, current = [], ""
    for word in text.split():
        combined = f"{current} {word}" if current else word
        if current and font.getlength(combined) > width:
            lines.append(current)
            current = ""
        while len(word) > 1 and font.getlength(word) > width:
            length = 1
            while length < len(word) and font.getlength(word[:length + 1]) <= width:
                length += 1
            lines.append(word[:length])
            word = word[length:]
        current = f"{current} {word}" if current else word
    if current:
        lines.append(current)
    return tuple(lines)


def _render_overlay(
    bgr: np.ndarray, args: argparse.Namespace, control: CollectorController, fonts: _UiFonts,
) -> np.ndarray:
    """Draw a separate instruction panel; preserve the entire camera region."""
    view = _build_ui_copy(args, control)
    height, width = bgr.shape[:2]
    margin = min(12, max(1, width // 8))
    padding = min(10, max(1, width // 10))
    text_width = max(1, width - 2 * (margin + padding))

    def rows(text: str, font: ImageFont.FreeTypeFont):
        return [(line, font) for line in _wrap_text(text, font, text_width)]

    statistics = [row for line in view.statistics for row in rows(line, fonts.normal)]
    instruction = rows("ЧТО НУЖНО СДЕЛАТЬ", fonts.emphasis)
    if view.gesture is not None:
        instruction += rows(view.gesture, fonts.title)
    if view.condition:
        instruction += rows(" · ".join(view.condition), fonts.normal)
    if view.instruction is not None:
        instruction += rows(view.instruction, fonts.normal)
    instruction += rows(view.status, fonts.emphasis)
    if view.hint is not None:
        instruction += rows(view.hint, fonts.normal)
    controls = rows(view.controls, fonts.normal)

    def row_height(items):
        return sum(font.size + 5 for _, font in items)

    panel_top = height + 10
    card_top = panel_top + row_height(statistics) + 8
    card_bottom = card_top + row_height(instruction) + 2 * padding
    controls_top = card_bottom + 8
    canvas_height = controls_top + row_height(controls) + 10
    image = Image.new("RGB", (width, canvas_height), (22, 28, 36))
    image.paste(Image.fromarray(bgr[:, :, ::-1]), (0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((margin, card_top, width - margin - 1, card_bottom),
                           radius=min(8, margin), fill=(37, 52, 66), outline=(75, 112, 141))

    def write(items, top, color):
        for line, font in items:
            draw.text((margin + padding, top), line, font=font, fill=color, anchor="lt")
            top += font.size + 5

    write(statistics, panel_top, (193, 204, 215))
    write(instruction, card_top + padding, (245, 248, 251))
    write(controls, controls_top, (193, 204, 215))
    return np.asarray(image)[:, :, ::-1].copy()


def _run(args: argparse.Namespace, control: CollectorController, fonts: _UiFonts) -> int:
    with ExitStack() as resources:
        camera = LatestFrameCamera(args.camera)
        resources.callback(camera.close)
        try:
            camera.start()
        except (RuntimeError, OSError, cv2.error) as cause:
            raise _CollectorError(f"Cannot start camera {args.camera}: {cause}") from cause
        try:
            tracker = HandTracker(args.model)
        except (RuntimeError, ValueError, OSError) as cause:
            raise _CollectorError(f"Cannot load Hand Landmarker {args.model}: {cause}") from cause
        resources.callback(tracker.close)
        motion_estimator = MotionEstimator()
        last_sequence = -1
        displayed = np.zeros((480, 640, 3), np.uint8)
        while True:
            frame = camera.get_latest(after_sequence=last_sequence)
            if frame is not None and frame.sequence > last_sequence:
                last_sequence = frame.sequence
                displayed = frame.bgr
                hand_frame, features = None, None
                try:
                    hand_frame = tracker.process_bgr(frame.bgr, frame.timestamp_s)
                    if hand_frame is not None:
                        features = extract_features(hand_frame, motion_estimator.update(hand_frame))
                except InvalidLandmarksError:
                    hand_frame, features = None, None
                if hand_frame is None:
                    motion_estimator.reset()
                sample = control.update(frame, hand_frame, features)
                if sample is not None:
                    selected = sample.observation
                    try:
                        saved = save_dataset_sample(
                            root=args.data_dir,
                            participant_id=args.participant,
                            session_id=args.session,
                            label=sample.block.label,
                            condition=sample.block.condition,
                            capture_timestamp_s=sample.capture_timestamp_s,
                            hand_frame=selected.hand_frame,
                            features=selected.features,
                            stability=sample.stability,
                            bgr=selected.bgr,
                        )
                    except OSError as cause:
                        raise _CollectorError(f"Cannot save dataset sample to {args.data_dir}: {cause}") from cause
                    print(f"Saved dataset sample: {saved}")
            # Polling without a new sequence only redraws UI and handles keys.
            # It never contributes an observation or changes timestamp history.
            cv2.imshow(_WINDOW_TITLE, _render_overlay(displayed, args, control, fonts))
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                return 0
            if key in (10, 13):
                control.start_block()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        control = CollectorController(default_collection_plan(), CollectorConfig())
        _preflight(args)
        fonts = _load_ui_fonts()
        return _run(args, control, fonts)
    except (_CollectorError, cv2.error) as cause:
        print(f"MusicPower collector error: {cause}", file=sys.stderr)
        return 1
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    raise SystemExit(main())
