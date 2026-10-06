"""Approved Light / Soft Modern palette and side-effect-free QSS.

Widget hooks for later UI integration:
panel/card=true; variant=primary|stop|segmented; segment=first|last;
semantic=muted|success|error|play|expression.
This module does not construct widgets, load fonts, or apply the stylesheet.
"""

APP_BACKGROUND = "#F4F7FB"
SURFACE = "#FFFFFF"
BORDER = "#E2E8F0"
PRIMARY = "#2563EB"
PRIMARY_HOVER = "#1D4ED8"
PRIMARY_PRESSED = "#1E40AF"
TEXT = "#0F172A"
MUTED_TEXT = "#64748B"
SUCCESS = "#16A34A"
ERROR = "#DC2626"
PLAY_ROLE = "#22C55E"
EXPRESSION_ROLE = "#3B82F6"

PANEL_RADIUS = 18
CARD_RADIUS = 14
BUTTON_RADIUS = 12
INPUT_RADIUS = 10

APP_STYLESHEET: str = f"""
QMainWindow, QWidget {{
    background-color: {APP_BACKGROUND};
    color: {TEXT};
    font-family: "Segoe UI";
    font-size: 14px;
}}
QLabel {{
    background-color: transparent;
}}
QWidget[panel="true"], QFrame[panel="true"] {{
    background-color: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: {PANEL_RADIUS}px;
}}
QWidget[card="true"], QFrame[card="true"] {{
    background-color: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: {CARD_RADIUS}px;
}}
QLineEdit, QSpinBox, QComboBox {{
    background-color: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: {INPUT_RADIUS}px;
    padding: 8px 10px;
    selection-background-color: {PRIMARY};
    selection-color: {SURFACE};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border-color: {PRIMARY};
}}
QComboBox QAbstractItemView {{
    background-color: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    selection-background-color: {PRIMARY};
    selection-color: {SURFACE};
}}
QPushButton {{
    background-color: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: {BUTTON_RADIUS}px;
    padding: 10px 16px;
    font-weight: 600;
}}
QPushButton:hover, QPushButton:focus {{
    border-color: {PRIMARY};
}}
QPushButton:pressed {{
    background-color: {APP_BACKGROUND};
}}
QPushButton[variant="primary"] {{
    background-color: {PRIMARY};
    color: {SURFACE};
    border-color: {PRIMARY};
}}
QPushButton[variant="primary"]:hover {{
    background-color: {PRIMARY_HOVER};
    border-color: {PRIMARY_HOVER};
}}
QPushButton[variant="primary"]:pressed {{
    background-color: {PRIMARY_PRESSED};
    border-color: {PRIMARY_PRESSED};
}}
QPushButton[variant="stop"] {{
    color: {ERROR};
    border-color: {ERROR};
}}
QPushButton[variant="stop"]:pressed {{
    background-color: {ERROR};
    color: {SURFACE};
}}
QPushButton[variant="segmented"] {{
    padding: 8px 12px;
}}
QPushButton[variant="segmented"]:checked {{
    background-color: {PRIMARY};
    border-color: {PRIMARY};
    color: {SURFACE};
}}
QPushButton[segment="first"] {{
    border-top-right-radius: 0px;
    border-bottom-right-radius: 0px;
}}
QPushButton[segment="last"] {{
    border-top-left-radius: 0px;
    border-bottom-left-radius: 0px;
}}
QPushButton:disabled,
QPushButton[variant="primary"]:disabled,
QPushButton[variant="stop"]:disabled,
QPushButton[variant="segmented"]:disabled,
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
    background-color: {APP_BACKGROUND};
    color: {MUTED_TEXT};
    border-color: {BORDER};
}}
QLabel[semantic="muted"] {{ color: {MUTED_TEXT}; }}
QLabel[semantic="success"] {{ color: {SUCCESS}; }}
QLabel[semantic="error"] {{ color: {ERROR}; }}
QLabel[semantic="play"] {{ color: {PLAY_ROLE}; }}
QLabel[semantic="expression"] {{ color: {EXPRESSION_ROLE}; }}
QStatusBar {{
    background-color: {SURFACE};
    color: {MUTED_TEXT};
    border-top: 1px solid {BORDER};
}}
"""
