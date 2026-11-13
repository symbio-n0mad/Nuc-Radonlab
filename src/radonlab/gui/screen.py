"""Fenstergrößen passend zum Bildschirm."""

from __future__ import annotations

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

#: Anteil des freien Bildschirms, den ein Fenster höchstens einnimmt
SHARE = 0.92


def fit_resize(widget: QWidget, width: int, height: int) -> None:
    """Setzt die Größe, höchstens aber 92 % des freien Bildschirms (ohne Taskleiste)."""
    screen = widget.screen() or QGuiApplication.primaryScreen()
    if screen is not None:
        free = screen.availableGeometry()
        width = min(width, int(free.width() * SHARE))
        height = min(height, int(free.height() * SHARE))
    widget.resize(width, height)


def keep_on_screen(widget: QWidget) -> None:
    """Holt ein Fenster vollständig auf den Bildschirm, etwa nach dem Wiederherstellen."""
    screen = widget.screen() or QGuiApplication.primaryScreen()
    if screen is None:
        return
    free = screen.availableGeometry()
    frame = widget.frameGeometry()
    if frame.width() > free.width() or frame.height() > free.height():
        fit_resize(widget, widget.width(), widget.height())
        frame = widget.frameGeometry()
    x = min(max(frame.x(), free.x()), free.right() - frame.width() + 1)
    y = min(max(frame.y(), free.y()), free.bottom() - frame.height() + 1)
    if (x, y) != (frame.x(), frame.y()):
        widget.move(x, y)
