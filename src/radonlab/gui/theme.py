"""Helles und dunkles Farbschema für Fenster und Plots.

Qt bekommt den Stil „Fusion“ mit passender Farbpalette, die Plots die Farben aus
:class:`radonlab.plotting.mpl.Theme`. So sehen Oberfläche, Verlauf und Analyse-Plots gleich aus.
"""

from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

from radonlab.plotting.mpl import DARK, LIGHT, Theme


def resolve(mode: str) -> str:
    """Löst ``system`` in ``light`` oder ``dark`` auf."""
    if mode in ("light", "dark"):
        return mode
    scheme = QGuiApplication.styleHints().colorScheme()
    return "dark" if scheme == Qt.ColorScheme.Dark else "light"


def _palette(theme: Theme, dark: bool) -> QPalette:
    palette = QPalette()
    if not dark:
        return QApplication.style().standardPalette()
    window, text = QColor("#202020"), QColor(theme.text)
    muted = QColor(theme.muted)
    for role, color in (
        (QPalette.ColorRole.Window, window),
        (QPalette.ColorRole.WindowText, text),
        (QPalette.ColorRole.Base, QColor("#2a2a28")),
        (QPalette.ColorRole.AlternateBase, QColor("#31312f")),
        (QPalette.ColorRole.Text, text),
        (QPalette.ColorRole.Button, QColor("#333331")),
        (QPalette.ColorRole.Mid, QColor("#5a5955")),
        (QPalette.ColorRole.Dark, QColor("#151514")),
        (QPalette.ColorRole.Light, QColor("#4a4945")),
        (QPalette.ColorRole.ButtonText, text),
        (QPalette.ColorRole.ToolTipBase, QColor("#2b2b2a")),
        (QPalette.ColorRole.ToolTipText, text),
        (QPalette.ColorRole.PlaceholderText, muted),
        (QPalette.ColorRole.Highlight, QColor(theme.series[0])),
        (QPalette.ColorRole.HighlightedText, QColor("#ffffff")),
        (QPalette.ColorRole.Link, QColor(theme.series[0])),
    ):
        palette.setColor(role, color)
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText,
                 QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, muted)
    return palette


def apply(app: QApplication, mode: str) -> Theme:
    """Setzt das Farbschema für die ganze Anwendung und liefert die Plotfarben."""
    dark = resolve(mode) == "dark"
    theme = DARK if dark else LIGHT
    app.setStyle("Fusion")
    app.setPalette(_palette(theme, dark))
    pg.setConfigOptions(antialias=True, background=theme.surface, foreground=theme.muted)
    return theme
