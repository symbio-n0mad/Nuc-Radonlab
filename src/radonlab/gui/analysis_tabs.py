"""Analyse-Ansichten: Muster, Zeiträume, Heatmap, Periodogramm, Zerlegung.

Jede Ansicht liest ihre Einstellungen, rechnet im Hintergrund mit denselben Funktionen wie die
Kommandozeile und zeichnet das Ergebnis mit matplotlib. Gerechnet wird nur, wenn die Ansicht
sichtbar ist und sich etwas geändert hat.
"""

from __future__ import annotations

from collections.abc import Callable

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from radonlab.analysis.decompose import decompose
from radonlab.analysis.fold import GROUPS, POSITIONS, FoldSpec, fold
from radonlab.analysis.periods import FREQUENCIES, period_means
from radonlab.analysis.spectrum import amplitude_spectrum
from radonlab.cli.patterns import describe_fold
from radonlab.core.durations import format_hours, parse_duration_h
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.units import BQ_M3, convert
from radonlab.gui.settings import Settings
from radonlab.gui.worker import TaskRunner
from radonlab.gui.workspace import Entry, Workspace
from radonlab.plotting import mpl
from radonlab.plotting.mpl import LIGHT, Theme
from radonlab.plotting.spec import (
    MAX_SERIES,
    AnySpec,
    decomposition_spec,
    heatmap_spec,
    means_spec,
    profile_spec,
    spectrum_spec,
)

Job = Callable[[], tuple[AnySpec, str]]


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

        self.controls = QHBoxLayout()
        layout = QVBoxLayout(self)
        layout.addLayout(self.controls)
        layout.addWidget(self.stack, 1)
        layout.addWidget(self.summary)

        self._timer = QTimer(self, singleShot=True, interval=200)
        self._timer.timeout.connect(self.refresh)
        for signal in (workspace.entries_changed, workspace.entry_updated,
                       workspace.current_changed):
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
    def add_control(self, key: str, widget: QWidget) -> QWidget:
        label = QLabel()
        self.labels[key] = label
        self.controls.addWidget(label)
        self.controls.addWidget(widget)
        if hasattr(widget, "currentIndexChanged"):
            widget.currentIndexChanged.connect(self.mark_dirty)
        elif hasattr(widget, "toggled"):
            widget.toggled.connect(self.mark_dirty)
        elif hasattr(widget, "editingFinished"):
            widget.editingFinished.connect(self.mark_dirty)
        return widget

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
        busy = tr("computing", self.settings.language)
        if self.spec is None:
            self._show_message(busy)
        else:
            self.summary.setText(busy)
        self.runner.submit(self.task_key, job, self._show, self._show_message)

    def _show_message(self, text: str) -> None:
        self.spec = None
        self.message.setText(text)
        self.summary.setText("")
        self.stack.setCurrentIndex(0)

    def _show(self, result: tuple[AnySpec, str]) -> None:
        self.spec, text = result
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
        lang, unit, tz = self.settings.language, self.settings.unit, self.settings.tz
        position, group = self.position.currentData(), self.group.currentData()
        spec = FoldSpec(position, group, _duration(self.bin.text()),
                        _duration(self.period.text()))
        if group == "all":
            entries = self.anchored(self.workspace.visible())
        else:
            entries = self.anchored([self.current()])
        series = [entry.series for entry in entries]
        options = dict(stat=self.stat.currentData(), band=self.band.currentData(),
                       polar=self.polar.isChecked(), clock=12 if self.clock.isChecked() else 24,
                       unit=unit, thresholds=self.settings.thresholds, lang=lang)

        def job() -> tuple[AnySpec, str]:
            results = [fold(item, spec, tz, lang) for item in series]
            lines = [line for result in results for line in describe_fold(result, unit, lang)]
            return profile_spec(results, **options), "\n".join(lines)

        return job


class MeansTab(AnalysisTab):
    """Mittelwerte je Tag, Woche, Monat oder Jahr."""

    task_key = "means"

    def build_controls(self) -> None:
        self.by = self.add_control("by", QComboBox())
        self.controls.addStretch(1)

    def translate_controls(self, lang: str) -> None:
        _combo([(item, f"by_{item}") for item in FREQUENCIES], lang, self.by)
        if self.by.findData("month") >= 0 and self.by.currentData() == "day":
            self.by.setCurrentIndex(self.by.findData("month"))

    def prepare(self) -> Job:
        lang, unit, tz = self.settings.language, self.settings.unit, self.settings.tz
        series = [entry.series for entry in self.anchored(self.workspace.visible())]
        freq, thresholds = self.by.currentData(), self.settings.thresholds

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
        lang, unit, tz = self.settings.language, self.settings.unit, self.settings.tz
        series = self.anchored([self.current()])[0].series
        return lambda: (heatmap_spec(series, unit, tz, lang), "")


class SpectrumTab(AnalysisTab):
    """Periodogramm aller sichtbaren Reihen."""

    task_key = "spectrum"

    def build_controls(self) -> None:
        self.max_period = self.add_control("period", QLineEdit())
        self.max_period.setPlaceholderText(tr("auto", "de"))
        self.max_period.setMaximumWidth(90)
        self.controls.addStretch(1)

    def prepare(self) -> Job:
        lang, unit = self.settings.language, self.settings.unit
        entries = self.workspace.visible()[:MAX_SERIES]
        if not entries:
            raise RadonlabError(tr("needs_series", lang))
        series = [entry.series for entry in entries]
        longest = _duration(self.max_period.text())

        def job() -> tuple[AnySpec, str]:
            spectra = [amplitude_spectrum(item, longest) for item in series]
            lines = []
            for spectrum in spectra:
                peaks = ", ".join(
                    f"{format_hours(peak.period_h)}: {convert(peak.amplitude, BQ_M3, unit):.1f}"
                    for peak in spectrum.peaks
                )
                lines.append(f"{spectrum.name}: {peaks or '–'} {unit if peaks else ''}")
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
        lang, unit, tz = self.settings.language, self.settings.unit, self.settings.tz
        series = self.anchored([self.current()])[0].series
        period = _duration(self.period.text()) or 24.0

        def job() -> tuple[AnySpec, str]:
            result = decompose(series, period, tz)
            return decomposition_spec(result, unit, lang), ""

        return job

