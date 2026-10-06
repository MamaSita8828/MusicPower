"""Worker contracts with real Qt event delivery and hardware-free sessions."""

from collections import deque
import ast
import inspect
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest
from PySide6.QtCore import (
    QCoreApplication, QEvent, QEventLoop, QMetaObject, QObject, QThread, QTimer,
    Qt, Slot, qInstallMessageHandler,
)
from PySide6.QtTest import QSignalSpy
from shiboken6 import isValid

from musicpower.gui import worker as worker_module
from musicpower.gui.preview import render_role_preview
from musicpower.gui.worker import MusicSessionWorker
from musicpower.music.models import HandMode, HandRoles, InstrumentId, MusicState, PitchMode, RoutedHands
from musicpower.music.session import MusicSessionConfig, MusicSessionError, MusicSessionUpdate, SessionLifecycle
from musicpower.vision.models import HandFrame, normalize_landmarks


def config():
    return MusicSessionConfig(
        Path("external-not-opened.task"), Path("external-not-opened.sf2"),
        camera_index=3, hand_mode=HandMode.ONE_HAND, hand_roles=HandRoles.SWAPPED,
        initial_instrument=InstrumentId.FLUTE,
    )


def music_state():
    return MusicState(
        HandMode.ONE_HAND, HandRoles.SWAPPED, InstrumentId.FLUTE, PitchMode.CONTINUOUS,
        False, None, None, None, 100, False, False,
    )


class FakeSession:
    """The public session protocol; only the external musical IO is replaced."""

    def __init__(self, factory, session_config):
        self.factory = factory
        self.config = session_config
        self.lifecycle = SessionLifecycle.NEW
        self.start_calls = self.poll_calls = self.stop_calls = 0
        self.call_threads = []

    def start(self):
        self.start_calls += 1
        self.call_threads.append(("start", QThread.currentThread()))
        self.factory.events.append("session.start")
        self.lifecycle = SessionLifecycle.STARTING
        if self.factory.on_start is not None:
            self.factory.on_start(self)
        if self.factory.start_error is not None:
            self.lifecycle = SessionLifecycle.STOPPED
            raise self.factory.start_error
        self.lifecycle = SessionLifecycle.RUNNING
        return self.factory.initial_state

    def process_latest(self):
        self.poll_calls += 1
        self.call_threads.append(("poll", QThread.currentThread()))
        if self.factory.on_poll is not None:
            self.factory.on_poll(self)
        if self.factory.poll_error is not None:
            raise self.factory.poll_error
        return self.factory.updates.popleft() if self.factory.updates else None

    def stop(self):
        self.stop_calls += 1
        self.call_threads.append(("stop", QThread.currentThread()))
        self.factory.events.append("session.stop")
        self.lifecycle = SessionLifecycle.STOPPING
        try:
            if self.factory.on_stop is not None:
                self.factory.on_stop(self)
            if self.factory.stop_error is not None:
                raise self.factory.stop_error
        finally:
            self.lifecycle = SessionLifecycle.STOPPED


class SessionFactory:
    def __init__(self, *, factory_error=None, start_error=None, poll_error=None, stop_error=None):
        self.factory_error = factory_error
        self.start_error = start_error
        self.poll_error = poll_error
        self.stop_error = stop_error
        self.initial_state = music_state()
        self.sessions, self.configs, self.events = [], [], []
        self.call_threads = []
        self.updates = deque()
        self.on_start = self.on_poll = self.on_stop = None

    def __call__(self, session_config):
        self.configs.append(session_config)
        self.call_threads.append(QThread.currentThread())
        self.events.append("factory")
        if self.factory_error is not None:
            raise self.factory_error
        session = FakeSession(self, session_config)
        self.sessions.append(session)
        return session


