"""Analyse-Ansichten: Muster, Zeiträume, Heatmap, Periodogramm, Zerlegung.

Jede Ansicht liest ihre Einstellungen, rechnet im Hintergrund mit denselben Funktionen wie die
Kommandozeile und zeichnet das Ergebnis mit matplotlib. Gerechnet wird nur, wenn die Ansicht
sichtbar ist und sich etwas geändert hat.
"""

from __future__ import annotations

from collections.abc import Callable

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from matplotlib.widgets import SpanSelector
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from radonlab.analysis.correlate import correlate, correlation_matrix
from radonlab.analysis.decompose import decompose
from radonlab.analysis.fold import GROUPS, POSITIONS, FoldSpec, fold
from radonlab.analysis.periods import FREQUENCIES, period_means
from radonlab.analysis.spectrum import amplitude_spectrum
from radonlab.cli.patterns import daily_line_note, describe_fold, describe_spectrum
from radonlab.cli.physics import breathing, describe_correlation, describe_decay
from radonlab.core.durations import parse_duration_h
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.units import BQ_M3, convert
from radonlab.gui.flow_layout import FlowLayout, labeled
from radonlab.gui.settings import Settings
from radonlab.gui.worker import TaskRunner
from radonlab.gui.workspace import Entry, Workspace
from radonlab.io.session import event_tuples
from radonlab.physics.decay import DecayOptions, fit_decay
from radonlab.physics.leak import leak_from_decay
from radonlab.plotting import mpl
from radonlab.plotting.mpl import LIGHT, Theme
from radonlab.plotting.spec import (
    MAX_SERIES,
    AnySpec,
    correlation_in_units,
    correlation_spec,
    decay_spec,
    decomposition_spec,
    heatmap_spec,
    matrix_spec,
    means_spec,
    profile_spec,
    spectrum_spec,
)

Job = Callable[[], tuple[AnySpec, str]]
#: Qt-Eigenschaft für Auswahllisten, deren Einträge Messreihen sind (Daten: Kennung).
SERIES_COMBO = "radonlab_series_combo"


def _combo(items: list[tuple[str, str]], lang: str, combo: QComboBox | None = None) -> QComboBox:
    """Füllt eine Auswahlliste mit ``(daten, textschlüssel)`` und behält die Auswahl."""
    combo = combo or QComboBox()
    chosen = combo.currentData()
    combo.blockSignals(True)
    combo.clear()
    for data, key in items:
        combo.addItem(tr(key, lang), data)
    index = combo.findData(chosen)
    combo.setCurrentIndex(max(index, 0))
    combo.blockSignals(False)
    return combo


def _duration(text: str) -> float | None:
    return parse_duration_h(text) if text.strip() else None


