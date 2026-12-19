"""Befehle für zeitliche Muster: ``profile``, ``means``, ``heatmap``, ``spectrum``, ``decompose``.

Jeder Befehl gibt eine kurze Textzusammenfassung aus und zeichnet einen Plot. ``--csv`` schreibt
die Zahlen zusätzlich in eine Datei (Komma als Trenner, Punkt als Dezimalzeichen).
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from radonlab.analysis.decompose import decompose
from radonlab.analysis.fold import FoldResult, FoldSpec, fold
from radonlab.analysis.periods import period_means
from radonlab.analysis.spectrum import Spectrum, amplitude_spectrum
from radonlab.core.durations import format_hours
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import judge_p, tr
from radonlab.core.series import Series, localize
from radonlab.core.units import BQ_M3, convert
from radonlab.plotting import mpl
from radonlab.plotting.spec import (
    AnySpec,
    decomposition_spec,
    heatmap_spec,
    means_spec,
    profile_spec,
    spectrum_spec,
)


def unique_path(path: Path) -> Path:
    """Hängt eine Nummer an, damit nichts überschrieben wird."""
    candidate, number = path, 1
    while candidate.exists():
        candidate = path.with_stem(f"{path.stem}_{number}")
        number += 1
    return candidate


def emit(spec: AnySpec, args: argparse.Namespace, suffix: str | None = None) -> None:
    """Zeigt den Plot oder speichert ihn unter ``--output``, bei Bedarf mit Namenszusatz."""
    if args.output is None:
        mpl.show(spec)
        return
    path = args.output
    if suffix:
        path = path.with_stem(f"{path.stem}_{suffix}")
    path = unique_path(path)
    mpl.save(spec, path)
    print(path)


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    path = unique_path(path)
    frame.to_csv(path, index=False)
    print(path)


def _value(value: float, unit: str) -> str:
    # Für andere Größen ist ``unit`` deren eigene Einheit; convert lässt die Werte dann stehen.
    return f"{convert(value, BQ_M3, unit):.1f} {unit}"


def _by_unit(items: list, units: list[str]) -> list[tuple[list, str]]:
    """Fasst Ergebnisse mit gleicher Anzeigeeinheit zu je einem Plot zusammen."""
    batches: dict[str, list] = {}
    for item, unit in zip(items, units, strict=True):
        batches.setdefault(unit, []).append(item)
    return [(batch, unit) for unit, batch in batches.items()]


def _thresholds(args: argparse.Namespace, quantity: str) -> tuple[float, ...]:
    """Radon-Schwellen nur in Plots von Radon."""
    return args.thresholds if quantity == "radon" else ()


def daily_line_note(series: Series, unit: str, lang: str) -> str | None:
    """Hinweis, wenn die Tageslinie im Periodogramm deutlich neben 24 h liegt.

    Siehe :mod:`radonlab.analysis.spectrum`. ``unit`` ist die Anzeigeeinheit der Reihe.
    """
    try:
        line = amplitude_spectrum(series).daily_line
    except RadonlabError:
        return None
    if line is None or not line.shifted:
        return None
    return tr("daily_shifted", lang, name=series.name, period=line.period_h,
              amp=_value(line.amplitude, unit), amp24=_value(line.amplitude_24, unit))


def _fold_spec(args: argparse.Namespace) -> FoldSpec:
    origin = localize(args.origin, args.tz) if args.origin else None
    events = getattr(args, "event_tuples", ())
    return FoldSpec(args.position, args.group, args.bin, args.period, origin, events)


def describe_fold(result: FoldResult, unit: str, lang: str) -> list[str]:
    """Eine Textzeile je Kurve: Maximum, Minimum, Spanne und p-Wert."""
    lines = []
    for curve in result.curves:
        if not (curve.n > 0).any():
            continue
        high, low = curve.peak_bin(), curve.low_bin()
        name = result.name if result.spec.group == "all" else f"{result.name} · {curve.label}"
        text = (
            f"{name}: "
            f"max {result.bin_label(high)} {_value(curve.mean[high], unit)}, "
            f"min {result.bin_label(low)} {_value(curve.mean[low], unit)}, "
            f"{tr('span', lang)} {_value(curve.span, unit)}"
        )
        if curve.p_value is not None:
            text += f", p = {curve.p_value:.3f} ({judge_p(curve.p_value, lang)})"
        lines.append(text)
    return lines


def _fold_frame(result: FoldResult, unit: str) -> pd.DataFrame:
    rows = []
    for curve in result.curves:
        for index, center in enumerate(result.axis.centers):
            row = {
                "file": result.name,
                "group": curve.label,
                "bin": result.bin_label(index),
                "bin_center": center,
            }
            for key in ("mean", "median", "p25", "p75", "std", "ci_low", "ci_high"):
                row[key] = convert(getattr(curve, key)[index], BQ_M3, unit)
            row.update(n=curve.n[index], n_cycles=curve.n_cycles[index],
                       p_value=curve.p_value, unit=unit)
            rows.append(row)
    return pd.DataFrame(rows)


def run_profile(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Faltet die Reihen und zeichnet Tages-, Wochen- oder Zyklusverläufe."""
    spec = _fold_spec(args)
    results = [
        fold(series, spec, args.tz, args.lang, args.permutations) for series in series_list
    ]
    units = [series.display_unit(args.unit) for series in series_list]
    for result, unit in zip(results, units, strict=True):
        print("\n".join(describe_fold(result, unit, args.lang)))
    if spec.position == "hour_of_day":
        for series, unit in zip(series_list, units, strict=True):
            note = daily_line_note(series, unit, args.lang)
            if note:
                print(note)
    if args.csv:
        frames = [_fold_frame(result, unit) for result, unit in zip(results, units, strict=True)]
        _write_csv(pd.concat(frames), args.csv)

    # Mehrere Dateien mit Gruppen: je Datei ein Plot, sonst würde es unübersichtlich. Reihen mit
    # verschiedenen Einheiten (Radon, Temperatur …) bekommen getrennte Plots.
    if spec.group != "all":
        batches = [([result], unit) for result, unit in zip(results, units, strict=True)]
    else:
        batches = _by_unit(results, units)
    for batch, unit in batches:
        plot = profile_spec(
            batch, args.stat, args.band, args.polar, args.clock, unit,
            _thresholds(args, batch[0].quantity), args.zero, args.facet, args.lang,
        )
        emit(plot, args, batch[0].name if len(batches) > 1 else None)


