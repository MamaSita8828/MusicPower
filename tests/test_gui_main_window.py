"""Offscreen MainWindow contracts; no physical camera/audio or real settings."""

from pathlib import Path
from dataclasses import replace
import os
import time

import numpy as np
import pytest
from PySide6.QtCore import QByteArray, QObject, QPoint, QRect, QSettings, QThread, Qt, Signal, Slot, qInstallMessageHandler
from PySide6.QtGui import QCloseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMainWindow, QMessageBox, QWidget

from musicpower.gui import main_window as window_module
from musicpower.gui.main_window import MainWindow, SessionUiState
from musicpower.gui.settings import SettingsStore
from musicpower.gui.theme import APP_STYLESHEET
from musicpower.gui.worker import MusicSessionWorker
from musicpower.music.models import HandMode, HandRoles, InstrumentId, MusicState, PitchMode
from musicpower.music.session import MusicSessionConfig


@pytest.fixture(scope="module")
def qt_app():
    # Windows offscreen Qt needs the installed fonts directory, unlike windows QPA.
    with pytest.MonkeyPatch.context() as patch:
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        if os.name == "nt" and fonts.is_dir() and "QT_QPA_FONTDIR" not in os.environ:
            patch.setenv("QT_QPA_FONTDIR", str(fonts))
        app = QApplication.instance() or QApplication([])
        app.setQuitOnLastWindowClosed(False)
        yield app


@pytest.fixture
def settings(tmp_path):
    value = QSettings(str(tmp_path / "ui.ini"), QSettings.Format.IniFormat)
    value.setFallbacksEnabled(False)
    return value


@pytest.fixture
def make_window(qt_app, settings, monkeypatch):
    windows, errors, warnings = [], [], []
    previous_handler = qInstallMessageHandler(lambda kind, context, message: warnings.append(message))
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: errors.append(args[1:]))

    def create(**kwargs):
        window = MainWindow(settings_store=SettingsStore(settings), **kwargs)
        windows.append(window)
        window.show()
        qt_app.processEvents()
        return window

    create.errors = errors
    yield create
    for window in windows:
        worker = window._worker
        if isinstance(worker, FakeWorker):
            worker.auto_finish = True
        window.close()
        pump_until(qt_app, lambda: window._thread is None)
        window.deleteLater()
    qt_app.processEvents()
    qInstallMessageHandler(previous_handler)
    assert warnings == [], warnings


def widget(window, name, cls=QWidget):
    found = window.findChildren(cls, name)
    assert len(found) == 1, name
    return found[0]


def value(window, name):
    return widget(window, name + "_card_value", QLabel).text()


SETTING_NAMES = (
    "camera_spin", "soundfont_edit", "soundfont_browse_button",
    "hand_mode_two_button", "hand_mode_one_button", "roles_normal_button",
    "roles_swapped_button", "initial_instrument_combo",
)


def test_ready_window_contract_and_no_resource_start(make_window, settings):
    def forbidden(config):
        pytest.fail("constructor/settings must not create a worker")

    window = make_window(worker_factory=forbidden)
    assert window.objectName() == "main_window"
    assert window.windowTitle() == "MusicPower — Управление музыкой жестами"
    assert (window.width(), window.height()) == (1440, 900)
    assert (window.minimumWidth(), window.minimumHeight()) == (1100, 700)
    assert not window.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert window.ui_state is SessionUiState.READY
    assert window.styleSheet() == APP_STYLESHEET
    assert widget(window, "start_button").isEnabled()
    assert not widget(window, "stop_button").isEnabled()
    assert all(widget(window, name).isEnabled() for name in SETTING_NAMES)
    preview = widget(window, "camera_preview", QLabel)
    for text in ("♪ MusicPower", "Камера пока не запущена", "Настройте сеанс", "«Старт»"):
        assert text in preview.text()
    assert preview.pixmap() is None or preview.pixmap().isNull()
    assert preview.alignment() == Qt.AlignmentFlag.AlignCenter
    assert 300 <= widget(window, "settings_panel").width() <= 340
    assert settings.allKeys() == []