class AnalysisTab(QWidget):
    """Grundgerüst: Bedienzeile, Plotfläche mit Werkzeugleiste und Textzeile darunter."""

    task_key = "analysis"

    def __init__(self, workspace: Workspace, settings: Settings, runner: TaskRunner,
                 parent=None) -> None:
        super().__init__(parent)
        self.workspace, self.settings, self.runner = workspace, settings, runner
        self.theme: Theme = LIGHT
        self.spec: AnySpec | None = None
        #: Woraus das gezeigte Ergebnis berechnet wurde, siehe :meth:`result_is_current`.
        self.source: tuple | None = None
        self._pending_source: tuple | None = None
        self.dirty = True
        self.labels: dict[str, QLabel] = {}

        self.figure = Figure(layout="constrained")
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.message = QLabel()
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.message)
        plot_page = QWidget()
        plot_layout = QVBoxLayout(plot_page)
        plot_layout.setContentsMargins(0, 0, 0, 0)
        plot_layout.addWidget(self.toolbar)
        plot_layout.addWidget(self.canvas)
        self.stack.addWidget(plot_page)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        # Umbrechende Leisten: Das Fenster bleibt auch mit vielen Feldern schmal.
        self.controls = FlowLayout()
        self.controls_second = FlowLayout()
        layout = QVBoxLayout(self)
        layout.addLayout(self.controls)
        layout.addLayout(self.controls_second)
        # Plot und Ergebnistext teilen sich die Höhe; der Text rollt, statt den Plot zu
        # verdrängen. Die Grenze lässt sich mit der Maus verschieben.
        summary_scroll = QScrollArea()
        summary_scroll.setWidgetResizable(True)
        summary_scroll.setFrameShape(QFrame.Shape.NoFrame)
        summary_scroll.setWidget(self.summary)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.stack)
        self.splitter.addWidget(summary_scroll)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        layout.addWidget(self.splitter, 1)

        self._timer = QTimer(self, singleShot=True, interval=200)
        self._timer.timeout.connect(self.refresh)
        for signal in (workspace.entries_changed, workspace.entry_updated,
                       workspace.current_changed, workspace.diary_changed):
            signal.connect(self.mark_dirty)
        settings.changed.connect(self.mark_dirty)
        self.build_controls()
        self.retranslate()

    # Für Unterklassen
    def build_controls(self) -> None:
        """Legt die Bedienelemente an."""

    def translate_controls(self, lang: str) -> None:
        """Beschriftet die Bedienelemente."""

    def prepare(self) -> Job:
        """Liest Einstellungen im Hauptthread und liefert die Rechnung für den Hintergrund."""
        raise NotImplementedError

    # Gemeinsames
    def add_control(self, key: str, widget: QWidget, second_row: bool = False) -> QWidget:
        row = self.controls_second if second_row else self.controls
        label = QLabel()
        self.labels[key] = label
        row.addWidget(labeled(label, widget))
        if hasattr(widget, "currentIndexChanged"):
            widget.currentIndexChanged.connect(self.mark_dirty)
        elif hasattr(widget, "toggled"):
            widget.toggled.connect(self.mark_dirty)
        elif hasattr(widget, "editingFinished"):
            widget.editingFinished.connect(self.mark_dirty)
        return widget

    def state(self) -> dict:
        """Einstellungen der Bedienelemente, zum Speichern in der Sitzung.

        Auswahllisten mit Messreihen speichern die Lage der Reihe im Arbeitsbereich, nicht ihre
        Kennung: Die Kennungen werden beim Öffnen einer Sitzung neu vergeben.
        """
        values = {}
        keys = [entry.key for entry in self.workspace.entries()]
        for name, widget in vars(self).items():
            if isinstance(widget, QComboBox) and widget.property(SERIES_COMBO):
                key = widget.currentData()
                values[name] = {"series_index": keys.index(key) if key in keys else None}
            elif isinstance(widget, QComboBox):
                values[name] = widget.currentData()
            elif isinstance(widget, QLineEdit):
                values[name] = widget.text()
            elif isinstance(widget, QCheckBox):
                values[name] = widget.isChecked()
        return values

    def restore(self, values: dict) -> None:
        """Stellt mit :meth:`state` gesicherte Einstellungen wieder her."""
        keys = [entry.key for entry in self.workspace.entries()]
        for name, value in values.items():
            widget = getattr(self, name, None)
            if isinstance(widget, QComboBox):
                if isinstance(value, dict) and "series_index" in value:
                    position = value["series_index"]
                    value = keys[position] if isinstance(position, int) and \
                        0 <= position < len(keys) else None
                index = widget.findData(value)
                if index >= 0:
                    widget.setCurrentIndex(index)
            elif isinstance(widget, QLineEdit):
                widget.setText(str(value))
            elif isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
        self.mark_dirty()

    def retranslate(self) -> None:
        lang = self.settings.language
        for key, label in self.labels.items():
            label.setText(tr(key, lang))
        self.translate_controls(lang)
        self.mark_dirty()

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.mark_dirty()

    def mark_dirty(self, *_args) -> None:
        self.dirty = True
        if self.isVisible():
            self._timer.start()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        super().showEvent(event)
        if self.dirty:
            self._timer.start()

    def anchored(self, entries: list[Entry]) -> list[Entry]:
        found = [entry for entry in entries if entry.series.anchor is not None]
        if not found:
            raise RadonlabError(tr("needs_anchor", self.settings.language)
                                if entries else tr("needs_series", self.settings.language))
        return found[:MAX_SERIES]

    def current(self) -> Entry:
        entry = self.workspace.current_entry()
        if entry is None:
            raise RadonlabError(tr("needs_series", self.settings.language))
        return entry

    def same_quantity(self, entries: list[Entry]) -> tuple[list[Entry], str, str]:
        """Nur Reihen derselben Größe wie die ausgewählte; dazu Größe und Anzeigeeinheit.

        Radon und Temperatur in einem Tagesverlauf übereinander wären nicht vergleichbar.
        """
        # Bezug ist die ausgewählte Reihe, sofern sie zu den übergebenen (sichtbaren) gehört.
        # Eine ausgeblendete Reihe einer anderen Größe darf die Ansicht nicht bestimmen.
        current = self.workspace.current_entry()
        keys = [entry.key for entry in entries]
        reference = current if current is not None and current.key in keys else (
            entries[0] if entries else None)
        if reference is None:
            raise RadonlabError(tr("needs_series", self.settings.language))
        kind = reference.series.quantity
        same = [entry for entry in entries if entry.series.quantity == kind]
        return same, kind, reference.series.display_unit(self.settings.unit)

    def _source_now(self) -> tuple:
        """Stand, von dem eine Rechnung ausgeht: ausgewählte Reihe, Einheit, Sprache."""
        entry = self.workspace.current_entry()
        return (entry.series if entry is not None else None, self.settings.unit,
                self.settings.language)

    def result_is_current(self) -> bool:
        """Wahr, wenn das gezeigte Ergebnis noch zur ausgewählten Reihe und den Einstellungen
        passt. Ein verdeckter Reiter rechnet nicht nach; sein altes Ergebnis darf dann etwa nicht
        in den Bericht."""
        if self.spec is None or self.source is None:
            return False
        series, unit, lang = self._source_now()
        return self.source[0] is series and self.source[1:] == (unit, lang)

    def refresh(self) -> None:
        """Rechnet neu, sofern sichtbar."""
        if not self.isVisible():
            return
        self.dirty = False
        try:
            job = self.prepare()
        except RadonlabError as error:
            self._show_message(str(error))
            return
        self._pending_source = self._source_now()
        busy = tr("computing", self.settings.language)
        if self.spec is None:
            self._show_message(busy)
        else:
            self.summary.setText(busy)
        self.runner.submit(self.task_key, job, self._show, self._show_message)

    def _show_message(self, text: str) -> None:
        self.spec = None
        self.source = None
        self.message.setText(text)
        self.summary.setText("")
        self.stack.setCurrentIndex(0)

    def _show(self, result: tuple[AnySpec, str]) -> None:
        self.spec, text = result
        self.source = self._pending_source
        self.figure.clear()
        mpl.draw(self.spec, self.figure, self.theme)
        self.canvas.draw_idle()
        self.stack.setCurrentIndex(1)
        self.summary.setText(text)


