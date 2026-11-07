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
from radonlab.analysis.spectrum import amplitude_spectrum
from radonlab.core.durations import format_hours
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
    return f"{convert(value, BQ_M3, unit):.1f} {unit}"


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
    for result in results:
        print("\n".join(describe_fold(result, args.unit, args.lang)))
    if args.csv:
        _write_csv(pd.concat([_fold_frame(result, args.unit) for result in results]), args.csv)

    # Mehrere Dateien mit Gruppen: je Datei ein Plot, sonst würde es unübersichtlich.
    batches = [[result] for result in results] if spec.group != "all" else [results]
    for batch in batches:
        plot = profile_spec(
            batch, args.stat, args.band, args.polar, args.clock, args.unit, args.thresholds,
            args.zero, args.facet, args.lang,
        )
        emit(plot, args, batch[0].name if len(batches) > 1 else None)


def run_means(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Mittelwerte je Tag, Woche, Monat oder Jahr."""
    tables = [period_means(series, args.by, args.tz, args.lang) for series in series_list]
    rows = []
    for table in tables:
        for index, label in enumerate(table.labels):
            print(
                f"{table.name} · {label}: {_value(table.mean[index], args.unit)}"
                f"  ({tr('coverage', args.lang)} {table.coverage[index]:.0%})"
            )
            rows.append({
                "file": table.name, "period": label,
                "start": table.start[index].isoformat(), "end": table.end[index].isoformat(),
                "mean": convert(table.mean[index], BQ_M3, args.unit),
                "median": convert(table.median[index], BQ_M3, args.unit),
                "n": table.n[index], "coverage": table.coverage[index], "unit": args.unit,
            })
    if args.csv:
        _write_csv(pd.DataFrame(rows), args.csv)
    emit(means_spec(tables, args.unit, args.thresholds, args.lang, args.tz), args)


def run_heatmap(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Je Reihe eine Heatmap Datum gegen Uhrzeit."""
    for series in series_list:
        emit(heatmap_spec(series, args.unit, args.tz, args.lang), args,
             series.name if len(series_list) > 1 else None)


def run_spectrum(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Periodogramm mit den stärksten Gipfeln."""
    spectra = [amplitude_spectrum(series, args.max_period) for series in series_list]
    for spectrum in spectra:
        peaks = ", ".join(
            f"{format_hours(peak.period_h)}: {_value(peak.amplitude, args.unit)}"
            for peak in spectrum.peaks
        )
        print(f"{spectrum.name}: {peaks or '–'}")
    emit(spectrum_spec(spectra, args.unit, args.lang), args)


def run_decompose(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Zerlegung in Trend, periodischen Anteil und Rest."""
    for series in series_list:
        result = decompose(series, args.period, args.tz)
        shares = result.variance_shares()
        print(f"{series.name}: " + tr("share_line", args.lang, trend=shares["trend"],
                                      seasonal=shares["seasonal"], rest=shares["rest"]))
        emit(decomposition_spec(result, args.unit, args.lang), args,
             series.name if len(series_list) > 1 else None)


HANDLERS: dict[str, Callable[[argparse.Namespace, list[Series]], None]] = {
    "profile": run_profile,
    "means": run_means,
    "heatmap": run_heatmap,
    "spectrum": run_spectrum,
    "decompose": run_decompose,
}