def test_required_object_names_are_unique(make_window):
    window = make_window()
    for name in (*SETTING_NAMES, "camera_preview", "settings_panel", "roles_help_label",
                 "start_button", "stop_button", "status_message",
                 *(name + "_card_value" for name in (
                     "instrument", "pitch_mode", "note", "volume", "session_state",
                     "play_hand", "expression_hand"))):
        widget(window, name)
    assert widget(window, "start_button").property("variant") == "primary"
    assert widget(window, "stop_button").property("variant") == "stop"
    assert widget(window, "start_button").text() == "▶ Старт"
    assert widget(window, "stop_button").text() == "■ Стоп"
    for first, last in (("hand_mode_two_button", "hand_mode_one_button"),
                        ("roles_normal_button", "roles_swapped_button")):
        assert widget(window, first).property("variant") == "segmented"
        assert widget(window, first).property("segment") == "first"
        assert widget(window, last).property("segment") == "last"


def test_gesture_help_matches_accepted_play_stop_instrument_and_mode(make_window, qt_app):
    window = make_window()
    expected = (
        "OPEN_PALM — играть · FIST — остановить · "
        "VICTORY — сменить инструмент · INDEX_UP — сменить режим"
    )
    labels = window.findChildren(QLabel)
    assert sum(label.text() == expected for label in labels) == 1
    assert not any("Pinch" in label.text() for label in labels)
    window.resize(1100, 700)
    qt_app.processEvents()
    help_label = next(label for label in labels if label.text() == expected)
    required = help_label.fontMetrics().boundingRect(
        QRect(0, 0, help_label.width(), 1000), Qt.TextFlag.TextWordWrap, expected,
    )
    assert required.width() <= help_label.width() and required.height() <= help_label.height()


@pytest.mark.parametrize("phase", [SessionUiState.STARTING, SessionUiState.STOPPING])
def test_transition_card_fits_at_minimum_window(make_window, qt_app, phase):
    window = make_window()
    window.resize(1100, 700)
    window._set_ui_state(phase)
    qt_app.processEvents()
    label = widget(window, "session_state_card_value", QLabel)
    required = label.fontMetrics().boundingRect(
        QRect(0, 0, label.width(), 1000), Qt.TextFlag.TextWordWrap, label.text(),
    )
    assert required.width() <= label.width() and required.height() <= label.height()


@pytest.mark.parametrize("instrument,name,mode", [
    (InstrumentId.PIANO, "ФОРТЕПИАНО", "ГАММА"),
    (InstrumentId.VIOLIN, "СКРИПКА", "ПЛАВНЫЙ"),
    (InstrumentId.ACOUSTIC_GUITAR, "АКУСТИЧЕСКАЯ ГИТАРА", "ГАММА"),
    (InstrumentId.FLUTE, "ФЛЕЙТА", "ПЛАВНЫЙ"),
    (InstrumentId.CELLO, "ВИОЛОНЧЕЛЬ", "ПЛАВНЫЙ"),
])
def test_instrument_changes_ready_cards_and_persists(make_window, settings, instrument, name, mode):
    window = make_window()
    combo = widget(window, "initial_instrument_combo")
    assert [combo.itemText(i) for i in range(combo.count())] == [
        "Фортепиано", "Скрипка", "Акустическая гитара", "Флейта", "Виолончель",
    ]
    index = combo.findData(instrument)
    assert combo.itemData(index) is instrument
    combo.setCurrentIndex(index)
    assert value(window, "instrument") == name and value(window, "pitch_mode") == mode
    assert [value(window, n) for n in ("note", "volume", "play_hand", "expression_hand")] == ["—"] * 4
    assert value(window, "session_state") == "ГОТОВ"
    assert SettingsStore(settings).load_preferences().initial_instrument is instrument
    assert window._thread is None and window._worker is None


