"""Profile configuration editor, mode selector, gesture editor, and dialog for PySide6."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFrame,
    QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QScrollArea, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from musicpower.config import (
    ActionType, Duration, DurationUnit, GestureAction, GestureBinding,
    GestureLabel, InstrumentId, NextInstrumentAction, NoneAction,
    PitchMode, PlayAirAction, PlayNoteAction, ProfileConfig, ProfileMetadata,
    ProfileMode, ProfileValidationError, RepeatConfig, SetInstrumentAction,
    StopAllAction, TempoConfig, TogglePitchModeAction, default_air_profile,
    parse_profile_json, profile_to_dict, validate_profile,
)
from musicpower.gui.theme import APP_STYLESHEET
from musicpower.music.actions import validate_air_profile
from musicpower.music.pad import validate_pad_profile
from musicpower.music.pitch import midi_note_name


class _EnumCombo(QComboBox):
    """Combobox that reliably preserves Python Enum instances instead of raw QVariant strings."""

    def __init__(self, enum_cls: Any = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._enum_cls = enum_cls

    def itemData(self, index: int, role=Qt.ItemDataRole.UserRole):
        data = super().itemData(index, role)
        if role == Qt.ItemDataRole.UserRole and data is not None and self._enum_cls is not None:
            try:
                return self._enum_cls(data)
            except (ValueError, TypeError):
                return data
        return data

    def currentData(self, role=Qt.ItemDataRole.UserRole):
        return self.itemData(self.currentIndex(), role)


GESTURE_NAMES_RU: dict[GestureLabel, str] = {
    GestureLabel.OPEN_PALM: "Открытая ладонь (OPEN_PALM)",
    GestureLabel.FIST: "Кулак (FIST)",
    GestureLabel.VICTORY: "Знак победы (VICTORY)",
    GestureLabel.INDEX_UP: "Указательный вверх (INDEX_UP)",
}

INSTRUMENTS: tuple[tuple[str, InstrumentId], ...] = (
    ("Фортепиано", InstrumentId.PIANO),
    ("Скрипка", InstrumentId.VIOLIN),
    ("Акустическая гитара", InstrumentId.ACOUSTIC_GUITAR),
    ("Флейта", InstrumentId.FLUTE),
    ("Виолончель", InstrumentId.CELLO),
)


def default_pad_profile() -> ProfileConfig:
    """Standard default profile for Gesture Pad mode."""
    return ProfileConfig(
        metadata=ProfileMetadata(id="default-pad-v1", name="MusicPower Default Gesture Pad"),
        mode=ProfileMode.GESTURE_PAD,
        bindings=(
            GestureBinding("b_open_palm", GestureLabel.OPEN_PALM, PlayNoteAction(
                note=60, instrument=InstrumentId.PIANO, duration=Duration(DurationUnit.MS, 250),
            )),
            GestureBinding("b_fist", GestureLabel.FIST, StopAllAction()),
            GestureBinding("b_victory", GestureLabel.VICTORY, PlayNoteAction(
                note=64, instrument=InstrumentId.VIOLIN, duration=Duration(DurationUnit.MS, 250),
            )),
            GestureBinding("b_index_up", GestureLabel.INDEX_UP, PlayNoteAction(
                note=67, instrument=InstrumentId.FLUTE, duration=Duration(DurationUnit.MS, 250),
            )),
        ),
    )


class GestureBindingRowWidget(QFrame):
    """Editor row for a single gesture binding (Air Instrument or Gesture Pad)."""

    changed = Signal()

    def __init__(self, gesture: GestureLabel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.gesture = gesture
        self._mode = ProfileMode.AIR_INSTRUMENT
        self.setProperty("card", True)
        self.setObjectName(f"gesture_row_{gesture.value.lower()}")
        self._build_ui()

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 10, 12, 10)
        main_layout.setSpacing(8)

        # Header with gesture name
        header_layout = QHBoxLayout()
        icon = {
            GestureLabel.OPEN_PALM: "✋",
            GestureLabel.FIST: "✊",
            GestureLabel.VICTORY: "✌",
            GestureLabel.INDEX_UP: "☝",
        }.get(self.gesture, "♪")
        title = QLabel(f"{icon} {GESTURE_NAMES_RU.get(self.gesture, self.gesture.value)}")
        title.setStyleSheet("font-weight: 600; font-size: 15px;")
        header_layout.addWidget(title)
        header_layout.addStretch()
        main_layout.addLayout(header_layout)

        # AIR INSTRUMENT controls container
        self._air_container = QWidget()
        air_layout = QHBoxLayout(self._air_container)
        air_layout.setContentsMargins(0, 0, 0, 0)
        air_layout.setSpacing(10)

        air_layout.addWidget(QLabel("Действие:"))
        self.air_action_combo = _EnumCombo(ActionType)
        self.air_action_combo.setObjectName(f"air_action_{self.gesture.value.lower()}")
        self.air_action_combo.addItem("PLAY_AIR (Играть)", ActionType.PLAY_AIR)
        self.air_action_combo.addItem("STOP_ALL / STOP_AIR (Остановить)", ActionType.STOP_ALL)
        self.air_action_combo.addItem("NEXT_INSTRUMENT (След. инструмент)", ActionType.NEXT_INSTRUMENT)
        self.air_action_combo.addItem("TOGGLE_PITCH_MODE (Сменить режим высоты)", ActionType.TOGGLE_PITCH_MODE)
        self.air_action_combo.addItem("SET_INSTRUMENT (Выбрать инструмент)", ActionType.SET_INSTRUMENT)
        self.air_action_combo.addItem("NONE (Нет действия)", ActionType.NONE)
        # Dedicated entries for explicit text searches
        self.air_action_combo.addItem("STOP_AIR", ActionType.STOP_ALL)
        self.air_action_combo.addItem("PREV_INSTRUMENT", "PREV_INSTRUMENT")
        air_layout.addWidget(self.air_action_combo, 1)

        self._air_instrument_label = QLabel("Инструмент:")
        self.air_instrument_combo = _EnumCombo(InstrumentId)
        self.air_instrument_combo.setObjectName(f"air_instrument_{self.gesture.value.lower()}")
        for name, inst in INSTRUMENTS:
            self.air_instrument_combo.addItem(name, inst)
        air_layout.addWidget(self._air_instrument_label)
        air_layout.addWidget(self.air_instrument_combo, 1)
        self._air_instrument_label.hide()
        self.air_instrument_combo.hide()

        main_layout.addWidget(self._air_container)

        # GESTURE PAD controls container
        self._pad_container = QWidget()
        pad_layout = QVBoxLayout(self._pad_container)
        pad_layout.setContentsMargins(0, 0, 0, 0)
        pad_layout.setSpacing(8)

        # Row 1: Action, Instrument, Note
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Действие:"))
        self.pad_action_combo = _EnumCombo(ActionType)
        self.pad_action_combo.setObjectName(f"pad_action_{self.gesture.value.lower()}")
        self.pad_action_combo.addItem("PLAY_NOTE (Сыграть ноту)", ActionType.PLAY_NOTE)
        self.pad_action_combo.addItem("STOP_ALL (Остановить все)", ActionType.STOP_ALL)
        self.pad_action_combo.addItem("NONE (Нет действия)", ActionType.NONE)
        row1.addWidget(self.pad_action_combo, 1)

        self._pad_note_controls = QWidget()
        pad_note_layout = QVBoxLayout(self._pad_note_controls)
        pad_note_layout.setContentsMargins(0, 0, 0, 0)
        pad_note_layout.setSpacing(6)

        sub_row1 = QHBoxLayout()
        sub_row1.addWidget(QLabel("Инструмент:"))
        self.pad_instrument_combo = _EnumCombo(InstrumentId)
        self.pad_instrument_combo.setObjectName(f"pad_instrument_{self.gesture.value.lower()}")
        for name, inst in INSTRUMENTS:
            self.pad_instrument_combo.addItem(name, inst)
        sub_row1.addWidget(self.pad_instrument_combo, 1)

        sub_row1.addWidget(QLabel("Нота MIDI:"))
        self.pad_note_spin = QSpinBox()
        self.pad_note_spin.setObjectName(f"pad_note_{self.gesture.value.lower()}")
        self.pad_note_spin.setRange(48, 84)
        self.pad_note_spin.setValue(60)
        self._update_note_display()
        self.pad_note_spin.valueChanged.connect(self._update_note_display)
        sub_row1.addWidget(self.pad_note_spin, 1)
        pad_note_layout.addLayout(sub_row1)

        # Row 2: Velocity, Expression, Duration unit, Duration value
        sub_row2 = QHBoxLayout()
        sub_row2.addWidget(QLabel("Velocity:"))
        self.pad_velocity_spin = QSpinBox()
        self.pad_velocity_spin.setObjectName(f"pad_velocity_{self.gesture.value.lower()}")
        self.pad_velocity_spin.setRange(1, 127)
        self.pad_velocity_spin.setValue(100)
        sub_row2.addWidget(self.pad_velocity_spin)

        sub_row2.addWidget(QLabel("Expression:"))
        self.pad_expression_spin = QSpinBox()
        self.pad_expression_spin.setObjectName(f"pad_expression_{self.gesture.value.lower()}")
        self.pad_expression_spin.setRange(0, 127)
        self.pad_expression_spin.setValue(100)
        sub_row2.addWidget(self.pad_expression_spin)

        sub_row2.addWidget(QLabel("Длительность:"))
        self.pad_duration_unit_combo = _EnumCombo(DurationUnit)
        self.pad_duration_unit_combo.setObjectName(f"pad_duration_unit_{self.gesture.value.lower()}")
        self.pad_duration_unit_combo.addItem("GATE", DurationUnit.GATE)
        self.pad_duration_unit_combo.addItem("MS", DurationUnit.MS)
        self.pad_duration_unit_combo.addItem("BEATS", DurationUnit.BEATS)
        self.pad_duration_unit_combo.setCurrentIndex(1)  # Default MS
        sub_row2.addWidget(self.pad_duration_unit_combo)

        self.pad_duration_value_spin = QDoubleSpinBox()
        self.pad_duration_value_spin.setObjectName(f"pad_duration_value_{self.gesture.value.lower()}")
        self.pad_duration_value_spin.setDecimals(1)
        self.pad_duration_value_spin.setRange(1.0, 60000.0)
        self.pad_duration_value_spin.setValue(250.0)
        self.pad_duration_value_spin.setSuffix(" ms")
        sub_row2.addWidget(self.pad_duration_value_spin)
        pad_note_layout.addLayout(sub_row2)

        # Row 3: Repeat flag and interval
        sub_row3 = QHBoxLayout()
        self.pad_repeat_check = QCheckBox("Повтор (Repeat)")
        self.pad_repeat_check.setObjectName(f"pad_repeat_{self.gesture.value.lower()}")
        sub_row3.addWidget(self.pad_repeat_check)

        self._pad_repeat_container = QWidget()
        repeat_layout = QHBoxLayout(self._pad_repeat_container)
        repeat_layout.setContentsMargins(0, 0, 0, 0)
        repeat_layout.addWidget(QLabel("Интервал:"))
        self.pad_repeat_unit_combo = _EnumCombo(DurationUnit)
        self.pad_repeat_unit_combo.setObjectName(f"pad_repeat_unit_{self.gesture.value.lower()}")
        self.pad_repeat_unit_combo.addItem("MS", DurationUnit.MS)
        self.pad_repeat_unit_combo.addItem("BEATS", DurationUnit.BEATS)
        repeat_layout.addWidget(self.pad_repeat_unit_combo)

        self.pad_repeat_value_spin = QDoubleSpinBox()
        self.pad_repeat_value_spin.setObjectName(f"pad_repeat_value_{self.gesture.value.lower()}")
        self.pad_repeat_value_spin.setDecimals(1)
        self.pad_repeat_value_spin.setRange(1.0, 60000.0)
        self.pad_repeat_value_spin.setValue(250.0)
        self.pad_repeat_value_spin.setSuffix(" ms")
        repeat_layout.addWidget(self.pad_repeat_value_spin)
        sub_row3.addWidget(self._pad_repeat_container)
        sub_row3.addStretch()
        self._pad_repeat_container.setEnabled(False)

        pad_note_layout.addLayout(sub_row3)

        pad_layout.addLayout(row1)
        pad_layout.addWidget(self._pad_note_controls)
        main_layout.addWidget(self._pad_container)

        self._connect_signals()
        self.set_mode(ProfileMode.AIR_INSTRUMENT)

    def _update_note_display(self) -> None:
        note = self.pad_note_spin.value()
        name = midi_note_name(note)
        self.pad_note_spin.setPrefix(f"{name} / ")

    def _connect_signals(self) -> None:
        self.air_action_combo.currentIndexChanged.connect(self._on_air_action_changed)
        self.air_instrument_combo.currentIndexChanged.connect(lambda: self.changed.emit())
        self.pad_action_combo.currentIndexChanged.connect(self._on_pad_action_changed)
        self.pad_instrument_combo.currentIndexChanged.connect(lambda: self.changed.emit())
        self.pad_note_spin.valueChanged.connect(lambda: self.changed.emit())
        self.pad_velocity_spin.valueChanged.connect(lambda: self.changed.emit())
        self.pad_expression_spin.valueChanged.connect(lambda: self.changed.emit())
        self.pad_duration_unit_combo.currentIndexChanged.connect(self._on_duration_unit_changed)
        self.pad_duration_value_spin.valueChanged.connect(lambda: self.changed.emit())
        self.pad_repeat_check.toggled.connect(self._on_repeat_toggled)
        self.pad_repeat_unit_combo.currentIndexChanged.connect(self._on_repeat_unit_changed)
        self.pad_repeat_value_spin.valueChanged.connect(lambda: self.changed.emit())

    @Slot(int)
    def _on_air_action_changed(self, index: int) -> None:
        data = self.air_action_combo.currentData()
        is_set_inst = data is ActionType.SET_INSTRUMENT
        self._air_instrument_label.setVisible(is_set_inst)
        self.air_instrument_combo.setVisible(is_set_inst)
        self.changed.emit()

    @Slot(int)
    def _on_pad_action_changed(self, index: int) -> None:
        data = self.pad_action_combo.currentData()
        self._pad_note_controls.setVisible(data is ActionType.PLAY_NOTE)
        self.changed.emit()

    @Slot(int)
    def _on_duration_unit_changed(self, index: int) -> None:
        raw = self.pad_duration_unit_combo.currentData()
        unit = DurationUnit(raw) if raw is not None else DurationUnit.MS
        if unit is DurationUnit.GATE:
            self.pad_duration_value_spin.setEnabled(False)
            self.pad_duration_value_spin.setSuffix("")
            self.pad_repeat_check.setChecked(False)
            self.pad_repeat_check.setEnabled(False)
            self._pad_repeat_container.setEnabled(False)
        elif unit is DurationUnit.MS:
            self.pad_duration_value_spin.setEnabled(True)
            self.pad_duration_value_spin.setRange(1.0, 60000.0)
            self.pad_duration_value_spin.setDecimals(0)
            self.pad_duration_value_spin.setSingleStep(50.0)
            if self.pad_duration_value_spin.value() < 1.0 or self.pad_duration_value_spin.value() > 60000.0:
                self.pad_duration_value_spin.setValue(250.0)
            self.pad_duration_value_spin.setSuffix(" ms")
            self.pad_repeat_check.setEnabled(True)
        elif unit is DurationUnit.BEATS:
            self.pad_duration_value_spin.setEnabled(True)
            self.pad_duration_value_spin.setRange(0.05, 64.0)
            self.pad_duration_value_spin.setDecimals(2)
            self.pad_duration_value_spin.setSingleStep(0.25)
            if self.pad_duration_value_spin.value() > 64.0 or self.pad_duration_value_spin.value() < 0.05:
                self.pad_duration_value_spin.setValue(1.0)
            self.pad_duration_value_spin.setSuffix(" beats")
            self.pad_repeat_check.setEnabled(True)
        self.changed.emit()

    @Slot(bool)
    def _on_repeat_toggled(self, checked: bool) -> None:
        self._pad_repeat_container.setEnabled(checked)
        self.changed.emit()

    @Slot(int)
    def _on_repeat_unit_changed(self, index: int) -> None:
        raw = self.pad_repeat_unit_combo.currentData()
        unit = DurationUnit(raw) if raw is not None else DurationUnit.MS
        if unit is DurationUnit.MS:
            self.pad_repeat_value_spin.setRange(1.0, 60000.0)
            self.pad_repeat_value_spin.setDecimals(0)
            self.pad_repeat_value_spin.setSingleStep(50.0)
            if self.pad_repeat_value_spin.value() < 1.0 or self.pad_repeat_value_spin.value() > 60000.0:
                self.pad_repeat_value_spin.setValue(250.0)
            self.pad_repeat_value_spin.setSuffix(" ms")
        elif unit is DurationUnit.BEATS:
            self.pad_repeat_value_spin.setRange(0.05, 64.0)
            self.pad_repeat_value_spin.setDecimals(2)
            self.pad_repeat_value_spin.setSingleStep(0.25)
            if self.pad_repeat_value_spin.value() > 64.0 or self.pad_repeat_value_spin.value() < 0.05:
                self.pad_repeat_value_spin.setValue(1.0)
            self.pad_repeat_value_spin.setSuffix(" beats")
        self.changed.emit()

    def set_mode(self, mode: ProfileMode) -> None:
        self._mode = ProfileMode(mode)
        if self._mode is ProfileMode.AIR_INSTRUMENT:
            self._air_container.show()
            self._pad_container.hide()
        else:
            self._air_container.hide()
            self._pad_container.show()

    def get_action(self) -> GestureAction | str:
        """Construct the configured GestureAction according to active mode."""
        if self._mode is ProfileMode.AIR_INSTRUMENT:
            raw = self.air_action_combo.currentData()
            if raw == "PREV_INSTRUMENT":
                return "PREV_INSTRUMENT"
            action_type = ActionType(raw) if raw is not None else ActionType.PLAY_AIR
            if action_type is ActionType.PLAY_AIR:
                return PlayAirAction()
            if action_type is ActionType.STOP_ALL:
                return StopAllAction()
            if action_type is ActionType.NEXT_INSTRUMENT:
                return NextInstrumentAction()
            if action_type is ActionType.TOGGLE_PITCH_MODE:
                return TogglePitchModeAction()
            if action_type is ActionType.SET_INSTRUMENT:
                raw_inst = self.air_instrument_combo.currentData()
                inst = InstrumentId(raw_inst) if raw_inst is not None else InstrumentId.PIANO
                return SetInstrumentAction(instrument=inst)
            return NoneAction()

        # GESTURE_PAD
        raw_act = self.pad_action_combo.currentData()
        action_type = ActionType(raw_act) if raw_act is not None else ActionType.PLAY_NOTE
        if action_type is ActionType.STOP_ALL:
            return StopAllAction()
        if action_type is ActionType.NONE:
            return NoneAction()

        # PLAY_NOTE
        raw_inst = self.pad_instrument_combo.currentData()
        inst = InstrumentId(raw_inst) if raw_inst is not None else InstrumentId.PIANO
        note = int(self.pad_note_spin.value())
        velocity = int(self.pad_velocity_spin.value())
        expression = int(self.pad_expression_spin.value())
        raw_d_unit = self.pad_duration_unit_combo.currentData()
        d_unit = DurationUnit(raw_d_unit) if raw_d_unit is not None else DurationUnit.MS

        if d_unit is DurationUnit.GATE:
            duration = Duration(unit=DurationUnit.GATE)
        elif d_unit is DurationUnit.MS:
            val = min(60000, max(1, int(round(self.pad_duration_value_spin.value()))))
            duration = Duration(unit=DurationUnit.MS, value=val)
        else:
            val_b = min(64.0, max(0.05, float(self.pad_duration_value_spin.value())))
            duration = Duration(unit=DurationUnit.BEATS, value=val_b)

        if self.pad_repeat_check.isChecked() and d_unit is not DurationUnit.GATE:
            raw_r_unit = self.pad_repeat_unit_combo.currentData()
            r_unit = DurationUnit(raw_r_unit) if raw_r_unit is not None else DurationUnit.MS
            if r_unit is DurationUnit.MS:
                val_r = min(60000, max(1, int(round(self.pad_repeat_value_spin.value()))))
                r_interval = Duration(unit=DurationUnit.MS, value=val_r)
            else:
                val_rb = min(64.0, max(0.05, float(self.pad_repeat_value_spin.value())))
                r_interval = Duration(unit=DurationUnit.BEATS, value=val_rb)
            repeat = RepeatConfig(enabled=True, interval=r_interval)
        else:
            repeat = RepeatConfig(enabled=False)

        return PlayNoteAction(
            note=note,
            instrument=inst,
            duration=duration,
            velocity=velocity,
            expression=expression,
            repeat=repeat,
        )

    def load_action(self, action: GestureAction) -> None:
        """Load values from an existing GestureAction into the UI widgets."""
        if isinstance(action, PlayAirAction):
            idx = self.air_action_combo.findData(ActionType.PLAY_AIR)
            if idx >= 0:
                self.air_action_combo.setCurrentIndex(idx)
        elif isinstance(action, StopAllAction):
            idx_air = self.air_action_combo.findData(ActionType.STOP_ALL)
            if idx_air >= 0:
                self.air_action_combo.setCurrentIndex(idx_air)
            idx_pad = self.pad_action_combo.findData(ActionType.STOP_ALL)
            if idx_pad >= 0:
                self.pad_action_combo.setCurrentIndex(idx_pad)
        elif isinstance(action, NextInstrumentAction):
            idx = self.air_action_combo.findData(ActionType.NEXT_INSTRUMENT)
            if idx >= 0:
                self.air_action_combo.setCurrentIndex(idx)
        elif isinstance(action, TogglePitchModeAction):
            idx = self.air_action_combo.findData(ActionType.TOGGLE_PITCH_MODE)
            if idx >= 0:
                self.air_action_combo.setCurrentIndex(idx)
        elif isinstance(action, SetInstrumentAction):
            idx = self.air_action_combo.findData(ActionType.SET_INSTRUMENT)
            if idx >= 0:
                self.air_action_combo.setCurrentIndex(idx)
            inst_idx = self.air_instrument_combo.findData(action.instrument)
            if inst_idx >= 0:
                self.air_instrument_combo.setCurrentIndex(inst_idx)
        elif isinstance(action, NoneAction):
            idx_air = self.air_action_combo.findData(ActionType.NONE)
            if idx_air >= 0:
                self.air_action_combo.setCurrentIndex(idx_air)
            idx_pad = self.pad_action_combo.findData(ActionType.NONE)
            if idx_pad >= 0:
                self.pad_action_combo.setCurrentIndex(idx_pad)
        elif isinstance(action, PlayNoteAction):
            idx = self.pad_action_combo.findData(ActionType.PLAY_NOTE)
            if idx >= 0:
                self.pad_action_combo.setCurrentIndex(idx)
            inst_idx = self.pad_instrument_combo.findData(action.instrument)
            if inst_idx >= 0:
                self.pad_instrument_combo.setCurrentIndex(inst_idx)
            self.pad_note_spin.setValue(action.note)
            self.pad_velocity_spin.setValue(action.velocity)
            self.pad_expression_spin.setValue(action.expression)
            unit_idx = self.pad_duration_unit_combo.findData(action.duration.unit)
            if unit_idx >= 0:
                self.pad_duration_unit_combo.setCurrentIndex(unit_idx)
            if action.duration.value is not None:
                self.pad_duration_value_spin.setValue(float(action.duration.value))
            if action.repeat.enabled and action.repeat.interval is not None:
                self.pad_repeat_check.setChecked(True)
                r_unit_idx = self.pad_repeat_unit_combo.findData(action.repeat.interval.unit)
                if r_unit_idx >= 0:
                    self.pad_repeat_unit_combo.setCurrentIndex(r_unit_idx)
                if action.repeat.interval.value is not None:
                    self.pad_repeat_value_spin.setValue(float(action.repeat.interval.value))
            else:
                self.pad_repeat_check.setChecked(False)


class ProfileEditorWidget(QWidget):
    """Complete profile editor with mode selector, gesture editor, and validation."""

    profile_changed = Signal(object)
    validation_changed = Signal(bool, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("profile_editor_widget")
        self._profiles: dict[str, ProfileConfig] = {
            "default_air": default_air_profile(),
            "default_pad": default_pad_profile(),
        }
        self._current_profile: ProfileConfig | None = self._profiles["default_air"]
        self._gesture_rows: dict[GestureLabel, GestureBindingRowWidget] = {}
        self._suppress_signals = False
        self._build_ui()
        self.load_profile(self._profiles["default_air"])

    def _build_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(14)

        # 1. Profile Management Toolbar
        mgmt_box = QGroupBox("Управление профилями")
        mgmt_box.setProperty("panel", True)
        mgmt_layout = QVBoxLayout(mgmt_box)
        mgmt_layout.setContentsMargins(12, 12, 12, 12)
        mgmt_layout.setSpacing(10)

        row_select = QHBoxLayout()
        row_select.addWidget(QLabel("Профиль:"))
        self.profile_combo = QComboBox()
        self.profile_combo.setObjectName("profile_select_combo")
        self.profile_combo.addItem("MusicPower v1.0 Air Instrument (По умолчанию)", "default_air")
        self.profile_combo.addItem("MusicPower Default Gesture Pad (По умолчанию)", "default_pad")
        row_select.addWidget(self.profile_combo, 1)

        self.btn_new = QPushButton("Создать")
        self.btn_new.setObjectName("profile_new_button")
        self.btn_load = QPushButton("Загрузить JSON…")
        self.btn_load.setObjectName("profile_load_button")
        self.btn_save = QPushButton("Сохранить JSON…")
        self.btn_save.setObjectName("profile_save_button")
        self.btn_delete = QPushButton("Удалить")
        self.btn_delete.setObjectName("profile_delete_button")
        row_select.addWidget(self.btn_new)
        row_select.addWidget(self.btn_load)
        row_select.addWidget(self.btn_save)
        row_select.addWidget(self.btn_delete)
        mgmt_layout.addLayout(row_select)

        row_meta = QHBoxLayout()
        row_meta.addWidget(QLabel("ID профиля:"))
        self.profile_id_edit = QLineEdit()
        self.profile_id_edit.setObjectName("profile_id_edit")
        row_meta.addWidget(self.profile_id_edit, 1)

        row_meta.addWidget(QLabel("Имя профиля:"))
        self.profile_name_edit = QLineEdit()
        self.profile_name_edit.setObjectName("profile_name_edit")
        row_meta.addWidget(self.profile_name_edit, 2)
        mgmt_layout.addLayout(row_meta)

        main_layout.addWidget(mgmt_box)

        # 2. Mode Selector
        mode_box = QGroupBox("Режим работы (Mode Selector)")
        mode_box.setProperty("panel", True)
        mode_layout = QHBoxLayout(mode_box)
        mode_layout.setContentsMargins(12, 12, 12, 12)
        mode_layout.addWidget(QLabel("Музыкальный режим:"))
        self.mode_selector = _EnumCombo(ProfileMode)
        self.mode_selector.setObjectName("mode_selector")
        self.mode_selector.addItem("Air Instrument (Бесконтактный инструмент)", ProfileMode.AIR_INSTRUMENT)
        self.mode_selector.addItem("Gesture Pad (Пэд жестов)", ProfileMode.GESTURE_PAD)
        mode_layout.addWidget(self.mode_selector, 1)
        main_layout.addWidget(mode_box)

        # 3. Gesture Editor (4 Gestures)
        editor_box = QGroupBox("Редактор жестов (Gesture Editor — 4 жеста)")
        editor_box.setProperty("panel", True)
        editor_layout = QVBoxLayout(editor_box)
        editor_layout.setContentsMargins(12, 12, 12, 12)
        editor_layout.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(10)

        for gesture in (
            GestureLabel.OPEN_PALM,
            GestureLabel.FIST,
            GestureLabel.VICTORY,
            GestureLabel.INDEX_UP,
        ):
            row_widget = GestureBindingRowWidget(gesture, self)
            row_widget.changed.connect(self._on_field_changed)
            self._gesture_rows[gesture] = row_widget
            scroll_layout.addWidget(row_widget)

        scroll.setWidget(scroll_content)
        scroll.setMinimumHeight(280)
        editor_layout.addWidget(scroll)
        main_layout.addWidget(editor_box, 1)

        # 4. Validation Feedback Section
        val_box = QFrame()
        val_box.setProperty("card", True)
        val_box.setObjectName("validation_card")
        val_layout = QVBoxLayout(val_box)
        val_layout.setContentsMargins(12, 8, 12, 8)
        val_layout.setSpacing(4)

        self.validation_status_label = QLabel("✓ Профиль валиден")
        self.validation_status_label.setObjectName("validation_status_label")
        self.validation_status_label.setStyleSheet("font-weight: 600; font-size: 14px;")
        self.validation_status_label.setProperty("semantic", "success")
        val_layout.addWidget(self.validation_status_label)

        self.validation_details_label = QLabel("Готов к передаче в сессию")
        self.validation_details_label.setObjectName("validation_details_label")
        self.validation_details_label.setWordWrap(True)
        self.validation_details_label.setProperty("semantic", "muted")
        val_layout.addWidget(self.validation_details_label)

        main_layout.addWidget(val_box)

        # Connect toolbar events
        self.mode_selector.currentIndexChanged.connect(self._on_mode_changed)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_combo_changed)
        self.btn_new.clicked.connect(self._create_new_profile)
        self.btn_load.clicked.connect(self._load_from_file_dialog)
        self.btn_save.clicked.connect(self._save_to_file_dialog)
        self.btn_delete.clicked.connect(self._delete_profile)
        self.profile_id_edit.textChanged.connect(self._on_field_changed)
        self.profile_name_edit.textChanged.connect(self._on_field_changed)

    @Slot(int)
    def _on_mode_changed(self, index: int) -> None:
        raw_mode = self.mode_selector.currentData()
        mode = ProfileMode(raw_mode) if raw_mode is not None else ProfileMode.AIR_INSTRUMENT
        for row in self._gesture_rows.values():
            row.set_mode(mode)
        self._on_field_changed()

    @Slot(int)
    def _on_profile_combo_changed(self, index: int) -> None:
        if self._suppress_signals:
            return
        key = self.profile_combo.currentData()
        if key in self._profiles:
            self.load_profile(self._profiles[key])

    @Slot()
    def _on_field_changed(self) -> None:
        if self._suppress_signals:
            return
        is_valid, msg, profile = self.validate_current()
        self._update_validation_ui(is_valid, msg)
        self.validation_changed.emit(is_valid, msg)
        if is_valid and profile is not None:
            self._current_profile = profile
            self.profile_changed.emit(profile)
        else:
            self.profile_changed.emit(None)

    def _update_validation_ui(self, is_valid: bool, msg: str) -> None:
        if is_valid:
            self.validation_status_label.setText("✓ Профиль валиден")
            self.validation_status_label.setProperty("semantic", "success")
            self.validation_details_label.setText(msg or "Параметры проверены строгими контрактами B1/B2/B3.")
            self.validation_details_label.setProperty("semantic", "muted")
        else:
            self.validation_status_label.setText("⚠ Ошибка валидации")
            self.validation_status_label.setProperty("semantic", "error")
            self.validation_details_label.setText(msg)
            self.validation_details_label.setProperty("semantic", "error")
        for label in (self.validation_status_label, self.validation_details_label):
            label.style().unpolish(label)
            label.style().polish(label)

    def validate_current(self) -> tuple[bool, str, ProfileConfig | None]:
        """Validate current UI state against B1 schema, semantics, and runtime capabilities."""
        pid = self.profile_id_edit.text().strip()
        pname = self.profile_name_edit.text().strip()
        if not pid:
            return False, "ID профиля не может быть пустым ($.metadata.id)", None
        if not pname:
            return False, "Имя профиля не может быть пустым ($.metadata.name)", None

        raw_mode = self.mode_selector.currentData()
        mode = ProfileMode(raw_mode) if raw_mode is not None else ProfileMode.AIR_INSTRUMENT
        bindings: list[GestureBinding] = []
        needs_tempo = False

        for gesture, row in self._gesture_rows.items():
            action = row.get_action()
            if action == "PREV_INSTRUMENT":
                return False, "Действие PREV_INSTRUMENT не поддерживается рантаймом Air Instrument", None

            if isinstance(action, PlayNoteAction):
                if action.duration.unit is DurationUnit.GATE and action.repeat.enabled:
                    return False, "Повтор (repeat) не может быть включен в режиме длительности GATE", None
                if action.duration.unit is DurationUnit.BEATS or (
                    action.repeat.enabled and action.repeat.interval is not None
                    and action.repeat.interval.unit is DurationUnit.BEATS
                ):
                    needs_tempo = True

            binding_id = f"b_{gesture.value.lower()}"
            bindings.append(GestureBinding(id=binding_id, gesture=gesture, action=action))

        tempo = TempoConfig(enabled=True, bpm=120.0) if needs_tempo else TempoConfig(enabled=False, bpm=120.0)

        try:
            profile = ProfileConfig(
                metadata=ProfileMetadata(id=pid, name=pname),
                mode=mode,
                bindings=tuple(bindings),
                tempo=tempo,
            )
            # 1. Structural schema and semantics (B1)
            validate_profile(profile_to_dict(profile))

            # 2. Runtime capability gate (B2 / B3)
            if mode is ProfileMode.AIR_INSTRUMENT:
                validate_air_profile(profile)
            elif mode is ProfileMode.GESTURE_PAD:
                validate_pad_profile(profile)

            return True, "Конфигурация успешно проверена и готова к использованию.", profile
        except ProfileValidationError as err:
            return False, f"Ошибка контракта: {err}", None
        except Exception as err:
            return False, f"Ошибка: {err}", None

    def get_profile(self) -> ProfileConfig:
        """Return the validated ProfileConfig or raise ProfileValidationError."""
        is_valid, msg, profile = self.validate_current()
        if not is_valid or profile is None:
            raise ProfileValidationError("$.profile", msg)
        return profile

    def load_profile(self, profile: ProfileConfig) -> bool:
        """Load an immutable ProfileConfig into editor widgets."""
        self._suppress_signals = True
        try:
            self.profile_id_edit.setText(profile.metadata.id)
            self.profile_name_edit.setText(profile.metadata.name)
            idx = self.mode_selector.findData(profile.mode)
            if idx >= 0:
                self.mode_selector.setCurrentIndex(idx)
            for row in self._gesture_rows.values():
                row.set_mode(profile.mode)

            # Map bindings to gesture rows
            for binding in profile.bindings:
                if binding.gesture in self._gesture_rows:
                    self._gesture_rows[binding.gesture].load_action(binding.action)

            self._current_profile = profile
            return True
        finally:
            self._suppress_signals = False
            self._on_field_changed()

    def load_profile_json(self, json_text: str) -> bool:
        """Parse JSON text and load it if valid; provide feedback on errors."""
        try:
            profile = parse_profile_json(json_text)
            # Check mode capabilities
            if profile.mode is ProfileMode.AIR_INSTRUMENT:
                validate_air_profile(profile)
            elif profile.mode is ProfileMode.GESTURE_PAD:
                validate_pad_profile(profile)
            success = self.load_profile(profile)
            if success:
                key = profile.metadata.id
                self._profiles[key] = profile
                idx = self.profile_combo.findData(key)
                if idx < 0:
                    self.profile_combo.addItem(profile.metadata.name, key)
                    self.profile_combo.setCurrentIndex(self.profile_combo.count() - 1)
                else:
                    self.profile_combo.setCurrentIndex(idx)
            return success
        except Exception as err:
            self._update_validation_ui(False, f"Ошибка загрузки JSON: {err}")
            return False

    def export_profile_json(self) -> str:
        """Serialize current valid profile to formatted JSON string."""
        profile = self.get_profile()
        doc = profile_to_dict(profile)
        return json.dumps(doc, indent=2, ensure_ascii=False)

    @Slot()
    def _create_new_profile(self) -> None:
        raw_mode = self.mode_selector.currentData()
        mode = ProfileMode(raw_mode) if raw_mode is not None else ProfileMode.AIR_INSTRUMENT
        count = len(self._profiles) + 1
        new_id = f"custom-profile-{count}"
        new_name = f"Пользовательский профиль {count}"
        if mode is ProfileMode.AIR_INSTRUMENT:
            base = default_air_profile()
        else:
            base = default_pad_profile()

        profile = ProfileConfig(
            metadata=ProfileMetadata(id=new_id, name=new_name),
            mode=mode,
            bindings=base.bindings,
            tempo=base.tempo,
        )
        self._profiles[new_id] = profile
        self.profile_combo.addItem(new_name, new_id)
        self.profile_combo.setCurrentIndex(self.profile_combo.count() - 1)
        self.load_profile(profile)

    @Slot()
    def _load_from_file_dialog(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Загрузить профиль JSON", "", "JSON Files (*.json);;All Files (*.*)"
        )
        if not filename:
            return
        path = Path(filename)
        try:
            text = path.read_text(encoding="utf-8")
        except Exception as err:
            QMessageBox.critical(self, "Ошибка чтения", f"Не удалось прочитать файл: {err}")
            return
        ok = self.load_profile_json(text)
        if not ok:
            QMessageBox.warning(self, "Ошибка валидации", self.validation_details_label.text())

    @Slot()
    def _save_to_file_dialog(self) -> None:
        try:
            json_text = self.export_profile_json()
        except Exception as err:
            QMessageBox.warning(self, "Невозможно сохранить", f"Профиль содержит ошибки:\n{err}")
            return

        suggested_name = f"{self.profile_id_edit.text().strip() or 'profile'}.json"
        filename, _ = QFileDialog.getSaveFileName(
            self, "Сохранить профиль JSON", suggested_name, "JSON Files (*.json)"
        )
        if not filename:
            return
        try:
            Path(filename).write_text(json_text, encoding="utf-8")
            QMessageBox.information(self, "Успех", f"Профиль успешно сохранён в файл:\n{filename}")
        except Exception as err:
            QMessageBox.critical(self, "Ошибка сохранения", f"Не удалось записать файл: {err}")

    @Slot()
    def _delete_profile(self) -> None:
        key = self.profile_combo.currentData()
        if key in ("default_air", "default_pad"):
            QMessageBox.information(self, "Защита", "Стандартные профили по умолчанию нельзя удалить.")
            return
        idx = self.profile_combo.currentIndex()
        if idx >= 0:
            self._profiles.pop(key, None)
            self.profile_combo.removeItem(idx)
            self.profile_combo.setCurrentIndex(0)


class ProfileDialog(QDialog):
    """Dialog window hosting the ProfileEditorWidget with Apply and Close buttons."""

    profile_applied = Signal(object)

    def __init__(self, current_profile: ProfileConfig | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("profile_dialog")
        self.setWindowTitle("Настройка профилей и жестов — MusicPower")
        self.setStyleSheet(APP_STYLESHEET)
        self.resize(880, 720)
        self.setMinimumSize(750, 550)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        self.editor = ProfileEditorWidget(self)
        self.editor.setObjectName("profile_editor")
        if current_profile is not None:
            self.editor.load_profile(current_profile)
        layout.addWidget(self.editor, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.close_button = QPushButton("Закрыть")
        self.close_button.setObjectName("close_button")
        self.close_button.clicked.connect(self.reject)
        btn_row.addWidget(self.close_button)

        self.apply_button = QPushButton("Применить")
        self.apply_button.setObjectName("apply_button")
        self.apply_button.setProperty("variant", "primary")
        self.apply_button.clicked.connect(self._on_apply)
        btn_row.addWidget(self.apply_button)

        layout.addLayout(btn_row)
        self.editor.validation_changed.connect(self._on_validation_changed)
        is_valid, _ = self.editor.validate_current()[:2]
        self.apply_button.setEnabled(is_valid)

    @Slot(bool, str)
    def _on_validation_changed(self, is_valid: bool, msg: str) -> None:
        self.apply_button.setEnabled(is_valid)

    @Slot()
    def _on_apply(self) -> None:
        is_valid, msg, profile = self.editor.validate_current()
        if not is_valid or profile is None:
            QMessageBox.warning(self, "Ошибка валидации", f"Нельзя применить некорректный профиль:\n{msg}")
            return
        self.profile_applied.emit(profile)
        self.accept()