def run_means(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Mittelwerte je Tag, Woche, Monat oder Jahr."""
    tables = [period_means(series, args.by, args.tz, args.lang) for series in series_list]
    units = [series.display_unit(args.unit) for series in series_list]
    rows = []
    for table, unit in zip(tables, units, strict=True):
        for index, label in enumerate(table.labels):
            print(
                f"{table.name} · {label}: {_value(table.mean[index], unit)}"
                f"  ({tr('coverage', args.lang)} {table.coverage[index]:.0%})"
            )
            rows.append({
                "file": table.name, "period": label,
                "start": table.start[index].isoformat(), "end": table.end[index].isoformat(),
                "mean": convert(table.mean[index], BQ_M3, unit),
                "median": convert(table.median[index], BQ_M3, unit),
                "n": table.n[index], "coverage": table.coverage[index], "unit": unit,
            })
    if args.csv:
        _write_csv(pd.DataFrame(rows), args.csv)
    batches = _by_unit(tables, units)
    for batch, unit in batches:
        spec = means_spec(batch, unit, _thresholds(args, batch[0].quantity), args.lang, args.tz)
        emit(spec, args, batch[0].name if len(batches) > 1 else None)


def run_heatmap(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Je Reihe eine Heatmap Datum gegen Uhrzeit."""
    for series in series_list:
        emit(heatmap_spec(series, series.display_unit(args.unit), args.tz, args.lang), args,
             series.name if len(series_list) > 1 else None)


def run_spectrum(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Periodogramm mit den Gipfeln über der Rauschgrenze."""
    spectra = [amplitude_spectrum(series, args.max_period) for series in series_list]
    units = [series.display_unit(args.unit) for series in series_list]
    for spectrum, unit in zip(spectra, units, strict=True):
        print("\n".join(describe_spectrum(spectrum, unit, args.lang)))
    batches = _by_unit(spectra, units)
    for batch, unit in batches:
        emit(spectrum_spec(batch, unit, args.lang), args,
             batch[0].name if len(batches) > 1 else None)


def describe_spectrum(spectrum: Spectrum, unit: str, lang: str) -> list[str]:
    """Textzeilen zu einem Periodogramm: Gipfel, fehlende Werte, Hinweis zur Tageslinie."""
    peaks = ", ".join(
        f"{format_hours(peak.period_h)}: {_value(peak.amplitude, unit)}"
        for peak in spectrum.peaks
    )
    lines = [tr("spectrum_line", lang, name=spectrum.name, level=spectrum.confidence,
                peaks=peaks or "–")]
    if spectrum.filled_fraction > 0:
        lines.append(tr("spectrum_gaps", lang, share=spectrum.filled_fraction))
    line = spectrum.daily_line
    if line is not None and line.shifted:
        lines.append(tr("daily_shifted", lang, name=spectrum.name, period=line.period_h,
                        amp=_value(line.amplitude, unit), amp24=_value(line.amplitude_24, unit)))
    return lines


def run_decompose(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Zerlegung in Trend, periodischen Anteil und Rest."""
    for series in series_list:
        result = decompose(series, args.period, args.tz)
        shares = result.variance_shares()
        print(f"{series.name}: " + tr("share_line", args.lang, trend=shares["trend"],
                                      seasonal=shares["seasonal"], rest=shares["rest"]))
        emit(decomposition_spec(result, series.display_unit(args.unit), args.lang), args,
             series.name if len(series_list) > 1 else None)


HANDLERS: dict[str, Callable[[argparse.Namespace, list[Series]], None]] = {
    "profile": run_profile,
    "means": run_means,
    "heatmap": run_heatmap,
    "spectrum": run_spectrum,
    "decompose": run_decompose,
}