class SignalCollector(QObject):
    def __init__(self, worker):
        super().__init__()
        self.events, self.frames, self.states, self.initial_states, self.errors = [], [], [], [], []
        self.frame_threads = []
        worker.frame_ready.connect(self.frame)
        worker.state_changed.connect(self.state)
        worker.session_started.connect(self.started)
        worker.session_error.connect(self.error)
        worker.session_stopped.connect(self.stopped)
        worker.finished.connect(self.finished)

    @Slot(object)
    def frame(self, value):
        self.events.append("frame")
        self.frames.append(value)
        self.frame_threads.append(QThread.currentThread())

    @Slot(object)
    def state(self, value):
        self.events.append("state")
        self.states.append(value)

    @Slot(object)
    def started(self, value):
        self.events.append("started")
        self.initial_states.append(value)

    @Slot(str)
    def error(self, value):
        self.events.append("error")
        self.errors.append(value)

    @Slot()
    def stopped(self):
        self.events.append("stopped")

    @Slot()
    def finished(self):
        self.events.append("finished")


@pytest.fixture(scope="module")
def qt_app():
    return QCoreApplication.instance() or QCoreApplication([])


@pytest.fixture
def make_worker(qt_app):
    workers = []

    def build(**failures):
        factory = SessionFactory(**failures)
        selected = config()
        worker = MusicSessionWorker(selected, session_factory=factory)
        collector = SignalCollector(worker)
        workers.append(worker)
        return worker, factory, collector, selected

    yield build
    for worker in workers:
        if isValid(worker):
            worker.stop_session()
            worker.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qt_app.processEvents()


def assert_no_active_timer(worker):
    assert not any(timer.isActive() for timer in worker.findChildren(QTimer))


def test_constructor_and_prestart_poll_create_no_session_or_timer(make_worker):
    worker, factory, signals, _ = make_worker()
    worker.poll()
    assert factory.configs == factory.sessions == []
    assert worker.findChildren(QTimer) == []
    assert signals.events == []


def test_start_passes_exact_config_and_running_state_before_timer_activation(make_worker):
    worker, factory, signals, selected = make_worker()
    observed = []

    def started(initial):
        observed.append((initial, factory.sessions[0].lifecycle, worker._timer.isActive()))
        assert worker._timer.parent() is worker
        assert worker._timer.thread() == worker.thread()
        assert worker._timer.interval() == 10

    worker.session_started.connect(started)
    worker.start_session()
    assert factory.configs == [selected] and factory.configs[0] is selected
    assert len(factory.sessions) == 1 and factory.sessions[0].start_calls == 1
    assert observed == [(factory.initial_state, SessionLifecycle.RUNNING, False)]
    assert signals.initial_states == [factory.initial_state]
    assert signals.initial_states[0] is factory.initial_state
    assert signals.events == ["started"]
    assert factory.events == ["factory", "session.start"]
    assert worker._timer.isActive()


def test_duplicate_and_reentrant_start_are_ignored(make_worker):
    worker, factory, signals, _ = make_worker()
    worker.session_started.connect(lambda initial: worker.start_session())
    worker.start_session()
    worker.start_session()
    assert len(factory.configs) == len(factory.sessions) == 1
    assert factory.sessions[0].start_calls == 1
    assert signals.events == ["started"]


def test_started_subscriber_can_stop_without_reactivating_timer(make_worker):
    worker, factory, signals, _ = make_worker()
    worker.session_started.connect(lambda initial: worker.stop_session())
    worker.start_session()
    assert factory.sessions[0].stop_calls == 1
    assert signals.events == ["started", "stopped", "finished"]
    assert_no_active_timer(worker)