class ProfileTab(AnalysisTab):
    """Tages-, Wochen- und Zyklusverläufe (Faltung)."""

    task_key = "profile"

    def build_controls(self) -> None:
        self.position = self.add_control("position", QComboBox())
        self.group = self.add_control("group", QComboBox())
        self.period = self.add_control("period", QLineEdit())
        self.period.setPlaceholderText("10d")
        self.period.setMaximumWidth(70)
        self.bin = self.add_control("bin", QLineEdit())
        self.bin.setPlaceholderText("1h")
        self.bin.setMaximumWidth(60)
        self.stat = self.add_control("stat", QComboBox())
        self.band = self.add_control("band", QComboBox())
        self.polar = QCheckBox()
        self.clock = QCheckBox()
        for box in (self.polar, self.clock):
            box.toggled.connect(self.mark_dirty)
            self.controls.addWidget(box)
        self.controls.addStretch(1)

    def translate_controls(self, lang: str) -> None:
        _combo([(item, f"pos_{item}") for item in POSITIONS], lang, self.position)
        _combo([(item, f"grp_{item}") for item in GROUPS], lang, self.group)
        _combo([("mean", "stat_mean"), ("median", "stat_median")], lang, self.stat)
        _combo([("auto", "auto"), ("iqr", "band_opt_iqr"), ("std", "band_opt_std"),
                ("ci", "band_opt_ci"), ("none", "none")], lang, self.band)
        self.polar.setText(tr("polar", lang))
        self.clock.setText(tr("clock12", lang))

    def prepare(self) -> Job:
        lang, tz = self.settings.language, self.settings.tz
        position, group = self.position.currentData(), self.group.currentData()
        events = event_tuples(self.workspace.events)
        spec = FoldSpec(position, group, _duration(self.bin.text()),
                        _duration(self.period.text()), events=events)
        if group == "all":
            entries, kind, unit = self.same_quantity(self.anchored(self.workspace.visible()))
        else:
            entries, kind, unit = self.same_quantity(self.anchored([self.current()]))
        series = [entry.series for entry in entries]
        thresholds = self.settings.thresholds if kind == "radon" else ()
        options = dict(stat=self.stat.currentData(), band=self.band.currentData(),
                       polar=self.polar.isChecked(), clock=12 if self.clock.isChecked() else 24,
                       unit=unit, thresholds=thresholds, lang=lang)

        def job() -> tuple[AnySpec, str]:
            results = [fold(item, spec, tz, lang) for item in series]
            lines = [line for result in results for line in describe_fold(result, unit, lang)]
            if position == "hour_of_day":
                notes = (daily_line_note(item, unit, lang) for item in series)
                lines += [note for note in notes if note]
            return profile_spec(results, **options), "\n".join(lines)

        return job


