"""Plot-Beschreibungen für Anstieg, Lüftungen, Was-wäre-wenn und Kalibrierkurve.

Wie :mod:`radonlab.plotting.spec`: Die Funktionen beschreiben nur, was zu sehen ist; gezeichnet
wird von :mod:`radonlab.plotting.mpl`.
"""

from __future__ import annotations

import numpy as np

from radonlab.core.i18n import tr
from radonlab.core.quantities import axis_label
from radonlab.core.series import DEFAULT_TZ, Flag, Series
from radonlab.core.units import BQ_M3, convert
from radonlab.physics.buildup import BuildupResult
from radonlab.physics.calibration import Calibration, slope_for
from radonlab.physics.ventilation import VentilationSummary
from radonlab.physics.whatif import WhatIfResult
from radonlab.plotting.spec import (
    LOW_COVERAGE_COLOR,
    Band,
    Bars,
    Line,
    PanelSpec,
    PlotSpec,
    ReferenceLine,
    timeseries_spec,
)


def buildup_spec(series: Series, result: BuildupResult, unit: str = BQ_M3, lang: str = "de",
                 log: bool = False) -> PanelSpec:
    """Anstieg mit Fit, Endwert und darunter die Abweichungen in σ."""
    t = result.t
    values = series.values_in(unit)
    hidden = (series.flags & (Flag.EXCLUDED | Flag.INVALID)) != 0
    other = np.where(~result.used & ~hidden, values, np.nan)
    inside = np.where(result.used, values, np.nan)
    curve = convert(result.model, BQ_M3, unit)
    final = float(convert(result.c_inf + result.thoron_amplitude, BQ_M3, unit))
    main = PlotSpec(
        title=series.name, xlabel="", ylabel=axis_label(series.quantity, unit, lang),
        x_kind="number", y_scale="log" if log else "linear", y_from_zero=not log,
        lines=[
            Line(t, other, tr("data_other", lang), 0, markers=True, width=0.0,
                 color=LOW_COVERAGE_COLOR),
            Line(t, inside, tr("data_used", lang), 0, markers=True, width=0.0),
            Line(t, curve, tr("fit_curve", lang), 1, width=1.6),
        ],
        bands=[Band(result.start_h, result.end_h, tr("fit_window", lang), slot=0)],
        references=[ReferenceLine(final, tr("c_inf_ref", lang))],
        legend=True,
    )
    saturated = (series.flags & Flag.SATURATED) != 0
    if saturated.any():
        main.bands.append(Band(float(t[saturated][0]), float(t[saturated][-1]),
                               tr("saturation", lang)))
    # Ist die Reihe viel länger als das Fenster (etwa ein Anstieg in einer Raummessung über
    # Monate), zeigt der Plot nur das Fenster mit etwas Rand.
    length = result.end_h - result.start_h
    if length < 0.3 * (float(t[-1]) - float(t[0])):
        main.x_limits = (max(float(t[0]), result.start_h - 0.5 * length),
                         min(float(t[-1]), result.end_h + 0.5 * length))
        outside = (t < main.x_limits[0]) | (t > main.x_limits[1])
        for line in main.lines:  # damit sich auch die y-Achse nach dem Ausschnitt richtet
            line.y = np.where(outside, np.nan, line.y)
    residual = PlotSpec(
        title=tr("residuals", lang), xlabel=tr("axis_elapsed_h", lang), ylabel="σ",
        x_kind="number",
        lines=[Line(t[result.used], result.residuals, tr("residuals", lang), 0, markers=True,
                    width=0.0)],
        references=[ReferenceLine(0.0, "0"), ReferenceLine(2.0, "+2"), ReferenceLine(-2.0, "−2")],
        y_from_zero=False,
    )
    return PanelSpec(
        title=f"{series.name}: {tr('title_buildup', lang)}  ·  τ = {result.tau_h:.1f} h",
        panels=[main, residual], heights=(3, 1),
    )


