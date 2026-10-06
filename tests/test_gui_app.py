"""GUI entry-point and import safety without starting the Qt event loop."""

import ast
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

from musicpower import gui_app
from musicpower.gui.theme import APP_STYLESHEET


@pytest.mark.parametrize("argv", [("MusicPower", "--unchanged"), [], None])
def test_main_configures_application_shows_window_and_returns_event_loop(monkeypatch, argv):
    events = []

    class FakeApplication:
        def __init__(self, args):
            assert isinstance(args, list)
            events.append(("application", args.copy()))

        def setOrganizationName(self, name):
            events.append(("organization", name))

        def setApplicationName(self, name):
            events.append(("name", name))

        def setStyleSheet(self, stylesheet):
            events.append(("style", stylesheet))

        def exec(self):
            events.append(("exec",))
            return 23

    class FakeWindow:
        def __init__(self):
            events.append(("window",))

        def show(self):
            events.append(("show",))

    monkeypatch.setattr(sys, "argv", ["default-program", "--opaque"])
    monkeypatch.setattr(gui_app, "QApplication", FakeApplication)
    monkeypatch.setattr(gui_app, "MainWindow", FakeWindow)
    assert gui_app.main(argv) == 23
    assert events == [
        ("application", list(argv) if argv is not None else sys.argv),
        ("organization", "MusicPower"), ("name", "MusicPower"),
        ("style", APP_STYLESHEET), ("window",), ("show",), ("exec",),
    ]


def test_all_runtime_modules_import_without_application_or_resources():
    script = '''
import importlib, sys, types
import cv2
from PySide6.QtCore import QThread, QSettings
from PySide6.QtWidgets import QApplication, QMainWindow
def forbidden(*args, **kwargs):
    raise AssertionError("runtime resource constructed during import")
cv2.VideoCapture = forbidden
QApplication.__init__ = forbidden
QMainWindow.__init__ = forbidden
QThread.__init__ = forbidden
QThread.start = forbidden
QSettings.__init__ = forbidden
sys.modules["fluidsynth"] = types.SimpleNamespace(Synth=forbidden)
for name in (
    "musicpower", "musicpower.app", "musicpower.music_app", "musicpower.music.session",
    "musicpower.gui", "musicpower.gui.worker", "musicpower.gui.main_window", "musicpower.gui_app",
):
    importlib.import_module(name)
assert QApplication.instance() is None
print("IMPORT_SMOKE=PASS; QApplication=None; resources=0")
'''
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert "IMPORT_SMOKE=PASS" in result.stdout


def test_module_execution_propagates_exit_code(monkeypatch):
    from PySide6 import QtWidgets
    from musicpower.gui import main_window

    class FakeApplication:
        def __init__(self, argv):
            pass

        def setOrganizationName(self, value):
            pass

        def setApplicationName(self, value):
            pass

        def setStyleSheet(self, value):
            pass

        def exec(self):
            return 19

    class FakeWindow:
        def show(self):
            pass

    monkeypatch.setattr(QtWidgets, "QApplication", FakeApplication)
    monkeypatch.setattr(main_window, "MainWindow", FakeWindow)
    monkeypatch.delitem(sys.modules, "musicpower.gui_app")
    with pytest.raises(SystemExit) as error:
        runpy.run_module("musicpower.gui_app", run_name="__main__")
    assert error.value.code == 19


def test_ui_sources_have_no_hardware_loop_or_custom_cli():
    for module in (gui_app, sys.modules["musicpower.gui.main_window"]):
        source = Path(module.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(item.name.split(".")[0] not in {"mediapipe", "fluidsynth", "argparse"} for item in node.names)
            if isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] not in {"mediapipe", "fluidsynth", "argparse"}
            if isinstance(node, ast.Call):
                name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                assert name not in {"terminate", "imshow", "waitKey", "VideoCapture", "MusicSession", "Synth", "HandTracker"}
            assert not isinstance(node, ast.While), "UI must use Qt's event loop"