class MeansTab(AnalysisTab):
    """Mittelwerte je Tag, Woche, Monat oder Jahr."""

    task_key = "means"

    def build_controls(self) -> None:
        self.by = self.add_control("by", QComboBox())
        self.controls.addStretch(1)

    def translate_controls(self, lang: str) -> None:
        first = self.by.count() == 0
        _combo([(item, f"by_{item}") for item in FREQUENCIES], lang, self.by)
        if first and self.by.findData("month") >= 0:
            # Vorgabe Monatsmittel nur beim ersten Füllen; ein Sprachwechsel behält die Wahl.
            self.by.setCurrentIndex(self.by.findData("month"))

    def prepare(self) -> Job:
        lang, tz = self.settings.language, self.settings.tz
        entries, kind, unit = self.same_quantity(self.anchored(self.workspace.visible()))
        series = [entry.series for entry in entries]
        freq = self.by.currentData()
        thresholds = self.settings.thresholds if kind == "radon" else ()

        def job() -> tuple[AnySpec, str]:
            tables = [period_means(item, freq, tz, lang) for item in series]
            lines = []
            for table in tables:
                if len(table.labels) <= 24:
                    values = ", ".join(
                        f"{label} {convert(mean, BQ_M3, unit):.0f}"
                        for label, mean in zip(table.labels, table.mean, strict=True)
                    )
                    lines.append(f"{table.name}: {values} {unit}")
            return means_spec(tables, unit, thresholds, lang, tz), "\n".join(lines)

        return job


class HeatmapTab(AnalysisTab):
    """Heatmap der ausgewählten Reihe."""

    task_key = "heatmap"

    def prepare(self) -> Job:
        lang, tz = self.settings.language, self.settings.tz
        series = self.anchored([self.current()])[0].series
        unit = series.display_unit(self.settings.unit)
        return lambda: (heatmap_spec(series, unit, tz, lang), "")


class SpectrumTab(AnalysisTab):
    """Periodogramm aller sichtbaren Reihen."""

    task_key = "spectrum"

    def build_controls(self) -> None:
        self.max_period = self.add_control("period", QLineEdit())
        self.max_period.setMaximumWidth(90)
        self.controls.addStretch(1)

    def translate_controls(self, lang: str) -> None:
        self.max_period.setPlaceholderText(tr("auto", lang))

    def prepare(self) -> Job:
        lang = self.settings.language
        entries, _, unit = self.same_quantity(self.workspace.visible()[:MAX_SERIES])
        series = [entry.series for entry in entries]
        longest = _duration(self.max_period.text())

        def job() -> tuple[AnySpec, str]:
            spectra = [amplitude_spectrum(item, longest) for item in series]
            lines = [line for spectrum in spectra
                     for line in describe_spectrum(spectrum, unit, lang)]
            return spectrum_spec(spectra, unit, lang), "\n".join(lines)

        return job


