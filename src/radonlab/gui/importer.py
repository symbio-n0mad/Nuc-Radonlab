"""Import-Assistent für Sensortabellen.

Er zeigt den Anfang der Datei, rät ein Profil (:func:`radonlab.io.table.detect_profile`) und lässt
alles anpassen: Trennzeichen, Kopfzeile, Zeitspalte oder Abstand und Beginn, und je Spalte
Name, Größe, Einheit und Faktor. Mit einem Namen wird das Profil gespeichert; Dateien mit gleichen
Spaltennamen werden dann künftig ohne Assistent gelesen.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDateTime, QStandardPaths
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from radonlab.core.durations import format_hours, parse_duration_h
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.quantities import Quantity, quantities, quantity, register_quantity
from radonlab.core.series import Series, TimeAnchor, localize
from radonlab.gui.screen import fit_resize
from radonlab.io.table import (
    ImportProfile,
    detect_profile,
    list_profiles,
    profile_matches,
    read_table,
    save_profile,
)

_DELIMITERS = (("whitespace", "delim_whitespace"), (",", "delim_comma"), (";", "delim_semicolon"),
               ("\t", "delim_tab"))
_FORMAT = "dd.MM.yyyy HH:mm"


def profiles_dir() -> Path:
    """Ordner der gespeicherten Sensorprofile im Datenordner des Benutzers."""
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    return Path(folder or Path.home() / ".radonlab") / "profiles"


def matching_profile(text: str, folder: Path | None = None) -> ImportProfile | None:
    """Ein gespeichertes Profil mit denselben Spaltennamen wie die Datei, sonst ``None``."""
    for profile in list_profiles(folder or profiles_dir()):
        if profile_matches(profile, text):
            return profile
    return None


class ImportWizard(QDialog):
    """Assistent für eine Sensortabelle. Nach ``exec()`` liefert :meth:`result_series` die Reihen.

    Args:
        path: Datei.
        tz: Zeitzone für Zeitangaben ohne Zone und für den Beginn.
        lang: Sprache.
        folder: Ordner für gespeicherte Profile.
    """

    def __init__(self, path: Path, tz: str, lang: str, folder: Path | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.path, self.tz, self.lang = Path(path), tz, lang
        self.folder = folder or profiles_dir()
        self.text = self.path.read_text(encoding="utf-8", errors="replace")
        self.profile = detect_profile(self.text)
        self.series: list[Series] = []
        self.setWindowTitle(tr("import_title", lang, name=self.path.name))
        fit_resize(self, 900, 700)

        preview = QPlainTextEdit("\n".join(self.text.splitlines()[:12]))
        preview.setReadOnly(True)
        preview.setMaximumHeight(160)

        self.delimiter = QComboBox()
        for value, key in _DELIMITERS:
            self.delimiter.addItem(tr(key, lang), value)
        self.delimiter.setCurrentIndex(max(self.delimiter.findData(self.profile.delimiter), 0))
        self.decimal = QComboBox()
        self.decimal.addItems([".", ","])
        self.decimal.setCurrentText(self.profile.decimal)
        self.header = QCheckBox(tr("import_header", lang))
        self.header.setChecked(self.profile.header)
        self.skip = QSpinBox()
        self.skip.setRange(0, 1000)
        for widget in (self.delimiter, self.decimal):
            widget.currentIndexChanged.connect(self._redetect)
        self.header.toggled.connect(self._redetect)
        self.skip.valueChanged.connect(self._redetect)

        self.time_column = QComboBox()
        self.interval = QLineEdit("1min")
        self.anchor_kind = QComboBox()
        self.anchor_kind.addItem(tr("anchor_kind_start", lang), "start")
        self.anchor_kind.addItem(tr("anchor_kind_end", lang), "end")
        self.anchor_time = QDateTimeEdit(QDateTime.currentDateTime())
        self.anchor_time.setDisplayFormat(_FORMAT)
        self.anchor_time.setCalendarPopup(True)
        self.warmup = QLineEdit("")
        self.warmup.setPlaceholderText("0")
        self.time_column.currentIndexChanged.connect(self._enable_time)

        self.columns = QTableWidget(0, 5)
        self.columns.setHorizontalHeaderLabels([tr(key, lang) for key in (
            "import_use", "style_name", "import_quantity", "import_unit", "import_factor")])
        self.columns.horizontalHeader().setStretchLastSection(True)

        self.profile_name = QLineEdit()
        self.profile_name.setPlaceholderText(tr("import_profile_hint", lang))
        self.status = QLabel()
        self.status.setWordWrap(True)

        format_box = QGroupBox(tr("import_format", lang))
        format_form = QFormLayout(format_box)
        format_form.addRow(tr("import_delimiter", lang), self.delimiter)
        format_form.addRow(tr("import_decimal", lang), self.decimal)
        format_form.addRow(tr("import_skip", lang), self.skip)
        format_form.addRow(self.header)
        time_box = QGroupBox(tr("import_time", lang))
        time_form = QFormLayout(time_box)
        time_form.addRow(tr("import_time_column", lang), self.time_column)
        time_form.addRow(tr("import_interval", lang), self.interval)
        time_form.addRow(tr("import_anchor", lang), self.anchor_kind)
        time_form.addRow("", self.anchor_time)
        time_form.addRow(tr("import_warmup", lang), self.warmup)
        boxes = QHBoxLayout()
        boxes.addWidget(format_box)
        boxes.addWidget(time_box)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(tr("import_preview", lang)))
        layout.addWidget(preview)
        layout.addLayout(boxes)
        layout.addWidget(QLabel(tr("import_columns", lang)))
        layout.addWidget(self.columns, 1)
        profile_row = QHBoxLayout()
        profile_row.addWidget(QLabel(tr("import_profile", lang)))
        profile_row.addWidget(self.profile_name)
        layout.addLayout(profile_row)
        layout.addWidget(self.status)
        layout.addWidget(buttons)
        self._fill()

    # Anzeige aus dem Profil
    def _fill(self) -> None:
        names = self.profile.signature
        self.time_column.blockSignals(True)
        self.time_column.clear()
        self.time_column.addItem(tr("import_no_time", self.lang), None)
        for index, name in enumerate(names):
            self.time_column.addItem(name, index)
        self.time_column.setCurrentIndex(max(self.time_column.findData(self.profile.time_column),
                                             0))
        self.time_column.blockSignals(False)
        self.columns.setRowCount(0)
        for column in self.profile.columns:
            row = self.columns.rowCount()
            self.columns.insertRow(row)
            use = QCheckBox()
            use.setChecked(column.use)
            kind = QComboBox()
            kind.setEditable(True)
            for item in quantities():
                kind.addItem(item.label(self.lang), item.key)
            index = kind.findData(column.quantity)
            if index >= 0:
                kind.setCurrentIndex(index)
            else:
                kind.setCurrentText(column.quantity)
            factor = QDoubleSpinBox()
            factor.setDecimals(6)
            factor.setRange(-1e9, 1e9)
            factor.setValue(column.factor)
            self.columns.setCellWidget(row, 0, use)
            self.columns.setItem(row, 1, QTableWidgetItem(column.name))
            self.columns.setCellWidget(row, 2, kind)
            self.columns.setItem(row, 3, QTableWidgetItem(column.unit))
            self.columns.setCellWidget(row, 4, factor)
        self._enable_time()

    def _enable_time(self, *_args) -> None:
        manual = self.time_column.currentData() is None
        for widget in (self.interval, self.anchor_kind, self.anchor_time):
            widget.setEnabled(manual)

    def _redetect(self, *_args) -> None:
        """Liest die Datei mit geändertem Format neu ein."""
        trial = ImportProfile(delimiter=self.delimiter.currentData(),
                              decimal=self.decimal.currentText(), header=self.header.isChecked(),
                              skip_rows=self.skip.value())
        try:
            detected = detect_profile("\n".join(self.text.splitlines()[trial.skip_rows:]))
        except RadonlabError as error:
            self.status.setText(str(error))
            return
        detected.delimiter, detected.decimal = trial.delimiter, trial.decimal
        detected.header, detected.skip_rows = trial.header, trial.skip_rows
        self.profile = detected
        self._fill()

    # Ergebnis
    def build_profile(self) -> ImportProfile:
        """Profil aus den Eingaben."""
        profile = self.profile
        profile.name = self.profile_name.text().strip()
        profile.time_column = self.time_column.currentData()
        profile.interval_s = None
        if profile.time_column is None:
            profile.interval_s = parse_duration_h(self.interval.text()) * 3600
        warmup = self.warmup.text().strip()
        profile.warmup_s = parse_duration_h(warmup) * 3600 if warmup and warmup != "0" else 0.0
        custom = []
        for row, column in enumerate(profile.columns):
            column.use = self.columns.cellWidget(row, 0).isChecked()
            column.name = self.columns.item(row, 1).text().strip() or column.name
            kind = self.columns.cellWidget(row, 2)
            key = kind.currentData() if kind.currentText() == kind.itemText(
                kind.currentIndex()) else kind.currentText().strip()
            column.quantity = key or "other"
            column.unit = self.columns.item(row, 3).text().strip()
            column.factor = self.columns.cellWidget(row, 4).value()
            if quantity(column.quantity).unit == "" and column.quantity not in custom:
                item = Quantity(column.quantity, column.quantity, column.quantity, column.unit)
                register_quantity(item)
                custom.append(column.quantity)
                profile.quantities.append(item.__dict__)
        return profile

    def anchor(self) -> TimeAnchor | None:
        if self.time_column.currentData() is not None:
            return None
        text = self.anchor_time.dateTime().toString("yyyy-MM-dd HH:mm")
        return TimeAnchor(self.anchor_kind.currentData(), localize(text, self.tz))

    def accept(self) -> None:
        try:
            profile = self.build_profile()
            self.series = read_table(self.text, profile, self.path.stem, self.anchor())
        except (RadonlabError, ValueError) as error:
            self.status.setText(str(error))
            return
        for series in self.series:
            series.source = self.path
        if profile.name:
            save_profile(profile, self.folder / profile.name.replace("/", "_"))
        first = self.series[0]
        self.status.setText(tr("import_result", self.lang, n=len(self.series), rows=len(first),
                               step=format_hours(first.step_h)))
        super().accept()

    def result_series(self) -> list[Series]:
        return self.series

