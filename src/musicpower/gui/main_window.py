"""Main-thread MusicPower UI; session resources belong to the worker."""

from enum import Enum
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QEvent, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QCloseEvent, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPushButton, QSizePolicy, QSpinBox,
    QVBoxLayout, QWidget,
)

from musicpower.config import (
    ProfileConfig, ProfileMode, default_air_profile, profile_to_dict, validate_profile,
)
from musicpower.gui.profiles import ProfileDialog, default_pad_profile
from musicpower.gui.settings import SettingsStore
from musicpower.gui.theme import APP_STYLESHEET
from musicpower.gui.worker import MusicSessionWorker
from musicpower.music.actions import validate_air_profile
from musicpower.music.models import (
    INSTRUMENT_PROFILES, HandMode, HandRoles, InstrumentId, MusicState, PitchMode,
)
from musicpower.music.pad import GesturePadState, validate_pad_profile
from musicpower.music.session import MusicSessionConfig


class SessionUiState(str, Enum):
    READY = "READY"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"


class _InstrumentCombo(QComboBox):
    """Restore the enum that Qt's QVariant converts to its underlying string."""

    def itemData(self, index: int, role=Qt.ItemDataRole.UserRole):
        data = super().itemData(index, role)
        return InstrumentId(data) if role == Qt.ItemDataRole.UserRole and data is not None else data

    def currentData(self, role=Qt.ItemDataRole.UserRole):
        return self.itemData(self.currentIndex(), role)


