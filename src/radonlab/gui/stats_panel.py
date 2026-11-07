"""Kennzahlen aller sichtbaren Reihen nebeneinander, zum Vergleichen.

Die Kennzahlen werden im Hintergrund mit :func:`radonlab.analysis.stats.summarize` berechnet,
genau wie bei ``radonlab info``. Die Tabelle ist dieselbe wie auf der Kommandozeile.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from radonlab.analysis.stats import summarize
from radonlab.cli.report import summary_rows
from radonlab.core.i18n import tr
from radonlab.gui.settings import Settings
from radonlab.gui.worker import TaskRunner
from radonlab.gui.workspace import Workspace


class StatsPanel(QTableWidget):
    """Tabelle mit einer Spalte je Reihe.

    Mit ``only_current`` zeigt sie nur die ausgewählte Reihe (Seitenleiste), sonst alle
    sichtbaren nebeneinander (Vergleich).
    """

    def __init__(self, workspace: Workspace, settings: Settings, runner: TaskRunner,
                 only_current: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.workspace, self.settings, self.runner = workspace, settings, runner
        self.only_current = only_current
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        # Schmale Seitenleiste: eine Spalte über die ganze Breite, lange Werte umbrechen.
        self.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch if only_current
            else QHeaderView.ResizeMode.ResizeToContents
        )
        self.setWordWrap(only_current)
        self._pending: dict[int, tuple] = {}
        workspace.entries_changed.connect(self.refresh)
        workspace.entry_updated.connect(self.refresh)
        workspace.current_changed.connect(self.refresh)
        settings.changed.connect(self._settings_changed)

    def _settings_changed(self, key: str) -> None:
        if key == "thresholds":
            for entry in self.workspace.entries():
                entry.summary = None
        self.refresh()

    def refresh(self, *_args) -> None:
        """Startet fehlende Berechnungen und zeigt, was schon da ist."""
        if self.only_current:
            current = self.workspace.current_entry()
            entries = [current] if current is not None else []
        else:
            entries = self.workspace.visible()
        lang, unit, tz = self.settings.language, self.settings.unit, self.settings.tz
        thresholds = self.settings.thresholds
        for entry in entries:
            token = (id(entry.series), thresholds, tz)
            if entry.summary is None and self._pending.get(entry.key) != token:
                self._pending[entry.key] = token
                series, key = entry.series, entry.key
                self.runner.submit(
                    f"summary-{key}",
                    lambda series=series: summarize(series, thresholds=thresholds, tz=tz),
                    lambda result, key=key: self._done(key, result),
                    lambda error, key=key: self._failed(key, error),
                )
        ready = [entry for entry in entries if entry.summary is not None]
        rows = [summary_rows(entry.summary, unit, tz, lang) for entry in ready]
        labels = [label for label, _ in rows[0]] if rows else []
        self.clear()
        self.setColumnCount(len(entries))
        self.setRowCount(len(labels) if labels else (1 if entries else 0))
        self.setHorizontalHeaderLabels([entry.name for entry in entries])
        self.setVerticalHeaderLabels(labels or [""] * self.rowCount())
        for column, entry in enumerate(entries):
            if entry.summary is None:
                self.setItem(0, column, QTableWidgetItem(tr("computing", lang)))
                continue
            for row, (_, text) in enumerate(rows[ready.index(entry)]):
                cell = QTableWidgetItem(text)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, column, cell)

    def _done(self, key: int, summary) -> None:
        self._pending.pop(key, None)
        self.workspace.set_summary(key, summary)

    def _failed(self, key: int, error: str) -> None:
        # Die Kennung bleibt vermerkt, damit dieselbe Rechnung nicht endlos neu startet.
        for column in range(self.columnCount()):
            if self.horizontalHeaderItem(column).text() == self.workspace.get(key).name:
                self.setItem(0, column, QTableWidgetItem(error))
