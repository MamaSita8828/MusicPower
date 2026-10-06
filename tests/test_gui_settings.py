"""Qt settings boundaries, using only temporary INI files."""

from dataclasses import FrozenInstanceError
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest
from PySide6.QtCore import QByteArray, QSettings

from musicpower.gui import settings as settings_module
from musicpower.gui.settings import SettingsStore, UiPreferences
from musicpower.music.models import HandMode, HandRoles, InstrumentId


@pytest.fixture
def ini_settings(tmp_path):
    settings = QSettings(str(tmp_path / "preferences.ini"), QSettings.Format.IniFormat)
    settings.setFallbacksEnabled(False)
    return settings


def reloaded_store(settings):
    settings.sync()
    fresh = QSettings(settings.fileName(), QSettings.Format.IniFormat)
    fresh.setFallbacksEnabled(False)
    return SettingsStore(fresh)


def test_empty_settings_load_exact_defaults_without_writing(ini_settings):
    preferences = SettingsStore(ini_settings).load_preferences()
    assert preferences.camera_index == 0
    assert preferences.hand_mode is HandMode.TWO_HAND
    assert preferences.hand_roles is HandRoles.NORMAL
    assert preferences.initial_instrument is InstrumentId.PIANO
    assert preferences.soundfont_path == Path("soundfonts/default.sf2")
    assert SettingsStore(ini_settings).load_geometry() is None
    assert ini_settings.allKeys() == []


def test_preferences_are_frozen():
    preferences = UiPreferences()
    with pytest.raises(FrozenInstanceError):
        preferences.camera_index = 3


@pytest.mark.parametrize("value", [True, False, 2.0, "2", None])
def test_preferences_reject_non_integer_camera(value):
    with pytest.raises(ValueError, match="camera_index"):
        UiPreferences(camera_index=value)


@pytest.mark.parametrize("field,value", [
    ("hand_mode", "TWO_HAND"),
    ("hand_roles", "NORMAL"),
    ("initial_instrument", "PIANO"),
    ("soundfont_path", "soundfonts/default.sf2"),
])
def test_preferences_validate_domain_types(field, value):
    with pytest.raises(ValueError, match=field):
        UiPreferences(**{field: value})


@pytest.mark.parametrize("value", [0, 3, -1, np.int64(8)])
def test_camera_round_trip(ini_settings, value):
    store = SettingsStore(ini_settings)
    store.save_camera_index(value)
    assert reloaded_store(ini_settings).load_preferences().camera_index == int(value)
    assert ini_settings.value("session/camera_index") == int(value)


@pytest.mark.parametrize("value", [True, False, 2.0, "2", None])
def test_camera_save_rejects_bad_value_without_overwriting(ini_settings, value):
    store = SettingsStore(ini_settings)
    store.save_camera_index(7)
    with pytest.raises(ValueError, match="camera_index"):
        store.save_camera_index(value)
    assert store.load_preferences().camera_index == 7


@pytest.mark.parametrize("method,key,field,value", [
    ("save_hand_mode", "session/hand_mode", "hand_mode", HandMode.TWO_HAND),
    ("save_hand_mode", "session/hand_mode", "hand_mode", HandMode.ONE_HAND),
    ("save_hand_roles", "session/hand_roles", "hand_roles", HandRoles.NORMAL),
    ("save_hand_roles", "session/hand_roles", "hand_roles", HandRoles.SWAPPED),
    *[("save_initial_instrument", "session/initial_instrument", "initial_instrument", value)
      for value in InstrumentId],
])
def test_enums_round_trip_as_domain_value(ini_settings, method, key, field, value):
    getattr(SettingsStore(ini_settings), method)(value)
    assert ini_settings.value(key) == value.value
    assert getattr(reloaded_store(ini_settings).load_preferences(), field) is value


@pytest.mark.parametrize("method,value", [
    ("save_hand_mode", "TWO_HAND"),
    ("save_hand_mode", HandRoles.NORMAL),
    ("save_hand_roles", "NORMAL"),
    ("save_hand_roles", HandMode.TWO_HAND),
    ("save_initial_instrument", "PIANO"),
    ("save_initial_instrument", HandMode.ONE_HAND),
])
def test_enum_saves_require_accepted_enum_type(ini_settings, method, value):
    with pytest.raises(ValueError):
        getattr(SettingsStore(ini_settings), method)(value)
    assert ini_settings.allKeys() == []


@pytest.mark.parametrize("key,field,default", [
    ("session/hand_mode", "hand_mode", HandMode.TWO_HAND),
    ("session/hand_roles", "hand_roles", HandRoles.NORMAL),
    ("session/initial_instrument", "initial_instrument", InstrumentId.PIANO),
])
@pytest.mark.parametrize("corruption", ["INVALID", "", True, 12, ["invalid"]])
def test_corrupt_enum_falls_back_only_that_field(ini_settings, key, field, default, corruption):
    store = SettingsStore(ini_settings)
    store.save_camera_index(5)
    store.save_hand_mode(HandMode.ONE_HAND)
    store.save_hand_roles(HandRoles.SWAPPED)
    store.save_initial_instrument(InstrumentId.CELLO)
    ini_settings.setValue(key, corruption)
    actual = reloaded_store(ini_settings).load_preferences()
    assert getattr(actual, field) is default
    assert actual.camera_index == 5
    for other, expected in [
        ("hand_mode", HandMode.ONE_HAND),
        ("hand_roles", HandRoles.SWAPPED),
        ("initial_instrument", InstrumentId.CELLO),
    ]:
        if other != field:
            assert getattr(actual, other) is expected
    assert ini_settings.value(key) == corruption  # Loading does not repair/write the store.


