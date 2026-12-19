"""Dialoge: Zeitanker festlegen und Darstellung einer Reihe ändern."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
from PySide6.QtCore import QDateTime
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from radonlab.cli.report import format_duration
from radonlab.core.durations import format_hours
from radonlab.core.i18n import tr
from radonlab.core.series import TimeAnchor, localize
from radonlab.gui.series_panel import color_icon
from radonlab.gui.workspace import LINE_STYLES, Entry, SeriesStyle
from radonlab.plotting.mpl import Theme

_DATE_FORMAT = "dd.MM.yyyy HH:mm"


class AnchorDialog(QDialog):
    """Legt Messbeginn oder Messende einer Reihe fest und zeigt sofort das Ergebnis."""

    def __init__(self, entry: Entry, tz: str, lang: str, parent=None) -> None:
        super().__init__(parent)
        self.entry, self.tz, self.lang = entry, tz, lang
        series = entry.series
        self.setWindowTitle(tr("anchor_title", lang, name=entry.name))

        self.end_button = QRadioButton(tr("anchor_kind_end", lang))
        self.start_button = QRadioButton(tr("anchor_kind_start", lang))
        self.none_button = QRadioButton(tr("anchor_none", lang))
        self.kind = QButtonGroup(self)
        for button in (self.end_button, self.start_button, self.none_button):
            self.kind.addButton(button)
        self.time_edit = QDateTimeEdit()
        self.time_edit.setDisplayFormat(_DATE_FORMAT)
        self.time_edit.setCalendarPopup(True)
        self.stamp = QComboBox()
        self.stamp.addItem(tr("stamp_end", lang), "interval_end")
        self.stamp.addItem(tr("stamp_start", lang), "interval_start")
        if series.stamp_at == "point":  # Momentanwerte (Wetter, Sensoren) behalten ihre Art
            self.stamp.addItem(tr("stamp_point", lang), "point")
        self.stamp.setCurrentIndex(max(self.stamp.findData(series.stamp_at), 0))
        self.preview = QLabel()
        info = QLabel(tr("anchor_info", lang, n=len(series), step=format_hours(series.step_h),
                         duration=format_duration(series.duration_h)))
        notes = QLabel("\n".join(series.notes))
        notes.setWordWrap(True)
        notes.setVisible(bool(series.notes))

        anchor = series.anchor
        if anchor is None or anchor.kind == "end":
            self.end_button.setChecked(anchor is not None)
            self.none_button.setChecked(anchor is None)
        else:
            self.start_button.setChecked(True)
        when = anchor.when.tz_convert(tz) if anchor else pd.Timestamp.now(tz=tz).floor("min")
        self.time_edit.setDateTime(QDateTime.fromString(when.strftime("%d.%m.%Y %H:%M"),
                                                        _DATE_FORMAT))
        # Das Feld zeigt nur Minuten. Bleibt die Zeit unverändert, gilt der alte Zeitpunkt mit
        # seinen Sekunden weiter (etwa ein Anker aus der Geräte-Auslesezeit).
        self._initial = (self.time_edit.dateTime().toString("yyyy-MM-dd HH:mm"),
                         anchor.when if anchor else None)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form = QFormLayout()
        form.addRow(tr("anchor_time", lang), self.time_edit)
        form.addRow(tr("anchor_stamp", lang), self.stamp)
        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(notes)
        for button in (self.end_button, self.start_button, self.none_button):
            layout.addWidget(button)
        layout.addLayout(form)
        layout.addWidget(self.preview)
        layout.addWidget(buttons)

        for signal in (self.kind.buttonToggled, self.time_edit.dateTimeChanged,
                       self.stamp.currentIndexChanged):
            signal.connect(self._update_preview)
        self._update_preview()

    def result_anchor(self) -> tuple[TimeAnchor | None, str]:
        """Gewählter Zeitanker und Zeitstempel-Lage."""
        stamp_at = self.stamp.currentData()
        if self.none_button.isChecked():
            return None, stamp_at
        text = self.time_edit.dateTime().toString("yyyy-MM-dd HH:mm")
        kind = "end" if self.end_button.isChecked() else "start"
        if text == self._initial[0] and self._initial[1] is not None:
            return TimeAnchor(kind, self._initial[1]), stamp_at
        return TimeAnchor(kind, localize(text, self.tz)), stamp_at

    def _update_preview(self, *_args) -> None:
        self.time_edit.setEnabled(not self.none_button.isChecked())
        anchor, stamp_at = self.result_anchor()
        if anchor is None:
            self.preview.setText("")
            return
        series = self.entry.series.with_anchor(anchor, stamp_at)
        start = series.start_time.tz_convert(self.tz).strftime("%d.%m.%Y %H:%M")
        end = series.end_time.tz_convert(self.tz).strftime("%d.%m.%Y %H:%M")
        self.preview.setText(tr("anchor_preview", self.lang, start=start, end=end))


class StyleDialog(QDialog):
    """Name, Farbe, Linienstärke und Linienart einer Reihe."""

    def __init__(self, entry: Entry, theme: Theme, lang: str, parent=None) -> None:
        super().__init__(parent)
        self.entry, self.theme, self.lang = entry, theme, lang
        self.color: str | None = entry.style.color
        self.setWindowTitle(tr("style_title", lang, name=entry.name))

        self.name = QLineEdit(entry.name)
        self.color_button = QPushButton()
        self.default_button = QPushButton(tr("style_default_color", lang))
        self.width = QDoubleSpinBox()
        self.width.setRange(0.5, 5.0)
        self.width.setSingleStep(0.2)
        self.width.setValue(entry.style.width)
        self.line = QComboBox()
        for style in LINE_STYLES:
            self.line.addItem(tr(f"line_{style}", lang), style)
        self.line.setCurrentIndex(LINE_STYLES.index(entry.style.line))

        colors = QHBoxLayout()
        colors.addWidget(self.color_button)
        colors.addWidget(self.default_button)
        form = QFormLayout()
        form.addRow(tr("style_name", lang), self.name)
        form.addRow(tr("style_color", lang), colors)
        form.addRow(tr("style_width", lang), self.width)
        form.addRow(tr("style_line", lang), self.line)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        self.color_button.clicked.connect(self._pick)
        self.default_button.clicked.connect(self._reset)
        self._show_color()

    def _current_color(self) -> str:
        return self.color or self.theme.series[self.entry.slot]

    def _show_color(self) -> None:
        self.color_button.setIcon(color_icon(self._current_color()))
        self.color_button.setText(self._current_color())

    def _pick(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._current_color()), self)
        if chosen.isValid():
            self.color = chosen.name()
            self._show_color()

    def _reset(self) -> None:
        self.color = None
        self._show_color()

    def result_style(self) -> tuple[SeriesStyle, str]:
        """Neue Darstellung und Name."""
        style = replace(self.entry.style, color=self.color, width=self.width.value(),
                        line=self.line.currentData())
        return style, self.name.text()