class DecomposeTab(AnalysisTab):
    """Zerlegung der ausgewählten Reihe."""

    task_key = "decompose"

    def build_controls(self) -> None:
        self.period = self.add_control("period", QLineEdit("24h"))
        self.period.setMaximumWidth(70)
        self.controls.addStretch(1)

    def prepare(self) -> Job:
        lang, tz = self.settings.language, self.settings.tz
        series = self.anchored([self.current()])[0].series
        unit = series.display_unit(self.settings.unit)
        period = _duration(self.period.text()) or 24.0

        def job() -> tuple[AnySpec, str]:
            result = decompose(series, period, tz)
            return decomposition_spec(result, unit, lang), ""

        return job


def _number(text: str) -> float | None:
    """Liest eine Zahl mit Punkt oder Komma; leer ergibt ``None``."""
    text = text.strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        raise RadonlabError(f"Keine Zahl: {text!r}") from None


class WindowTab(AnalysisTab):
    """Grundlage für Fits mit Fenster: Felder ``start``/``end``, Mausauswahl im oberen Plot."""

    start: QLineEdit
    end: QLineEdit
    selector: SpanSelector | None = None

    def reset_window(self) -> None:
        """Fenster wieder automatisch bestimmen."""
        self.start.clear()
        self.end.clear()
        self.mark_dirty()

    def _show(self, result) -> None:
        super()._show(result)
        axes = self.figure.axes[0] if self.figure.axes else None
        if axes is not None:
            self.selector = SpanSelector(
                axes, self._window_selected, "horizontal", useblit=True, minspan=2.0,
                props={"alpha": 0.15, "facecolor": self.theme.series[0]},
            )

    def _window_selected(self, low: float, high: float) -> None:
        """Übernimmt das mit der Maus aufgezogene Fenster."""
        self.start.setText(f"{low:.0f}")
        self.end.setText(f"{high:.0f}")
        self.mark_dirty()


def fill_series_combo(combo: QComboBox, entries: list[Entry], empty: str | None = None) -> None:
    """Füllt eine Auswahl mit Reihen und behält die bisherige Wahl, falls noch vorhanden."""
    chosen = combo.currentData()
    combo.blockSignals(True)
    combo.clear()
    if empty is not None:
        combo.addItem(empty, None)
    for entry in entries:
        combo.addItem(entry.name, entry.key)
    position = combo.findData(chosen)
    combo.setCurrentIndex(max(position, 0))
    combo.blockSignals(False)
    combo.setProperty(SERIES_COMBO, True)