def test_restored_preferences_geometry_and_missing_soundfont_do_not_autostart(make_window, settings):
    settings.setValue("session/camera_index", 7)
    settings.setValue("session/hand_mode", "ONE_HAND")
    settings.setValue("session/hand_roles", "SWAPPED")
    settings.setValue("session/initial_instrument", "CELLO")
    settings.setValue("session/soundfont_path", "removed.sf2")
    original = make_window()
    original.resize(1200, 800)
    geometry = original.saveGeometry()
    SettingsStore(settings).save_geometry(geometry)
    # Qt constrains saved geometry to the current display (offscreen is 800x800).
    reference = QMainWindow()
    reference.setMinimumSize(1100, 700)
    reference.resize(1440, 900)
    assert reference.restoreGeometry(geometry)
    restored = make_window()
    assert restored.size() == reference.size()
    assert widget(restored, "camera_spin").value() == 7
    assert widget(restored, "hand_mode_one_button").isChecked()
    assert widget(restored, "roles_swapped_button").isChecked()
    assert widget(restored, "initial_instrument_combo").currentData() is InstrumentId.CELLO
    assert widget(restored, "soundfont_edit").text() == "removed.sf2"
    assert widget(restored, "soundfont_edit").toolTip() == "removed.sf2"
    assert restored.ui_state is SessionUiState.READY and restored._worker is None


def test_bad_geometry_falls_back_to_default(make_window, settings):
    settings.setValue("window/geometry", QByteArray(b"invalid geometry"))
    window = make_window()
    assert (window.width(), window.height()) == (1440, 900)


@pytest.mark.parametrize("instrument", list(InstrumentId))
def test_minimum_window_keeps_sidebar_controls_readable(make_window, qt_app, instrument):
    window = make_window()
    combo = widget(window, "initial_instrument_combo")
    combo.setCurrentIndex(combo.findData(instrument))
    window.resize(1100, 700)
    qt_app.processEvents()
    assert (window.width(), window.height()) == (1100, 700)
    sidebar = widget(window, "settings_panel")
    controls = [widget(window, n) for n in (*SETTING_NAMES, "start_button", "stop_button")]
    rects = []
    for control in controls:
        assert control.height() >= control.fontMetrics().height() + 12, (control.objectName(), control.height())
        rect = QRect(control.mapTo(sidebar, QPoint(0, 0)), control.size())
        assert sidebar.contentsRect().contains(rect)
        assert all(not rect.intersects(other) for other in rects)
        rects.append(rect)
    for name in ("instrument", "pitch_mode", "note", "volume", "session_state", "play_hand", "expression_hand"):
        label = widget(window, name + "_card_value", QLabel)
        assert label.height() >= label.fontMetrics().height()
    assert widget(window, "camera_preview").height() >= 300


def test_ready_camera_mode_and_roles_persist_immediately(make_window, settings):
    window = make_window()
    camera = widget(window, "camera_spin")
    assert camera.minimum() == 0 and camera.maximum() == 99
    camera.setValue(9)
    widget(window, "hand_mode_one_button").click()
    widget(window, "roles_swapped_button").click()
    prefs = SettingsStore(settings).load_preferences()
    assert prefs.camera_index == 9 and prefs.hand_mode is HandMode.ONE_HAND
    assert prefs.hand_roles is HandRoles.SWAPPED
    assert widget(window, "roles_help_label", QLabel).text() == "Play — левая · Expression — правая"
    assert widget(window, "roles_normal_button").isEnabled()
    widget(window, "roles_normal_button").click()
    assert widget(window, "roles_help_label", QLabel).text() == "Play — правая · Expression — левая"
    assert not widget(window, "roles_swapped_button").isChecked()
    widget(window, "hand_mode_two_button").click()
    assert not widget(window, "hand_mode_one_button").isChecked()


