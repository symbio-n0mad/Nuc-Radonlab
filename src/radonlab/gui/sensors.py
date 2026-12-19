"""Dialoge für Wetterdaten und abgeleitete Reihen."""

from __future__ import annotations

import pandas as pd
from PySide6.QtCore import QDateTime, Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.series import localize
from radonlab.gui.screen import fit_resize
from radonlab.gui.worker import TaskRunner
from radonlab.gui.workspace import Workspace
from radonlab.io.dwd import PARAMETERS, Client, Station, find_stations, nearest_stations

_FORMAT = "dd.MM.yyyy HH:mm"
_DEFAULT_PARAMETERS = ("temperature", "pressure")


def _qt(stamp: pd.Timestamp, tz: str) -> QDateTime:
    return QDateTime.fromString(stamp.tz_convert(tz).strftime("%d.%m.%Y %H:%M"), _FORMAT)


class WeatherDialog(QDialog):
    """Station suchen, Messgrößen und Zeitraum wählen. Der Download läuft im Hintergrund.

    Nach ``exec()`` liefert :meth:`request` die Station, die Messgrößen und den Zeitraum.
    """

    def __init__(self, workspace: Workspace, runner: TaskRunner, tz: str, lang: str,
                 client: Client | None = None, parent=None) -> None:
        super().__init__(parent)
        self.runner, self.tz, self.lang = runner, tz, lang
        self.client = client or Client()
        self.stations: list[Station] = []
        self.setWindowTitle(tr("weather_title", lang))
        fit_resize(self, 560, 560)

        self.query = QLineEdit()
        self.lat, self.lon = QLineEdit(), QLineEdit()
        for edit, hint in ((self.lat, "48.00"), (self.lon, "7.85")):
            edit.setPlaceholderText(hint)
            edit.setMaximumWidth(90)
        self.find_button = QPushButton(tr("weather_find", lang))
        self.find_button.clicked.connect(self.search)
        self.query.returnPressed.connect(self.search)
        self.results = QListWidget()
        self.parameters = {}
        for key in PARAMETERS:
            box = QCheckBox(tr(f"dwd_{key}", lang))
            box.setChecked(key in _DEFAULT_PARAMETERS)
            self.parameters[key] = box

        anchored = [entry.series for entry in workspace.entries()
                    if entry.series.anchor is not None]
        now = pd.Timestamp.now(tz=tz).floor("h")
        start = min((series.start_time for series in anchored), default=now - pd.Timedelta(days=30))
        end = max((series.end_time for series in anchored), default=now)
        self.start, self.end = QDateTimeEdit(_qt(start, tz)), QDateTimeEdit(_qt(end, tz))
        for edit in (self.start, self.end):
            edit.setDisplayFormat(_FORMAT)
            edit.setCalendarPopup(True)
        self.status = QLabel(tr("weather_note", lang))
        self.status.setWordWrap(True)

        search_row = QHBoxLayout()
        search_row.addWidget(self.query, 1)
        search_row.addWidget(self.find_button)
        near_row = QHBoxLayout()
        near_row.addWidget(self.lat)
        near_row.addWidget(self.lon)
        near_row.addStretch(1)
        period_row = QHBoxLayout()
        period_row.addWidget(self.start)
        period_row.addWidget(QLabel("–"))
        period_row.addWidget(self.end)
        form = QFormLayout()
        form.addRow(tr("weather_search", lang), search_row)
        form.addRow(tr("weather_near", lang), near_row)
        form.addRow(tr("weather_period", lang), period_row)
        parameter_box = QVBoxLayout()
        for box in self.parameters.values():
            parameter_box.addWidget(box)
        form.addRow(tr("weather_params", lang), parameter_box)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                        | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.results.currentRowChanged.connect(
            lambda row: self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
                row >= 0))
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.results, 1)
        layout.addWidget(self.status)
        layout.addWidget(self.buttons)

    def period(self) -> tuple[pd.Timestamp, pd.Timestamp]:
        return tuple(localize(edit.dateTime().toString("yyyy-MM-dd HH:mm"), self.tz)
                     for edit in (self.start, self.end))

    def search(self) -> None:
        """Lädt die Stationsliste im Hintergrund und zeigt die Treffer."""
        self.status.setText(tr("weather_loading", self.lang))
        chosen = [key for key, box in self.parameters.items() if box.isChecked()]
        query, lat, lon = self.query.text(), self.lat.text(), self.lon.text()
        start, end = self.period()
        self.searched = (start, end, chosen or ["temperature"])

        def work():
            # Nur Stationen, die alle gewählten Messgrößen liefern; passende zuerst.
            wanted = chosen or ["temperature"]
            stations = self.client.stations(wanted)
            if lat.strip() and lon.strip():
                return nearest_stations(stations, float(lat.replace(",", ".")),
                                        float(lon.replace(",", ".")), start, end, 10, wanted)
            return [(station, None) for station in find_stations(stations, query, start,
                                                                 end, wanted)][:30]

        self.runner.submit("dwd-search", work, self._show, self.status.setText)

    def _show(self, found) -> None:
        self.results.clear()
        self.stations = []
        for station, distance in found:
            start, end, wanted = self.searched
            text = (f"{station.id}  {station.name} ({station.state}, {station.height:.0f} m, "
                    f"{station.period_text(self.lang)})")
            if distance is not None:
                text += f" · {distance:.1f} km"
            text += "\n      " + station.offer_text(wanted, start, end, self.lang)
            item = QListWidgetItem(text)
            if not station.covers(start, end, wanted):
                # Bleibt wählbar (vielleicht reicht ein Teil), ist aber blass markiert.
                item.setForeground(self.palette().color(QPalette.ColorGroup.Disabled,
                                                        QPalette.ColorRole.Text))
                item.setToolTip(tr("weather_not_covering", self.lang))
            item.setData(Qt.ItemDataRole.UserRole, len(self.stations))
            self.results.addItem(item)
            self.stations.append(station)
        self.status.setText("" if found else tr("weather_none", self.lang))
        if found:
            self.results.setCurrentRow(0)

    def request(self) -> tuple[Station, list[str], pd.Timestamp, pd.Timestamp]:
        """Gewählte Station, Messgrößen und Zeitraum."""
        row = self.results.currentRow()
        if row < 0:
            raise RadonlabError(tr("weather_none", self.lang))
        parameters = [key for key, box in self.parameters.items() if box.isChecked()]
        return (self.stations[row], parameters, *self.period())