class DecayTab(WindowTab):
    """Halbwertszeit und Dichtigkeit eines Abklingversuchs (ausgewählte Reihe).

    Das Fitfenster wird automatisch bestimmt oder mit der Maus im oberen Plot aufgezogen.
    Mit einer Luftdruck-Reihe (und optional der Temperatur am Gefäß) zeigt der Text zusätzlich,
    wie viel des Lecks das „Atmen“ erklären kann (:mod:`radonlab.physics.pumping`).
    """

    task_key = "decay"

    def build_controls(self) -> None:
        self.start = self.add_control("fit_start", QLineEdit())
        self.end = self.add_control("fit_end", QLineEdit())
        for edit in (self.start, self.end):
            edit.setMaximumWidth(70)
        self.auto_button = QPushButton()
        self.auto_button.clicked.connect(self.reset_window)
        self.controls.addWidget(self.auto_button)
        self.offset = self.add_control("offset", QComboBox())
        self.offset_value = QLineEdit()
        self.offset_value.setMaximumWidth(60)
        self.offset_value.editingFinished.connect(self.mark_dirty)
        self.controls.addWidget(self.offset_value)
        self.thoron = self.add_control("thoron", QComboBox())
        self.thoron_fraction = QLineEdit()
        self.thoron_fraction.setMaximumWidth(50)
        self.thoron_fraction.setPlaceholderText("0.1")
        self.thoron_fraction.editingFinished.connect(self.mark_dirty)
        self.controls.addWidget(self.thoron_fraction)
        self.log = QCheckBox()
        self.log.setChecked(True)
        self.log.toggled.connect(self.mark_dirty)
        self.controls.addWidget(self.log)
        self.controls.addStretch(1)
        self.volume = self.add_control("volume", QLineEdit(), second_row=True)
        self.wall = self.add_control("wall", QLineEdit(), second_row=True)
        self.ambient = self.add_control("ambient", QLineEdit(), second_row=True)
        for edit in (self.volume, self.wall, self.ambient):
            edit.setMaximumWidth(70)
        self.pressure = self.add_control("pressure_series", QComboBox(), second_row=True)
        self.temperature = self.add_control("temperature_series", QComboBox(), second_row=True)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.controls_second.addWidget(self.hint)
        self.controls_second.addStretch(1)
        self.offset.currentIndexChanged.connect(self._enable)
        self.thoron.currentIndexChanged.connect(self._enable)
        for signal in (self.workspace.entries_changed, self.workspace.entry_updated):
            signal.connect(self._fill_sensors)
        # Offset und Raumluft stehen in der Anzeigeeinheit; wechselt sie, wird umgerechnet.
        self._unit = self.settings.unit
        self.settings.changed.connect(self._unit_changed)

    def _convert_fields(self, source: str, target: str) -> None:
        """Rechnet die Konzentrationsfelder von ``source`` in ``target`` um."""
        if source == target:
            return
        for edit in (self.offset_value, self.ambient):
            try:
                value = _number(edit.text())
            except RadonlabError:
                continue  # keine Zahl: unverändert lassen, die Rechnung meldet den Fehler
            if value is not None:
                edit.setText(f"{float(convert(value, source, target)):.6g}")

    def _unit_changed(self, key: str) -> None:
        if key != "unit":
            return
        self._convert_fields(self._unit, self.settings.unit)
        self._unit = self.settings.unit
        self.offset_value.setPlaceholderText(self._unit)
        self.ambient.setPlaceholderText(self._unit)

    def state(self) -> dict:
        values = super().state()
        values["concentration_unit"] = self._unit
        return values

    def restore(self, values: dict) -> None:
        super().restore(values)
        saved = values.get("concentration_unit")
        if isinstance(saved, str):
            self._convert_fields(saved, self.settings.unit)

    def _fill_sensors(self, *_args) -> None:
        none = tr("none", self.settings.language)
        for combo, kind in ((self.pressure, "pressure"), (self.temperature, "temperature")):
            entries = [entry for entry in self.workspace.entries()
                       if entry.series.quantity == kind and entry.series.anchor is not None]
            fill_series_combo(combo, entries, none)

    def translate_controls(self, lang: str) -> None:
        _combo([("free", "offset_free"), ("zero", "offset_zero"), ("fixed", "offset_fixed")],
               lang, self.offset)
        _combo([("none", "thoron_none"), ("unknown", "thoron_unknown"),
                ("known", "thoron_known")], lang, self.thoron)
        for edit in (self.start, self.end):
            edit.setPlaceholderText(tr("auto", lang))
        self.auto_button.setText(tr("auto_window", lang))
        self.log.setText(tr("log_axis", lang))
        self.hint.setText(tr("decay_hint", lang))
        self.offset_value.setPlaceholderText(self.settings.unit)
        self.ambient.setPlaceholderText(self.settings.unit)
        self.volume.setPlaceholderText("L")
        self.wall.setPlaceholderText("mm")
        self.pressure.setToolTip(tr("pressure_tip", lang))
        self.temperature.setToolTip(tr("temperature_tip", lang))
        self._fill_sensors()
        self._enable()

    def _enable(self, *_args) -> None:
        self.offset_value.setEnabled(self.offset.currentData() == "fixed")
        self.thoron_fraction.setEnabled(self.thoron.currentData() == "known")

    def prepare(self) -> Job:
        lang, unit = self.settings.language, self.settings.unit
        series = self.current().series
        pressure, temperature = (None if combo.currentData() is None
                                 else self.workspace.get(combo.currentData()).series
                                 for combo in (self.pressure, self.temperature))
        offset: str | float = self.offset.currentData()
        if offset == "fixed":
            value = _number(self.offset_value.text())
            if value is None:
                raise RadonlabError(tr("offset_value_needed", lang))
            offset = float(convert(value, unit, BQ_M3))
        ambient = _number(self.ambient.text())
        ambient = None if ambient is None else float(convert(ambient, unit, BQ_M3))
        options = DecayOptions(
            start_h=_number(self.start.text()), end_h=_number(self.end.text()), offset=offset,
            thoron=self.thoron.currentData(),
            thoron_fraction=_number(self.thoron_fraction.text()) or 0.0,
        )
        volume, wall, log = _number(self.volume.text()), _number(self.wall.text()), \
            self.log.isChecked()

        def job() -> tuple[AnySpec, str]:
            decay = fit_decay(series, options)
            leak = leak_from_decay(decay, volume, wall, ambient)
            pumping = breathing(series, decay, pressure, temperature)
            text = "\n".join(describe_decay(decay, leak, unit, lang, wall, pumping))
            return decay_spec(series, decay, unit, lang, log=log), text

        return job