@pytest.mark.parametrize("selection", ["cancel", "valid", "missing", "wrong_suffix"])
def test_soundfont_picker_persists_only_valid_choice(make_window, settings, monkeypatch, tmp_path, selection):
    window = make_window()
    previous = widget(window, "soundfont_edit").text()
    path = tmp_path / ("new.txt" if selection == "wrong_suffix" else "new.sf2")
    if selection in ("valid", "wrong_suffix"):
        path.touch()
    calls = []

    def choose(*args, **kwargs):
        calls.append((args, kwargs))
        return ("" if selection == "cancel" else str(path), "SoundFont (*.sf2)")

    monkeypatch.setattr(QFileDialog, "getOpenFileName", choose)
    widget(window, "soundfont_browse_button").click()
    assert "SoundFont (*.sf2)" in str(calls)
    assert widget(window, "soundfont_edit").isReadOnly()
    if selection == "valid":
        assert widget(window, "soundfont_edit").text() == str(path)
        assert widget(window, "soundfont_edit").toolTip() == str(path)
        assert SettingsStore(settings).load_preferences().soundfont_path == path
    else:
        assert widget(window, "soundfont_edit").text() == previous
        assert "session/soundfont_path" not in settings.allKeys()
        assert len(make_window.errors) == (0 if selection == "cancel" else 1)


def test_close_ready_saves_geometry_and_accepts(make_window, settings):
    window = make_window()
    event = QCloseEvent()
    window.closeEvent(event)
    assert event.isAccepted() and SettingsStore(settings).load_geometry() is not None
    assert window._worker is None and window._thread is None


def pump_until(app, predicate):
    deadline = time.monotonic() + 3
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        QThread.msleep(1)
    assert predicate(), "Qt event condition timed out"


def state(**changes):
    initial = MusicState(
        hand_mode=HandMode.TWO_HAND, hand_roles=HandRoles.NORMAL,
        instrument=InstrumentId.PIANO, pitch_mode=PitchMode.SCALE,
        is_playing=False, active_note=None, display_note=None, cents_offset=None,
        expression_value=0, play_hand_detected=False, expression_hand_detected=False,
    )
    return replace(initial, **changes)


class FakeWorker(QObject):
    frame_ready = Signal(object)
    state_changed = Signal(object)
    session_started = Signal(object)
    session_stopped = Signal()
    session_error = Signal(str)
    finished = Signal()
    command = Signal(str, object)

    def __init__(self, config, *, auto_finish=True):
        super().__init__()
        self.config, self.auto_finish = config, auto_finish
        self.starts, self.stops = [], []
        self.done = False
        self.command.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    @Slot()
    def start_session(self):
        self.starts.append(QThread.currentThread())

    @Slot()
    def stop_session(self):
        self.stops.append(QThread.currentThread())
        if self.auto_finish:
            self._finish()

    def _finish(self):
        if not self.done:
            self.done = True
            self.session_stopped.emit()
            self.finished.emit()

    @Slot(str, object)
    def _deliver(self, kind, payload):
        if kind == "finish":
            self._finish()
        else:
            {"started": self.session_started, "frame": self.frame_ready,
             "state": self.state_changed, "error": self.session_error}[kind].emit(payload)


@pytest.fixture
def fake_factory():
    workers = []

    def factory(config):
        worker = FakeWorker(config)
        workers.append(worker)
        return worker

    factory.workers = workers
    return factory


def start_window(make_window, fake_factory, qt_app, initial=None):
    window = make_window(worker_factory=fake_factory)
    widget(window, "start_button").click()
    assert len(fake_factory.workers) == 1
    worker = fake_factory.workers[0]
    pump_until(qt_app, lambda: bool(worker.starts))
    worker.command.emit("started", initial or state())
    pump_until(qt_app, lambda: window.ui_state is SessionUiState.RUNNING)
    return window, worker


def assert_matrix(window, session_state):
    assert window.ui_state is session_state
    assert all(widget(window, n).isEnabled() == (session_state is SessionUiState.READY)
               for n in SETTING_NAMES)
    assert widget(window, "start_button").isEnabled() == (session_state is SessionUiState.READY)
    assert widget(window, "stop_button").isEnabled() == (session_state is SessionUiState.RUNNING)


