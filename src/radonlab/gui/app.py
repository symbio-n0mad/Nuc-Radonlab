"""Startpunkt der Oberfläche: ``radonlab-gui [DATEIEN …]``."""

from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from radonlab.gui.main_window import MainWindow
from radonlab.gui.settings import Settings
from radonlab.shortcut import icon_path


def main(argv: list[str] | None = None) -> int:
    """Startet die Oberfläche. Als Argumente übergebene Dateien werden gleich geladen."""
    argv = list(sys.argv if argv is None else argv)
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("radonlab")
    app.setOrganizationName("radonlab")
    app.setDesktopFileName("radonlab")
    app.setWindowIcon(QIcon(str(icon_path("png"))))
    window = MainWindow(Settings())
    window.show()
    window.load_paths([arg for arg in argv[1:] if not arg.startswith("-")])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