@pytest.mark.parametrize("phase", ["factory", "start"])
@pytest.mark.parametrize("primary,message", [
    (RuntimeError("startup primary"), "startup primary"),
    (MusicSessionError("SoundFont unavailable"), "SoundFont unavailable"),
    (ValueError(), "ValueError"),
])
def test_startup_failure_terminalizes_once_with_plain_primary_text(make_worker, phase, primary, message):
    worker, factory, signals, _ = make_worker(**{phase + "_error": primary})
    error_spy, stopped_spy, finished_spy = (
        QSignalSpy(worker.session_error), QSignalSpy(worker.session_stopped), QSignalSpy(worker.finished),
    )
    worker.start_session()
    worker.start_session()
    worker.poll()
    worker.stop_session()
    assert len(factory.configs) == 1
    assert len(factory.sessions) == int(phase == "start")
    if factory.sessions:
        assert factory.sessions[0].start_calls == factory.sessions[0].stop_calls == 1
        assert factory.sessions[0].poll_calls == 0
    assert signals.events == ["error", "stopped", "finished"]
    assert signals.errors == [message] and type(signals.errors[0]) is str
    assert error_spy.count() == stopped_spy.count() == finished_spy.count() == 1
    assert error_spy.at(0) == [message]
    assert_no_active_timer(worker)


def test_failed_start_cleanup_does_not_replace_primary_message(make_worker):
    primary = RuntimeError("primary model load")
    worker, factory, signals, _ = make_worker(
        start_error=primary, stop_error=MusicSessionError("secondary cleanup"),
    )
    worker.start_session()
    assert signals.events == ["error", "stopped", "finished"]
    assert signals.errors == ["primary model load"]
    assert factory.sessions[0].stop_calls == 1
    assert_no_active_timer(worker)


def test_stop_before_start_finishes_once_and_prevents_later_session(make_worker):
    worker, factory, signals, _ = make_worker()
    worker.stop_session()
    worker.stop_session()
    worker.start_session()
    worker.poll()
    assert factory.configs == factory.sessions == []
    assert signals.events == ["stopped", "finished"]
    assert_no_active_timer(worker)


def test_normal_stop_stops_timer_before_session_and_deduplicates_reentrant_requests(make_worker):
    worker, factory, signals, _ = make_worker()
    worker.start_session()
    timer = worker._timer

    def during_stop(session):
        assert not timer.isActive()
        worker.poll()
        worker.stop_session()
        worker.start_session()

    factory.on_stop = during_stop
    worker.stop_session()
    worker.stop_session()
    worker.start_session()
    worker.poll()
    assert factory.sessions[0].stop_calls == 1
    assert factory.sessions[0].poll_calls == 0
    assert len(factory.sessions) == 1
    assert signals.events == ["started", "stopped", "finished"]
    assert_no_active_timer(worker)


@pytest.mark.parametrize("error,message", [
    (MusicSessionError("cleanup-only audio error"), "cleanup-only audio error"),
    (MusicSessionError(), "MusicSessionError"),
])
def test_stop_cleanup_error_reports_then_finishes_once(make_worker, error, message):
    worker, factory, signals, _ = make_worker(stop_error=error)
    worker.start_session()
    worker.stop_session()
    worker.stop_session()
    assert factory.sessions[0].stop_calls == 1
    assert signals.events == ["started", "error", "stopped", "finished"]
    assert signals.errors == [message]
    assert_no_active_timer(worker)


