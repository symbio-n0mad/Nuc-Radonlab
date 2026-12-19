"""Befehle für Anstieg, Raum, Lüften, Was-wäre-wenn, Quellstärke und Kalibrierung.

Die ``describe_*``-Funktionen liefern die Textzeilen, die auch die Oberfläche zeigt.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from radonlab.analysis.saturation import mark_saturation
from radonlab.cli.report import format_duration
from radonlab.core.durations import parse_duration_h
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.quantities import RADON
from radonlab.core.series import Series
from radonlab.core.units import BQ_M3, convert, normalize_unit
from radonlab.io.loader import load_many
from radonlab.physics.buildup import (
    BuildupOptions,
    BuildupResult,
    SourceResult,
    fit_buildup,
    source_from_buildup,
)
from radonlab.physics.calibration import (
    Calibration,
    CalibrationPoint,
    area_over_length_mm,
    fit_calibration,
)
from radonlab.physics.decay import Check, fit_decay
from radonlab.physics.leak import leak_from_decay
from radonlab.physics.pumping import PumpingResult
from radonlab.physics.room import (
    DEFAULT_FILTER_H,
    air_exchange_series,
    building_mean,
    building_source,
    source_from_flow,
    source_series,
    source_two_point,
)
from radonlab.physics.ventilation import VentilationSummary, detect_ventilation
from radonlab.physics.whatif import Scenario, WhatIfResult, required_per_day, simulate
from radonlab.plotting.room_spec import (
    buildup_spec,
    calibration_spec,
    ventilation_spec,
    whatif_spec,
)
from radonlab.plotting.spec import stacked_timeseries_spec

_VOLUME = re.compile(r"^\s*([0-9.,]+)\s*(l|L|m3|m³)?\s*$")


def parse_volume_m3(text: str, default_unit: str = "l") -> float:
    """Volumen wie ``4.5`` (in ``default_unit``), ``4.5l`` oder ``30m3`` in m³."""
    match = _VOLUME.match(text)
    if not match:
        raise RadonlabError(f"Unverständliches Volumen: {text!r} (Beispiele: 4.5l, 30m3)")
    value = float(match[1].replace(",", "."))
    unit = (match[2] or default_unit).lower()
    return value / 1000 if unit == "l" else value


def _list(text: str) -> list[float]:
    """Liste wie ``20,60`` oder ``20;60`` (Dezimalpunkt)."""
    return [float(part) for part in re.split(r"[,;\s]+", text.strip()) if part]


def _checks_lines(checks: list[Check], lang: str) -> list[str]:
    lines = [f"{tr('checks_title', lang)}:"]
    lines += [f"  [{tr('verdict_' + check.verdict, lang)}] {check.message}" for check in checks]
    return lines


# Anstieg


def describe_buildup(result: BuildupResult, source: SourceResult, kind: str, unit: str,
                     lang: str) -> list[str]:
    """Ergebnis eines Anstiegs als Textzeilen. ``kind`` ist ``room`` oder ``vessel``."""
    def conc(value: float) -> float:
        return float(convert(value, BQ_M3, unit))

    mode = tr("window_auto" if result.auto_start and result.auto_end else "window_manual", lang)
    lines = [
        tr("buildup_rate_line", lang, r=result.rate, s=result.rate_total_sigma, tau=result.tau_h),
        tr("buildup_values_line", lang, c0=conc(result.c0), cinf=conc(result.c_inf),
           sc=conc(result.c_inf_sigma), unit=unit),
        tr("window_line", lang, start=result.start_h, end=result.end_h, n=result.n_points,
           mode=mode),
    ]
    if result.thoron_amplitude:
        lines.append(tr("buildup_thoron_line", lang, a=conc(result.thoron_amplitude), unit=unit))
    lines.append(tr("fit_quality_line", lang, chi=result.chi2_red))
    key = "room_exchange_line" if kind == "room" else "vessel_exchange_line"
    lines.append(tr(key, lang, k=source.exchange, s=source.exchange_sigma))
    text = tr("source_line", lang, q=source.source_per_volume, s=source.source_sigma)
    lines.append(text + (tr("source_upper", lang) if source.upper_bound else ""))
    if source.source_bq_per_h is not None:
        lines.append(tr("source_total_line", lang, e=source.source_bq_per_h))
    return lines + _checks_lines(result.checks, lang)


def run_buildup(args: argparse.Namespace, series_list: list[Series]) -> None:
    from radonlab.cli.patterns import emit

    radon = [series for series in series_list if series.quantity == RADON]
    options = BuildupOptions(start_h=args.fit_start, end_h=args.fit_end, guard_h=args.guard,
                             thoron=args.thoron, thoron_fraction=args.thoron_fraction)
    ambient = None if args.ambient is None else float(convert(args.ambient, args.unit, BQ_M3))
    volume = None
    if args.volume:
        volume = parse_volume_m3(args.volume, "m3" if args.kind == "room" else "l")
    for series in radon:
        result = fit_buildup(series, options)
        source = source_from_buildup(result, ambient, volume)
        print(f"{series.name}:")
        lines = describe_buildup(result, source, args.kind, args.unit, args.lang)
        print("\n".join("  " + line for line in lines))
        emit(buildup_spec(series, result, args.unit, args.lang, log=args.log), args,
             series.name if len(radon) > 1 else None)


# Lüften


def describe_ventilation(summary: VentilationSummary, unit: str, lang: str, tz: str,
                         every: bool = False) -> list[str]:
    """Zusammenfassung der Lüftungen, auf Wunsch mit jedem Ereignis."""
    if not summary.count:
        return [tr("vent_none", lang)]

    def conc(value: float) -> float:
        return float(convert(value, BQ_M3, unit))

    lines = [tr("vent_count_line", lang, n=summary.count, days=summary.valid_days,
                week=summary.per_week),
             tr("vent_depth_line", lang, d=conc(summary.median("depth")),
                rel=summary.median("relative_depth"), unit=unit)]
    recovery = summary.median("recovery_h")
    if recovery is not None:
        lines.append(tr("vent_recovery_line", lang, h=recovery))
    changes, exchange = summary.median("air_changes"), summary.median("min_exchange")
    if changes is not None and exchange is not None:
        lines.append(tr("vent_exchange_line", lang, n=changes, k=exchange))
    if summary.typical_hour is not None:
        lines.append(tr("vent_hour_line", lang, h=summary.typical_hour))
    lines.append(tr("vent_lower_note", lang))
    if every:
        for event in summary.events:
            when = (f"{event.time.tz_convert(tz):%a %d.%m.%Y %H:%M}" if event.time is not None
                    else f"{event.start_h:.0f} h")
            recovery_text = "–" if event.recovery_h is None else format_duration(event.recovery_h)
            lines.append("  " + tr("vent_event_line", lang, time=when, pre=conc(event.pre_level),
                                   trough=conc(event.trough), rel=event.relative_depth,
                                   rec=recovery_text, unit=unit))
    return lines


def run_ventilation(args: argparse.Namespace, series_list: list[Series]) -> None:
    from radonlab.cli.patterns import emit

    radon = [series for series in series_list if series.quantity == RADON]
    ambient = float(convert(args.ambient, args.unit, BQ_M3))
    for series in radon:
        summary = detect_ventilation(series, args.min_drop, args.max_fall, ambient, args.tz)
        print(f"{series.name}:")
        lines = describe_ventilation(summary, args.unit, args.lang, args.tz, args.list)
        print("\n".join("  " + line for line in lines))
        spec = ventilation_spec(series, summary, args.unit, args.tz, args.lang,
                                getattr(args, "diary", ()))
        emit(spec, args, series.name if len(radon) > 1 else None)


# Luftwechsel und Quellstärke als Zeitreihe


def describe_derived(series: Series, label: str, filter_h: float, lang: str) -> str:
    """Median und 10–90-%-Bereich einer abgeleiteten Reihe."""
    values = series.values[np.isfinite(series.values)]
    if not values.size:
        return f"{label}: –"
    low, median, high = np.percentile(values, [10, 50, 90])
    return tr("series_summary_line", lang, label=label, f=filter_h, m=median, lo=low, hi=high,
              unit=series.unit)


def derived_series(series: Series, source: float | None, exchange: float | None,
                   ambient: float, filter_h: float) -> Series:
    """Formel 3 (bei bekannter Quellstärke) oder Quellstärke-Zeitreihe (bei bekanntem k)."""
    if (source is None) == (exchange is None):
        raise RadonlabError("Entweder die Quellstärke (für den Luftwechsel) oder den "
                            "Luftwechsel (für die Quellstärke) angeben.")
    if source is not None:
        return air_exchange_series(series, source, ambient, filter_h)
    return source_series(series, exchange, ambient, filter_h)


def run_airchange(args: argparse.Namespace, series_list: list[Series]) -> None:
    from radonlab.cli.patterns import emit

    radon = [series for series in series_list if series.quantity == RADON]
    ambient = float(convert(args.ambient, args.unit, BQ_M3))
    for series in radon:
        derived = derived_series(series, args.source, args.exchange, ambient, args.filter)
        label = tr("title_airchange" if args.source is not None else "title_source_series",
                   args.lang)
        print(f"{series.name}: {describe_derived(derived, label, args.filter, args.lang)}")
        if args.csv:
            _write_derived(derived, args.csv, args.tz)
        spec = stacked_timeseries_spec([series, derived], args.unit, args.tz, lang=args.lang)
        emit(spec, args, series.name if len(radon) > 1 else None)


def _write_derived(series: Series, path: Path, tz: str) -> None:
    from radonlab.cli.patterns import unique_path

    times = series.local_times(tz)
    frame = pd.DataFrame({"time": times if times is not None else series.elapsed_h,
                          f"{series.quantity} [{series.unit}]": series.values})
    target = unique_path(path)
    frame.to_csv(target, index=False)
    print(target)


# Gebäudemittel


def run_building(args: argparse.Namespace, series_list: list[Series]) -> None:
    from radonlab.cli.patterns import emit

    radon = [series for series in series_list if series.quantity == RADON]
    volumes = _list(args.volumes)
    mean = building_mean(radon, volumes, tr("building_name", args.lang))
    level = float(convert(np.nanmean(mean.values), BQ_M3, args.unit))
    print(tr("building_line", args.lang, n=len(radon), v=sum(volumes), c=level, unit=args.unit))
    if args.sources:
        print(tr("building_source_line", args.lang,
                 q=building_source(_list(args.sources), volumes)))
    if args.csv:
        _write_derived(mean, args.csv, args.tz)
    emit(stacked_timeseries_spec([*radon, mean], args.unit, args.tz, lang=args.lang), args)


# Was wäre, wenn


def describe_whatif(results: list[tuple[str, WhatIfResult]], unit: str, lang: str,
                    target: float | None = None, needed: int | None = None,
                    limit: int = 48) -> list[str]:
    """Kennzahlen je Szenario und, falls gewünscht, die nötige Anzahl Lüftungen."""
    def conc(value: float) -> float:
        return float(convert(value, BQ_M3, unit))

    lines = []
    if results:
        # Mit dauerhaft zusätzlichem Luftwechsel gilt der Vergleichswert für geschlossene Fenster.
        key = ("whatif_without_closed_line" if results[0][1].scenario.extra_exchange > 0
               else "whatif_without_line")
        lines.append(tr(key, lang, c=conc(results[0][1].without), unit=unit))
    for label, result in results:
        lines.append(tr("whatif_line", lang, label=label, mean=conc(result.mean),
                        red=max(result.reduction, 0.0), low=conc(result.minimum),
                        high=conc(result.maximum), unit=unit))
    if target is not None:
        key = "whatif_needed" if needed is not None else "whatif_impossible"
        lines.append(tr(key, lang, t=conc(target), n=needed if needed is not None else limit,
                        unit=unit))
    return lines


def whatif_scenarios(base: Scenario, counts: list[int], lang: str) -> list[tuple[str,
                                                                             WhatIfResult]]:
    """Ein Szenario je Anzahl Lüftungen; bei festen Uhrzeiten nur dieses."""
    def label(count: int) -> str:
        if base.extra_exchange > 0:
            return tr("whatif_label_extra", lang, n=count, k=base.extra_exchange)
        return tr("whatif_label", lang, n=count)

    if base.hours is not None:
        return [(label(len(base.hours)), simulate(base))]
    return [(label(count), simulate(Scenario(**{**base.__dict__, "per_day": count})))
            for count in counts]


def run_whatif(args: argparse.Namespace) -> None:
    from radonlab.cli.patterns import emit

    to_bq = lambda value: float(convert(value, args.unit, BQ_M3))  # noqa: E731
    hours = tuple(_list(args.hours)) if args.hours else None
    base = Scenario(source=args.source, base_exchange=args.exchange,
                    ambient=to_bq(args.ambient), extra_exchange=args.extra,
                    vent_exchange=args.vent_rate, vent_minutes=args.vent_minutes,
                    first_hour=args.first, last_hour=args.last, hours=hours)
    counts = [int(value) for value in _list(args.per_day)]
    results = whatif_scenarios(base, counts, args.lang)
    target = needed = None
    if args.target is not None:
        target = to_bq(args.target)
        needed = required_per_day(base, target)
    print("\n".join(describe_whatif(results, args.unit, args.lang, target, needed)))
    emit(whatif_spec(results, args.unit, args.lang), args)


def run_source(args: argparse.Namespace) -> None:
    to_bq = lambda value: float(convert(value, args.unit, BQ_M3))  # noqa: E731
    done = False
    if args.c0 is not None and args.c1 is not None and args.hours is not None:
        if args.exchange is None:
            raise RadonlabError("Für Formel 10 wird der Luftwechsel --exchange gebraucht.")
        q = source_two_point(to_bq(args.c0), to_bq(args.c1), args.hours, args.exchange,
                             to_bq(args.ambient))
        print(tr("two_point_line", args.lang, q=q))
        done = True
    if args.flow is not None:
        if args.volume is None or args.conc is None:
            raise RadonlabError("Für die Formeln 7/8 werden --volume und --conc gebraucht.")
        k, q = source_from_flow(args.flow, parse_volume_m3(args.volume, "m3"),
                                to_bq(args.conc), to_bq(args.ambient))
        print(tr("flow_line", args.lang, k=k, q=q))
        done = True
    if not done:
        raise RadonlabError("Angaben fehlen: --c0, --c1, --hours und --exchange (Formel 10) "
                            "oder --flow, --volume und --conc (Formeln 7/8).")


# Kalibrierung


def _leak_of(path: Path) -> tuple[float, float]:
    series = mark_saturation(next(iter(load_many(path))))[0]
    leak = leak_from_decay(fit_decay(series))
    return leak.lambda_leak, leak.lambda_leak_sigma


def read_calibration_table(path: Path) -> list[CalibrationPoint]:
    """Liest die Versuchsreihe (siehe Doku „Physik“, Kalibrierkurve).

    Spalten: ``label``, dann ``file`` *oder* ``lambda`` und ``sigma``, dann ``a_over_l_mm`` *oder*
    ``diameter_mm`` und ``wall_mm``. Dateipfade gelten relativ zur Tabelle.
    """
    try:
        frame = pd.read_csv(path, sep=None, engine="python", comment="#")
    except (OSError, ValueError) as error:
        raise RadonlabError(f"{path}: Tabelle nicht lesbar ({error}).") from None
    frame.columns = [str(column).strip().lower() for column in frame.columns]
    points = []
    for number, row in frame.iterrows():
        label = str(row.get("label", f"#{number + 1}"))
        if "file" in frame and isinstance(row["file"], str) and row["file"].strip():
            lambda_leak, sigma = _leak_of(path.parent / row["file"].strip())
        elif {"lambda", "sigma"} <= set(frame.columns):
            lambda_leak, sigma = float(row["lambda"]), float(row["sigma"])
        else:
            raise RadonlabError(f"{path}: Zeile {label} braucht 'file' oder 'lambda' und 'sigma'.")
        if "a_over_l_mm" in frame and pd.notna(row["a_over_l_mm"]):
            x = float(row["a_over_l_mm"])
        elif {"diameter_mm", "wall_mm"} <= set(frame.columns):
            x = area_over_length_mm(float(row["diameter_mm"]), float(row["wall_mm"]))
        else:
            raise RadonlabError(f"{path}: Zeile {label} braucht 'a_over_l_mm' oder "
                                "'diameter_mm' und 'wall_mm'.")
        points.append(CalibrationPoint(label, x, lambda_leak, sigma))
    return points


def describe_calibration(calibration: Calibration, lang: str, volume_l: float | None = None,
                         classified=(), wall_mm: float | None = None) -> list[str]:
    """Steigung, Grunddichtigkeit, Diffusionskoeffizient und eingeordnete Versuche."""
    lines = [tr("cal_slope_line", lang, s=calibration.slope, ss=calibration.slope_sigma,
                b=calibration.intercept, sb=calibration.intercept_sigma)]
    if calibration.chi2_red is not None:
        lines.append(tr("cal_chi_line", lang, chi=calibration.chi2_red))
    if volume_l:
        d, sd = calibration.diffusion(volume_l)
        ratio = d / 1.1e-5
        verdict = "cal_diffusion_ok" if 0.5 <= ratio <= 2 else \
            "cal_diffusion_high" if ratio > 2 else "cal_diffusion_low"
        lines.append(tr("cal_diffusion_line", lang, d=d, sd=sd, verdict=tr(verdict, lang)))
    for name, x, sigma_x, lambda_leak in classified:
        lines.append(tr("cal_predict_line", lang, name=name, l=lambda_leak, x=x, sx=sigma_x))
        if wall_mm is not None:
            lines.append(tr("cal_hole_line", lang, d=calibration.hole_diameter_mm(x, wall_mm),
                            w=wall_mm))
    return lines


def run_calibrate(args: argparse.Namespace) -> None:
    from radonlab.cli.patterns import emit

    calibration = fit_calibration(read_calibration_table(args.table), args.origin)
    classified = []
    for path in args.predict or []:
        lambda_leak, sigma = _leak_of(path)
        x, sigma_x = calibration.invert(lambda_leak, sigma)
        classified.append((path.stem, x, sigma_x, lambda_leak))
    print("\n".join(describe_calibration(calibration, args.lang, args.volume, classified,
                                         args.wall)))
    emit(calibration_spec(calibration, args.lang, args.volume, classified), args)


# Atmen des Gefäßes


def describe_pumping(result: PumpingResult, lambda_leak: float, lang: str) -> list[str]:
    """Atem-Rate im Vergleich zur Leckrate."""
    share = result.share_of(lambda_leak)
    share_text = f"{share:.0%}" if share is not None else "–"
    temp = tr("pumping_temp", lang) if result.rate_temperature is not None else ""
    parts = tr("pumping_temp_part", lang, t=result.rate_temperature) \
        if result.rate_temperature is not None else ""
    return [tr("pumping_line", lang, temp=temp, r=result.rate, share=share_text),
            tr("pumping_parts", lang, p=result.rate_pressure, t=parts,
               range=result.pressure_range)]


# Parser


def _duration(text: str) -> float:
    try:
        return parse_duration_h(text)
    except RadonlabError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def add_commands(commands, common: argparse.ArgumentParser,
                 output: argparse.ArgumentParser) -> None:
    """Hängt die Befehle dieses Moduls an den Parser."""
    buildup = commands.add_parser(
        "buildup", parents=[common, output],
        help="Quellstärke und Luftwechsel aus einem Anstieg (Raum nach dem Lüften, Gefäß mit "
             "Quelle)",
        description="Fittet C(t) = C∞ + (C0 − C∞)·exp(−Λt) (BfS-Formel 5) und leitet daraus "
        "Luftwechsel bzw. Leckrate und Quellstärke ab (BfS-Formel 6).",
    )
    window = buildup.add_argument_group("Fitfenster (Zeit seit Messbeginn)")
    window.add_argument("--fit-start", type=_duration, metavar="DAUER")
    window.add_argument("--fit-end", type=_duration, metavar="DAUER")
    window.add_argument("--guard", type=_duration, default=6.0, metavar="DAUER",
                        help="Abstand vor der Sättigung (Standard: 6h)")
    buildup.add_argument("--kind", choices=["vessel", "room"], default="vessel",
                         help="Gefäß mit Quelle (Standard) oder Raum")
    buildup.add_argument("--thoron", choices=["none", "unknown", "known"], default="none")
    buildup.add_argument("--thoron-fraction", type=float, default=0.0, metavar="ANTEIL",
                         help="Bekannter Pb-212-Anteil am Endwert (0 bis 1)")
    buildup.add_argument("--volume", metavar="VOLUMEN",
                         help="Gas- bzw. Raumvolumen, z. B. 4.5l oder 30m3 (ohne Einheit: Liter "
                              "beim Gefäß, m³ beim Raum)")
    buildup.add_argument("--ambient", type=float, metavar="WERT",
                         help="Radon außen in der Anzeigeeinheit (ohne: Obergrenze)")
    buildup.add_argument("--log", action=argparse.BooleanOptionalAction, default=False)

    ventilation = commands.add_parser("ventilation", parents=[common, output],
                                      help="Lüftungen erkennen und auswerten")
    ventilation.add_argument("--min-drop", type=float, default=0.25, metavar="ANTEIL",
                             help="Mindesttiefe als Anteil des Niveaus davor (Standard: 0.25)")
    ventilation.add_argument("--max-fall", type=_duration, default=3.0, metavar="DAUER",
                             help="Längste Falldauer bis zum Tiefpunkt (Standard: 3h)")
    ventilation.add_argument("--ambient", type=float, default=0.0, metavar="WERT",
                             help="Radon außen in der Anzeigeeinheit (Standard: 0)")
    ventilation.add_argument("--list", action="store_true", help="Jedes Ereignis ausgeben")

    airchange = commands.add_parser(
        "airchange", parents=[common, output],
        help="Luftwechsel (BfS-Formel 3) oder Quellstärke als Zeitreihe",
    )
    airchange.add_argument("--source", type=float, metavar="Q",
                           help="Quellstärke in Bq/(m³·h): ergibt den Luftwechsel k(t)")
    airchange.add_argument("--exchange", type=float, metavar="K",
                           help="Luftwechsel in 1/h: ergibt die Quellstärke Q(t)")
    airchange.add_argument("--ambient", type=float, default=0.0, metavar="WERT")
    airchange.add_argument("--filter", type=_duration, default=DEFAULT_FILTER_H, metavar="DAUER",
                           help="Breite des Glättungsfensters (Standard: 6h)")
    airchange.add_argument("--csv", type=Path, help="Abgeleitete Reihe als CSV speichern")

    building = commands.add_parser("building", parents=[common, output],
                                   help="Volumengewichtetes Gebäudemittel (BfS-Formeln 12/13)")
    building.add_argument("--volumes", required=True, metavar="LISTE",
                          help="Raumvolumen in m³ je Datei, z. B. 40,25,60")
    building.add_argument("--sources", metavar="LISTE",
                          help="Quellstärken je Raum in Bq/(m³·h) für Formel 12")
    building.add_argument("--csv", type=Path, help="Gebäudemittel als CSV speichern")

    general = argparse.ArgumentParser(add_help=False)
    general.add_argument("-u", "--unit", default=BQ_M3, type=normalize_unit)
    general.add_argument("--lang", choices=["de", "en"], default="de")

    whatif = commands.add_parser("whatif", parents=[general, output],
                                 help="Was wäre, wenn: Wirkung des Lüftens berechnen")
    whatif.add_argument("--source", type=float, required=True, metavar="Q",
                        help="Quellstärke in Bq/(m³·h)")
    whatif.add_argument("--exchange", type=float, required=True, metavar="K",
                        help="Grundluftwechsel bei geschlossenem Fenster in 1/h")
    whatif.add_argument("--ambient", type=float, default=0.0, metavar="WERT")
    whatif.add_argument("--extra", type=float, default=0.0, metavar="K",
                        help="Dauerhaft zusätzlicher Luftwechsel in 1/h (z. B. gekippt)")
    whatif.add_argument("--vent-rate", type=float, default=10.0, metavar="K",
                        help="Luftwechsel beim Stoßlüften in 1/h (Standard: 10)")
    whatif.add_argument("--vent-minutes", type=float, default=10.0, metavar="MIN")
    whatif.add_argument("--per-day", default="0,1,3,6", metavar="LISTE",
                        help="Zu vergleichende Anzahlen je Tag (Standard: 0,1,3,6)")
    whatif.add_argument("--hours", metavar="LISTE",
                        help="Feste Uhrzeiten, z. B. 7,12.5,19 (ersetzt --per-day)")
    whatif.add_argument("--first", type=float, default=7.0, metavar="STUNDE")
    whatif.add_argument("--last", type=float, default=21.0, metavar="STUNDE")
    whatif.add_argument("--target", type=float, metavar="WERT",
                        help="Ziel für das Tagesmittel: Wie oft muss gelüftet werden?")

    source = commands.add_parser("source", parents=[general],
                                 help="Quellstärke aus zwei Werten oder einem Volumenstrom")
    source.add_argument("--c0", type=float, metavar="WERT", help="Anfangskonzentration")
    source.add_argument("--c1", type=float, metavar="WERT", help="Endkonzentration")
    source.add_argument("--hours", type=_duration, metavar="DAUER", help="Zeit dazwischen")
    source.add_argument("--exchange", type=float, metavar="K", help="Luftwechsel in 1/h")
    source.add_argument("--ambient", type=float, default=0.0, metavar="WERT")
    source.add_argument("--flow", type=float, metavar="M3H", help="Volumenstrom in m³/h")
    source.add_argument("--volume", metavar="VOLUMEN", help="Raumvolumen, z. B. 30m3")
    source.add_argument("--conc", type=float, metavar="WERT",
                        help="Eingeschwungene Konzentration bei diesem Volumenstrom")

    calibrate = commands.add_parser("calibrate", parents=[general, output],
                                    help="Kalibrierkurve aus Versuchen mit bekannten Lecks")
    calibrate.add_argument("table", type=Path,
                           help="Tabelle: label, file oder lambda+sigma, a_over_l_mm oder "
                                "diameter_mm+wall_mm")
    calibrate.add_argument("--volume", type=float, metavar="LITER",
                           help="Gasvolumen für den effektiven Diffusionskoeffizienten")
    calibrate.add_argument("--origin", action="store_true",
                           help="Gerade durch den Ursprung (Gefäß ohne Loch ist dicht)")
    calibrate.add_argument("--predict", type=Path, action="append", metavar="DATEI",
                           help="Abklingversuch eines unbekannten Lecks einordnen")
    calibrate.add_argument("--wall", type=float, metavar="MM",
                           help="Wanddicke für den gleichwertigen Lochdurchmesser")


#: Befehle mit Messdateien
HANDLERS: dict[str, Callable[[argparse.Namespace, list[Series]], None]] = {
    "buildup": run_buildup,
    "ventilation": run_ventilation,
    "airchange": run_airchange,
    "building": run_building,
}
#: Befehle ohne Messdateien
STANDALONE: dict[str, Callable[[argparse.Namespace], None]] = {
    "whatif": run_whatif,
    "source": run_source,
    "calibrate": run_calibrate,
}


def run_standalone(args: argparse.Namespace) -> int:
    """Führt einen Befehl ohne Messdateien aus; Rückgabe wie :func:`radonlab.cli.main.main`."""
    from radonlab.cli.device import run as run_device

    STANDALONE.setdefault("device", run_device)
    try:
        STANDALONE[args.command](args)
    except RadonlabError as error:
        print(f"Fehler: {error}", file=sys.stderr)
        return 1
    return 0