def test_start_once_config_and_exact_state_matrix(make_window, fake_factory, qt_app):
    window = make_window(worker_factory=fake_factory)
    widget(window, "camera_spin").setValue(3)
    widget(window, "hand_mode_one_button").click()
    widget(window, "roles_swapped_button").click()
    widget(window, "initial_instrument_combo").setCurrentIndex(4)
    assert_matrix(window, SessionUiState.READY)
    window._start_session()
    window._start_session()
    assert_matrix(window, SessionUiState.STARTING)
    assert len(fake_factory.workers) == 1
    worker = fake_factory.workers[0]
    thread = window._thread
    assert worker.thread() is thread and thread is not qt_app.thread()
    assert worker.config == MusicSessionConfig(
        model_path=Path("models/hand_landmarker.task"), soundfont_path=Path("soundfonts/default.sf2"),
        camera_index=3, hand_mode=HandMode.ONE_HAND, hand_roles=HandRoles.SWAPPED,
        initial_instrument=InstrumentId.CELLO,
    )
    pump_until(qt_app, lambda: bool(worker.starts))
    assert worker.starts == [thread]
    worker.command.emit("started", state(instrument=InstrumentId.CELLO, pitch_mode=PitchMode.CONTINUOUS))
    pump_until(qt_app, lambda: window.ui_state is SessionUiState.RUNNING)
    assert_matrix(window, SessionUiState.RUNNING)
    assert value(window, "instrument") == "ВИОЛОНЧЕЛЬ"
    worker.auto_finish = False
    widget(window, "stop_button").click()
    window._stop_session()
    assert_matrix(window, SessionUiState.STOPPING)
    assert window._thread is thread and window._worker is worker
    pump_until(qt_app, lambda: bool(worker.stops))
    assert worker.stops == [thread]
    worker.command.emit("finish", None)
    pump_until(qt_app, lambda: window._thread is None)
    assert_matrix(window, SessionUiState.READY)


@pytest.mark.parametrize("instrument,pitch,display,cents,expected", [
    (InstrumentId.PIANO, PitchMode.SCALE, "E4", 42, "E4"),
    (InstrumentId.VIOLIN, PitchMode.CONTINUOUS, "G4", 23.1, "G4 +23"),
    (InstrumentId.ACOUSTIC_GUITAR, PitchMode.SCALE, "A3", None, "A3"),
    (InstrumentId.FLUTE, PitchMode.CONTINUOUS, "G4", -17.8, "G4 -18"),
    (InstrumentId.CELLO, PitchMode.CONTINUOUS, "G4", 0, "G4 +0"),
    (InstrumentId.CELLO, PitchMode.CONTINUOUS, "G4", None, "G4"),
    (InstrumentId.PIANO, PitchMode.SCALE, None, None, "—"),
])
@pytest.mark.parametrize("expression,playing,one_hand", [(0, False, False), (100, True, True), (127, True, False)])
def test_running_cards_from_music_state(make_window, fake_factory, qt_app, settings,
                                       instrument, pitch, display, cents, expected,
                                       expression, playing, one_hand):
    window, worker = start_window(make_window, fake_factory, qt_app)
    before = {key: settings.value(key) for key in settings.allKeys()}
    update = state(instrument=instrument, pitch_mode=pitch, display_note=display, cents_offset=cents,
                   expression_value=expression, is_playing=playing,
                   hand_mode=HandMode.ONE_HAND if one_hand else HandMode.TWO_HAND)
    worker.command.emit("state", update)
    pump_until(qt_app, lambda: value(window, "note") == expected and
               value(window, "volume") == {0: "0%", 100: "79% (фиксированная)", 127: "100%"}[expression])
    names = {InstrumentId.PIANO: "ФОРТЕПИАНО", InstrumentId.VIOLIN: "СКРИПКА",
             InstrumentId.ACOUSTIC_GUITAR: "АКУСТИЧЕСКАЯ ГИТАРА", InstrumentId.FLUTE: "ФЛЕЙТА",
             InstrumentId.CELLO: "ВИОЛОНЧЕЛЬ"}
    assert value(window, "instrument") == names[instrument]
    assert value(window, "pitch_mode") == ("ГАММА" if pitch is PitchMode.SCALE else "ПЛАВНЫЙ")
    assert value(window, "session_state") == ("ИГРАЕТ" if playing else "ТИШИНА")
    assert widget(window, "session_state_card_value").property("semantic") == ("success" if playing else "muted")
    assert {key: settings.value(key) for key in settings.allKeys()} == before