class MainWindow(QMainWindow):
    _stop_requested = Signal()

    def __init__(
        self, *, settings_store: SettingsStore | None = None,
        worker_factory=MusicSessionWorker, parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings_store = settings_store if settings_store is not None else SettingsStore()
        self._worker_factory = worker_factory
        self._thread = None
        self._worker = None
        self._last_display_pixmap = None
        self._last_error = None
        self._session_has_started = False
        self._close_pending = False
        self._allow_close = False
        self._stop_sent = False
        self._active_profile: ProfileConfig | None = None
        self._profile_dialog: ProfileDialog | None = None
        self._restart_after_stop = False
        self._ui_state = SessionUiState.READY
        self.setObjectName("main_window")
        self.setWindowTitle("MusicPower — Управление музыкой жестами")
        self.setStyleSheet(APP_STYLESHEET)
        self.setMinimumSize(1100, 700)
        self.resize(1440, 900)
        self._build_layout()
        self._populate_preferences()
        self._connect_settings()
        self._start_button.clicked.connect(self._start_session)
        self._stop_button.clicked.connect(self._stop_session)
        for sequence in ("Q", "Shift+Q", "Esc"):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(self.close)
        geometry = self._settings_store.load_geometry()
        if geometry is not None and not self.restoreGeometry(geometry):
            self.resize(1440, 900)
        self._set_ui_state(SessionUiState.READY)

    @property
    def ui_state(self) -> SessionUiState:
        return self._ui_state

    @property
    def active_profile(self) -> ProfileConfig | None:
        return self._active_profile

    def set_active_profile(self, profile: ProfileConfig | None, *, restart_if_running: bool = True) -> None:
        """Apply a validated profile. If running, stop cleanly (STOP_ALL) first."""
        if profile is not None:
            validate_profile(profile_to_dict(profile))
            if profile.mode is ProfileMode.AIR_INSTRUMENT:
                validate_air_profile(profile)
            elif profile.mode is ProfileMode.GESTURE_PAD:
                validate_pad_profile(profile)
        self._active_profile = profile
        self._update_profile_badge()
        if self._ui_state is SessionUiState.RUNNING and restart_if_running:
            self._restart_after_stop = True
            self._stop_session()
        elif self._ui_state is SessionUiState.READY:
            self._reset_cards()

    def _update_profile_badge(self) -> None:
        if not hasattr(self, "_profile_badge"):
            return
        if self._active_profile is None:
            self._profile_badge.setText("Профиль: По умолчанию (Air)")
        else:
            mode_tag = "Air" if self._active_profile.mode is ProfileMode.AIR_INSTRUMENT else "Pad"
            self._profile_badge.setText(f"Профиль: {self._active_profile.metadata.name} ({mode_tag})")

    @Slot()
    def _open_profile_dialog(self) -> ProfileDialog:
        dialog = ProfileDialog(current_profile=self._active_profile, parent=self)
        dialog.profile_applied.connect(self.set_active_profile)
        self._profile_dialog = dialog
        dialog.show()
        return dialog

    @staticmethod
    def _label(text: str, *, muted: bool = False, size: int | None = None) -> QLabel:
        label = QLabel(text)
        if muted:
            label.setProperty("semantic", "muted")
        if size is not None:
            label.setStyleSheet(f"font-size: {size}px; font-weight: 600;")
        return label

    @staticmethod
    def _button(text: str, name: str, variant: str, segment: str | None = None) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(name)
        button.setProperty("variant", variant)
        if segment is not None:
            button.setCheckable(True)
            button.setProperty("segment", segment)
        return button

    def _segments(self, layout, first, last) -> QButtonGroup:
        row = QHBoxLayout()
        row.setSpacing(0)
        row.addWidget(first)
        row.addWidget(last)
        layout.addLayout(row)
        group = QButtonGroup(self)
        group.setExclusive(True)
        group.addButton(first)
        group.addButton(last)
        return group

    def _build_layout(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(24, 16, 24, 12)
        layout.setSpacing(10)

        header_row = QHBoxLayout()
        header = QVBoxLayout()
        header.setSpacing(2)
        header.addWidget(self._label("♪ MusicPower", size=28))
        header.addWidget(self._label("Управление музыкой жестами", muted=True))
        header_row.addLayout(header, 1)

        profile_row = QHBoxLayout()
        profile_row.setSpacing(10)
        self._profile_badge = self._label("Профиль: По умолчанию (Air)", muted=True)
        self._profile_badge.setObjectName("profile_badge_label")
        self._profile_button = self._button("⚙ Профили и жесты…", "profile_button", "default")
        self._profile_button.clicked.connect(self._open_profile_dialog)
        profile_row.addWidget(self._profile_badge)
        profile_row.addWidget(self._profile_button)
        header_row.addLayout(profile_row)
        layout.addLayout(header_row)

        body = QHBoxLayout()
        body.setSpacing(20)
        camera_panel = QFrame()
        camera_panel.setProperty("panel", True)
        camera_layout = QVBoxLayout(camera_panel)
        camera_layout.setContentsMargins(16, 16, 16, 16)
        self._camera_preview = QLabel()
        self._camera_preview.setObjectName("camera_preview")
        self._camera_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._camera_preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._camera_preview.setMinimumSize(1, 1)
        self._camera_preview.setProperty("semantic", "muted")
        self._camera_preview.installEventFilter(self)
        camera_layout.addWidget(self._camera_preview)
        body.addWidget(camera_panel, 1)

        sidebar = QFrame()
        sidebar.setObjectName("settings_panel")
        sidebar.setProperty("panel", True)
        sidebar.setFixedWidth(320)
        settings = QVBoxLayout(sidebar)
        settings.setContentsMargins(16, 16, 16, 16)
        settings.setSpacing(4)
        settings.addWidget(self._label("Сеанс", size=18))
        camera_row = QHBoxLayout()
        camera_row.addWidget(self._label("Камера", muted=True))
        self._camera_spin = QSpinBox()
        self._camera_spin.setObjectName("camera_spin")
        self._camera_spin.setRange(0, 99)
        camera_row.addWidget(self._camera_spin, 1)
        settings.addLayout(camera_row)
        settings.addWidget(self._label("SoundFont", muted=True))
        soundfont_row = QHBoxLayout()
        self._soundfont_edit = QLineEdit()
        self._soundfont_edit.setObjectName("soundfont_edit")
        self._soundfont_edit.setReadOnly(True)
        self._soundfont_edit.setMinimumWidth(1)
        soundfont_row.addWidget(self._soundfont_edit, 1)
        self._soundfont_browse = self._button("Обзор…", "soundfont_browse_button", "default")
        soundfont_row.addWidget(self._soundfont_browse)
        settings.addLayout(soundfont_row)
        settings.addWidget(self._label("Аудио: FluidSynth", muted=True))
        settings.addWidget(self._label("Режим рук", size=16))
        self._two_hand = self._button("Две руки", "hand_mode_two_button", "segmented", "first")
        self._one_hand = self._button("Одна рука", "hand_mode_one_button", "segmented", "last")
        self._mode_group = self._segments(settings, self._two_hand, self._one_hand)
        settings.addWidget(self._label("Роли рук", size=16))
        self._roles_normal = self._button("Обычный", "roles_normal_button", "segmented", "first")
        self._roles_swapped = self._button("Swap", "roles_swapped_button", "segmented", "last")
        self._roles_group = self._segments(settings, self._roles_normal, self._roles_swapped)
        self._roles_help = self._label("", muted=True)
        self._roles_help.setObjectName("roles_help_label")
        self._roles_help.setWordWrap(True)
        settings.addWidget(self._roles_help)
        settings.addWidget(self._label("Начальный инструмент", size=16))
        self._instrument_combo = _InstrumentCombo()
        self._instrument_combo.setObjectName("initial_instrument_combo")
        for title, instrument in (
            ("Фортепиано", InstrumentId.PIANO), ("Скрипка", InstrumentId.VIOLIN),
            ("Акустическая гитара", InstrumentId.ACOUSTIC_GUITAR),
            ("Флейта", InstrumentId.FLUTE), ("Виолончель", InstrumentId.CELLO),
        ):
            self._instrument_combo.addItem(title, instrument)
        settings.addWidget(self._instrument_combo)
        settings.addStretch(1)
        settings.addWidget(self._label("Управление", size=16))
        controls = QHBoxLayout()
        self._start_button = self._button("▶ Старт", "start_button", "primary")
        self._stop_button = self._button("■ Стоп", "stop_button", "stop")
        controls.addWidget(self._start_button)
        controls.addWidget(self._stop_button)
        settings.addLayout(controls)
        body.addWidget(sidebar)
        layout.addLayout(body, 1)

        cards = QHBoxLayout()
        cards.setSpacing(10)
        self._card_values = {}
        for name, title, stretch in (
            ("instrument", "Инструмент", 3), ("pitch_mode", "Режим", 2),
            ("note", "Нота", 2), ("volume", "Громкость", 3),
            ("session_state", "Состояние", 2), ("play_hand", "Play", 2),
            ("expression_hand", "Expression", 3),
        ):
            card = QFrame()
            card.setProperty("card", True)
            card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(14, 10, 14, 10)
            card_layout.setSpacing(6)
            title_label = self._label(title, muted=True)
            title_label.setWordWrap(True)
            card_layout.addWidget(title_label)
            card_value = self._label("—", size=16)
            card_value.setObjectName(name + "_card_value")
            card_value.setWordWrap(True)
            card_layout.addWidget(card_value, 1)
            self._card_values[name] = card_value
            if name in ("play_hand", "expression_hand"):
                card_value.setProperty("semantic", "play" if name == "play_hand" else "expression")
            cards.addWidget(card, stretch)
        layout.addLayout(cards)
        help_row = QHBoxLayout()
        help_text = self._label(
            "OPEN_PALM — играть · FIST — остановить · "
            "VICTORY — сменить инструмент · INDEX_UP — сменить режим", muted=True,
        )
        help_text.setWordWrap(True)
        help_row.addWidget(help_text, 1)
        help_row.addWidget(self._label("Q / Esc — выход", muted=True))
        layout.addLayout(help_row)
        self._status_message = self._label("", muted=True)
        self._status_message.setObjectName("status_message")
        layout.addWidget(self._status_message)
        self._settings_controls = (
            self._camera_spin, self._soundfont_edit, self._soundfont_browse,
            self._two_hand, self._one_hand, self._roles_normal, self._roles_swapped,
            self._instrument_combo,
        )
        for control in (*self._settings_controls, self._start_button, self._stop_button):
            control.setMinimumHeight(control.sizeHint().height())

    def _populate_preferences(self) -> None:
        preferences = self._settings_store.load_preferences()
        self._camera_spin.setValue(preferences.camera_index)
        self._set_soundfont_field(preferences.soundfont_path)
        (self._two_hand if preferences.hand_mode is HandMode.TWO_HAND else self._one_hand).setChecked(True)
        (self._roles_normal if preferences.hand_roles is HandRoles.NORMAL else self._roles_swapped).setChecked(True)
        self._instrument_combo.setCurrentIndex(self._instrument_combo.findData(preferences.initial_instrument))
        self._update_roles_help()

    def _connect_settings(self) -> None:
        self._camera_spin.valueChanged.connect(self._save_camera)
        self._mode_group.buttonClicked.connect(self._save_mode)
        self._roles_group.buttonClicked.connect(self._save_roles)
        self._instrument_combo.currentIndexChanged.connect(self._save_instrument)
        self._soundfont_browse.clicked.connect(self._browse_soundfont)

    def _selected_hand_mode(self) -> HandMode:
        return HandMode.TWO_HAND if self._two_hand.isChecked() else HandMode.ONE_HAND

    def _selected_hand_roles(self) -> HandRoles:
        return HandRoles.NORMAL if self._roles_normal.isChecked() else HandRoles.SWAPPED

    def _update_roles_help(self) -> None:
        self._roles_help.setText(
            "Play — правая · Expression — левая" if self._selected_hand_roles() is HandRoles.NORMAL
            else "Play — левая · Expression — правая"
        )

    def _set_soundfont_field(self, path: Path) -> None:
        self._soundfont_edit.setText(str(path))
        self._soundfont_edit.setToolTip(str(path))

    @Slot(int)
    def _save_camera(self, value: int) -> None:
        if self._ui_state is SessionUiState.READY:
            self._settings_store.save_camera_index(value)

    def _save_mode(self) -> None:
        if self._ui_state is SessionUiState.READY:
            self._settings_store.save_hand_mode(self._selected_hand_mode())

    def _save_roles(self) -> None:
        if self._ui_state is SessionUiState.READY:
            self._settings_store.save_hand_roles(self._selected_hand_roles())
            self._update_roles_help()

    @Slot(int)
    def _save_instrument(self, _index: int) -> None:
        if self._ui_state is SessionUiState.READY:
            self._settings_store.save_initial_instrument(self._instrument_combo.currentData())
            self._reset_cards()

    @Slot()
    def _browse_soundfont(self) -> None:
        if self._ui_state is not SessionUiState.READY:
            return
        filename, _filter = QFileDialog.getOpenFileName(
            self, "Выберите SoundFont", self._soundfont_edit.text(), "SoundFont (*.sf2)",
        )
        if not filename:
            return
        path = Path(filename)
        try:
            self._settings_store.save_soundfont_path(path)
        except ValueError:
            QMessageBox.critical(self, "Не удалось выбрать SoundFont", "Выберите существующий файл SoundFont (.sf2).")
            return
        self._set_soundfont_field(path)

    def _reset_cards(self) -> None:
        if self._active_profile is not None and self._active_profile.mode is ProfileMode.GESTURE_PAD:
            for label in self._card_values.values():
                label.setText("—")
            self._card_values["instrument"].setText("Gesture Pad")
            self._card_values["pitch_mode"].setText("ПЭД")
            self._card_values["session_state"].setText("ГОТОВ")
            self._set_semantic(self._card_values["session_state"], "muted")
            return
        profile = next(p for p in INSTRUMENT_PROFILES if p.id is self._instrument_combo.currentData())
        for label in self._card_values.values():
            label.setText("—")
        self._card_values["instrument"].setText(profile.display_name_ru)
        self._card_values["pitch_mode"].setText("ГАММА" if profile.default_pitch_mode is PitchMode.SCALE else "ПЛАВНЫЙ")
        self._card_values["session_state"].setText("ГОТОВ")
        self._set_semantic(self._card_values["session_state"], "muted")

    @staticmethod
    def _set_semantic(label: QLabel, semantic: str) -> None:
        label.setProperty("semantic", semantic)
        label.style().unpolish(label)
        label.style().polish(label)

    def _set_ui_state(self, state: SessionUiState) -> None:
        self._ui_state = state
        for control in self._settings_controls:
            control.setEnabled(state is SessionUiState.READY)
        self._start_button.setEnabled(state is SessionUiState.READY)
        self._stop_button.setEnabled(state is SessionUiState.RUNNING)
        if hasattr(self, "_profile_button"):
            self._profile_button.setEnabled(state in (SessionUiState.READY, SessionUiState.RUNNING))
        messages = {
            SessionUiState.READY: "Готово", SessionUiState.STARTING: "Подготовка сессии...",
            SessionUiState.RUNNING: "Сессия запущена", SessionUiState.STOPPING: "Остановка сессии...",
        }
        self._status_message.setText(messages[state])
        if state is not SessionUiState.RUNNING:
            self._last_display_pixmap = None
            self._camera_preview.clear()
            self._camera_preview.setText({
                SessionUiState.READY: "♪ MusicPower\n\nКамера пока не запущена\n\nНастройте сеанс\nи нажмите «Старт»",
                SessionUiState.STARTING: "Подготовка музыкальной сессии...",
                SessionUiState.STOPPING: "Остановка музыкальной сессии...",
            }[state])
        if state is SessionUiState.READY:
            self._reset_cards()
        elif state in (SessionUiState.STARTING, SessionUiState.STOPPING):
            self._card_values["session_state"].setText(
                "ЗАПУСК..." if state is SessionUiState.STARTING else "СТОП..."
            )
            self._set_semantic(self._card_values["session_state"], "muted")

    @Slot()
    def _start_session(self) -> None:
        if self._ui_state is not SessionUiState.READY or self._thread is not None or self._close_pending:
            return
        # Lock the UI before any factory call, including reentrant clicks.
        self._set_ui_state(SessionUiState.STARTING)
        self._last_error = None
        self._session_has_started = False
        self._stop_sent = False
        try:
            config = MusicSessionConfig(
                model_path=Path("models/hand_landmarker.task"),
                soundfont_path=Path(self._soundfont_edit.text()),
                camera_index=self._camera_spin.value(),
                hand_mode=self._selected_hand_mode(), hand_roles=self._selected_hand_roles(),
                initial_instrument=self._instrument_combo.currentData(),
                profile=self._active_profile,
            )
            worker = self._worker_factory(config)
        except Exception as error:
            self._last_error = str(error) or type(error).__name__
            self._set_ui_state(SessionUiState.READY)
            self._show_pending_error()
            return

        thread = QThread(self)
        self._thread, self._worker = thread, worker
        worker.moveToThread(thread)
        thread.started.connect(worker.start_session)
        worker.session_started.connect(self._on_session_started, Qt.ConnectionType.QueuedConnection)
        worker.state_changed.connect(self._on_state_changed, Qt.ConnectionType.QueuedConnection)
        worker.frame_ready.connect(self._on_frame_ready, Qt.ConnectionType.QueuedConnection)
        worker.session_error.connect(self._on_session_error, Qt.ConnectionType.QueuedConnection)
        self._stop_requested.connect(worker.stop_session, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(self._on_thread_finished, Qt.ConnectionType.QueuedConnection)
        thread.finished.connect(thread.deleteLater)
        thread.start()

    @Slot(object)
    def _on_session_started(self, initial_state: object) -> None:
        if self._ui_state is not SessionUiState.STARTING or self._close_pending:
            return
        self._session_has_started = True
        self._camera_preview.clear()
        self._set_ui_state(SessionUiState.RUNNING)
        self._show_music_state(initial_state)

    @Slot(object)
    def _on_state_changed(self, state: object) -> None:
        if self._ui_state is SessionUiState.RUNNING:
            self._show_music_state(state)

    def _show_music_state(self, state: object) -> None:
        if isinstance(state, MusicState):
            profile = next(p for p in INSTRUMENT_PROFILES if p.id is state.instrument)
            values = self._card_values
            values["instrument"].setText(profile.display_name_ru)
            values["pitch_mode"].setText("ГАММА" if state.pitch_mode is PitchMode.SCALE else "ПЛАВНЫЙ")
            note = state.display_note or "—"
            if state.display_note is not None and state.pitch_mode is PitchMode.CONTINUOUS and state.cents_offset is not None:
                note += f" {round(state.cents_offset):+d}"
            values["note"].setText(note)
            volume = f"{min(100, max(0, round(state.expression_value * 100 / 127)))}%"
            if state.hand_mode is HandMode.ONE_HAND:
                volume += " (фиксированная)"
            values["volume"].setText(volume)
            values["session_state"].setText("ИГРАЕТ" if state.is_playing else "ТИШИНА")
            self._set_semantic(values["session_state"], "success" if state.is_playing else "muted")
            play, expression = ("Правая", "Левая") if state.hand_roles is HandRoles.NORMAL else ("Левая", "Правая")
            values["play_hand"].setText(play + (" ✓" if state.play_hand_detected else " —"))
            values["expression_hand"].setText(
                "Не используется" if state.hand_mode is HandMode.ONE_HAND
                else expression + (" ✓" if state.expression_hand_detected else " —")
            )
        elif isinstance(state, GesturePadState):
            values = self._card_values
            if state.instrument is not None:
                inst_profile = next((p for p in INSTRUMENT_PROFILES if p.id is state.instrument), None)
                values["instrument"].setText(inst_profile.display_name_ru if inst_profile else "Gesture Pad")
            elif state.active_voices:
                names = [next((p.display_name_ru for p in INSTRUMENT_PROFILES if p.id is v.instrument), "Пэд") for v in state.active_voices]
                values["instrument"].setText(", ".join(names))
            else:
                values["instrument"].setText("Gesture Pad")
            values["pitch_mode"].setText("ПЭД")
            if state.active_voices:
                values["note"].setText(", ".join(v.display_note for v in state.active_voices))
            else:
                values["note"].setText(state.display_note or "—")
            volume = f"{min(100, max(0, round(state.expression_value * 100 / 127)))}%"
            if state.hand_mode is HandMode.ONE_HAND:
                volume += " (фиксированная)"
            values["volume"].setText(volume)
            values["session_state"].setText("ИГРАЕТ" if state.is_playing else "ТИШИНА")
            self._set_semantic(values["session_state"], "success" if state.is_playing else "muted")
            play, expression = ("Правая", "Левая") if state.hand_roles is HandRoles.NORMAL else ("Левая", "Правая")
            values["play_hand"].setText(play + (" ✓" if state.play_hand_detected else " —"))
            values["expression_hand"].setText(
                "Не используется" if state.hand_mode is HandMode.ONE_HAND
                else expression + (" ✓" if state.expression_hand_detected else " —")
            )
        else:
            self._fail_session("Не удалось прочитать состояние музыкальной сессии. Попробуйте запустить сеанс снова.")

    @Slot(object)
    def _on_frame_ready(self, frame: object) -> None:
        if self._ui_state is not SessionUiState.RUNNING:
            return
        if (not isinstance(frame, np.ndarray) or frame.dtype != np.uint8 or frame.ndim != 3
                or frame.shape[0] == 0 or frame.shape[1] == 0 or frame.shape[2] != 3):
            self._fail_session("Не удалось отобразить кадр камеры. Остановите сеанс и попробуйте запустить его снова.")
            return
        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            height, width, _channels = rgb.shape
            # Detach Qt pixels from the temporary NumPy storage before returning.
            image = QImage(rgb.data, width, height, rgb.strides[0], QImage.Format.Format_RGB888).copy()
            self._last_display_pixmap = QPixmap.fromImage(image)
            self._rescale_preview()
        except Exception as error:
            self._fail_session(f"Не удалось отобразить кадр камеры: {error}")

    def _rescale_preview(self) -> None:
        if self._ui_state is SessionUiState.RUNNING and self._last_display_pixmap is not None:
            self._camera_preview.setPixmap(self._last_display_pixmap.scaled(
                self._camera_preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))

    def eventFilter(self, watched, event) -> bool:
        if watched is self._camera_preview and event.type() == QEvent.Type.Resize:
            self._rescale_preview()
        return super().eventFilter(watched, event)

    @Slot()
    def _stop_session(self) -> None:
        if self._ui_state is SessionUiState.RUNNING:
            self._set_ui_state(SessionUiState.STOPPING)
            self._request_worker_stop()

    def _request_worker_stop(self) -> None:
        if self._worker is not None and not self._stop_sent:
            self._stop_sent = True
            self._stop_requested.emit()

    def _fail_session(self, message: str) -> None:
        if self._last_error is None:
            self._last_error = message
        self._set_ui_state(SessionUiState.STOPPING)
        self._request_worker_stop()

    @Slot(str)
    def _on_session_error(self, message: str) -> None:
        if self._thread is not None:
            self._fail_session(message)

    @Slot()
    def _on_thread_finished(self) -> None:
        # Qt emitted finished: the worker has completed its own resource cleanup.
        self._thread = None
        self._worker = None
        self._set_ui_state(SessionUiState.READY)
        if self._restart_after_stop:
            self._restart_after_stop = False
            QTimer.singleShot(0, self._start_session)
            return
        if self._close_pending:
            self._last_error = None
            self._allow_close = True
            QTimer.singleShot(0, self.close)
        else:
            self._show_pending_error()

    def _show_pending_error(self) -> None:
        if self._last_error is not None:
            message = self._last_error
            self._last_error = None
            self._status_message.setText("Ошибка сессии")
            title = "Ошибка MusicPower" if self._session_has_started else "Не удалось запустить MusicPower"
            QMessageBox.critical(self, title, message)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._thread is not None and not self._allow_close:
            self._close_pending = True
            self._set_ui_state(SessionUiState.STOPPING)
            self._request_worker_stop()
            event.ignore()
            return
        self._settings_store.save_geometry(self.saveGeometry())
        event.accept()
