"""Typed UI preferences stored by Qt; importing this module writes nothing."""

from __future__ import annotations

from dataclasses import dataclass
from numbers import Integral
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings

from musicpower.music.models import HandMode, HandRoles, InstrumentId


def _camera_index(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise ValueError("camera_index must be an integer, not bool")
    return int(value)


@dataclass(frozen=True)
class UiPreferences:
    camera_index: int = 0
    hand_mode: HandMode = HandMode.TWO_HAND
    hand_roles: HandRoles = HandRoles.NORMAL
    initial_instrument: InstrumentId = InstrumentId.PIANO
    soundfont_path: Path = Path("soundfonts/default.sf2")

    def __post_init__(self) -> None:
        _camera_index(self.camera_index)
        for name, enum_type in (
            ("hand_mode", HandMode),
            ("hand_roles", HandRoles),
            ("initial_instrument", InstrumentId),
        ):
            if not isinstance(getattr(self, name), enum_type):
                raise ValueError(f"{name} must be {enum_type.__name__}")
        if not isinstance(self.soundfont_path, Path):
            raise ValueError("soundfont_path must be Path")


_DEFAULTS = UiPreferences()


def _stored_camera(value: object) -> int:
    if isinstance(value, bool):
        return _DEFAULTS.camera_index
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            pass
    return _DEFAULTS.camera_index


def _stored_enum(value: object, default):
    try:
        return type(default)(value)
    except (TypeError, ValueError):
        return default


class SettingsStore:
    """Persist configuration only; inject INI QSettings for isolated tests.

    The production identity is explicitly MusicPower / MusicPower and does
    not depend on an existing QApplication. Saves sync immediately.
    """

    def __init__(self, settings: QSettings | None = None) -> None:
        self._settings = settings if settings is not None else QSettings("MusicPower", "MusicPower")

    def load_preferences(self) -> UiPreferences:
        saved_path = self._settings.value("session/soundfont_path")
        # Existence belongs to Start validation, not preference restoration.
        path = Path(saved_path) if isinstance(saved_path, str) and saved_path else _DEFAULTS.soundfont_path
        return UiPreferences(
            camera_index=_stored_camera(self._settings.value("session/camera_index")),
            hand_mode=_stored_enum(self._settings.value("session/hand_mode"), _DEFAULTS.hand_mode),
            hand_roles=_stored_enum(self._settings.value("session/hand_roles"), _DEFAULTS.hand_roles),
            initial_instrument=_stored_enum(
                self._settings.value("session/initial_instrument"), _DEFAULTS.initial_instrument
            ),
            soundfont_path=path,
        )

    def _save(self, key: str, value: object) -> None:
        self._settings.setValue(key, value)
        self._settings.sync()

    def save_camera_index(self, value: int) -> None:
        self._save("session/camera_index", _camera_index(value))

    def save_hand_mode(self, value: HandMode) -> None:
        if not isinstance(value, HandMode):
            raise ValueError("hand_mode must be HandMode")
        self._save("session/hand_mode", value.value)

    def save_hand_roles(self, value: HandRoles) -> None:
        if not isinstance(value, HandRoles):
            raise ValueError("hand_roles must be HandRoles")
        self._save("session/hand_roles", value.value)

    def save_initial_instrument(self, value: InstrumentId) -> None:
        if not isinstance(value, InstrumentId):
            raise ValueError("initial_instrument must be InstrumentId")
        self._save("session/initial_instrument", value.value)

    def save_soundfont_path(self, value: Path) -> None:
        if not isinstance(value, Path) or not value.is_file() or value.suffix.lower() != ".sf2":
            raise ValueError(f"soundfont_path must be an existing .sf2 file: {value}")
        self._save("session/soundfont_path", str(value))

    def load_geometry(self) -> QByteArray | None:
        value = self._settings.value("window/geometry")
        return QByteArray(value) if isinstance(value, QByteArray) else None

    def save_geometry(self, value: QByteArray) -> None:
        if not isinstance(value, QByteArray):
            raise ValueError("geometry must be QByteArray")
        self._save("window/geometry", QByteArray(value))
