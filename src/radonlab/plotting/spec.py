"""Plotbeschreibung unabhängig von der Darstellung.

Eine Auswertung beschreibt nur, *was* zu sehen ist. Wie es gezeichnet wird, entscheidet die
Ausgabe: :mod:`radonlab.plotting.mpl` für Dateien und später pyqtgraph für die Oberfläche.

Es gibt drei Arten:

* :class:`PlotSpec`: ein Diagramm, kartesisch oder polar
* :class:`PanelSpec`: mehrere Diagramme als Raster, etwa für viele Gruppen oder die Zerlegung
* :class:`HeatmapSpec`: eine Farbmatrix, etwa Datum gegen Uhrzeit
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Literal

import numpy as np
import pandas as pd

from radonlab.analysis.correlate import Correlation
from radonlab.analysis.decompose import Decomposition
from radonlab.analysis.fold import FoldResult
from radonlab.analysis.periods import MIN_COVERAGE, PeriodMeans
from radonlab.analysis.spectrum import REFERENCE_PERIODS_H, Spectrum
from radonlab.core.durations import format_hours
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import judge_p, tr
from radonlab.core.quantities import RADON, axis_label, quantity
from radonlab.core.series import DEFAULT_TZ, Flag, Series, epoch_seconds
from radonlab.core.units import BQ_M3, convert
from radonlab.physics.decay import DecayResult
from radonlab.plotting.gaps import AxisGaps

#: Feste Farbzuordnung. Reihenfolge ist auf Farbfehlsichtigkeit geprüft, daher nie zyklisch.
SERIES_COLORS = (
    "#2a78d6", "#eb6834", "#1baf7a", "#eda100",
    "#e87ba4", "#008300", "#6250d6", "#e34948",
)
#: Dieselben acht Farbtöne, abgestimmt auf dunklen Hintergrund.
SERIES_COLORS_DARK = (
    "#3987e5", "#d95926", "#199e70", "#c98500",
    "#d55181", "#008300", "#9085e9", "#e66767",
)
MAX_SERIES = len(SERIES_COLORS)
#: Neutrales Grau für Punkte mit geringer Abdeckung, in hellem und dunklem Schema lesbar.
LOW_COVERAGE_COLOR = "#9a9893"
#: Ab so vielen Zeiträumen werden Mittelwerte als Linie statt als Balken gezeichnet.
MAX_BARS = 60


@dataclass
class Line:
    """Eine Kurve. ``x`` ist je nach :attr:`PlotSpec.x_kind` UTC-Zeit oder eine Zahl.

    Attributes:
        band: Optional untere und obere Grenze einer Fläche um die Kurve.
        dashed: Gestrichelt, etwa für die zweite Tageshälfte im 12-h-Polarplot.
        dotted: Gepunktet.
        markers: Punkte an den Werten zeigen.
        color: Eigene Farbe statt der Farbe des Platzes ``slot``.
        width: Eigene Linienstärke in Punkt.
        errors, x_errors: Fehlerbalken (eine Standardabweichung) in y bzw. x.
    """

    x: np.ndarray
    y: np.ndarray
    label: str
    slot: int = 0
    emphasis: Literal["normal", "raw", "smooth"] = "normal"
    band: tuple[np.ndarray, np.ndarray] | None = None
    dashed: bool = False
    dotted: bool = False
    markers: bool = False
    color: str | None = None
    width: float | None = None
    errors: np.ndarray | None = None
    x_errors: np.ndarray | None = None


@dataclass
class Bars:
    """Balken; bei Zeitachsen ist ``width`` in Tagen angegeben.

    Attributes:
        faded: Balken, die blass gezeichnet werden (z. B. geringe Abdeckung).
    """

    x: np.ndarray
    y: np.ndarray
    width: np.ndarray
    label: str
    slot: int = 0
    faded: np.ndarray | None = None
    faded_label: str = ""
    color: str | None = None


@dataclass
class Band:
    """Hervorgehobener Bereich entlang der x-Achse."""

    x0: object
    x1: object
    label: str
    slot: int | None = None


@dataclass
class ReferenceLine:
    """Waagerechte Bezugslinie, etwa ein Referenzwert."""

    y: float
    label: str


@dataclass
class VerticalLine:
    """Senkrechte Markierung mit Beschriftung."""

    x: float
    label: str


@dataclass
class EventMark:
    """Tagebuch-Eintrag im Plot: Zeitpunkt (``x1`` ``None``) oder Zeitraum."""

    x0: object
    x1: object | None
    label: str


@dataclass
class Note:
    """Angeheftete Notiz an Position ``(x, y)``."""

    x: object
    y: float
    text: str


@dataclass
class PlotSpec:
    """Vollständige Beschreibung eines Diagramms.

    Attributes:
        x_kind: ``time`` (Werte sind UTC-Zeiten) oder ``number``.
        x_scale: ``linear`` oder ``log``.
        x_ticks: Feste Achsenbeschriftung als ``(position, text)``.
        polar: Polardiagramm; ``x`` wird über ``polar_period`` auf den Vollkreis abgebildet,
            ``polar_start`` liegt oben, gezählt wird im Uhrzeigersinn.
        y_from_zero: y-Achse bei null beginnen.
        note: Fußnote, etwa die Erklärung einer Fläche oder ein Testergebnis.
    """

    title: str
    xlabel: str
    ylabel: str
    x_kind: Literal["time", "number"]
    lines: list[Line] = field(default_factory=list)
    bars: list[Bars] = field(default_factory=list)
    bands: list[Band] = field(default_factory=list)
    references: list[ReferenceLine] = field(default_factory=list)
    vertical_lines: list[VerticalLine] = field(default_factory=list)
    x_scale: Literal["linear", "log"] = "linear"
    y_scale: Literal["linear", "log"] = "linear"
    x_ticks: list[tuple[float, str]] | None = None
    x_limits: tuple[float, float] | None = None
    polar: bool = False
    polar_period: float = 24.0
    polar_start: float = 0.0
    y_from_zero: bool = True
    note: str = ""
    tz: str = DEFAULT_TZ
    legend: bool = False
    events: list[EventMark] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    gaps: list[tuple[float, float]] = field(default_factory=list)
    #: Sprache der Datumsbeschriftung (Monatsnamen).
    lang: str = "de"


@dataclass
class PanelSpec:
    """Mehrere Diagramme im Raster. Bei ``share_y`` haben alle dieselbe y-Skala."""

    title: str
    panels: list[PlotSpec]
    columns: int = 1
    share_x: bool = True
    share_y: bool = False
    note: str = ""
    heights: tuple[float, ...] | None = None


@dataclass
class HeatmapSpec:
    """Farbmatrix: Zeilen sind Kalendertage, Spalten Stunden des Tages.

    Attributes:
        values: Matrix Tage × Spalten, fehlende Werte NaN.
        days: Beginn jedes Tages als UTC-Zeit (für die Datumsachse).
        column_edges: Spaltengrenzen in Stunden.
    """

    title: str
    values: np.ndarray
    days: np.ndarray
    column_edges: np.ndarray
    xlabel: str
    colorbar_label: str
    tz: str = DEFAULT_TZ
    lang: str = "de"


@dataclass
class MatrixSpec:
    """Quadratische Matrix von Korrelationen mit Beschriftung je Zelle."""

    title: str
    names: list[str]
    values: np.ndarray
    p_values: np.ndarray
    colorbar_label: str = "r"


AnySpec = PlotSpec | PanelSpec | HeatmapSpec | MatrixSpec


def _plot_values(series: Series, unit: str) -> np.ndarray:
    """Werte zum Zeichnen: Ausgeschlossenes wird zur Lücke, Sättigung bleibt sichtbar."""
    hidden = (series.flags & (Flag.EXCLUDED | Flag.INVALID)) != 0
    return np.where(hidden, np.nan, series.values_in(unit))


def _window_sum(values: np.ndarray, half: int) -> np.ndarray:
    """Summe von ``values[i - half]`` bis ``values[i + half]``; außerhalb zählt null."""
    cumulative = np.concatenate(([0.0], np.cumsum(values)))
    index = np.arange(values.size)
    low = np.clip(index - half, 0, values.size)
    high = np.clip(index + half + 1, 0, values.size)
    return cumulative[high] - cumulative[low]


def _shifted(values: np.ndarray, offset: int) -> np.ndarray:
    """``values[i + offset]``; außerhalb der Reihe null."""
    result = np.zeros_like(values)
    if offset >= 0:
        result[: values.size - offset] = values[offset:]
    else:
        result[-offset:] = values[: values.size + offset]
    return result


def _rolling_mean(values: np.ndarray, step_h: float, hours: float) -> np.ndarray:
    """Zentriertes gleitendes Mittel über ``hours`` Stunden; fehlende Werte zählen nicht.

    Bei einer ungeraden Anzahl :math:`w` von Werten im Fenster ist das Mittel symmetrisch zum
    Wert in der Mitte. Bei gerader Anzahl reicht das Fenster :math:`w/2` Werte nach beiden Seiten,
    die beiden Randwerte zählen halb (zentriertes 2×w-Mittel). Sonst läge das Mittel einen halben
    Messabstand neben dem Zeitpunkt. Gerechnet wird nur, wo mindestens :math:`w/2` Werte da sind.
    """
    values = np.asarray(values, dtype=float)
    width = max(1, round(hours / step_h))
    finite = np.isfinite(values)
    data = np.where(finite, values, 0.0)
    weight = finite.astype(float)
    half = width // 2
    total, count = _window_sum(data, half), _window_sum(weight, half)
    if width % 2 == 0:
        total = total - 0.5 * (_shifted(data, -half) + _shifted(data, half))
        norm = count - 0.5 * (_shifted(weight, -half) + _shifted(weight, half))
    else:
        norm = count
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = total / norm
    return np.where((count >= max(1, width // 2)) & (norm > 0), mean, np.nan)


def _utc_naive(index: pd.DatetimeIndex) -> np.ndarray:
    """Zeitpunkte als UTC ohne Zeitzonenangabe, so wie die Zeichenebene sie erwartet."""
    return index.tz_convert("UTC").tz_localize(None).to_numpy()


def _references(thresholds: tuple[float, ...], unit: str) -> list[ReferenceLine]:
    lines = []
    for limit in thresholds:
        value = convert(limit, BQ_M3, unit)
        lines.append(ReferenceLine(value, f"{value:g} {unit}"))
    return lines


def _check_count(count: int) -> None:
    if count > MAX_SERIES:
        raise RadonlabError(
            f"Ein Plot zeigt höchstens {MAX_SERIES} Reihen unterscheidbar an;"
            " teile sie auf mehrere Plots auf."
        )


def timeseries_spec(
    series_list: list[Series],
    unit: str = BQ_M3,
    tz: str = DEFAULT_TZ,
    xaxis: Literal["auto", "time", "hours", "days"] = "auto",
    thresholds: tuple[float, ...] = (),
    smooth_h: float | None = None,
    lang: str = "de",
    events=(),
    annotations=(),
    gaps=(),
) -> PlotSpec:
    """Beschreibt den Zeitverlauf einer oder mehrerer Messreihen.

    Args:
        series_list: Messreihen, höchstens :data:`MAX_SERIES`.
        unit: Anzeigeeinheit.
        tz: Anzeige-Zeitzone.
        xaxis: ``time`` für Datum/Uhrzeit, ``hours`` oder ``days`` für die relative Messdauer.
            ``auto`` nimmt Datum/Uhrzeit, wenn alle Reihen einen Zeitanker haben, sonst Stunden
            oder bei mehr als 30 Tagen Tage.
        thresholds: Bezugslinien in Bq/m³.
        smooth_h: Fenster eines zusätzlichen gleitenden Mittels in Stunden.
        lang: Sprache der Beschriftung.
        events: Tagebuch-Einträge (:class:`radonlab.io.session.Event`), nur auf der Datumsachse.
        annotations: Angeheftete Notizen (:class:`radonlab.io.session.Annotation`).
        gaps: Ausgesparte Zeiträume als ``(beginn, ende)`` mit Zeitzone.

    Raises:
        RadonlabError: Zu viele Reihen, oder Datum/Uhrzeit ohne Zeitanker.
    """
    _check_count(len(series_list))
    anchored = all(series.anchor is not None for series in series_list)
    if xaxis == "time" and not anchored:
        raise RadonlabError("Eine Datumsachse braucht bei jeder Reihe einen Start oder ein Ende.")
    if xaxis == "auto":
        longest = max(series.duration_h for series in series_list)
        xaxis = "time" if anchored else ("days" if longest > 30 * 24 else "hours")

    is_time = xaxis == "time"
    single = len(series_list) == 1
    if is_time:
        xlabel = tr("axis_time", lang)
    else:
        xlabel = tr("axis_elapsed_d" if xaxis == "days" else "axis_elapsed_h", lang)
    spec = PlotSpec(
        title=series_list[0].name if single else tr("title", lang),
        xlabel=xlabel,
        ylabel=axis_label(series_list[0].quantity, unit, lang),
        x_kind="time" if is_time else "number",
        tz=tz,
        lang=lang,
    )
    # Ausgesparte Zeiträume fehlen schon vor dem Glätten, wie in der Oberfläche. Sonst flössen
    # Werte aus dem ausgesparten Zeitraum in die geglättete Kurve daneben ein.
    hidden_axis = AxisGaps([(start.timestamp(), end.timestamp()) for start, end in gaps]) \
        if is_time else AxisGaps()

    for slot, series in enumerate(series_list):
        if is_time:
            x = _utc_naive(series.times)
        else:
            x = series.elapsed_h / (24.0 if xaxis == "days" else 1.0)
        y = _plot_values(series, unit)
        if hidden_axis:
            y = np.where(hidden_axis.hidden(epoch_seconds(series.times)), np.nan, y)
        if smooth_h:
            spec.lines.append(Line(x, y, series.name, slot, "raw"))
            smoothed = _rolling_mean(y, series.step_h, smooth_h)
            label = f"{series.name}: {tr('mean_of', lang)} {smooth_h:g} h"
            spec.lines.append(Line(x, smoothed, label, slot, "smooth"))
        else:
            spec.lines.append(Line(x, y, series.name, slot))

        saturated = (series.flags & Flag.SATURATED) != 0
        if saturated.any():
            # Die Fläche deckt die Messintervalle ab, nicht nur die Zeitstempel; sonst wäre ein
            # einzelner gesättigter Wert unsichtbar.
            if is_time:
                step = np.timedelta64(int(round(series.step_s * 1e6)), "us")
            else:
                step = series.step_h / (24.0 if xaxis == "days" else 1.0)
            begin = x - step if series.stamp_at == "interval_end" else x
            edges = np.flatnonzero(np.diff(np.concatenate(([0], saturated.astype(int), [0]))))
            for first, stop in zip(edges[::2], edges[1::2], strict=True):
                spec.bands.append(Band(begin[first], begin[stop - 1] + step,
                                       tr("saturation", lang)))

    spec.references = _references(thresholds, unit)
    if is_time:
        def utc(stamp):
            return None if stamp is None else np.datetime64(
                stamp.tz_convert("UTC").tz_localize(None).to_datetime64())

        spec.events = [EventMark(utc(event.start), utc(event.end), event.label())
                       for event in events]
        spec.notes = [Note(utc(item.time), float(convert(item.value, BQ_M3, unit)), item.text)
                      for item in annotations]
        spec.gaps = [(start.timestamp(), end.timestamp()) for start, end in gaps]
    return spec


def _band_of(curve, band: str, unit: str) -> tuple[np.ndarray, np.ndarray] | None:
    if band == "iqr":
        low, high = curve.p25, curve.p75
    elif band == "std":
        low, high = curve.mean - curve.std, curve.mean + curve.std
    elif band == "ci":
        low, high = curve.ci_low, curve.ci_high
    else:
        return None
    return convert(low, BQ_M3, unit), convert(high, BQ_M3, unit)


def _p_text(p: float | None, lang: str) -> str:
    return "" if p is None else f"p = {p:.3f} ({judge_p(p, lang)})"


def profile_spec(
    results: list[FoldResult],
    stat: Literal["mean", "median"] = "mean",
    band: Literal["auto", "iqr", "std", "ci", "none"] = "auto",
    polar: bool = False,
    clock: Literal[12, 24] = 24,
    unit: str = BQ_M3,
    thresholds: tuple[float, ...] = (),
    y_from_zero: bool | None = None,
    facet: bool = False,
    lang: str = "de",
) -> PlotSpec | PanelSpec:
    """Beschreibt gefaltete Verläufe (Tages-, Wochen-, Zyklusverlauf).

    Alle Ergebnisse müssen dieselbe Position haben. Sind es mehr Kurven als
    :data:`MAX_SERIES` oder ist ``facet`` gesetzt, entsteht je Kurve ein eigenes Feld
    (Kleinvielfache) mit gemeinsamer y-Skala.

    Args:
        results: Ergebnisse von :func:`~radonlab.analysis.fold.fold`.
        stat: Gezeigte Lage: Mittelwert oder Median.
        band: Fläche um die Kurve: mittlere 50 % der Werte (``iqr``), ± Standardabweichung,
            95-%-Vertrauensbereich (``ci``) oder keine. ``auto`` zeigt bei bis zu zwei Kurven
            die mittleren 50 %.
        polar: Als Polardiagramm zeichnen.
        clock: 12 legt im Polardiagramm die beiden Tageshälften übereinander (nur Tagesverlauf).
        unit: Anzeigeeinheit.
        thresholds: Bezugslinien in Bq/m³.
        y_from_zero: y-Achse ab null; Standard: nur im Polardiagramm.
        facet: Immer ein Feld je Kurve.
        lang: Sprache.

    Raises:
        RadonlabError: Unterschiedliche Positionen oder 12-h-Uhr außerhalb eines Tagesverlaufs.
    """
    positions = {(result.spec.position, result.spec.period_h) for result in results}
    if len(positions) != 1:
        raise RadonlabError("Alle Verläufe eines Plots brauchen dieselbe Position.")
    first = results[0]
    axis = first.axis
    if clock == 12 and (not polar or first.spec.position != "hour_of_day"):
        raise RadonlabError("Die 12-h-Uhr gibt es nur im polaren Tagesverlauf.")

    pairs = [(result, curve) for result in results for curve in result.curves]
    lines_per_curve = 2 if clock == 12 else 1
    if band == "auto":
        band = "iqr" if len(pairs) * lines_per_curve <= 2 else "none"
    from_zero = polar if y_from_zero is None else y_from_zero

    title = axis.title
    if first.spec.group != "all":
        title += f" {tr('per_group', lang, group=tr('group_' + first.spec.group, lang))}"
    if len(results) == 1:
        title = f"{first.name}: {title}"

    def make_spec() -> PlotSpec:
        spec = PlotSpec(
            title=title,
            xlabel=axis.label,
            ylabel=axis_label(first.quantity, unit, lang),
            x_kind="number",
            x_ticks=list(axis.ticks),
            x_limits=(float(axis.edges[0]), float(axis.edges[-1])),
            polar=polar,
            polar_period=12.0 if clock == 12 else axis.period,
            polar_start=float(axis.edges[0]),
            y_from_zero=from_zero,
            references=_references(thresholds, unit),
        )
        if clock == 12:
            spec.x_ticks = [(float(hour), f"{hour}/{hour + 12}") for hour in range(0, 12, 3)]
            spec.x_limits = (0.0, 12.0)
        return spec

    def add_curve(spec: PlotSpec, curve, slot: int, label: str, extra: str = "") -> None:
        y = convert(getattr(curve, stat), BQ_M3, unit)
        limits = _band_of(curve, band, unit)
        x = axis.centers
        if clock != 12:
            spec.lines.append(Line(x, y, label + extra, slot, band=limits))
            return
        for half, dashed in ((x < 12, False), (x >= 12, True)):
            part = None if limits is None else (limits[0][half], limits[1][half])
            suffix = tr("pm" if dashed else "am", lang)
            spec.lines.append(
                Line(x[half] - (12 if dashed else 0), y[half], f"{label}, {suffix}{extra}",
                     slot, band=part, dashed=dashed)
            )

    notes = []
    if band != "none":
        notes.append(tr(f"band_{band}", lang))
    tested = [curve.p_value for _, curve in pairs if curve.p_value is not None]
    if tested:
        notes.append(tr("test_note", lang, n=first.permutations))

    if facet or len(pairs) > MAX_SERIES:
        panels = []
        for result, curve in pairs:
            panel = make_spec()
            prefix = f"{result.name}: " if len(results) > 1 else ""
            panel.title = f"{prefix}{curve.label}"
            if curve.p_value is not None:
                panel.title += f"  ·  {_p_text(curve.p_value, lang)}"
            add_curve(panel, curve, 0, curve.label)
            panels.append(panel)
        columns = min(4, int(np.ceil(np.sqrt(len(panels)))))
        return PanelSpec(
            title=title, panels=panels, columns=columns, share_y=True, note="  ·  ".join(notes)
        )

    spec = make_spec()
    for slot, (result, curve) in enumerate(pairs):
        label = curve.label if len(results) == 1 else result.name
        if len(results) > 1 and first.spec.group != "all":
            label = f"{result.name}: {curve.label}"
        extra = ""
        if curve.p_value is not None and len(pairs) > 1:
            extra = f" (p = {curve.p_value:.3f})"
        add_curve(spec, curve, slot, label, extra)
    if len(pairs) == 1 and pairs[0][1].p_value is not None:
        curve = pairs[0][1]
        span = f"{convert(curve.span, BQ_M3, unit):.1f} {unit}"
        notes.insert(0, f"{tr('span', lang)} {span}, {_p_text(curve.p_value, lang)}")
    spec.note = "  ·  ".join(notes)
    return spec


def means_spec(
    tables: list[PeriodMeans],
    unit: str = BQ_M3,
    thresholds: tuple[float, ...] = (),
    lang: str = "de",
    tz: str = DEFAULT_TZ,
) -> PlotSpec:
    """Beschreibt Mittelwerte je Zeitraum.

    Eine Reihe mit bis zu :data:`MAX_BARS` Zeiträumen wird als Balken gezeichnet, sonst als
    Linie mit Punkten. Zeiträume mit weniger als 50 % Abdeckung erscheinen blass.
    """
    _check_count(len(tables))
    freq = tables[0].freq
    title = tr(f"title_means_{freq}", lang)
    if len(tables) == 1:
        title = f"{tables[0].name}: {title}"
    spec = PlotSpec(
        title=title,
        xlabel=tr("axis_date", lang),
        ylabel=axis_label(tables[0].quantity, unit, lang),
        x_kind="time",
        references=_references(thresholds, unit),
        tz=tz,
        lang=lang,
    )
    as_bars = len(tables) == 1 and len(tables[0].labels) <= MAX_BARS
    for slot, table in enumerate(tables):
        start, end = _utc_naive(table.start), _utc_naive(table.end)
        middle = start + (end - start) / 2
        y = convert(table.mean, BQ_M3, unit)
        low = table.coverage < MIN_COVERAGE
        if as_bars:
            width = (end - start) / np.timedelta64(1, "D") * 0.86
            spec.bars.append(
                Bars(middle, y, width, table.name, slot, faded=low,
                     faded_label=tr("low_coverage", lang))
            )
        else:
            spec.lines.append(Line(middle, y, table.name, slot, markers=True))
            if low.any():
                label = tr("low_coverage", lang) if not any(
                    line.label == tr("low_coverage", lang) for line in spec.lines) else ""
                spec.lines.append(Line(middle, np.where(low, y, np.nan), label, slot,
                                       markers=True, color=LOW_COVERAGE_COLOR, width=0.0))
    return spec


def heatmap_spec(
    series: Series, unit: str = BQ_M3, tz: str = DEFAULT_TZ, lang: str = "de"
) -> HeatmapSpec:
    """Beschreibt eine Kalender-Heatmap: Zeilen sind Tage, Spalten Stunden (Ortszeit)."""
    mids = series.local_mid_times(tz)
    if mids is None:
        raise RadonlabError(f"{series.name}: Die Heatmap braucht einen Start oder ein Ende.")
    local = mids.tz_localize(None)
    valid = series.valid_mask()
    if not valid.any():
        raise RadonlabError(f"{series.name}: Keine gültigen Messwerte.")
    frame = pd.DataFrame(
        {
            "day": local.normalize()[valid],
            "hour": np.asarray(local.hour)[valid],
            "value": series.values_in(unit)[valid],
        }
    )
    matrix = frame.pivot_table(index="day", columns="hour", values="value", aggfunc="mean")
    days = pd.date_range(matrix.index.min(), matrix.index.max(), freq="D")
    matrix = matrix.reindex(index=days, columns=range(24))
    day_edges = days.append(pd.DatetimeIndex([days[-1] + pd.Timedelta(days=1)]))
    utc_edges = day_edges.tz_localize(tz, ambiguous=True, nonexistent="shift_forward")
    return HeatmapSpec(
        title=f"{series.name}: {tr('title_heatmap', lang)}",
        values=matrix.to_numpy(),
        days=_utc_naive(utc_edges),
        column_edges=np.arange(25, dtype=float),
        xlabel=tr("axis_hour_of_day", lang),
        colorbar_label=axis_label(series.quantity, unit, lang),
        tz=tz,
        lang=lang,
    )


_PERIOD_TICKS_H = (1, 2, 3, 6, 12, 24, 48, 84, 168, 336, 720, 2160, 4320, 8760)


def spectrum_spec(spectra: list[Spectrum], unit: str = BQ_M3, lang: str = "de") -> PlotSpec:
    """Beschreibt Periodogramme: Amplitude über der Periode, logarithmische x-Achse."""
    _check_count(len(spectra))
    title = tr("title_spectrum", lang)
    if len(spectra) == 1:
        title = f"{spectra[0].name}: {title}"
    low = min(float(spectrum.period_h[0]) for spectrum in spectra)
    high = max(float(spectrum.period_h[-1]) for spectrum in spectra)
    spec = PlotSpec(
        title=title,
        xlabel=f"{tr('axis_period', lang)}",
        ylabel=f"{tr('axis_amplitude', lang)} [{unit}]",
        x_kind="number",
        x_scale="log",
        x_ticks=[(float(t), format_hours(t)) for t in _PERIOD_TICKS_H if low <= t <= high],
        x_limits=(low, high),
        vertical_lines=[
            VerticalLine(period, format_hours(period))
            for period in REFERENCE_PERIODS_H
            if low <= period <= high
        ],
    )
    for slot, spectrum in enumerate(spectra):
        spec.lines.append(
            Line(spectrum.period_h, convert(spectrum.amplitude, BQ_M3, unit), spectrum.name, slot)
        )
        if spectrum.threshold is not None:
            label = tr("noise_limit", lang, level=spectrum.confidence)
            if len(spectra) > 1:
                label = f"{spectrum.name}: {label}"
            spec.lines.append(Line(spectrum.period_h, convert(spectrum.threshold, BQ_M3, unit),
                                   label, slot, dashed=True, width=0.8))
    return spec


def decomposition_spec(result: Decomposition, unit: str = BQ_M3, lang: str = "de") -> PanelSpec:
    """Beschreibt eine Zerlegung als vier Felder untereinander mit gemeinsamer Zeitachse."""
    x = _utc_naive(result.times)
    parts = (
        ("panel_data", result.data),
        ("panel_trend", result.trend),
        ("panel_seasonal", result.seasonal),
        ("panel_remainder", result.remainder),
    )
    panels = []
    for key, values in parts:
        panels.append(
            PlotSpec(
                title=tr(key, lang),
                xlabel=tr("axis_time", lang) if key == "panel_remainder" else "",
                ylabel=unit,
                x_kind="time",
                lines=[Line(x, convert(values, BQ_M3, unit), tr(key, lang), 0)],
                y_from_zero=key in ("panel_data", "panel_trend"),
                lang=lang,
            )
        )
    shares = result.variance_shares()
    return PanelSpec(
        title=f"{result.name}: {tr('title_decompose', lang, period=format_hours(result.period_h))}",
        panels=panels,
        note=tr("share_line", lang, trend=shares["trend"], seasonal=shares["seasonal"],
                rest=shares["rest"]),
    )


def decay_spec(series: Series, result: DecayResult, unit: str = BQ_M3, lang: str = "de",
               log: bool = True) -> PanelSpec:
    """Beschreibt einen Abklingversuch: Messwerte mit Fit und darunter die Abweichungen.

    Mit ``log`` ist die y-Achse logarithmisch. Ein reiner Zerfall wird dann zur Geraden, und
    Abweichungen wie ein Offset oder eine zweite Komponente fallen sofort auf.
    """
    t = result.t
    values = series.values_in(unit)
    used = result.used
    hidden = (series.flags & (Flag.EXCLUDED | Flag.INVALID)) != 0
    other = np.where(~used & ~hidden, values, np.nan)
    inside = np.where(used, values, np.nan)
    fit_range = t >= result.start_h
    curve = np.where(fit_range, convert(result.model, BQ_M3, unit), np.nan)
    main = PlotSpec(
        title=series.name,
        xlabel="",
        ylabel=axis_label(series.quantity, unit, lang),
        x_kind="number",
        y_scale="log" if log else "linear",
        y_from_zero=not log,
        lines=[
            Line(t, other, tr("data_other", lang), 0, markers=True, width=0.0,
                 color=LOW_COVERAGE_COLOR),
            Line(t, inside, tr("data_used", lang), 0, markers=True, width=0.0),
            Line(t, curve, tr("fit_curve", lang), 1, width=1.6),
        ],
        bands=[Band(result.start_h, result.end_h, tr("fit_window", lang), slot=0)],
        legend=True,
        references=[ReferenceLine(float(convert(result.offset, BQ_M3, unit)),
                                  tr("offset_line", lang))] if result.offset > 0 else [],
    )
    saturated = (series.flags & Flag.SATURATED) != 0
    if saturated.any():
        main.bands.append(Band(float(t[saturated][0]), float(t[saturated][-1]),
                               tr("saturation", lang)))
    residual_x = t[used]
    residual = PlotSpec(
        title=tr("residuals", lang),
        xlabel=tr("axis_elapsed_h", lang),
        ylabel="σ",
        x_kind="number",
        lines=[Line(residual_x, result.residuals, tr("residuals", lang), 0, markers=True,
                    width=0.0)],
        references=[ReferenceLine(0.0, "0"), ReferenceLine(2.0, "+2"), ReferenceLine(-2.0, "−2")],
        y_from_zero=False,
    )
    if result.window_unstable:
        half_life = (f"T½ = {result.half_life_h:.1f} ± {result.half_life_sigma:.1f} h "
                     f"({tr('window_unstable', lang)})")
    else:
        half_life = f"T½ = {result.half_life_h:.1f} ± {result.half_life_total_sigma:.1f} h"
    return PanelSpec(
        title=f"{series.name}: {tr('title_decay', lang)}  ·  {half_life}",
        panels=[main, residual],
        heights=(3, 1),
    )


def stacked_timeseries_spec(series_list: list[Series], unit: str = BQ_M3, tz: str = DEFAULT_TZ,
                            xaxis: str = "auto", thresholds: tuple[float, ...] = (),
                            smooth_h: float | None = None, lang: str = "de", events=(),
                            annotations=(), gaps=()) -> PlotSpec | PanelSpec:
    """Zeitverlauf mehrerer Größen: je Größe ein Feld, alle mit derselben Zeitachse.

    Radon steht oben. Zwei y-Achsen in einem Feld gibt es bewusst nicht: Deren freie Skalierung
    kann jeden beliebigen Zusammenhang vortäuschen. Bei nur einer Größe entsteht ein einfaches
    Diagramm wie bei :func:`timeseries_spec`.
    """
    order: list[str] = []
    for series in series_list:
        if series.quantity not in order:
            order.append(series.quantity)
    order.sort(key=lambda key: key != RADON)
    if len(order) == 1:
        own = series_list[0].display_unit(unit)
        return timeseries_spec(series_list, own, tz, xaxis, thresholds if order[0] == RADON
                               else (), smooth_h, lang, events, annotations, gaps)
    panels = []
    for index, key in enumerate(order):
        group = [series for series in series_list if series.quantity == key]
        panel = timeseries_spec(group, group[0].display_unit(unit), tz, xaxis,
                                thresholds if key == RADON else (), smooth_h, lang, events,
                                annotations if key == RADON else (), gaps)
        panel.title = quantity(key).label(lang)
        panel.y_from_zero = key == RADON
        panel.legend = len(group) > 1
        if index < len(order) - 1:
            panel.xlabel = ""
        panels.append(panel)
    return PanelSpec(title=tr("title", lang), panels=panels, share_x=True)


def correlation_in_units(result: Correlation, a: Series, b: Series,
                         radon_unit: str) -> Correlation:
    """Rechnet Werte und Ausgleichsgerade einer Korrelation in die Anzeigeeinheiten um.

    :func:`~radonlab.analysis.correlate.correlate` rechnet mit den Rohwerten, bei Radon also in
    Bq/m³. Für die Anzeige in pCi/L werden ``x``, ``y``, Steigung und Achsenabschnitt
    umgerechnet; die Korrelationen selbst ändern sich dadurch nicht.
    """
    def factor(series: Series) -> float:
        if series.quantity != RADON:
            return 1.0
        return float(convert(1.0, series.unit, series.display_unit(radon_unit)))

    fa, fb = factor(a), factor(b)
    if fa == 1.0 and fb == 1.0:
        return result
    return replace(result, x=np.asarray(result.x) * fa, y=np.asarray(result.y) * fb,
                   slope=result.slope * fb / fa, intercept=result.intercept * fb)


def correlation_spec(result: Correlation, unit_a: str, unit_b: str, quantity_a: str,
                     quantity_b: str, lang: str = "de") -> PanelSpec:
    """Streudiagramm mit Ausgleichsgerade und daneben die Korrelation je Versatz."""
    level = tr(f"level_{result.level}", lang)
    order = np.argsort(result.x)
    scatter = PlotSpec(
        title=f"r = {result.r:+.2f}  ·  ρ = {result.rho:+.2f}  ·  p = {result.p:.2g}",
        xlabel=f"{result.a}: {axis_label(quantity_a, unit_a, lang)}",
        ylabel=f"{result.b}: {axis_label(quantity_b, unit_b, lang)}",
        x_kind="number", y_from_zero=False,
        lines=[Line(result.x, result.y, result.b, 0, markers=True, width=0.0),
               Line(result.x[order], result.slope * result.x[order] + result.intercept,
                    tr("fit_curve", lang), 1, width=1.6)],
    )
    days = result.lag_step_h >= 24
    lags = result.lags_h / (24.0 if days else 1.0)
    best = result.best_lag_h / (24.0 if days else 1.0)
    lag = PlotSpec(
        title=tr("lag_title", lang),
        xlabel=tr("lag_axis_d" if days else "lag_axis_h", lang),
        ylabel="r",
        x_kind="number", y_from_zero=False,
        lines=[Line(lags, result.r_lags, "r", 0, markers=days)],
        references=[ReferenceLine(0.0, "0")],
        vertical_lines=[VerticalLine(best, f"{best:+g}")],
    )
    return PanelSpec(
        title=f"{tr('title_correlation', lang)}: {result.a} ↔ {result.b} ({level})",
        panels=[scatter, lag], columns=2, share_x=False,
    )


def matrix_spec(names: list[str], values: np.ndarray, p_values: np.ndarray, level: str,
                lang: str = "de") -> MatrixSpec:
    """Korrelationsmatrix; Zellen mit p < 0,05 bekommen ein Sternchen."""
    return MatrixSpec(f"{tr('title_matrix', lang)} ({tr(f'level_{level}', lang)})", names,
                      values, p_values)
