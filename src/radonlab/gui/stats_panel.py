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
        header = self.horizontalHeader()
        if only_current:
            # Schmale Seitenleiste: Bezeichnung und Wert als zwei Spalten. Die Bezeichnungen
            # stünden sonst im Zeilenkopf, der so breit wird wie die längste und dem Wert
            # kaum Platz lässt. Lange Bezeichnungen und Werte brechen um.
            self.verticalHeader().hide()
            header.setStretchLastSection(False)
            header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        else:
            header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.setWordWrap(only_current)
        self._pending: dict[int, tuple] = {}
        #: Fehlgeschlagene Rechnungen: Kennung → (Stand, Meldung). Bleibt sichtbar, bis sich die
        #: Reihe ändert, statt nach dem nächsten Neuzeichnen wieder „wird berechnet“ zu zeigen.
        self._errors: dict[int, tuple[tuple, str]] = {}
        # Eigener Aufgabenschlüssel je Tabelle: Seitenleiste und Vergleich teilen sich den
        # TaskRunner, und ein gemeinsamer Schlüssel ließe die Meldung nur bei einer ankommen.
        self._task_prefix = f"summary-{'current' if only_current else 'all'}"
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
        errors = {}
        for entry in entries:
            token = (id(entry.series), thresholds, tz)
            failed = self._errors.get(entry.key)
            if entry.summary is None and failed is not None and failed[0] == token:
                errors[entry.key] = failed[1]
            elif entry.summary is None and self._pending.get(entry.key) != token:
                self._pending[entry.key] = token
                self._errors.pop(entry.key, None)
                series, key = entry.series, entry.key
                self.runner.submit(
                    f"{self._task_prefix}-{key}",
                    lambda series=series: summarize(series, thresholds=thresholds, tz=tz),
                    lambda result, key=key, series=series: self._done(key, series, result),
                    lambda error, key=key: self._failed(key, error),
                )
        ready = [entry for entry in entries if entry.summary is not None]
        rows = [summary_rows(entry.summary, unit, tz, lang) for entry in ready]
        labels = [label for label, _ in rows[0]] if rows else []
        self.clear()
        if self.only_current:
            self._fill_sidebar(entries, rows[0] if rows else [], lang,
                               errors.get(entries[0].key) if entries else None)
            return
        self.setColumnCount(len(entries))
        self.setRowCount(len(labels) if labels else (1 if entries else 0))
        self.setHorizontalHeaderLabels([entry.name for entry in entries])
        self.setVerticalHeaderLabels(labels or [""] * self.rowCount())
        for column, entry in enumerate(entries):
            if entry.summary is None:
                self.setItem(0, column, QTableWidgetItem(errors.get(entry.key)
                                                         or tr("computing", lang)))
                continue
            for row, (_, text) in enumerate(rows[ready.index(entry)]):
                self.setItem(row, column, _value_item(text))

    def _fill_sidebar(self, entries: list, rows: list[tuple[str, str]], lang: str,
                      error: str | None = None) -> None:
        """Eine Reihe als Liste: links die Bezeichnung, rechts der Wert."""
        self.setColumnCount(2 if entries else 0)
        if not entries:
            self.setRowCount(0)
            return
        self.setHorizontalHeaderLabels([entries[0].name, ""])
        if not rows:
            self.setRowCount(1)
            self.setItem(0, 0, QTableWidgetItem(error or tr("computing", lang)))
            return
        header = self.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.setRowCount(len(rows))
        for row, (label, text) in enumerate(rows):
            self.setItem(row, 0, QTableWidgetItem(label))
            self.setItem(row, 1, _value_item(text))
        self._fit_value_column()

    def _fit_value_column(self) -> None:
        """Wertespalte so breit wie der längste Wert, höchstens gut die halbe Breite."""
        if self.only_current and self.columnCount() == 2:
            width = self.viewport().width()
            wanted = self.sizeHintForColumn(1)
            self.horizontalHeader().resizeSection(1, max(60, min(wanted, int(width * 0.55))))
            self.resizeRowsToContents()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        super().resizeEvent(event)
        self._fit_value_column()

    def _done(self, key: int, series, summary) -> None:
        self._pending.pop(key, None)
        entries = {entry.key: entry for entry in self.workspace.entries()}
        entry = entries.get(key)
        # Die andere Tabelle kann dieselbe Reihe schon fertig gerechnet haben; ein zweites
        # Setzen würde alle Ansichten unnötig neu rechnen lassen.
        if entry is None or entry.series is not series or entry.summary is not None:
            return  # entfernt, inzwischen geändert oder schon von der anderen Tabelle gesetzt
        self.workspace.set_summary(key, summary)

    def _failed(self, key: int, error: str) -> None:
        # Die Kennung bleibt vermerkt, damit dieselbe Rechnung nicht endlos neu startet.
        token = self._pending.get(key)
        if token is None or key not in {entry.key for entry in self.workspace.entries()}:
            return  # Reihe inzwischen entfernt
        self._errors[key] = (token, error)
        self.refresh()


def _value_item(text: str) -> QTableWidgetItem:
    cell = QTableWidgetItem(text)
    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return cell