class DifferenceDialog(QDialog):
    """Zwei Reihen wählen; das Ergebnis A − B wird als neue Reihe angelegt."""

    def __init__(self, workspace: Workspace, lang: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("difference_title", lang))
        self.first, self.second = QComboBox(), QComboBox()
        for entry in workspace.entries():
            if entry.series.anchor is not None:
                label = f"{entry.name} [{entry.series.unit}]"
                self.first.addItem(label, entry.key)
                self.second.addItem(label, entry.key)
        if self.second.count() > 1:
            self.second.setCurrentIndex(1)
        hint = QLabel(tr("difference_hint", lang))
        hint.setWordWrap(True)
        form = QFormLayout()
        form.addRow(tr("series_a", lang), self.first)
        form.addRow(tr("series_b", lang), self.second)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        # A − A ergäbe nur Nullen, ohne Reihe gäbe es gar nichts: OK erst bei zwei verschiedenen.
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        for combo in (self.first, self.second):
            combo.currentIndexChanged.connect(self._enable_ok)
        self._enable_ok()
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _enable_ok(self, *_args) -> None:
        first, second = self.keys()
        self.ok_button.setEnabled(None not in (first, second) and first != second)

    def keys(self) -> tuple[int, int]:
        return self.first.currentData(), self.second.currentData()
