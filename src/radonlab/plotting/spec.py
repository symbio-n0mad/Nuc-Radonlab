"""Plotbeschreibung unabhängig von der Darstellung.

Eine Auswertung beschreibt nur, *was* zu sehen ist. Wie es gezeichnet wird, entscheidet die
Ausgabe: :mod:`radonlab.plotting.mpl` für Dateien und später pyqtgraph für die Oberfläche.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.series import DEFAULT_TZ, Flag, Series
from radonlab.core.units import BQ_M3, convert

#: Feste Farbzuordnung. Reihenfolge ist auf Farbfehlsichtigkeit geprüft, daher nie zyklisch.
SERIES_COLORS = (
    "#2a78d6", "#eb6834", "#1baf7a", "#eda100",
    "#e87ba4", "#008300", "#6250d6", "#e34948",
)
MAX_SERIES = len(SERIES_COLORS)


@dataclass
class Line:
    """Eine Kurve. ``x`` ist je nach :attr:`PlotSpec.x_kind` UTC-Zeit oder eine Zahl."""

    x: np.ndarray
    y: np.ndarray
    label: str
    slot: int = 0
    emphasis: Literal["normal", "raw", "smooth"] = "normal"


@dataclass
class Band:
    """Hervorgehobener Bereich entlang der x-Achse."""

    x0: object
    x1: object
    label: str


@dataclass
class ReferenceLine:
    """Waagerechte Bezugslinie, etwa ein Referenzwert."""

    y: float
    label: str


@dataclass
class PlotSpec:
    """Vollständige Beschreibung eines Plots."""

    title: str
    xlabel: str
    ylabel: str
    x_kind: Literal["time", "number"]
    lines: list[Line] = field(default_factory=list)
    bands: list[Band] = field(default_factory=list)
    references: list[ReferenceLine] = field(default_factory=list)
    tz: str = DEFAULT_TZ


def _plot_values(series: Series, unit: str) -> np.ndarray:
    """Werte zum Zeichnen: Ausgeschlossenes wird zur Lücke, Sättigung bleibt sichtbar."""
    hidden = (series.flags & (Flag.EXCLUDED | Flag.INVALID)) != 0
    return np.where(hidden, np.nan, series.values_in(unit))


def _rolling_mean(values: np.ndarray, step_h: float, hours: float) -> np.ndarray:
    """Zentriertes gleitendes Mittel über ``hours`` Stunden."""
    width = max(1, round(hours / step_h))
    return (
        pd.Series(values)
        .rolling(width, center=True, min_periods=max(1, width // 2))
        .mean()
        .to_numpy()
    )


def timeseries_spec(
    series_list: list[Series],
    unit: str = BQ_M3,
    tz: str = DEFAULT_TZ,
    xaxis: Literal["auto", "time", "hours", "days"] = "auto",
    thresholds: tuple[float, ...] = (),
    smooth_h: float | None = None,
    lang: str = "de",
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

    Raises:
        RadonlabError: Zu viele Reihen, oder Datum/Uhrzeit ohne Zeitanker.
    """
    if len(series_list) > MAX_SERIES:
        raise RadonlabError(
            f"Ein Plot zeigt höchstens {MAX_SERIES} Reihen unterscheidbar an;"
            " teile sie auf mehrere Plots auf."
        )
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
        ylabel=f"{tr('axis_radon', lang)} [{unit}]",
        x_kind="time" if is_time else "number",
        tz=tz,
    )

    for slot, series in enumerate(series_list):
        if is_time:
            x = series.times.tz_localize(None).to_numpy()
        else:
            x = series.elapsed_h / (24.0 if xaxis == "days" else 1.0)
        y = _plot_values(series, unit)
        if smooth_h:
            spec.lines.append(Line(x, y, series.name, slot, "raw"))
            smoothed = _rolling_mean(y, series.step_h, smooth_h)
            label = f"{series.name}: {tr('mean_of', lang)} {smooth_h:g} h"
            spec.lines.append(Line(x, smoothed, label, slot, "smooth"))
        else:
            spec.lines.append(Line(x, y, series.name, slot))

        saturated = (series.flags & Flag.SATURATED) != 0
        if saturated.any():
            edges = np.flatnonzero(np.diff(np.concatenate(([0], saturated.astype(int), [0]))))
            for first, stop in zip(edges[::2], edges[1::2], strict=True):
                spec.bands.append(Band(x[first], x[stop - 1], tr("saturation", lang)))

    for limit in thresholds:
        value = convert(limit, BQ_M3, unit)
        spec.references.append(ReferenceLine(value, f"{value:g} {unit}"))
    return spec