def routed_hand(x, handedness):
    points = np.zeros((21, 3), dtype=np.float32)
    points[:, 0] = x + (np.arange(21) % 4) * 0.02
    points[:, 1] = 0.3 + (np.arange(21) // 4) * 0.06
    return HandFrame(7.25, handedness, points, normalize_landmarks(points), points[0])


def test_none_update_polls_session_without_frame_or_state(make_worker):
    worker, factory, signals, _ = make_worker()
    worker.start_session()
    worker.poll()
    assert factory.sessions[0].poll_calls == 1
    assert signals.events == ["started"]
    assert signals.frames == signals.states == []


@pytest.mark.parametrize("hands", [
    RoutedHands(None, None), RoutedHands(routed_hand(0.2, "Right"), None),
    RoutedHands(routed_hand(0.2, "Right"), routed_hand(0.7, "Left")),
])
def test_update_uses_exact_preview_inputs_then_emits_frame_and_authoritative_state(
    make_worker, monkeypatch, hands,
):
    worker, factory, signals, _ = make_worker()
    source = np.full((180, 320, 3), 17, dtype=np.uint8)
    before = source.copy()
    state = music_state()
    factory.updates.append(MusicSessionUpdate(source, hands, state))
    calls = []

    def render(frame, routed):
        calls.append((frame, routed))
        return render_role_preview(frame, routed)

    monkeypatch.setattr(worker_module, "render_role_preview", render, raising=False)
    worker.start_session()
    worker.poll()
    assert factory.sessions[0].poll_calls == len(calls) == 1
    assert calls[0][0] is source and calls[0][1] is hands
    assert signals.events == ["started", "frame", "state"]
    assert len(signals.frames) == len(signals.states) == 1
    assert signals.states[0] is state
    display = signals.frames[0]
    assert display.dtype == np.uint8 and display.shape == source.shape
    assert not np.shares_memory(display, source)
    np.testing.assert_array_equal(source, before)
    np.testing.assert_array_equal(display, render_role_preview(source, hands))


def test_emitted_frames_survive_source_mutation_and_reused_next_session_buffer(make_worker):
    worker, factory, signals, _ = make_worker()
    source = np.full((20, 30, 3), 11, dtype=np.uint8)
    hands = RoutedHands(None, None)
    first_update = MusicSessionUpdate(source, hands, music_state())
    factory.updates.append(first_update)
    worker.start_session()
    worker.poll()
    assert len(signals.frames) == 1
    first = signals.frames[0]
    original = first.copy()
    first_update.frame_bgr.fill(35)
    factory.updates.append(MusicSessionUpdate(source, hands, music_state()))
    worker.poll()
    assert len(signals.frames) == 2
    second = signals.frames[1]
    source.fill(99)
    assert not np.shares_memory(first, source)
    assert not np.shares_memory(second, source)
    assert not np.shares_memory(first, second)
    np.testing.assert_array_equal(first, original)
    np.testing.assert_array_equal(second, np.full_like(second, 35))


def test_poll_during_start_does_not_process_partial_session(make_worker):
    worker, factory, signals, _ = make_worker()
    factory.on_start = lambda session: worker.poll()
    worker.start_session()
    assert factory.sessions[0].poll_calls == 0
    worker.poll()
    assert factory.sessions[0].poll_calls == 1
    assert signals.events == ["started"]


def test_frame_subscriber_stop_prevents_state_after_terminal_signals(make_worker):
    worker, factory, signals, _ = make_worker()
    factory.updates.append(MusicSessionUpdate(
        np.zeros((12, 20, 3), dtype=np.uint8), RoutedHands(None, None), music_state(),
    ))
    worker.frame_ready.connect(lambda frame: worker.stop_session())
    worker.start_session()
    worker.poll()
    assert signals.events == ["started", "frame", "stopped", "finished"]
    assert signals.states == []
    assert factory.sessions[0].poll_calls == factory.sessions[0].stop_calls == 1
    assert_no_active_timer(worker)


def test_late_timer_callback_after_finish_cannot_poll_or_emit(make_worker):
    worker, factory, signals, _ = make_worker()
    worker.start_session()
    timer = worker._timer
    worker.stop_session()
    timer.timeout.emit()
    worker.poll()
    worker.start_session()
    assert factory.sessions[0].poll_calls == 0
    assert len(factory.sessions) == 1
    assert signals.events == ["started", "stopped", "finished"]


@pytest.mark.parametrize("phase", ["process", "preview"])
@pytest.mark.parametrize("primary,message", [
    (RuntimeError("primary runtime failure"), "primary runtime failure"),
    (ValueError(), "ValueError"),
    (KeyboardInterrupt("interrupted runtime"), "interrupted runtime"),
])
def test_poll_failure_stops_before_cleanup_and_terminalizes_once(
    make_worker, monkeypatch, phase, primary, message,
):
    worker, factory, signals, _ = make_worker(
        poll_error=primary if phase == "process" else None,
    )
    if phase == "preview":
        factory.updates.append(MusicSessionUpdate(
            np.zeros((12, 20, 3), dtype=np.uint8), RoutedHands(None, None), music_state(),
        ))

        def fail_preview(frame, hands):
            raise primary

        monkeypatch.setattr(worker_module, "render_role_preview", fail_preview)
    worker.start_session()
    timer = worker._timer
    cleanup_observations = []

    def cleanup(session):
        cleanup_observations.append((timer.isActive(), worker._stopping))
        worker.poll()
        worker.stop_session()

    factory.on_stop = cleanup
    worker.session_error.connect(lambda text: worker.stop_session())
    worker.poll()
    worker.poll()
    worker.start_session()
    worker.stop_session()
    assert cleanup_observations == [(False, True)]
    assert signals.events == ["started", "error", "stopped", "finished"]
    assert signals.errors == [message]
    assert signals.frames == signals.states == []
    assert factory.sessions[0].poll_calls == factory.sessions[0].stop_calls == 1
    assert len(factory.sessions) == 1
    assert_no_active_timer(worker)


@pytest.mark.parametrize("phase", ["process", "preview"])
def test_poll_cleanup_failure_does_not_replace_primary(make_worker, monkeypatch, phase):
    primary = RuntimeError("primary processing error")
    worker, factory, signals, _ = make_worker(
        poll_error=primary if phase == "process" else None,
        stop_error=MusicSessionError("secondary cleanup error"),
    )
    if phase == "preview":
        factory.updates.append(MusicSessionUpdate(
            np.zeros((10, 20, 3), dtype=np.uint8), RoutedHands(None, None), music_state(),
        ))

        def fail_preview(frame, hands):
            raise primary

        monkeypatch.setattr(worker_module, "render_role_preview", fail_preview)
    worker.start_session()
    worker.poll()
    assert signals.errors == ["primary processing error"]
    assert signals.events == ["started", "error", "stopped", "finished"]
    assert factory.sessions[0].stop_calls == 1
    assert_no_active_timer(worker)


def test_real_preview_validation_error_is_reported_without_frame_or_state(make_worker):
    worker, factory, signals, _ = make_worker()
    factory.updates.append(MusicSessionUpdate(
        np.zeros((12, 20, 3), dtype=np.float32), RoutedHands(None, None), music_state(),
    ))
    worker.start_session()
    worker.poll()
    assert signals.errors == ["frame_bgr must be a nonempty uint8 H x W x 3 BGR array"]
    assert signals.events == ["started", "error", "stopped", "finished"]
    assert factory.sessions[0].stop_calls == 1
    assert signals.frames == signals.states == []


def wait_until(predicate, timeout_ms=5000):
    """Run the main Qt event loop with a bounded deadline, including on failure."""
    if predicate():
        return True
    loop = QEventLoop()
    check = QTimer()
    check.setInterval(2)
    check.timeout.connect(lambda: loop.quit() if predicate() else None)
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    check.start()
    deadline.start(timeout_ms)
    try:
        loop.exec()
    finally:
        check.stop()
        deadline.stop()
    return bool(predicate())


@pytest.fixture
def make_thread_worker(qt_app):
    live = []
    messages = []
    previous = qInstallMessageHandler(lambda kind, context, text: messages.append(text))

    def build(factory=None):
        factory = factory or SessionFactory()
        worker = MusicSessionWorker(config(), session_factory=factory)
        thread = QThread()
        worker.moveToThread(thread)
        collector = SignalCollector(worker)
        observations = []

        def started(initial):
            timer = worker._timer
            observations.append((
                QThread.currentThread() == thread, worker.thread() == thread,
                timer.thread() == thread, timer.parent() is worker,
                timer.interval(), timer.isActive(),
            ))

        worker.session_started.connect(started, Qt.ConnectionType.DirectConnection)
        thread.started.connect(worker.start_session)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        live.append((worker, thread))
        return worker, thread, factory, collector, observations

    yield build
    try:
        for worker, thread in live:
            if thread.isRunning():
                if isValid(worker):
                    QMetaObject.invokeMethod(worker, "stop_session", Qt.ConnectionType.QueuedConnection)
                if not wait_until(lambda: not thread.isRunning()):
                    thread.quit()
            assert thread.wait(5000), "test QThread did not quit cleanly"
            thread.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        qt_app.processEvents()
    finally:
        qInstallMessageHandler(previous)
    assert messages == [], f"Qt lifecycle warnings: {messages}"


def test_real_thread_affinity_and_queued_stop_while_timer_is_active(make_thread_worker):
    worker, thread, factory, signals, observations = make_thread_worker()
    active_when_polling = []
    inactive_when_stopping = []
    factory.on_poll = lambda session: active_when_polling.append(worker._timer.isActive())

    def stopping(session):
        inactive_when_stopping.append(not any(t.isActive() for t in worker.findChildren(QTimer)))

    factory.on_stop = stopping
    thread.start()
    assert wait_until(lambda: bool(active_when_polling) and signals.events == ["started"])
    assert active_when_polling and all(active_when_polling)
    assert observations == [(True, True, True, True, 10, False)]
    assert QMetaObject.invokeMethod(worker, "stop_session", Qt.ConnectionType.QueuedConnection)
    assert wait_until(lambda: signals.events == ["started", "stopped", "finished"]
                      and not thread.isRunning())
    assert thread.wait(5000)
    assert inactive_when_stopping == [True]
    assert factory.call_threads == [thread]
    session = factory.sessions[0]
    assert session.start_calls == session.stop_calls == 1 and session.poll_calls >= 1
    assert all(call_thread == thread for name, call_thread in session.call_threads)
    assert not isValid(worker)


def test_stop_queued_during_start_finishes_after_running_without_restarting(make_thread_worker):
    worker, thread, factory, signals, observations = make_thread_worker()
    queued = []

    def during_start(session):
        queued.append(QMetaObject.invokeMethod(worker, "stop_session", Qt.ConnectionType.QueuedConnection))
        queued.append(QMetaObject.invokeMethod(worker, "start_session", Qt.ConnectionType.QueuedConnection))

    factory.on_start = during_start
    thread.start()
    assert wait_until(lambda: signals.events == ["started", "stopped", "finished"]
                      and not thread.isRunning())
    assert queued == [True, True]
    assert observations == [(True, True, True, True, 10, False)]
    assert len(factory.sessions) == 1
    assert factory.sessions[0].start_calls == factory.sessions[0].stop_calls == 1
    assert factory.sessions[0].lifecycle is SessionLifecycle.STOPPED


def test_frames_are_owned_across_real_queued_delivery_and_next_poll(make_thread_worker, qt_app):
    worker, thread, factory, signals, _ = make_thread_worker()
    source = np.full((20, 30, 3), 11, dtype=np.uint8)
    state = music_state()
    factory.updates.append(MusicSessionUpdate(source, RoutedHands(None, None), state))

    def next_poll(session):
        if session.poll_calls > 1:
            source.fill(77)

    factory.on_poll = next_poll
    thread.start()
    assert wait_until(lambda: len(signals.frames) == 1 and factory.sessions[0].poll_calls >= 2)
    assert signals.events == ["started", "frame", "state"]
    assert signals.states[0] is state
    assert signals.frame_threads == [qt_app.thread()]
    np.testing.assert_array_equal(source, np.full_like(source, 77))
    np.testing.assert_array_equal(signals.frames[0], np.full_like(source, 11))
    assert not np.shares_memory(source, signals.frames[0])
    assert QMetaObject.invokeMethod(worker, "stop_session", Qt.ConnectionType.QueuedConnection)
    assert wait_until(lambda: signals.events[-2:] == ["stopped", "finished"]
                      and not thread.isRunning())


@pytest.mark.parametrize("phase", ["factory", "start", "process", "preview", "stop"])
def test_errors_in_real_thread_finish_cleanly_without_escaping_qt(
    make_thread_worker, monkeypatch, capfd, phase,
):
    primary = RuntimeError("thread primary failure")
    failures = {"stop_error": MusicSessionError("secondary cleanup")}
    if phase in {"factory", "start"}:
        failures[phase + "_error"] = primary
    elif phase == "process":
        failures["poll_error"] = primary
    elif phase == "stop":
        failures["stop_error"] = primary
    factory = SessionFactory(**failures)
    if phase == "preview":
        factory.updates.append(MusicSessionUpdate(
            np.zeros((12, 20, 3), dtype=np.uint8), RoutedHands(None, None), music_state(),
        ))

        def fail_preview(frame, hands):
            raise primary

        monkeypatch.setattr(worker_module, "render_role_preview", fail_preview)
    worker, thread, _, signals, observations = make_thread_worker(factory)
    thread.start()
    if phase == "stop":
        assert wait_until(lambda: signals.events == ["started"])
        assert QMetaObject.invokeMethod(worker, "stop_session", Qt.ConnectionType.QueuedConnection)
    expected = (["started"] if phase in {"process", "preview", "stop"} else [])
    expected += ["error", "stopped", "finished"]
    assert wait_until(lambda: signals.events == expected and not thread.isRunning())
    assert signals.errors == ["thread primary failure"]
    assert signals.frames == signals.states == []
    assert len(factory.configs) == 1
    if factory.sessions:
        assert factory.sessions[0].stop_calls == 1
        assert factory.sessions[0].lifecycle is SessionLifecycle.STOPPED
    assert thread.wait(5000)
    assert not isValid(worker)
    assert capfd.readouterr().err == ""


def test_public_slots_are_registered_with_qt_metaobject(make_worker):
    worker, _, _, _ = make_worker()
    for name in ("start_session()", "poll()", "stop_session()"):
        assert worker.metaObject().indexOfSlot(name) >= 0


def test_worker_has_no_widget_thread_creation_or_blocking_loop_dependencies():
    tree = ast.parse(inspect.getsource(worker_module))
    qt_imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module.startswith("PySide6"):
            assert node.module == "PySide6.QtCore"
            qt_imports.extend(name.name for name in node.names)
        if isinstance(node, ast.Import):
            assert all(not name.name.startswith("PySide6.QtWidgets") for name in node.names)
        assert not isinstance(node, ast.While)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                assert node.func.attr not in {"terminate", "sleep"}
            if isinstance(node.func, ast.Name):
                assert node.func.id not in {"QThread", "QApplication", "QImage", "QPixmap", "sleep"}
    assert set(qt_imports) <= {"QObject", "QTimer", "Signal", "Slot"}


def test_all_required_imports_create_no_session_timer_application_or_native_resources():
    script = """
import importlib
import sys
import cv2
from PySide6 import QtCore
import musicpower.music.audio as audio
import musicpower.vision.tracker as tracker
import musicpower.vision.two_hand_tracker as two

assert QtCore.QCoreApplication.instance() is None
application_type = QtCore.QCoreApplication
def forbidden(*args, **kwargs):
    raise AssertionError('resource construction during import')
audio.FluidSynthAudioEngine = forbidden
audio._load_fluidsynth_module = forbidden
tracker.HandTracker = tracker.LatestFrameCamera = forbidden
two.TwoHandTracker = forbidden
cv2.VideoCapture = forbidden
cv2.imshow = cv2.namedWindow = cv2.waitKey = cv2.destroyAllWindows = forbidden
import musicpower.music.session as session
session.MusicSession = forbidden
QtCore.QTimer = forbidden
QtCore.QThread = forbidden
QtCore.QCoreApplication = forbidden
for name in ('musicpower', 'musicpower.app', 'musicpower.music_app',
             'musicpower.music.session', 'musicpower.gui', 'musicpower.gui.worker'):
    importlib.import_module(name)
assert 'PySide6.QtWidgets' not in sys.modules
assert 'fluidsynth' not in sys.modules
assert application_type.instance() is None
print('worker imports are inert')
"""
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["QT_QPA_PLATFORM"] = "offscreen"
    result = subprocess.run(
        [sys.executable, "-c", script], env=environment, capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "worker imports are inert"
