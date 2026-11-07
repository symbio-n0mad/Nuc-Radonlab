"""Ereignis-Tagebuch und Notizen in der Oberfläche.

* :class:`DiaryPanel`: Tabelle aller Einträge mit Neu, Bearbeiten, Löschen, Import und Export.
* :class:`EventDialog`: einen Eintrag anlegen oder ändern (Zeitpunkt oder Zeitraum).
* :class:`NotesPanel`: Notizen zur Sitzung und ein Kommentar zur ausgewählten Reihe.
"""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import QDateTime, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from radonlab.core.i18n import tr
from radonlab.core.series import localize
from radonlab.gui.settings import Settings
from radonlab.gui.workspace import Workspace
from radonlab.io.session import Event

_FORMAT = "dd.MM.yyyy HH:mm"
#: Vorschläge für Kategorien; frei überschreibbar.
CATEGORY_KEYS = ("cat_ventilation", "cat_heating", "cat_absence", "cat_holiday",
                 "cat_experiment", "cat_other")


def _to_qt(stamp: pd.Timestamp, tz: str) -> QDateTime:
    return QDateTime.fromString(stamp.tz_convert(tz).strftime("%d.%m.%Y %H:%M"), _FORMAT)


def _from_qt(value: QDateTime, tz: str) -> pd.Timestamp:
    return localize(value.toString("yyyy-MM-dd HH:mm"), tz)


class EventDialog(QDialog):
    """Ein Tagebuch-Eintrag: Beginn, optional Ende, Kategorie und Text."""

    def __init__(self, event: Event, tz: str, lang: str, parent=None) -> None:
        super().__init__(parent)
        self.tz = tz
        self.setWindowTitle(tr("event_title", lang))
        self.start = QDateTimeEdit(_to_qt(event.start, tz))
        self.has_end = QCheckBox(tr("event_has_end", lang))
        self.end = QDateTimeEdit(_to_qt(event.end or event.start + pd.Timedelta(hours=1), tz))
        for edit in (self.start, self.end):
            edit.setDisplayFormat(_FORMAT)
            edit.setCalendarPopup(True)
        self.has_end.setChecked(event.end is not None)
        self.end.setEnabled(event.end is not None)
        self.has_end.toggled.connect(self.end.setEnabled)
        self.category = QComboBox()
        self.category.setEditable(True)
        self.category.addItems([tr(key, lang) for key in CATEGORY_KEYS])
        self.category.setCurrentText(event.category)
        self.text = QLineEdit(event.text)
        form = QFormLayout()
        form.addRow(tr("col_start", lang), self.start)
        form.addRow(self.has_end, self.end)
        form.addRow(tr("col_category", lang), self.category)
        form.addRow(tr("col_text", lang), self.text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def result_event(self) -> Event:
        start = _from_qt(self.start.dateTime(), self.tz)
        end = _from_qt(self.end.dateTime(), self.tz) if self.has_end.isChecked() else None
        if end is not None and end < start:
            start, end = end, start
        return Event(start, end, self.category.currentText().strip(), self.text.text().strip())


class DiaryPanel(QWidget):
    """Tabelle des Tagebuchs.

    Signale:
        edit_requested(int): Eintrag bearbeiten (Index), ``-1`` für einen neuen.
        import_requested, export_requested: CSV-Austausch.
    """

    edit_requested = Signal(int)
    import_requested = Signal()
    export_requested = Signal()

    def __init__(self, workspace: Workspace, settings: Settings, parent=None) -> None:
        super().__init__(parent)
        self.workspace, self.settings = workspace, settings
        self.table = QTableWidget(0, 4)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.doubleClicked.connect(lambda index: self.edit_requested.emit(index.row()))
        self.buttons = {key: QPushButton() for key in ("event_new", "event_edit", "event_delete",
                                                       "diary_import", "diary_export")}
        self.buttons["event_new"].clicked.connect(lambda: self.edit_requested.emit(-1))
        self.buttons["event_edit"].clicked.connect(self._edit_selected)
        self.buttons["event_delete"].clicked.connect(self._delete_selected)
        self.buttons["diary_import"].clicked.connect(self.import_requested)
        self.buttons["diary_export"].clicked.connect(self.export_requested)
        first, second = QHBoxLayout(), QHBoxLayout()
        for key in ("event_new", "event_edit", "event_delete"):
            first.addWidget(self.buttons[key])
        for key in ("diary_import", "diary_export"):
            second.addWidget(self.buttons[key])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.table)
        layout.addLayout(first)
        layout.addLayout(second)
        workspace.diary_changed.connect(self.refresh)
        settings.changed.connect(lambda _key: self.refresh())
        self.retranslate()

    def retranslate(self) -> None:
        lang = self.settings.language
        self.table.setHorizontalHeaderLabels([tr(key, lang) for key in
                                              ("col_start", "col_end", "col_category",
                                               "col_text")])
        for key, button in self.buttons.items():
            button.setText(tr(key, lang))
        self.refresh()

    def refresh(self) -> None:
        tz = self.settings.tz

        def local(stamp: pd.Timestamp | None) -> str:
            return "" if stamp is None else stamp.tz_convert(tz).strftime("%d.%m.%Y %H:%M")

        events = self.workspace.events
        self.table.setRowCount(len(events))
        for row, event in enumerate(events):
            for column, text in enumerate((local(event.start), local(event.end), event.category,
                                           event.text)):
                self.table.setItem(row, column, QTableWidgetItem(text))

    def selected_row(self) -> int | None:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def _edit_selected(self) -> None:
        row = self.selected_row()
        if row is not None:
            self.edit_requested.emit(row)

    def _delete_selected(self) -> None:
        row = self.selected_row()
        if row is not None:
            self.workspace.remove_event(row)