def ventilation_spec(series: Series, summary: VentilationSummary, unit: str = BQ_M3,
                     tz: str = DEFAULT_TZ, lang: str = "de", events=()) -> PlotSpec | PanelSpec:
    """Verlauf mit markierten Tiefpunkten; mit Uhrzeit zusätzlich die Verteilung über den Tag."""
    main = timeseries_spec([series], unit, tz, lang=lang, events=events)
    main.title = f"{series.name}: {tr('title_ventilation', lang)}"
    indices = np.array([event.trough_index for event in summary.events], dtype=int)
    if indices.size:
        x = main.lines[0].x[indices]
        y = series.values_in(unit)[indices]
        main.lines.append(Line(x, y, tr("vent_marks", lang), 2, markers=True, width=0.0))
        main.legend = True
    if summary.hour_counts is None:
        return main
    hours = PlotSpec(
        title=tr("vent_by_hour", lang), xlabel=tr("axis_hour_of_day", lang),
        ylabel=tr("axis_count", lang), x_kind="number",
        bars=[Bars(np.arange(24) + 0.5, summary.hour_counts.astype(float), np.full(24, 0.8),
                   tr("vent_by_hour", lang), 2)],
        x_limits=(0, 24), x_ticks=[(hour, str(hour)) for hour in range(0, 25, 3)],
    )
    title, main.title = main.title, ""
    return PanelSpec(title=title, panels=[main, hours], share_x=False, heights=(3, 1.4))


def whatif_spec(results: list[tuple[str, WhatIfResult]], unit: str = BQ_M3,
                lang: str = "de") -> PlotSpec:
    """Tagesverläufe mehrerer Szenarien, dazu die Stundenmittel des Geräts für das erste
    Szenario mit Lüftung."""
    spec = PlotSpec(
        title=tr("title_whatif", lang), xlabel=tr("axis_hour_of_day", lang),
        ylabel=axis_label("radon", unit, lang), x_kind="number", legend=True,
        x_limits=(0, 24), x_ticks=[(hour, str(hour)) for hour in range(0, 25, 3)],
    )
    for slot, (label, result) in enumerate(results):
        spec.lines.append(Line(result.hours, convert(result.concentration, BQ_M3, unit), label,
                               slot))
    if results:
        airing = [slot for slot, (_, result) in enumerate(results)
                  if result.scenario.vent_times()]
        slot = airing[0] if airing else 0
        first = results[slot][1]
        spec.lines.append(Line(np.arange(24) + 0.5, convert(first.hourly, BQ_M3, unit),
                               tr("whatif_hourly", lang), slot, markers=True, width=0.0))
        spec.references.append(ReferenceLine(float(convert(first.without, BQ_M3, unit)),
                                             tr("whatif_without", lang)))
    return spec


def calibration_spec(calibration: Calibration, lang: str = "de", volume_l: float | None = None,
                     classified: list[tuple[str, float, float, float]] = ()) -> PlotSpec:
    """Leckrate gegen A/L_eff mit Fehlerbalken, Gerade, Band und Diffusions-Erwartung.

    Args:
        classified: Eingeordnete Versuche als ``(name, x, sigma_x, lambda)``.
    """
    x = np.array([point.x_mm for point in calibration.points])
    y = np.array([point.lambda_leak for point in calibration.points])
    errors = np.array([point.sigma for point in calibration.points])
    highest = max([*x, *(item[1] + item[2] for item in classified), 0.0]) * 1.1 or 1.0
    grid = np.linspace(0, highest, 100)
    line, sigma = calibration.line(grid)
    spec = PlotSpec(
        title=tr("title_calibration", lang), xlabel=tr("axis_a_over_l", lang),
        ylabel=tr("axis_leak_rate", lang), x_kind="number", legend=True,
        lines=[
            Line(grid, line, tr("cal_fit", lang), 1, band=(line - 1.96 * sigma,
                                                           line + 1.96 * sigma)),
            Line(x, y, tr("cal_points", lang), 0, markers=True, width=0.0, errors=errors),
        ],
    )
    if volume_l:
        expected = slope_for(volume_l) * grid + calibration.intercept
        spec.lines.append(Line(grid, expected, tr("cal_theory", lang), 3, dashed=True))
    if classified:
        spec.lines.append(Line(np.array([item[1] for item in classified]),
                               np.array([item[3] for item in classified]),
                               tr("cal_unknown", lang), 2, markers=True, width=0.0,
                               x_errors=np.array([item[2] for item in classified])))
    return spec
