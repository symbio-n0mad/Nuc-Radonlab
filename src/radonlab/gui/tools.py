"""Werkzeuge: Lüftungsrechner, Gebäudemittel und Kalibrierkurve.

Die Dialoge rechnen mit denselben Funktionen wie die Kommandozeilen-Befehle ``whatif``,
``source``, ``building`` und ``calibrate``.
"""

from __future__ import annotations

from collections.abc import Callable

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from radonlab.cli.room import (
    _list,
    describe_calibration,
    describe_whatif,
    parse_volume_m3,
    whatif_scenarios,
)
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.quantities import RADON
from radonlab.core.units import BQ_M3, convert
from radonlab.gui.analysis_tabs import _number
from radonlab.gui.screen import fit_resize
from radonlab.gui.workspace import Workspace
from radonlab.physics.buildup import SourceResult
from radonlab.physics.calibration import (
    CalibrationPoint,
    area_over_length_mm,
    fit_calibration,
)
from radonlab.physics.decay import fit_decay
from radonlab.physics.leak import leak_from_decay
from radonlab.physics.room import building_mean, building_source, source_from_flow, source_two_point
from radonlab.physics.whatif import Scenario, required_per_day
from radonlab.plotting import mpl
from radonlab.plotting.mpl import Theme
from radonlab.plotting.room_spec import calibration_spec, whatif_spec

Suggestion = Callable[[], tuple[SourceResult, str] | None]


def _edit(text: str = "", width: int = 80) -> QLineEdit:
    edit = QLineEdit(text)
    edit.setMaximumWidth(width)
    return edit


