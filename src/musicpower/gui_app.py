"""Launch the desktop UI with ``python -m musicpower.gui_app``."""

from collections.abc import Sequence
import sys

from PySide6.QtWidgets import QApplication

from musicpower.gui.main_window import MainWindow
from musicpower.gui.theme import APP_STYLESHEET


def main(argv: Sequence[str] | None = None) -> int:
    app = QApplication(list(argv) if argv is not None else sys.argv)
    app.setOrganizationName("MusicPower")
    app.setApplicationName("MusicPower")
    app.setStyleSheet(APP_STYLESHEET)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
