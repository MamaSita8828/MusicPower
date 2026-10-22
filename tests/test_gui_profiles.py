"""Offscreen tests for Profile Management, Mode Selector, and Gesture Editor (C1).

Runs headless (QT_QPA_PLATFORM=offscreen). No hardware or audio devices required.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QPushButton

from musicpower.config import (
    ActionType, Duration, DurationUnit, GestureBinding, GestureLabel,
    InstrumentId, NextInstrumentAction, NoneAction, PitchMode,
    PlayAirAction, PlayNoteAction, ProfileConfig, ProfileMetadata,
    ProfileMode, ProfileValidationError, RepeatConfig, SetInstrumentAction,
    StopAllAction, TempoConfig, TogglePitchModeAction, default_air_profile,
    parse_profile_json, profile_to_dict, validate_profile,
)
from musicpower.gui.main_window import MainWindow, SessionUiState
from musicpower.gui.profiles import (
    GestureBindingRowWidget, ProfileDialog, ProfileEditorWidget, default_pad_profile,
)
from musicpower.gui.settings import SettingsStore
from musicpower.music.models import INSTRUMENT_PROFILES, HandMode, HandRoles, MusicState
from musicpower.music.pad import GesturePadState, PadVoiceState
from musicpower.music.session import MusicSessionConfig


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    yield app


@pytest.fixture
def make_editor(qt_app):
    widgets = []

    def factory():
        editor = ProfileEditorWidget()
        widgets.append(editor)
        editor.show()
        qt_app.processEvents()
        return editor

    yield factory
    for w in widgets:
        w.close()
        w.deleteLater()
    qt_app.processEvents()


@pytest.fixture
def make_dialog(qt_app):
    dialogs = []

    def factory(current_profile=None):
        dlg = ProfileDialog(current_profile=current_profile)
        dialogs.append(dlg)
        dlg.show()
        qt_app.processEvents()
        return dlg

    yield factory
    for d in dialogs:
        d.close()
        d.deleteLater()
    qt_app.processEvents()


# ==============================================================================
# 1. Mode Selector Tests
# ==============================================================================

def test_mode_selector_switches_modes_and_updates_visibility(make_editor, qt_app):
    editor = make_editor()
    # Default is Air Instrument
    assert editor.mode_selector.currentData() is ProfileMode.AIR_INSTRUMENT
    for row in editor._gesture_rows.values():
        assert row._air_container.isVisible()
        assert not row._pad_container.isVisible()

    # Switch to GESTURE_PAD
    pad_idx = editor.mode_selector.findData(ProfileMode.GESTURE_PAD)
    assert pad_idx >= 0
    editor.mode_selector.setCurrentIndex(pad_idx)
    qt_app.processEvents()

    assert editor.mode_selector.currentData() is ProfileMode.GESTURE_PAD
    for row in editor._gesture_rows.values():
        assert not row._air_container.isVisible()
        assert row._pad_container.isVisible()

    # Switch back to AIR_INSTRUMENT
    air_idx = editor.mode_selector.findData(ProfileMode.AIR_INSTRUMENT)
    editor.mode_selector.setCurrentIndex(air_idx)
    qt_app.processEvents()

    assert editor.mode_selector.currentData() is ProfileMode.AIR_INSTRUMENT
    for row in editor._gesture_rows.values():
        assert row._air_container.isVisible()
        assert not row._pad_container.isVisible()


# ==============================================================================
# 2. Gesture Editor — Air Instrument Tests
# ==============================================================================

def test_gesture_editor_air_instrument_actions(make_editor, qt_app):
    editor = make_editor()
    editor.load_profile(default_air_profile())
    open_palm_row = editor._gesture_rows[GestureLabel.OPEN_PALM]

    # Verify Air options are present
    combo = open_palm_row.air_action_combo
    expected_actions = [
        "PLAY_AIR", "STOP_ALL", "NEXT_INSTRUMENT", "TOGGLE_PITCH_MODE",
        "SET_INSTRUMENT", "NONE", "STOP_AIR", "PREV_INSTRUMENT",
    ]
    for act in expected_actions:
        assert combo.findText(act, Qt.MatchFlag.MatchContains) >= 0, f"Missing {act}"

    # Change OPEN_PALM to NEXT_INSTRUMENT
    idx = combo.findData(ActionType.NEXT_INSTRUMENT)
    combo.setCurrentIndex(idx)
    qt_app.processEvents()

    profile = editor.get_profile()
    palm_binding = next(b for b in profile.bindings if b.gesture is GestureLabel.OPEN_PALM)
    assert isinstance(palm_binding.action, NextInstrumentAction)

    # Change to SET_INSTRUMENT with CELLO
    set_idx = combo.findData(ActionType.SET_INSTRUMENT)
    combo.setCurrentIndex(set_idx)
    open_palm_row.air_instrument_combo.setCurrentIndex(
        open_palm_row.air_instrument_combo.findData(InstrumentId.CELLO)
    )
    qt_app.processEvents()

    profile = editor.get_profile()
    palm_binding = next(b for b in profile.bindings if b.gesture is GestureLabel.OPEN_PALM)
    assert isinstance(palm_binding.action, SetInstrumentAction)
    assert palm_binding.action.instrument is InstrumentId.CELLO

    # Change to NONE
    none_idx = combo.findData(ActionType.NONE)
    combo.setCurrentIndex(none_idx)
    qt_app.processEvents()
    profile = editor.get_profile()
    palm_binding = next(b for b in profile.bindings if b.gesture is GestureLabel.OPEN_PALM)
    assert isinstance(palm_binding.action, NoneAction)


def test_gesture_editor_air_prev_instrument_triggers_validation_error(make_editor, qt_app):
    editor = make_editor()
    row = editor._gesture_rows[GestureLabel.OPEN_PALM]
    idx = row.air_action_combo.findText("PREV_INSTRUMENT", Qt.MatchFlag.MatchContains)
    row.air_action_combo.setCurrentIndex(idx)
    qt_app.processEvents()

    is_valid, msg, profile = editor.validate_current()
    assert not is_valid
    assert profile is None
    assert "PREV_INSTRUMENT" in msg
    assert "⚠ Ошибка валидации" in editor.validation_status_label.text()


# ==============================================================================
# 3. Gesture Editor — Gesture Pad Tests
# ==============================================================================

def test_gesture_editor_gesture_pad_parameters(make_editor, qt_app):
    editor = make_editor()
    editor.mode_selector.setCurrentIndex(editor.mode_selector.findData(ProfileMode.GESTURE_PAD))
    editor.load_profile(default_pad_profile())
    qt_app.processEvents()

    row = editor._gesture_rows[GestureLabel.OPEN_PALM]
    # Set instrument: Flute
    row.pad_instrument_combo.setCurrentIndex(row.pad_instrument_combo.findData(InstrumentId.FLUTE))
    # Set MIDI note: 72 (C5)
    row.pad_note_spin.setValue(72)
    # Set velocity: 115
    row.pad_velocity_spin.setValue(115)
    # Set expression: 90
    row.pad_expression_spin.setValue(90)
    # Duration: MS 500
    row.pad_duration_unit_combo.setCurrentIndex(row.pad_duration_unit_combo.findData(DurationUnit.MS))
    row.pad_duration_value_spin.setValue(500)
    # Repeat: enabled, interval MS 300
    row.pad_repeat_check.setChecked(True)
    row.pad_repeat_unit_combo.setCurrentIndex(row.pad_repeat_unit_combo.findData(DurationUnit.MS))
    row.pad_repeat_value_spin.setValue(300)
    qt_app.processEvents()

    profile = editor.get_profile()
    assert profile.mode is ProfileMode.GESTURE_PAD
    binding = next(b for b in profile.bindings if b.gesture is GestureLabel.OPEN_PALM)
    action = binding.action
    assert isinstance(action, PlayNoteAction)
    assert action.instrument is InstrumentId.FLUTE
    assert action.note == 72
    assert action.velocity == 115
    assert action.expression == 90
    assert action.duration == Duration(DurationUnit.MS, 500)
    assert action.repeat.enabled is True
    assert action.repeat.interval == Duration(DurationUnit.MS, 300)


def test_gesture_pad_gate_duration_disables_repeat(make_editor, qt_app):
    editor = make_editor()
    editor.mode_selector.setCurrentIndex(editor.mode_selector.findData(ProfileMode.GESTURE_PAD))
    row = editor._gesture_rows[GestureLabel.OPEN_PALM]

    # Select GATE duration
    row.pad_duration_unit_combo.setCurrentIndex(row.pad_duration_unit_combo.findData(DurationUnit.GATE))
    qt_app.processEvents()

    # Repeat checkbox must be disabled and unchecked
    assert not row.pad_repeat_check.isEnabled()
    assert not row.pad_repeat_check.isChecked()
    assert not row.pad_duration_value_spin.isEnabled()

    profile = editor.get_profile()
    action = profile.bindings[0].action
    assert isinstance(action, PlayNoteAction)
    assert action.duration.unit is DurationUnit.GATE
    assert action.duration.value is None
    assert action.repeat.enabled is False


def test_gesture_pad_beats_duration_enables_tempo(make_editor, qt_app):
    editor = make_editor()
    editor.mode_selector.setCurrentIndex(editor.mode_selector.findData(ProfileMode.GESTURE_PAD))
    row = editor._gesture_rows[GestureLabel.OPEN_PALM]

    row.pad_duration_unit_combo.setCurrentIndex(row.pad_duration_unit_combo.findData(DurationUnit.BEATS))
    row.pad_duration_value_spin.setValue(2.0)
    qt_app.processEvents()

    profile = editor.get_profile()
    action = profile.bindings[0].action
    assert isinstance(action, PlayNoteAction)
    assert action.duration == Duration(DurationUnit.BEATS, 2.0)
    assert profile.tempo.enabled is True
    assert profile.tempo.bpm == 120.0


def test_gesture_pad_actions_stop_and_none(make_editor, qt_app):
    editor = make_editor()
    editor.mode_selector.setCurrentIndex(editor.mode_selector.findData(ProfileMode.GESTURE_PAD))
    row = editor._gesture_rows[GestureLabel.FIST]

    # Stop all
    idx = row.pad_action_combo.findData(ActionType.STOP_ALL)
    row.pad_action_combo.setCurrentIndex(idx)
    qt_app.processEvents()
    action = editor.get_profile().bindings[1].action
    assert isinstance(action, StopAllAction)

    # None
    none_idx = row.pad_action_combo.findData(ActionType.NONE)
    row.pad_action_combo.setCurrentIndex(none_idx)
    qt_app.processEvents()
    action2 = editor.get_profile().bindings[1].action
    assert isinstance(action2, NoneAction)


def test_gesture_pad_note_boundary_limits(make_editor, qt_app):
    editor = make_editor()
    editor.mode_selector.setCurrentIndex(editor.mode_selector.findData(ProfileMode.GESTURE_PAD))
    row = editor._gesture_rows[GestureLabel.OPEN_PALM]

    assert row.pad_note_spin.minimum() == 48  # C3
    assert row.pad_note_spin.maximum() == 84  # C6

    row.pad_note_spin.setValue(48)
    qt_app.processEvents()
    assert editor.get_profile().bindings[0].action.note == 48

    row.pad_note_spin.setValue(84)
    qt_app.processEvents()
    assert editor.get_profile().bindings[0].action.note == 84


# ==============================================================================
# 4. Profile Management Tests (New, Load, Save, Delete, Validation)
# ==============================================================================

def test_profile_creation_and_deletion(make_editor, qt_app):
    editor = make_editor()
    initial_count = editor.profile_combo.count()

    # Create new profile
    editor.btn_new.click()
    qt_app.processEvents()
    assert editor.profile_combo.count() == initial_count + 1

    # Deleting custom profile
    editor.btn_delete.click()
    qt_app.processEvents()
    assert editor.profile_combo.count() == initial_count


def test_profile_default_cannot_be_deleted(make_editor, qt_app, monkeypatch):
    editor = make_editor()
    editor.profile_combo.setCurrentIndex(0)  # default_air
    info_shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: info_shown.append(args))
    editor.btn_delete.click()
    assert len(info_shown) == 1
    assert editor.profile_combo.count() >= 2


def test_save_and_load_profile_json(make_editor, qt_app, tmp_path):
    editor = make_editor()
    editor.load_profile(default_pad_profile())
    json_text = editor.export_profile_json()

    # Verify JSON round-trip
    parsed = json.loads(json_text)
    assert parsed["mode"] == "GESTURE_PAD"
    assert len(parsed["bindings"]) == 4

    # Load back in another editor
    editor2 = make_editor()
    assert editor2.load_profile_json(json_text)
    assert editor2.mode_selector.currentData() is ProfileMode.GESTURE_PAD
    assert editor2.get_profile().metadata.id == "default-pad-v1"


def test_invalid_json_shows_feedback_without_crash(make_editor, qt_app):
    editor = make_editor()
    bad_json = '{"mode": "UNKNOWN_MODE", "schema_version": 99}'
    ok = editor.load_profile_json(bad_json)
    assert not ok
    assert "⚠ Ошибка валидации" in editor.validation_status_label.text()
    assert "Ошибка загрузки JSON" in editor.validation_details_label.text()


def test_validation_empty_id_or_name_feedback(make_editor, qt_app):
    editor = make_editor()
    editor.profile_id_edit.setText("")
    qt_app.processEvents()

    is_valid, msg, profile = editor.validate_current()
    assert not is_valid
    assert "ID профиля не может быть пустым" in msg
    assert "⚠ Ошибка валидации" in editor.validation_status_label.text()

    editor.profile_id_edit.setText("valid-id")
    editor.profile_name_edit.setText("")
    qt_app.processEvents()

    is_valid2, msg2, profile2 = editor.validate_current()
    assert not is_valid2
    assert "Имя профиля не может быть пустым" in msg2


# ==============================================================================
# 5. ProfileDialog Tests
# ==============================================================================

def test_profile_dialog_apply_emits_valid_profile(make_dialog, qt_app):
    dialog = make_dialog(default_air_profile())
    applied = []
    dialog.profile_applied.connect(lambda p: applied.append(p))

    assert dialog.apply_button.isEnabled()
    dialog.apply_button.click()
    qt_app.processEvents()

    assert len(applied) == 1
    assert applied[0].mode is ProfileMode.AIR_INSTRUMENT


def test_profile_dialog_apply_disabled_when_invalid(make_dialog, qt_app):
    dialog = make_dialog()
    dialog.editor.profile_id_edit.setText("")
    qt_app.processEvents()

    assert not dialog.apply_button.isEnabled()


def test_profile_dialog_close_rejects_without_applying(make_dialog, qt_app):
    dialog = make_dialog(default_air_profile())
    applied = []
    dialog.profile_applied.connect(lambda p: applied.append(p))

    dialog.close_button.click()
    qt_app.processEvents()

    assert len(applied) == 0


# ==============================================================================
# 6. Integration with MainWindow Tests
# ==============================================================================

def test_main_window_starts_with_default_air_when_no_user_profile(qt_app, tmp_path):
    store = SettingsStore()
    created_configs = []

    def mock_worker_factory(cfg):
        created_configs.append(cfg)
        mock = MagicMock()
        mock.start_session = MagicMock()
        mock.stop_session = MagicMock()
        return mock

    window = MainWindow(settings_store=store, worker_factory=mock_worker_factory)
    window.show()
    qt_app.processEvents()

    try:
        assert window.active_profile is None
        assert "По умолчанию" in window._profile_badge.text()

        # Start session
        window._start_button.click()
        qt_app.processEvents()

        assert len(created_configs) == 1
        assert created_configs[0].profile is None  # Legacy Air Instrument behavior preserved!
    finally:
        if hasattr(window, "_thread") and window._thread is not None and window._thread.isRunning():
            window._stop_session()
            window._thread.quit()
            window._thread.wait(2000)
        window.close()
        qt_app.processEvents()


def test_main_window_set_active_profile_pad_updates_cards_and_config(qt_app, tmp_path):
    store = SettingsStore()
    created_configs = []

    def mock_worker_factory(cfg):
        created_configs.append(cfg)
        mock = MagicMock()
        mock.start_session = MagicMock()
        mock.stop_session = MagicMock()
        return mock

    window = MainWindow(settings_store=store, worker_factory=mock_worker_factory)
    window.show()
    qt_app.processEvents()

    try:
        pad_prof = default_pad_profile()
        window.set_active_profile(pad_prof)
        qt_app.processEvents()

        assert window.active_profile == pad_prof
        assert "Pad" in window._profile_badge.text()
        assert window._card_values["pitch_mode"].text() == "ПЭД"
        assert window._card_values["instrument"].text() == "Gesture Pad"

        # Start session passes pad profile
        window._start_button.click()
        qt_app.processEvents()

        assert len(created_configs) == 1
        assert created_configs[0].profile == pad_prof
    finally:
        if hasattr(window, "_thread") and window._thread is not None and window._thread.isRunning():
            window._stop_session()
            window._thread.quit()
            window._thread.wait(2000)
        window.close()
        qt_app.processEvents()


def test_main_window_gesture_pad_state_updates_ui(qt_app):
    window = MainWindow()
    window.show()
    try:
        window.set_active_profile(default_pad_profile())
        window._set_ui_state(SessionUiState.RUNNING)
        qt_app.processEvents()

        voice = PadVoiceState(
            voice_id="v1", gesture=GestureLabel.OPEN_PALM, instrument=InstrumentId.PIANO,
            note=60, display_note="C4", channel=1, is_playing=True,
        )
        pad_state = GesturePadState(
            mode=ProfileMode.GESTURE_PAD,
            hand_mode=HandMode.TWO_HAND,
            hand_roles=HandRoles.NORMAL,
            is_playing=True,
            active_voices=(voice,),
            play_hand_detected=True,
            expression_hand_detected=True,
            display_note="C4",
            instrument=InstrumentId.PIANO,
            expression_value=127,
        )

        window._show_music_state(pad_state)
        qt_app.processEvents()

        expected_piano_name = next(p.display_name_ru for p in INSTRUMENT_PROFILES if p.id is InstrumentId.PIANO)
        assert window._card_values["instrument"].text() == expected_piano_name
        assert window._card_values["pitch_mode"].text() == "ПЭД"
        assert window._card_values["note"].text() == "C4"
        assert window._card_values["session_state"].text() == "ИГРАЕТ"
        assert "✓" in window._card_values["play_hand"].text()
        assert "✓" in window._card_values["expression_hand"].text()
    finally:
        if hasattr(window, "_thread") and window._thread is not None and window._thread.isRunning():
            window._stop_session()
            window._thread.quit()
            window._thread.wait(2000)
        window.close()
        qt_app.processEvents()


def test_main_window_safe_switch_profile_while_running(qt_app):
    stop_called = []
    window = MainWindow()
    window.show()
    try:
        window._set_ui_state(SessionUiState.RUNNING)
        window._stop_session = lambda: stop_called.append(True)
        qt_app.processEvents()

        # Changing profile while running must initiate clean stop
        new_profile = default_air_profile()
        window.set_active_profile(new_profile, restart_if_running=True)
        assert len(stop_called) == 1
        assert window._restart_after_stop is True
    finally:
        if hasattr(window, "_thread") and window._thread is not None and window._thread.isRunning():
            window._stop_session()
            window._thread.quit()
            window._thread.wait(2000)
        window.close()
        qt_app.processEvents()


def test_main_window_profile_dialog_button_opens_dialog(qt_app):
    window = MainWindow()
    window.show()
    qt_app.processEvents()

    try:
        dialog = window._open_profile_dialog()
        assert isinstance(dialog, ProfileDialog)
        assert dialog.isVisible()
        dialog.close()
    finally:
        if hasattr(window, "_thread") and window._thread is not None and window._thread.isRunning():
            window._stop_session()
            window._thread.quit()
            window._thread.wait(2000)
        window.close()
        qt_app.processEvents()