@pytest.mark.parametrize("roles", [HandRoles.NORMAL, HandRoles.SWAPPED])
@pytest.mark.parametrize("mode", [HandMode.TWO_HAND, HandMode.ONE_HAND])
@pytest.mark.parametrize("play,expression", [(True, False), (False, True), (False, False), (True, True)])
def test_physical_hand_cards_only_use_state(make_window, fake_factory, qt_app, roles, mode, play, expression):
    window, worker = start_window(make_window, fake_factory, qt_app)
    update = state(hand_roles=roles, hand_mode=mode, play_hand_detected=play, expression_hand_detected=expression)
    worker.command.emit("state", update)
    expected_play = ("Правая" if roles is HandRoles.NORMAL else "Левая") + (" ✓" if play else " —")
    expected_expression = "Не используется" if mode is HandMode.ONE_HAND else (
        ("Левая" if roles is HandRoles.NORMAL else "Правая") + (" ✓" if expression else " —"))
    pump_until(qt_app, lambda: value(window, "play_hand") == expected_play and
               value(window, "expression_hand") == expected_expression)


def test_frame_owns_rgb_memory_scales_and_shrinks(make_window, fake_factory, qt_app):
    window, worker = start_window(make_window, fake_factory, qt_app)
    frame = np.zeros((180, 320, 3), dtype=np.uint8)
    frame[:] = (7, 31, 211)
    untouched = frame.copy()
    worker.command.emit("frame", frame)
    pump_until(qt_app, lambda: window._last_display_pixmap is not None)
    np.testing.assert_array_equal(frame, untouched)
    image = window._last_display_pixmap.toImage()
    assert image.pixelColor(0, 0).getRgb() == (211, 31, 7, 255)
    frame[:] = 0
    assert window._last_display_pixmap.toImage().pixelColor(0, 0).getRgb() == (211, 31, 7, 255)
    preview = widget(window, "camera_preview", QLabel)
    large_width = preview.pixmap().width()
    window.resize(1100, 700)
    qt_app.processEvents()
    small = preview.pixmap()
    assert small.width() < large_width
    assert small.width() <= preview.width() and small.height() <= preview.height()
    assert abs(small.width() / small.height() - 320 / 180) < 0.02
    assert preview.minimumWidth() <= 1 and preview.minimumHeight() <= 1


@pytest.mark.parametrize("frame", [None, "bad", np.zeros((0, 3, 3), dtype=np.uint8),
    np.zeros((3, 0, 3), dtype=np.uint8), np.zeros((3, 3), dtype=np.uint8),
    np.zeros((3, 3, 4), dtype=np.uint8), np.zeros((3, 3, 3), dtype=np.float32)])
def test_invalid_frame_safe_stop_then_error_after_cleanup(make_window, fake_factory, qt_app, frame):
    window, worker = start_window(make_window, fake_factory, qt_app)
    worker.auto_finish = False
    worker.command.emit("frame", frame)
    pump_until(qt_app, lambda: bool(worker.stops))
    assert_matrix(window, SessionUiState.STOPPING)
    assert window._last_error and window._last_display_pixmap is None
    assert make_window.errors == []
    worker.command.emit("finish", None)
    pump_until(qt_app, lambda: window._thread is None)
    assert_matrix(window, SessionUiState.READY)
    assert len(make_window.errors) == 1 and "кадр" in make_window.errors[0][1].lower()
    assert window._last_error is None


def test_stop_clears_frame_immediately_ignores_late_payload_and_resets(make_window, fake_factory, qt_app):
    window, worker = start_window(make_window, fake_factory, qt_app,
                                  state(instrument=InstrumentId.VIOLIN, pitch_mode=PitchMode.CONTINUOUS))
    worker.command.emit("frame", np.zeros((100, 200, 3), dtype=np.uint8))
    pump_until(qt_app, lambda: window._last_display_pixmap is not None)
    worker.auto_finish = False
    widget(window, "stop_button").click()
    assert_matrix(window, SessionUiState.STOPPING)
    assert window._last_display_pixmap is None
    preview = widget(window, "camera_preview", QLabel)
    assert "Остановка музыкальной сессии" in preview.text()
    assert preview.pixmap() is None or preview.pixmap().isNull()
    worker.command.emit("frame", np.ones((5, 5, 3), dtype=np.uint8))
    worker.command.emit("state", state(instrument=InstrumentId.CELLO))
    worker.command.emit("started", state())
    worker.command.emit("finish", None)
    pump_until(qt_app, lambda: window._thread is None)
    assert_matrix(window, SessionUiState.READY)
    assert value(window, "instrument") == "ФОРТЕПИАНО"
    assert value(window, "session_state") == "ГОТОВ"
    assert value(window, "note") == "—" and window._last_display_pixmap is None
    assert "Камера пока не запущена" in preview.text()


