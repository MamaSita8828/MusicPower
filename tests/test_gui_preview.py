"""Pure camera role overlays and approved Qt theme boundaries."""

import importlib.abc
import inspect
import subprocess
import sys

import cv2
import numpy as np
import pytest

from musicpower.gui import preview
from musicpower.gui.preview import render_role_preview
from musicpower.music.models import RoutedHands
from musicpower.vision.models import HandFrame, normalize_landmarks
from musicpower.vision.topology import HAND_CONNECTIONS


PLAY_BGR = (94, 197, 34)
EXPRESSION_BGR = (246, 130, 59)


def hand(x=0.25, handedness="Left"):
    points = np.zeros((21, 3), dtype=np.float32)
    points[:, 0] = x + (np.arange(21) % 4) * 0.02
    points[:, 1] = 0.3 + (np.arange(21) // 4) * 0.06
    return HandFrame(1.0, handedness, points, normalize_landmarks(points), points[0])


def has_color(frame, color):
    return bool(np.any(np.all(frame == color, axis=2)))


@pytest.mark.parametrize("roles", [
    RoutedHands(None, None), RoutedHands(hand(), None),
    RoutedHands(None, hand()), RoutedHands(hand(), hand(0.7)),
])
def test_renderer_returns_independent_same_shape_uint8_without_mutation(roles):
    source = np.full((240, 400, 3), 17, dtype=np.uint8)
    before = source.copy()
    hand_before = [(h.raw_landmarks.copy(), h.normalized_landmarks.copy(),
                    h.wrist_position.copy()) for h in (roles.play, roles.expression) if h]
    output = render_role_preview(source, roles)
    assert output is not source
    assert not np.shares_memory(source, output)
    assert output.shape == source.shape
    assert output.dtype == np.uint8
    np.testing.assert_array_equal(source, before)
    for h, arrays in zip([h for h in (roles.play, roles.expression) if h], hand_before):
        for actual, expected in zip((h.raw_landmarks, h.normalized_landmarks, h.wrist_position), arrays):
            np.testing.assert_array_equal(actual, expected)


def test_no_hands_is_pixel_identical_copy():
    source = np.arange(12 * 20 * 3, dtype=np.uint8).reshape(12, 20, 3)
    np.testing.assert_array_equal(render_role_preview(source, RoutedHands(None, None)), source)


@pytest.mark.parametrize("roles,expected,absent", [
    (RoutedHands(hand(handedness="Left"), None), PLAY_BGR, EXPRESSION_BGR),
    (RoutedHands(None, hand(handedness="Right")), EXPRESSION_BGR, PLAY_BGR),
])
def test_role_color_uses_routed_slot_not_handedness(roles, expected, absent):
    output = render_role_preview(np.zeros((240, 400, 3), dtype=np.uint8), roles)
    assert has_color(output, expected)
    assert not has_color(output, absent)


def test_both_roles_have_exact_approved_bgr_colors():
    output = render_role_preview(
        np.zeros((240, 400, 3), dtype=np.uint8),
        RoutedHands(hand(0.2, "Left"), hand(0.7, "Right")),
    )
    assert has_color(output, PLAY_BGR)
    assert has_color(output, EXPRESSION_BGR)


def test_role_tags_are_exact_and_really_painted(monkeypatch):
    calls = []
    native = cv2.putText
    def spy(image, text, *args, **kwargs):
        before = image.copy()
        result = native(image, text, *args, **kwargs)
        calls.append((text, bool(np.any(image != before))))
        return result
    monkeypatch.setattr(preview.cv2, "putText", spy)
    render_role_preview(np.zeros((240, 400, 3), np.uint8),
                        RoutedHands(hand(0.2), hand(0.7)))
    assert calls == [("PLAY", True), ("EXPRESSION", True)]


def test_connections_and_points_use_existing_topology(monkeypatch):
    lines, circles = [], []
    native_line, native_circle = cv2.line, cv2.circle
    def line(image, p1, p2, color, *args, **kwargs):
        lines.append((p1, p2, color))
        return native_line(image, p1, p2, color, *args, **kwargs)
    def circle(image, point, *args, **kwargs):
        circles.append(point)
        return native_circle(image, point, *args, **kwargs)
    monkeypatch.setattr(preview.cv2, "line", line)
    monkeypatch.setattr(preview.cv2, "circle", circle)
    assert preview.HAND_CONNECTIONS is HAND_CONNECTIONS
    output = render_role_preview(np.zeros((101, 101, 3), np.uint8), RoutedHands(hand(), None))
    assert len(lines) == 21
    assert len(circles) == 21
    assert lines[0] == ((25, 30), (27, 30), PLAY_BGR)
    assert lines[1] == ((25, 30), (27, 36), PLAY_BGR)
    assert has_color(output, PLAY_BGR)


def test_out_of_frame_coordinates_are_clamped_before_drawing(monkeypatch):
    points = hand().raw_landmarks.copy()
    points[0, :2] = (-0.2, -0.3)
    points[1, :2] = (1.3, 1.4)
    points[9, :2] = (0.5, 0.5)
    outside = HandFrame(1.0, None, points, normalize_landmarks(points), points[0])
    lines, centers = [], []
    native_line, native_circle = cv2.line, cv2.circle
    def line(image, p1, p2, *args, **kwargs):
        lines.append((p1, p2))
        return native_line(image, p1, p2, *args, **kwargs)
    def circle(image, point, *args, **kwargs):
        centers.append(point)
        return native_circle(image, point, *args, **kwargs)
    monkeypatch.setattr(preview.cv2, "line", line)
    monkeypatch.setattr(preview.cv2, "circle", circle)
    output = render_role_preview(np.zeros((60, 80, 3), np.uint8), RoutedHands(outside, None))
    assert lines[0] == ((0, 0), (79, 59))
    assert centers[:2] == [(0, 0), (79, 59)]
    assert all(0 <= x < 80 and 0 <= y < 60 for x, y in centers)
    assert has_color(output, PLAY_BGR)


def test_z_has_no_effect_on_preview():
    original = hand()
    points = original.raw_landmarks.copy()
    points[:, 2] = np.linspace(-100, 100, 21)
    other = HandFrame(1.0, None, points, normalize_landmarks(points), points[0])
    frame = np.zeros((240, 400, 3), np.uint8)
    np.testing.assert_array_equal(
        render_role_preview(frame, RoutedHands(original, None)),
        render_role_preview(frame, RoutedHands(other, None)),
    )


@pytest.mark.parametrize("shape", [(1, 1, 3), (1, 15, 3), (15, 1, 3)])
def test_tiny_valid_frames_are_supported(shape):
    output = render_role_preview(np.zeros(shape, np.uint8), RoutedHands(hand(), hand(0.7)))
    assert output.shape == shape


def test_noncontiguous_readonly_frame_is_supported_without_mutation():
    source = np.zeros((50, 80, 3), np.uint8)[:, ::2]
    source.flags.writeable = False
    output = render_role_preview(source, RoutedHands(hand(), None))
    assert not np.shares_memory(source, output)
    assert not source.any()
    assert has_color(output, PLAY_BGR)


@pytest.mark.parametrize("source", [
    None, [], np.zeros((5, 5)), np.zeros((5, 5, 3), np.float32),
    np.zeros((5, 5, 4), np.uint8), np.zeros((5, 5, 1), np.uint8),
    np.zeros((0, 5, 3), np.uint8), np.zeros((5, 0, 3), np.uint8),
    np.zeros((2, 5, 5, 3), np.uint8),
])
def test_invalid_bgr_frames_raise_consistent_value_error(source):
    with pytest.raises(ValueError, match="frame_bgr"):
        render_role_preview(source, RoutedHands(None, None))


def test_preview_api_has_only_frame_and_routed_hands():
    assert tuple(inspect.signature(render_role_preview).parameters) == ("frame_bgr", "routed_hands")


def test_preview_is_repeatable():
    frame = np.zeros((240, 400, 3), np.uint8)
    roles = RoutedHands(hand(), hand(0.7))
    np.testing.assert_array_equal(render_role_preview(frame, roles), render_role_preview(frame, roles))


def test_gui_modules_import_without_constructing_ui_settings_or_resources():
    code = """
import importlib.abc
import sys
import cv2
from PySide6 import QtCore, QtWidgets
real_app = QtWidgets.QApplication
def forbidden(*args, **kwargs):
    raise AssertionError('GUI import constructed a resource')
QtCore.QSettings = forbidden
QtCore.QCoreApplication = forbidden
QtWidgets.QApplication = forbidden
class BlockResources(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'fluidsynth', 'mediapipe'} or fullname in {
            'musicpower.vision.camera', 'musicpower.vision.tracking',
            'musicpower.music.audio',
        }:
            raise AssertionError('GUI import loaded a runtime resource: ' + fullname)
sys.meta_path.insert(0, BlockResources())
import musicpower.gui
import musicpower.gui.settings
import musicpower.gui.theme
import musicpower.gui.preview
assert real_app.instance() is None
assert 'fluidsynth' not in sys.modules
print('GUI side-effect audit OK')
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "GUI side-effect audit OK"


def test_theme_constants_pin_approved_palette():
    from musicpower.gui import theme
    colors = {
        "APP_BACKGROUND": "#F4F7FB", "SURFACE": "#FFFFFF", "BORDER": "#E2E8F0",
        "PRIMARY": "#2563EB", "PRIMARY_HOVER": "#1D4ED8", "PRIMARY_PRESSED": "#1E40AF",
        "TEXT": "#0F172A", "MUTED_TEXT": "#64748B", "SUCCESS": "#16A34A",
        "ERROR": "#DC2626", "PLAY_ROLE": "#22C55E", "EXPRESSION_ROLE": "#3B82F6",
    }
    for name, expected in colors.items():
        assert getattr(theme, name) == expected
    assert isinstance(theme.APP_STYLESHEET, str) and theme.APP_STYLESHEET.strip()


def test_theme_applies_primary_disabled_panel_and_semantic_colors_offscreen():
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
    from musicpower.gui.theme import APP_STYLESHEET
    app = QApplication.instance() or QApplication([])
    root = QWidget()
    button = QPushButton("Start", root)
    button.setProperty("variant", "primary")
    panel = QWidget(root)
    panel.setProperty("panel", True)
    label = QLabel("PLAY", panel)
    label.setProperty("semantic", "play")
    root.setStyleSheet(APP_STYLESHEET)
    for widget in (root, button, panel, label):
        widget.ensurePolished()
    assert root.palette().color(QPalette.ColorRole.Window).name() == "#f4f7fb"
    assert panel.palette().color(QPalette.ColorRole.Window).name() == "#ffffff"
    assert button.palette().color(QPalette.ColorRole.Button).name() == "#2563eb"
    assert label.palette().color(QPalette.ColorRole.WindowText).name() == "#22c55e"
    button.setEnabled(False)
    app.processEvents()
    assert button.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText).name() == "#64748b"
    root.close()