class _PlotDialog(QDialog):
    """Dialog mit Eingaben links, Plot und Text rechts."""

    def __init__(self, title: str, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.theme = theme
        self.figure = Figure(layout="constrained")
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.inputs = QVBoxLayout()
        left = QWidget()
        left.setLayout(self.inputs)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.addWidget(NavigationToolbar2QT(self.canvas, self))
        # Plot und Text teilen sich die Höhe; beide Seiten rollen, damit der Dialog auch auf
        # kleine Bildschirme passt.
        result_scroll = QScrollArea()
        result_scroll.setWidgetResizable(True)
        result_scroll.setFrameShape(QFrame.Shape.NoFrame)
        result_scroll.setWidget(self.result)
        right_split = QSplitter(Qt.Orientation.Vertical)
        right_split.setChildrenCollapsible(False)
        right_split.addWidget(self.canvas)
        right_split.addWidget(result_scroll)
        right_split.setStretchFactor(0, 3)
        right_split.setStretchFactor(1, 1)
        right_layout.addWidget(right_split, 1)
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setWidget(left)
        splitter = QSplitter()
        splitter.addWidget(left_scroll)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        layout.addWidget(splitter)
        fit_resize(self, 1200, 720)

    def draw(self, spec) -> None:
        self.figure.clear()
        mpl.draw(spec, self.figure, self.theme)
        self.canvas.draw_idle()


class WhatIfDialog(_PlotDialog):
    """Lüftungsrechner mit Quellstärke aus zwei Werten (Formel 10) und Volumenstrom (7/8)."""

    def __init__(self, unit: str, lang: str, theme: Theme, suggest: Suggestion,
                 parent=None) -> None:
        super().__init__(tr("whatif_title", lang), theme, parent)
        self.unit, self.lang = unit, lang
        self.source, self.exchange = _edit("40"), _edit("0.3")
        self.ambient, self.extra = _edit("0"), _edit("0")
        self.vent_rate, self.vent_minutes = _edit("10"), _edit("10")
        self.per_day, self.hours, self.target = _edit("0,1,3,6"), _edit(), _edit()
        self.hours.setPlaceholderText("7, 12.5, 19")
        suggestion = suggest()
        if suggestion is not None and suggestion[1] == "room" and suggestion[0].exchange > 0:
            self.source.setText(f"{suggestion[0].source_per_volume:.3g}")
            self.exchange.setText(f"{suggestion[0].exchange:.3g}")
            # Die Quellstärke gilt nur zusammen mit der Außenkonzentration des Anstiegs.
            self.ambient.setText(f"{float(convert(suggestion[0].ambient, BQ_M3, unit)):.3g}")
        room = QFormLayout()
        for key, widget in (("wi_source", self.source), ("wi_exchange", self.exchange),
                            ("wi_ambient", self.ambient), ("wi_extra", self.extra)):
            room.addRow(tr(key, lang).format(unit=unit), widget)
        airing = QFormLayout()
        for key, widget in (("wi_vent_rate", self.vent_rate),
                            ("wi_vent_minutes", self.vent_minutes),
                            ("wi_per_day", self.per_day), ("wi_hours", self.hours),
                            ("wi_target", self.target)):
            airing.addRow(tr(key, lang).format(unit=unit), widget)
        self.inputs.addWidget(self._group(tr("wi_room", lang), room))
        self.inputs.addWidget(self._group(tr("wi_airing", lang), airing))
        compute = QPushButton(tr("compute", lang))
        compute.clicked.connect(self.compute)
        self.inputs.addWidget(compute)

        self.c0, self.c1, self.span, self.k10 = _edit(), _edit(), _edit(), _edit()
        formula10 = QFormLayout()
        for key, widget in (("wi_c0", self.c0), ("wi_c1", self.c1), ("wi_span", self.span),
                            ("wi_exchange", self.k10)):
            formula10.addRow(tr(key, lang).format(unit=unit), widget)
        self.flow, self.room_volume, self.conc = _edit(), _edit(), _edit()
        for key, widget in (("wi_flow", self.flow), ("wi_volume", self.room_volume),
                            ("wi_conc", self.conc)):
            formula10.addRow(tr(key, lang).format(unit=unit), widget)
        source_button = QPushButton(tr("compute", lang))
        source_button.clicked.connect(self.compute_source)
        formula10.addRow(source_button)
        self.source_result = QLabel()
        self.source_result.setWordWrap(True)
        formula10.addRow(self.source_result)
        self.inputs.addWidget(self._group(tr("wi_source_group", lang), formula10))
        self.inputs.addStretch(1)
        self.compute()

    @staticmethod
    def _group(title: str, layout) -> QGroupBox:
        box = QGroupBox(title)
        box.setLayout(layout)
        return box

    def _bq(self, edit: QLineEdit, default: float | None = None) -> float | None:
        value = _number(edit.text())
        value = default if value is None else value
        return None if value is None else float(convert(value, self.unit, BQ_M3))

    def compute(self) -> None:
        """Rechnet die Szenarien und zeichnet sie."""
        try:
            hours = tuple(_list(self.hours.text())) if self.hours.text().strip() else None
            base = Scenario(
                source=_number(self.source.text()) or 0.0,
                base_exchange=_number(self.exchange.text()) or 0.0,
                ambient=self._bq(self.ambient, 0.0),
                extra_exchange=_number(self.extra.text()) or 0.0,
                vent_exchange=_number(self.vent_rate.text()) or 0.0,
                vent_minutes=_number(self.vent_minutes.text()) or 0.0, hours=hours,
            )
            counts = [int(value) for value in _list(self.per_day.text() or "0")]
            results = whatif_scenarios(base, counts, self.lang)
            target = self._bq(self.target)
            needed = required_per_day(base, target) if target is not None else None
        except (RadonlabError, ValueError) as error:
            self.result.setText(str(error))
            return
        self.draw(whatif_spec(results, self.unit, self.lang))
        self.result.setText("\n".join(describe_whatif(results, self.unit, self.lang, target,
                                                      needed)))

    def compute_source(self) -> None:
        """Formel 10 und, falls ausgefüllt, Formeln 7/8."""
        lines = []
        try:
            c0, c1 = self._bq(self.c0), self._bq(self.c1)
            span, k = _number(self.span.text()), _number(self.k10.text())
            if None not in (c0, c1, span, k):
                q = source_two_point(c0, c1, span, k, self._bq(self.ambient, 0.0))
                lines.append(tr("two_point_line", self.lang, q=q))
            flow, conc = _number(self.flow.text()), self._bq(self.conc)
            if flow is not None and conc is not None and self.room_volume.text().strip():
                k_flow, q_flow = source_from_flow(flow, parse_volume_m3(self.room_volume.text(),
                                                                        "m3"),
                                                  conc, self._bq(self.ambient, 0.0))
                lines.append(tr("flow_line", self.lang, k=k_flow, q=q_flow))
        except RadonlabError as error:
            lines.append(str(error))
        self.source_result.setText("\n".join(lines) or tr("wi_source_missing", self.lang))


class BuildingDialog(QDialog):
    """Räume mit Volumen (und optional Quellstärke) wählen; ergibt das Gebäudemittel."""

    def __init__(self, workspace: Workspace, lang: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("building_title", lang))
        self.workspace, self.lang = workspace, lang
        entries = [entry for entry in workspace.entries()
                   if entry.series.quantity == RADON and entry.series.anchor is not None]
        self.table = QTableWidget(len(entries), 3)
        self.table.setHorizontalHeaderLabels([tr("building_room", lang),
                                              tr("building_volume", lang),
                                              tr("building_source", lang)])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for row, entry in enumerate(entries):
            item = QTableWidgetItem(entry.name)
            item.setData(Qt.ItemDataRole.UserRole, entry.key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            item.setCheckState(Qt.CheckState.Checked)
            self.table.setItem(row, 0, item)
            self.table.setItem(row, 1, QTableWidgetItem(""))
            self.table.setItem(row, 2, QTableWidgetItem(""))
        hint = QLabel(tr("building_hint", lang))
        hint.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self.table)
        layout.addWidget(buttons)
        fit_resize(self, 560, 360)

    def rows(self) -> list[tuple[int, float, float | None]]:
        """Gewählte Räume als ``(schlüssel, volumen, quellstärke)``."""
        chosen = []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item.checkState() != Qt.CheckState.Checked:
                continue
            volume = _number(self.table.item(row, 1).text())
            if volume is None:
                raise RadonlabError(tr("building_volume_needed", self.lang, room=item.text()))
            chosen.append((item.data(Qt.ItemDataRole.UserRole), volume,
                           _number(self.table.item(row, 2).text())))
        if len(chosen) < 2:
            raise RadonlabError(tr("building_two_rooms", self.lang))
        return chosen

    def run(self) -> str | None:
        """Legt das Gebäudemittel an; Rückgabe ist der Text für die Statuszeile."""
        rows = self.rows()
        series = [self.workspace.get(key).series for key, _, _ in rows]
        volumes = [volume for _, volume, _ in rows]
        mean = building_mean(series, volumes, tr("building_name", self.lang))
        self.workspace.add_series(mean)
        sources = [source for _, _, source in rows]
        if all(source is not None for source in sources):
            return tr("building_source_line", self.lang, q=building_source(sources, volumes))
        return None


class CalibrationDialog(_PlotDialog):
    """Kalibrierkurve aus einer Reihe von Abklingversuchen mit bekannten Lecks."""

    COLUMNS = ("cal_col_label", "cal_col_series", "cal_col_lambda", "cal_col_sigma",
               "cal_col_diameter", "cal_col_wall", "cal_col_x")

    def __init__(self, workspace: Workspace, lang: str, theme: Theme, parent=None) -> None:
        super().__init__(tr("calibration_title", lang), theme, parent)
        self.workspace, self.lang = workspace, lang
        hint = QLabel(tr("calibration_hint", lang))
        hint.setWordWrap(True)
        self.inputs.addWidget(hint)
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels([tr(key, lang) for key in self.COLUMNS])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.
                                                           ResizeToContents)
        self.inputs.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        for key, slot in (("cal_add", self.add_row), ("cal_remove", self.remove_row),
                          ("cal_from_series", self.fill_from_series)):
            button = QPushButton(tr(key, lang))
            button.clicked.connect(slot)
            buttons.addWidget(button)
        self.inputs.addLayout(buttons)
        form = QFormLayout()
        self.volume, self.wall = _edit(), _edit()
        self.origin = QCheckBox(tr("cal_origin", lang))
        self.predict = QComboBox()
        self.predict.addItem(tr("none", lang), None)
        for entry in self._radon():
            self.predict.addItem(entry.name, entry.key)
        form.addRow(tr("volume", lang), self.volume)
        form.addRow(tr("cal_predict", lang), self.predict)
        form.addRow(tr("wall", lang), self.wall)
        form.addRow(self.origin)
        self.inputs.addLayout(form)
        compute = QPushButton(tr("compute", lang))
        compute.clicked.connect(self.compute)
        self.inputs.addWidget(compute)
        for _ in range(3):
            self.add_row()
        # Der Dialog bleibt offen, während Reihen dazukommen oder entfernt werden.
        workspace.entries_changed.connect(self.refresh_series)

    def _radon(self):
        return [entry for entry in self.workspace.entries() if entry.series.quantity == RADON]

    def _fill_combo(self, combo: QComboBox, empty: str) -> None:
        """Füllt eine Auswahl mit den aktuellen Radonreihen und behält die Wahl, wenn möglich."""
        chosen = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(empty, None)
        for entry in self._radon():
            combo.addItem(entry.name, entry.key)
        index = combo.findData(chosen) if chosen is not None else 0
        combo.setCurrentIndex(max(index, 0))
        combo.blockSignals(False)

    def refresh_series(self) -> None:
        """Gleicht die Reihen-Auswahlen mit dem Arbeitsbereich ab (entfernte fallen weg)."""
        for row in range(self.table.rowCount()):
            self._fill_combo(self.table.cellWidget(row, 1), "–")
        self._fill_combo(self.predict, tr("none", self.lang))

    def _exists(self, key: int | None) -> bool:
        return key is not None and any(entry.key == key for entry in self.workspace.entries())

    def add_row(self) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        combo = QComboBox()
        self._fill_combo(combo, "–")
        self.table.setCellWidget(row, 1, combo)
        for column in (0, 2, 3, 4, 5, 6):
            self.table.setItem(row, column, QTableWidgetItem(""))

    def remove_row(self) -> None:
        if self.table.rowCount():
            self.table.removeRow(max(self.table.currentRow(), 0))

    def _leak(self, key: int) -> tuple[float, float]:
        leak = leak_from_decay(fit_decay(self.workspace.get(key).series))
        return leak.lambda_leak, leak.lambda_leak_sigma

    def fill_from_series(self) -> None:
        """Leckrate und Unsicherheit aus den gewählten Reihen (automatisches Fenster)."""
        for row in range(self.table.rowCount()):
            key = self.table.cellWidget(row, 1).currentData()
            if not self._exists(key):
                continue
            try:
                lambda_leak, sigma = self._leak(key)
            except RadonlabError as error:
                QMessageBox.warning(self, tr("calibration_title", self.lang), str(error))
                continue
            self.table.item(row, 2).setText(f"{lambda_leak:.6f}")
            self.table.item(row, 3).setText(f"{sigma:.6f}")
            if not self.table.item(row, 0).text():
                self.table.item(row, 0).setText(self.workspace.get(key).name)

    def points(self) -> list[CalibrationPoint]:
        """Vollständige Zeilen der Tabelle als Kalibrierpunkte."""
        points = []
        for row in range(self.table.rowCount()):
            cells = [self.table.item(row, column).text() for column in (0, 2, 3, 4, 5, 6)]
            label, lam, sigma, diameter, wall, x = cells
            lam, sigma = _number(lam), _number(sigma)
            if lam is None or sigma is None:
                continue
            x_value = _number(x)
            if x_value is None:
                diameter, wall = _number(diameter), _number(wall)
                if diameter is None or wall is None:
                    raise RadonlabError(tr("cal_needs_x", self.lang, row=row + 1))
                x_value = area_over_length_mm(diameter, wall)
            points.append(CalibrationPoint(label or f"#{row + 1}", x_value, lam, sigma))
        return points

    def compute(self) -> None:
        try:
            calibration = fit_calibration(self.points(), self.origin.isChecked())
            volume = _number(self.volume.text())
            wall = _number(self.wall.text())
            classified = []
            key = self.predict.currentData()
            if self._exists(key):
                lambda_leak, sigma = self._leak(key)
                x, sigma_x = calibration.invert(lambda_leak, sigma)
                classified.append((self.workspace.get(key).name, x, sigma_x, lambda_leak))
        except RadonlabError as error:
            self.result.setText(str(error))
            return
        self.draw(calibration_spec(calibration, self.lang, volume, classified))
        self.result.setText("\n".join(describe_calibration(calibration, self.lang, volume,
                                                           classified, wall)))
