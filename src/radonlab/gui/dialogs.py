"""Dialoge: Zeitanker festlegen und Darstellung einer Reihe ändern."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
from PySide6.QtCore import QDateTime
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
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
from radonlab.device.reads import last_value_before
from radonlab.gui.series_panel import color_icon
from radonlab.gui.workspace import LINE_STYLES, Entry, SeriesStyle
from radonlab.plotting.mpl import Theme

_DATE_FORMAT = "dd.MM.yyyy HH:mm"


class AnchorDialog(QDialog):
    """Legt Messbeginn oder Messende einer Reihe fest und zeigt sofort das Ergebnis.

    „Messung beendet um“ nimmt die Uhrzeit, zu der eine Messung beendet wurde. Der letzte Wert
    endete davor, mit der letzten vollen Stunde seit dem Einschalten
    (:func:`~radonlab.device.reads.last_value_before`). Den Einschaltzeitpunkt schlägt der Dialog
    aus `power_ons` vor (Auslesungen des Geräts, siehe :mod:`radonlab.device.reads`). Ist er
    unbekannt, gilt die Mitte der letzten Stunde, auf ±30 min genau.
    """

    def __init__(self, entry: Entry, tz: str, lang: str, parent=None,
                 power_ons: list[tuple[pd.Timestamp, str]] | None = None) -> None:
        super().__init__(parent)
        self.entry, self.tz, self.lang = entry, tz, lang
        self.power_ons = sorted(power_ons or [], key=lambda item: item[0])
        series = entry.series
        self.setWindowTitle(tr("anchor_title", lang, name=entry.name))

        self.end_button = QRadioButton(tr("anchor_kind_end", lang))
        self.stop_button = QRadioButton(tr("anchor_kind_stop", lang))
        self.start_button = QRadioButton(tr("anchor_kind_start", lang))
        self.none_button = QRadioButton(tr("anchor_none", lang))
        self.kind = QButtonGroup(self)
        for button in (self.end_button, self.stop_button, self.start_button, self.none_button):
            self.kind.addButton(button)
        self.time_edit = QDateTimeEdit()
        self.time_edit.setDisplayFormat(_DATE_FORMAT)
        self.time_edit.setCalendarPopup(True)
        self.power_edit = QDateTimeEdit()
        self.power_edit.setDisplayFormat(_DATE_FORMAT)
        self.power_edit.setCalendarPopup(True)
        self.power_unknown = QCheckBox(tr("anchor_power_unknown", lang))
        self.power_source = QLabel()
        self._power_touched = self._suggesting = False
        self.stamp = QComboBox()
        self.stamp.addItem(tr("stamp_end", lang), "interval_end")
        self.stamp.addItem(tr("stamp_start", lang), "interval_start")
        if series.stamp_at == "point":  # Momentanwerte (Wetter, Sensoren) behalten ihre Art
            self.stamp.addItem(tr("stamp_point", lang), "point")
        self.stamp.setCurrentIndex(max(self.stamp.findData(series.stamp_at), 0))
        self.preview = QLabel()
        self.preview.setWordWrap(True)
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
        self.time_edit.setDateTime(_qt_time(when))
        # Das Feld zeigt nur Minuten. Bleibt die Zeit unverändert, gilt der alte Zeitpunkt mit
        # seinen Sekunden weiter (etwa ein Anker aus der Geräte-Auslesezeit).
        self._initial = (self.time_edit.dateTime().toString("yyyy-MM-dd HH:mm"),
                         anchor.when if anchor else None)
        self._suggest_power_on()

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                        | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        power = QHBoxLayout()
        power.addWidget(self.power_edit)
        power.addWidget(self.power_unknown)
        form = self._form = QFormLayout()
        form.addRow(tr("anchor_time", lang), self.time_edit)
        form.addRow(tr("anchor_power_on", lang), power)
        form.addRow("", self.power_source)
        form.addRow(tr("anchor_stamp", lang), self.stamp)
        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(notes)
        for button in (self.end_button, self.stop_button, self.start_button, self.none_button):
            layout.addWidget(button)
        layout.addLayout(form)
        layout.addWidget(self.preview)
        layout.addWidget(self.buttons)

        self.power_edit.dateTimeChanged.connect(self._power_edited)
        self.time_edit.dateTimeChanged.connect(self._suggest_power_on)
        for signal in (self.kind.buttonToggled, self.time_edit.dateTimeChanged,
                       self.stamp.currentIndexChanged, self.power_edit.dateTimeChanged,
                       self.power_unknown.toggled):
            signal.connect(self._update_preview)
        self._update_preview()

    def _time(self, edit: QDateTimeEdit) -> pd.Timestamp:
        return localize(edit.dateTime().toString("yyyy-MM-dd HH:mm"), self.tz)

    def _power_edited(self, *_args) -> None:
        if not self._suggesting:
            self._power_touched = True
            self.power_source.setText("")

    def _suggest_power_on(self, *_args) -> None:
        """Schlägt den letzten bekannten Einschaltzeitpunkt vor dem Ende vor."""
        if self._power_touched:
            return
        stop = self._time(self.time_edit)
        known = [(when, source) for when, source in self.power_ons if when <= stop]
        self._suggesting = True
        try:
            if known:
                when, source = known[-1]
                self.power_edit.setDateTime(_qt_time(when.tz_convert(self.tz)))
                self.power_unknown.setChecked(False)
                self.power_source.setText(tr("anchor_power_from", self.lang, source=source))
            else:
                self.power_unknown.setChecked(True)
                self.power_source.setText("")
        finally:
            self._suggesting = False

    def _stop_anchor(self) -> tuple[TimeAnchor | None, str]:
        """Anker und Erklärung für „Messung beendet um“."""
        stop = self._time(self.time_edit)
        step = pd.Timedelta(seconds=self.entry.series.step_s)
        fmt = "%d.%m.%Y %H:%M"
        if self.power_unknown.isChecked():
            first, last = (stop - step).tz_convert(self.tz), stop.tz_convert(self.tz)
            text = tr("anchor_stop_unknown", self.lang, first=first.strftime(fmt),
                      last=last.strftime(fmt), half=format_hours(step / pd.Timedelta(hours=2)))
            return TimeAnchor("end", stop - step / 2), text
        end = last_value_before(stop, self._time(self.power_edit), step)
        if end is None:
            return None, tr("anchor_stop_early", self.lang)
        return TimeAnchor("end", end), tr("anchor_stop_snapped", self.lang,
                                          end=end.tz_convert(self.tz).strftime(fmt))

    def result_anchor(self) -> tuple[TimeAnchor | None, str]:
        """Gewählter Zeitanker und Zeitstempel-Lage."""
        stamp_at = self.stamp.currentData()
        if self.none_button.isChecked():
            return None, stamp_at
        if self.stop_button.isChecked():
            return self._stop_anchor()[0], stamp_at
        text = self.time_edit.dateTime().toString("yyyy-MM-dd HH:mm")
        kind = "end" if self.end_button.isChecked() else "start"
        if text == self._initial[0] and self._initial[1] is not None:
            return TimeAnchor(kind, self._initial[1]), stamp_at
        return TimeAnchor(kind, localize(text, self.tz)), stamp_at

    def _update_preview(self, *_args) -> None:
        stop = self.stop_button.isChecked()
        self.time_edit.setEnabled(not self.none_button.isChecked())
        if hasattr(self, "_form"):  # Zeilen 1 und 2: Einschaltzeitpunkt und Vorschlag
            for row in (1, 2):
                self._form.setRowVisible(row, stop)
        self.power_edit.setEnabled(not self.power_unknown.isChecked())
        explanation = self._stop_anchor()[1] if stop else ""
        anchor, stamp_at = self.result_anchor()
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            anchor is not None or self.none_button.isChecked())
        if anchor is None:
            self.preview.setText(explanation)
            return
        series = self.entry.series.with_anchor(anchor, stamp_at)
        start = series.start_time.tz_convert(self.tz).strftime("%d.%m.%Y %H:%M")
        end = series.end_time.tz_convert(self.tz).strftime("%d.%m.%Y %H:%M")
        text = tr("anchor_preview", self.lang, start=start, end=end)
        self.preview.setText(f"{explanation}\n{text}" if explanation else text)


def _qt_time(when: pd.Timestamp) -> QDateTime:
    return QDateTime.fromString(when.strftime("%d.%m.%Y %H:%M"), _DATE_FORMAT)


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