@pytest.mark.parametrize("corruption", ["bad", "2.5", True, False, 2.5, [], None])
def test_corrupt_camera_falls_back_without_resetting_other_field(ini_settings, corruption):
    ini_settings.setValue("session/camera_index", corruption)
    SettingsStore(ini_settings).save_hand_mode(HandMode.ONE_HAND)
    preferences = SettingsStore(ini_settings).load_preferences()
    assert preferences.camera_index == 0
    assert preferences.hand_mode is HandMode.ONE_HAND


@pytest.mark.parametrize("stored,expected", [("7", 7), ("-2", -2)])
def test_camera_accepts_integer_text_from_ini(ini_settings, stored, expected):
    ini_settings.setValue("session/camera_index", stored)
    assert reloaded_store(ini_settings).load_preferences().camera_index == expected


@pytest.mark.parametrize("suffix", [".sf2", ".SF2"])
def test_soundfont_save_and_reload(ini_settings, tmp_path, suffix):
    path = tmp_path / ("chosen" + suffix)
    path.write_bytes(b"temporary path validation fixture")
    SettingsStore(ini_settings).save_soundfont_path(path)
    assert ini_settings.value("session/soundfont_path") == str(path)
    assert reloaded_store(ini_settings).load_preferences().soundfont_path == path


@pytest.mark.parametrize("kind", ["missing", "directory", "wrong_suffix", "wrong_type"])
def test_invalid_soundfont_save_preserves_previous(ini_settings, tmp_path, kind):
    valid = tmp_path / "valid.sf2"
    valid.touch()
    store = SettingsStore(ini_settings)
    store.save_soundfont_path(valid)
    path = tmp_path / "invalid.sf2"
    if kind == "directory":
        path.mkdir()
    elif kind == "wrong_suffix":
        path = tmp_path / "invalid.txt"
        path.touch()
    elif kind == "wrong_type":
        path = None
    with pytest.raises(ValueError):
        store.save_soundfont_path(path)
    assert store.load_preferences().soundfont_path == valid


def test_saved_soundfont_may_disappear_without_breaking_load(ini_settings, tmp_path):
    path = tmp_path / "removed.sf2"
    path.touch()
    SettingsStore(ini_settings).save_soundfont_path(path)
    path.unlink()
    assert reloaded_store(ini_settings).load_preferences().soundfont_path == path


def test_geometry_round_trip_is_copy_safe(ini_settings):
    original = QByteArray(b"window geometry\x00\xff")
    store = SettingsStore(ini_settings)
    store.save_geometry(original)
    original.append(b"caller mutation")
    actual = reloaded_store(ini_settings).load_geometry()
    assert isinstance(actual, QByteArray)
    assert bytes(actual) == b"window geometry\x00\xff"
    actual.append(b"result mutation")
    assert bytes(store.load_geometry()) == b"window geometry\x00\xff"


@pytest.mark.parametrize("value", [b"geometry", "geometry", None])
def test_geometry_save_requires_qbytearray(ini_settings, value):
    with pytest.raises(ValueError, match="QByteArray"):
        SettingsStore(ini_settings).save_geometry(value)
    assert ini_settings.allKeys() == []


def test_corrupt_geometry_is_ignored(ini_settings):
    ini_settings.setValue("window/geometry", "not binary geometry")
    assert SettingsStore(ini_settings).load_geometry() is None


def test_only_exact_preferences_and_geometry_keys_are_written(ini_settings, tmp_path):
    path = tmp_path / "valid.sf2"
    path.touch()
    store = SettingsStore(ini_settings)
    store.save_camera_index(3)
    store.save_hand_mode(HandMode.ONE_HAND)
    store.save_hand_roles(HandRoles.SWAPPED)
    store.save_initial_instrument(InstrumentId.FLUTE)
    store.save_soundfont_path(path)
    store.save_geometry(QByteArray(b"geometry"))
    assert set(ini_settings.allKeys()) == {
        "session/camera_index", "session/hand_mode", "session/hand_roles",
        "session/initial_instrument", "session/soundfont_path", "window/geometry",
    }


def test_default_qsettings_uses_exact_production_identity_without_user_store(
    monkeypatch, ini_settings
):
    calls = []
    def isolated_constructor(organization, application):
        calls.append((organization, application))
        return ini_settings
    monkeypatch.setattr(settings_module, "QSettings", isolated_constructor)
    store = SettingsStore()
    assert calls == [("MusicPower", "MusicPower")]
    assert store.load_preferences().camera_index == 0
    assert ini_settings.allKeys() == []


def test_preferences_survive_fresh_process(ini_settings):
    store = SettingsStore(ini_settings)
    store.save_camera_index(6)
    store.save_hand_mode(HandMode.ONE_HAND)
    code = """
import sys
from PySide6.QtCore import QSettings
from musicpower.gui.settings import SettingsStore
settings = QSettings(sys.argv[1], QSettings.Format.IniFormat)
settings.setFallbacksEnabled(False)
preferences = SettingsStore(settings).load_preferences()
print(preferences.camera_index, preferences.hand_mode.value)
"""
    result = subprocess.run(
        [sys.executable, "-c", code, ini_settings.fileName()],
        capture_output=True, text=True, check=True,
    )
    assert result.stdout.strip() == "6 ONE_HAND"


def test_gui_package_import_is_lightweight():
    code = """
import importlib.abc
import sys
class BlockHeavyImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'PySide6', 'cv2', 'mediapipe', 'fluidsynth'}:
            raise AssertionError('GUI package imported a heavy resource: ' + fullname)
sys.meta_path.insert(0, BlockHeavyImports())
import musicpower.gui
print('gui package import OK')
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "gui package import OK"
