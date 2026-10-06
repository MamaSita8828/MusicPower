"""One-use MusicSession adapter for an externally owned Qt worker thread."""

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from musicpower.gui.preview import render_role_preview
from musicpower.music.session import MusicSession, MusicSessionConfig


class MusicSessionWorker(QObject):
    """Call lifecycle slots in the worker's thread, using queued connections."""

    frame_ready = Signal(object)
    state_changed = Signal(object)
    session_started = Signal(object)
    session_stopped = Signal()
    session_error = Signal(str)
    finished = Signal()

    def __init__(self, config: MusicSessionConfig, *, session_factory=MusicSession) -> None:
        super().__init__()
        self._config = config
        self._session_factory = session_factory
        self._session: MusicSession | None = None
        self._timer: QTimer | None = None
        self._started = False
        self._stopping = False
        self._finished = False

    @Slot()
    def start_session(self) -> None:
        if self._started or self._stopping or self._finished:
            return
        self._started = True
        try:
            self._session = self._session_factory(self._config)
            initial_state = self._session.start()
            timer = QTimer(self)
            timer.setInterval(10)
            timer.timeout.connect(self.poll)
            self._timer = timer
            self.session_started.emit(initial_state)
            if not self._stopping and not self._finished:
                timer.start()
        except BaseException as error:
            self._complete(error)

    @Slot()
    def poll(self) -> None:
        if (
            not self._started or self._stopping or self._finished
            or self._session is None or self._timer is None
        ):
            return
        try:
            update = self._session.process_latest()
            if update is None:
                return
            display_frame = render_role_preview(update.frame_bgr, update.routed_hands)
        except BaseException as error:
            self._complete(error)
            return
        self.frame_ready.emit(display_frame)
        if not self._stopping and not self._finished:
            self.state_changed.emit(update.state)

    @Slot()
    def stop_session(self) -> None:
        self._complete()

    def _complete(self, primary: BaseException | None = None) -> None:
        if self._stopping or self._finished:
            return
        self._stopping = True
        if self._timer is not None:
            self._timer.stop()
            self._timer.deleteLater()
            self._timer = None
        if self._session is not None:
            try:
                self._session.stop()
            except BaseException as cleanup_error:
                if primary is None:
                    primary = cleanup_error
            finally:
                self._session = None
        self._finished = True
        if primary is not None:
            self.session_error.emit(str(primary) or type(primary).__name__)
        self.session_stopped.emit()
        self.finished.emit()