class CorrelationTab(AnalysisTab):
    """Zusammenhang zweier Reihen oder Matrix aller sichtbaren (siehe
    :mod:`radonlab.analysis.correlate`)."""

    task_key = "correlation"

    def build_controls(self) -> None:
        self.first = self.add_control("series_a", QComboBox())
        self.second = self.add_control("series_b", QComboBox())
        self.level = self.add_control("corr_level", QComboBox())
        self.max_lag = self.add_control("corr_max_lag", QLineEdit("48h"))
        self.max_lag.setMaximumWidth(70)
        self.matrix = QCheckBox()
        self.matrix.toggled.connect(self.mark_dirty)
        self.controls.addWidget(self.matrix)
        self.controls.addStretch(1)
        for signal in (self.workspace.entries_changed, self.workspace.entry_updated):
            signal.connect(self._fill_series)

    def translate_controls(self, lang: str) -> None:
        _combo([(level, f"level_{level}") for level in ("deseasoned", "raw", "daily")], lang,
               self.level)
        self.matrix.setText(tr("corr_matrix", lang))
        self._fill_series()

    def _fill_series(self, *_args) -> None:
        entries = [entry for entry in self.workspace.visible() if entry.series.anchor is not None]
        for index, combo in enumerate((self.first, self.second)):
            combo.setProperty(SERIES_COMBO, True)
            chosen = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for entry in entries:
                combo.addItem(entry.name, entry.key)
            position = combo.findData(chosen)
            combo.setCurrentIndex(position if position >= 0 else min(index, combo.count() - 1))
            combo.blockSignals(False)

    def prepare(self) -> Job:
        lang, tz = self.settings.language, self.settings.tz
        level, max_lag = self.level.currentData(), _duration(self.max_lag.text()) or 48.0
        entries = [entry for entry in self.workspace.visible() if entry.series.anchor is not None]
        if len(entries) < 2:
            raise RadonlabError(tr("corr_needs_two", lang))
        if self.matrix.isChecked():
            series = [entry.series for entry in entries[:MAX_SERIES]]

            def matrix_job() -> tuple[AnySpec, str]:
                names, values, p_values = correlation_matrix(series, level, tz)
                return matrix_spec(names, values, p_values, level, lang), ""

            return matrix_job
        first = self.workspace.get(self.first.currentData()).series
        second = self.workspace.get(self.second.currentData()).series
        if first is second:
            raise RadonlabError(tr("corr_needs_two", lang))
        radon_unit = self.settings.unit
        units = [item.display_unit(radon_unit) for item in (first, second)]

        def job() -> tuple[AnySpec, str]:
            result = correlation_in_units(correlate(first, second, level, max_lag, tz), first,
                                          second, radon_unit)
            spec = correlation_spec(result, units[0], units[1], first.quantity, second.quantity,
                                    lang)
            return spec, "\n".join(describe_correlation(result, lang))

        return job
