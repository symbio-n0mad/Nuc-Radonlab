"""Textausgabe der Kennzahlen für die Kommandozeile."""

from __future__ import annotations

import math

import pandas as pd

from radonlab.analysis.stats import Summary
from radonlab.core.durations import format_hours
from radonlab.core.i18n import judge_p, tr
from radonlab.core.units import BQ_M3, convert


def format_duration(hours: float) -> str:
    """Schreibt eine Dauer lesbar, z. B. ``247 d 16 h``."""
    days, rest = divmod(round(hours), 24)
    return f"{days} d {rest} h" if days else f"{hours:g} h"


def _number(value: float | None, digits: int = 1) -> str:
    if value is None or not math.isfinite(value):
        return "–"
    return f"{value:.{digits}f}"


def _time(value: pd.Timestamp | None, at_h: float | None, tz: str) -> str:
    if value is not None:
        return value.tz_convert(tz).strftime("%d.%m.%Y %H:%M")
    return "–" if at_h is None else f"t = {at_h:.1f} h"


def summary_rows(summary: Summary, unit: str, tz: str, lang: str) -> list[tuple[str, str]]:
    """Baut die Zeilen ``(Bezeichnung, Text)`` einer Messreihe."""
    digits = 1 if unit == BQ_M3 else 2

    def conc(value: float | None, bound: bool = False) -> str:
        if value is None or not math.isfinite(value):
            return "–"
        return f"{'≥ ' if bound else ''}{convert(value, BQ_M3, unit):.{digits}f} {unit}"

    def slope(value: float | None) -> str:
        return "–" if value is None else f"{convert(value, BQ_M3, unit):+.{digits}f} {unit}/h"

    def pattern(span: float | None, p: float | None) -> str:
        if span is None:
            return "–"
        if p is None:
            return conc(span)
        return f"{conc(span)} (p = {p:.3f}, {judge_p(p, lang)})"

    if summary.annual_mean is not None:
        annual = conc(summary.annual_mean)
    else:
        annual = f"– ({tr('annual_missing', lang, months=summary.annual_months)})"
    radon_unit = unit
    radon = summary.quantity == "radon"
    if not radon:
        unit = summary.unit  # andere Größen behalten ihre Einheit
    exposure = convert(summary.exposure_bq_h_m3, BQ_M3, unit)
    radon_digits = 1 if radon_unit == BQ_M3 else 2
    bound = set(summary.lower_bounds)
    at_least = "≥ " if "exposure" in bound else ""
    rows = [
        (tr("start", lang), _time(summary.start, None, tz)),
        (tr("end", lang), _time(summary.end, None, tz)),
        (tr("duration", lang), format_duration(summary.duration_h)),
        (tr("step", lang), format_hours(summary.step_h)),
        (tr("n_total", lang), str(summary.n_total)),
        (tr("n_valid", lang), str(summary.n_valid)),
        (tr("coverage", lang), f"{summary.coverage:.1%}"),
        (tr("n_gaps", lang), str(summary.n_gaps)),
        (tr("n_saturated", lang), str(summary.n_saturated)),
        (tr("n_excluded", lang), str(summary.n_excluded)),
        (tr("mean", lang), conc(summary.mean, summary.mean_is_lower_bound)),
        (tr("median", lang), conc(summary.median, "median" in bound)),
        (tr("std", lang), conc(summary.std)),
        (tr("geo_mean", lang), conc(summary.geo_mean, "geo_mean" in bound)),
        (tr("geo_std", lang), _number(summary.geo_std, 2)),
        (tr("p5", lang), conc(summary.p5, "p5" in bound)),
        (tr("p25", lang), conc(summary.p25, "p25" in bound)),
        (tr("p75", lang), conc(summary.p75, "p75" in bound)),
        (tr("p95", lang), conc(summary.p95, "p95" in bound)),
        (tr("iqr", lang), conc(summary.iqr, "iqr" in bound)),
        (tr("min", lang), conc(summary.min)),
        (tr("min_at", lang), _time(summary.min_at, summary.min_at_h, tz)),
        (tr("max", lang), conc(summary.max, summary.max_is_lower_bound)),
        (tr("max_at", lang), _time(summary.max_at, summary.max_at_h, tz)),
        (f"{tr('max_rise', lang)} ({summary.slope_window_h:g} h)", slope(summary.max_rise_per_h)),
        (tr("max_rise_at", lang), _time(summary.max_rise_at, summary.max_rise_at_h, tz)),
        (f"{tr('max_fall', lang)} ({summary.slope_window_h:g} h)", slope(summary.max_fall_per_h)),
        (tr("max_fall_at", lang), _time(summary.max_fall_at, summary.max_fall_at_h, tz)),
        (tr("exposure", lang), f"{at_least}{exposure:.0f} {unit}·h" if radon else "–"),
    ]
    for limit, share in summary.above.items():
        label = f"{convert(limit, BQ_M3, radon_unit):.{radon_digits}f} {radon_unit}"
        share_bound = "≥ " if "above" in bound else ""
        rows.append((f"{tr('above', lang)} {label}",
                     f"{share_bound}{share:.1%}" if math.isfinite(share) else "–"))
    rows += [
        (tr("sigma", lang), conc(summary.counting_sigma_at_mean)),
        (tr("decorrelation", lang), f"{_number(summary.decorrelation_h)} h"),
        (tr("night_day", lang), _number(summary.night_day_ratio, 2)),
        (tr("weekend", lang), _number(summary.weekend_weekday_ratio, 2)),
        (tr("daily_pattern", lang), pattern(summary.daily_span, summary.daily_p)),
        (tr("weekly_pattern", lang), pattern(summary.weekly_span, summary.weekly_p)),
        (tr("annual_mean", lang), annual),
    ]
    return rows


def format_table(summaries: list[Summary], unit: str, tz: str, lang: str) -> str:
    """Setzt die Kennzahlen als Tabelle mit einer Spalte je Messreihe."""
    columns = [summary_rows(summary, unit, tz, lang) for summary in summaries]
    header = [tr("key", lang)] + [summary.name for summary in summaries]
    rows = [header]
    for index, (label, _) in enumerate(columns[0]):
        rows.append([label] + [column[index][1] for column in columns])
    widths = [max(len(row[position]) for row in rows) for position in range(len(header))]
    lines = []
    for number, row in enumerate(rows):
        cells = [row[0].ljust(widths[0])]
        cells += [cell.rjust(width) for cell, width in zip(row[1:], widths[1:], strict=True)]
        lines.append("  ".join(cells).rstrip())
        if number == 0:
            lines.append("  ".join("-" * width for width in widths))
    return "\n".join(lines)