def test_start_stop_start_owns_fresh_worker_and_thread(make_window, fake_factory, qt_app):
    window, first = start_window(make_window, fake_factory, qt_app)
    first_thread = window._thread
    widget(window, "stop_button").click()
    pump_until(qt_app, lambda: window._thread is None)
    widget(window, "start_button").click()
    second = fake_factory.workers[1]
    assert second is not first and window._thread is not first_thread
    second.command.emit("started", state())
    pump_until(qt_app, lambda: window.ui_state is SessionUiState.RUNNING)


@pytest.mark.parametrize("running", [False, True])
def test_error_recovery_waits_for_thread_finish_and_allows_restart(make_window, fake_factory, qt_app, running):
    window = make_window(worker_factory=fake_factory)
    widget(window, "start_button").click()
    worker = fake_factory.workers[0]
    if running:
        worker.command.emit("started", state())
        pump_until(qt_app, lambda: window.ui_state is SessionUiState.RUNNING)
    worker.auto_finish = False
    worker.command.emit("error", "SoundFont missing; choose another .sf2")
    pump_until(qt_app, lambda: window.ui_state is SessionUiState.STOPPING)
    assert make_window.errors == [] and window._thread is not None
    worker.command.emit("finish", None)
    pump_until(qt_app, lambda: window._thread is None)
    assert_matrix(window, SessionUiState.READY)
    assert len(make_window.errors) == 1
    assert "SoundFont missing" in make_window.errors[0][1]
    assert widget(window, "status_message", QLabel).text() == "Ошибка сессии"
    widget(window, "start_button").click()
    assert len(fake_factory.workers) == 2


@pytest.mark.parametrize("phase", ["starting", "running", "stopping"])
def test_active_close_waits_queues_once_and_saves_only_final_geometry(make_window, fake_factory, qt_app, settings, phase):
    window = make_window(worker_factory=fake_factory)
    widget(window, "start_button").click()
    worker = fake_factory.workers[0]
    worker.auto_finish = False
    if phase != "starting":
        worker.command.emit("started", state())
        pump_until(qt_app, lambda: window.ui_state is SessionUiState.RUNNING)
    if phase == "stopping":
        widget(window, "stop_button").click()
    event = QCloseEvent()
    window.closeEvent(event)
    assert not event.isAccepted() and window._close_pending
    assert "window/geometry" not in settings.allKeys()
    assert_matrix(window, SessionUiState.STOPPING)
    again = QCloseEvent()
    window.closeEvent(again)
    assert not again.isAccepted()
    worker.command.emit("started", state())
    pump_until(qt_app, lambda: bool(worker.stops))
    assert len(worker.stops) == 1 and window.ui_state is SessionUiState.STOPPING
    worker.command.emit("finish", None)
    pump_until(qt_app, lambda: not window.isVisible())
    assert window._thread is None and window._worker is None
    assert SettingsStore(settings).load_geometry() is not None


@pytest.mark.parametrize("key,modifier", [(Qt.Key.Key_Q, Qt.KeyboardModifier.NoModifier),
    (Qt.Key.Key_Q, Qt.KeyboardModifier.ShiftModifier), (Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)])
def test_exit_keys_share_active_close_path(make_window, fake_factory, qt_app, key, modifier):
    window, worker = start_window(make_window, fake_factory, qt_app)
    worker.auto_finish = False
    QTest.keyClick(window, key, modifier)
    assert window._close_pending and window.ui_state is SessionUiState.STOPPING
    pump_until(qt_app, lambda: len(worker.stops) == 1)
    worker.command.emit("finish", None)
    pump_until(qt_app, lambda: not window.isVisible())