class NotesPanel(QWidget):
    """Notizen zur Sitzung und Kommentar zur ausgewählten Reihe. Speichert beim Tippen."""

    def __init__(self, workspace: Workspace, settings: Settings, parent=None) -> None:
        super().__init__(parent)
        self.workspace, self.settings = workspace, settings
        self.notes_label, self.comment_label = QLabel(), QLabel()
        self.notes = QPlainTextEdit()
        self.comment = QPlainTextEdit()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.notes_label)
        layout.addWidget(self.notes, 2)
        layout.addWidget(self.comment_label)
        layout.addWidget(self.comment, 1)
        self._key: int | None = None
        self._timer = QTimer(self, singleShot=True, interval=400)
        self._timer.timeout.connect(self._commit)
        self.notes.textChanged.connect(self._timer.start)
        self.comment.textChanged.connect(self._timer.start)
        workspace.current_changed.connect(lambda _key: self.load())
        workspace.entries_changed.connect(self.load)
        workspace.notes_changed.connect(self._external_change)
        self.retranslate()
        self.load()

    def retranslate(self) -> None:
        lang = self.settings.language
        self.notes_label.setText(tr("notes_session", lang))
        self.notes.setPlaceholderText(tr("notes_placeholder", lang))
        entry = self.workspace.current_entry()
        name = entry.name if entry else "–"
        self.comment_label.setText(tr("notes_series", lang, name=name))

    def _external_change(self) -> None:
        if self.notes.toPlainText() != self.workspace.notes:
            self.load()

    def load(self) -> None:
        """Übernimmt Text aus dem Arbeitsbereich, ohne ihn als Änderung zu werten."""
        if self._timer.isActive():
            self._timer.stop()
            self._commit()  # Getipptes zur bisherigen Reihe nicht verlieren
        entry = self.workspace.current_entry()
        for widget, text in ((self.notes, self.workspace.notes),
                             (self.comment, entry.comment if entry else "")):
            widget.blockSignals(True)
            if widget.toPlainText() != text:
                widget.setPlainText(text)
            widget.blockSignals(False)
        self.comment.setEnabled(entry is not None)
        self._key = entry.key if entry else None
        self.retranslate()

    def _commit(self) -> None:
        self.workspace.set_notes(self.notes.toPlainText())
        if self._key is not None and self._key in {item.key for item in self.workspace.entries()}:
            self.workspace.set_comment(self._key, self.comment.toPlainText())