def test_accepted_worker_integration_thread_affinity_and_cleanup(make_window, qt_app):
    events = []

    class FakeSession:
        def __init__(self, config):
            self.config = config
            events.append(("construct", QThread.currentThread()))

        def start(self):
            events.append(("start", QThread.currentThread()))
            return state()

        def process_latest(self):
            return None

        def stop(self):
            events.append(("stop", QThread.currentThread()))

    def factory(config):
        return MusicSessionWorker(config, session_factory=FakeSession)

    window = make_window(worker_factory=factory)
    widget(window, "start_button").click()
    thread = window._thread
    pump_until(qt_app, lambda: window.ui_state is SessionUiState.RUNNING)
    widget(window, "stop_button").click()
    pump_until(qt_app, lambda: window._thread is None)
    assert [name for name, _thread in events] == ["construct", "start", "stop"]
    assert all(observed is thread and observed is not qt_app.thread() for _name, observed in events)


def test_factory_error_does_not_leave_thread_or_worker(make_window):
    def factory(config):
        raise RuntimeError("Worker could not be created")

    window = make_window(worker_factory=factory)
    widget(window, "start_button").click()
    assert_matrix(window, SessionUiState.READY)
    assert window._thread is None and window._worker is None
    assert len(make_window.errors) == 1 and "Worker could not be created" in make_window.errors[0][1]


@pytest.mark.parametrize("at_start", [True, False])
def test_accepted_worker_error_signal_order_recovers_after_resource_cleanup(make_window, qt_app, at_start):
    stopped = []

    class FailingSession:
        def __init__(self, config):
            pass

        def start(self):
            if at_start:
                raise ValueError("Missing SoundFont (.sf2)")
            return state()

        def process_latest(self):
            raise RuntimeError("Camera read failed")

        def stop(self):
            stopped.append(QThread.currentThread())

    window = make_window(worker_factory=lambda config: MusicSessionWorker(config, session_factory=FailingSession))
    widget(window, "start_button").click()
    thread = window._thread
    pump_until(qt_app, lambda: window._thread is None)
    assert stopped == [thread]
    assert_matrix(window, SessionUiState.READY)
    assert len(make_window.errors) == 1
    assert make_window.errors[0][0] == ("Не удалось запустить MusicPower" if at_start else "Ошибка MusicPower")
    assert ("Missing SoundFont" if at_start else "Camera read failed") in make_window.errors[0][1]


def test_minimum_running_wrapped_cards_fit(make_window, fake_factory, qt_app):
    window, worker = start_window(make_window, fake_factory, qt_app, state(
        instrument=InstrumentId.ACOUSTIC_GUITAR, hand_mode=HandMode.ONE_HAND,
        hand_roles=HandRoles.SWAPPED, expression_value=100, play_hand_detected=True,
    ))
    window.resize(1100, 700)
    qt_app.processEvents()
    for name in ("instrument", "pitch_mode", "note", "volume", "session_state", "play_hand", "expression_hand"):
        label = widget(window, name + "_card_value", QLabel)
        required = label.fontMetrics().boundingRect(QRect(0, 0, label.width(), 1000), Qt.TextFlag.TextWordWrap, label.text())
        assert required.height() <= label.height(), (name, label.text(), required, label.size())
        assert required.width() <= label.width(), (name, label.text(), required, label.size())


def test_worker_signal_widget_updates_stay_in_gui_thread(make_window, fake_factory, qt_app, monkeypatch):
    calls = []
    native = QLabel.setText

    def observed(label, text):
        calls.append(QThread.currentThread())
        native(label, text)

    monkeypatch.setattr(QLabel, "setText", observed)
    window, worker = start_window(make_window, fake_factory, qt_app)
    calls.clear()
    worker.command.emit("state", state(display_note="E4", expression_value=127))
    pump_until(qt_app, lambda: value(window, "note") == "E4")
    assert len(calls) >= 7 and all(thread is qt_app.thread() for thread in calls)
