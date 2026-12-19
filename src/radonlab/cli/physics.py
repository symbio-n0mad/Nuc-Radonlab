"""Befehl ``decay``: Halbwertszeit und Dichtigkeit aus einem Abklingversuch."""

from __future__ import annotations

import argparse
import math

from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.series import Series
from radonlab.core.units import BQ_M3, convert
from radonlab.physics import nuclides
from radonlab.physics.decay import DecayOptions, DecayResult, fit_decay
from radonlab.physics.leak import LeakResult, leak_from_decay, offset_check
from radonlab.physics.pumping import PumpingResult, decay_window, pumping_rate
from radonlab.plotting.spec import decay_spec


def describe_decay(decay: DecayResult, leak: LeakResult | None, unit: str, lang: str,
                   wall_mm: float | None = None,
                   pumping: PumpingResult | None = None) -> list[str]:
    """Ergebnis als Textzeilen, wie in Kommandozeile und Oberfläche gezeigt."""
    from radonlab.cli.room import describe_pumping

    def conc(value: float) -> float:
        return float(convert(value, BQ_M3, unit))

    radon = nuclides.half_life("Rn-222", lang)
    radon_hours = f"{radon.hours:.2f}".replace(".", "," if lang == "de" else ".")
    mode = tr("window_auto" if decay.auto_start and decay.auto_end else "window_manual", lang)
    lines = [
        tr("half_life_line_unstable" if decay.window_unstable else "half_life_line", lang,
           t=decay.half_life_h, stat=decay.half_life_sigma, win=decay.half_life_window_sigma),
        tr("radon_ratio_line", lang, t=radon_hours, source=radon.source,
           ratio=decay.ratio_to_radon),
        tr("window_line", lang, start=decay.start_h, end=decay.end_h, n=decay.n_points,
           mode=mode),
    ]
    if decay.offset_mode == "free":
        lines.append(tr("offset_free_line", lang, b=conc(decay.offset),
                        sb=conc(decay.offset_sigma), unit=unit))
    else:
        lines.append(tr("offset_fixed_line", lang, b=conc(decay.offset), unit=unit))
    if decay.thoron_amplitude:
        lines.append(tr("thoron_line", lang, a=conc(decay.thoron_amplitude), unit=unit))
    lines.append(tr("fit_quality_line", lang, chi=decay.chi2_red))
    if leak is not None:
        lines.append(f"{tr('leak_title', lang)}:")
        undetermined = (not leak.detected and leak.upper_limit is not None
                        and not math.isfinite(leak.upper_limit))
        if leak.detected:
            lines.append("  " + tr("leak_rate_line", lang, l=leak.lambda_leak,
                                   s=leak.lambda_leak_sigma, share=leak.leak_share,
                                   tl=leak.leak_half_life_h))
        elif undetermined:  # instabiles Fenster: keine Obergrenze, kein Leckfluss
            lines.append("  " + tr("leak_undetermined_line", lang))
        else:
            lines.append("  " + tr("leak_none_line", lang, u=leak.upper_limit))
        if leak.flow_l_per_h is not None and not undetermined:
            lines.append("  " + tr("leak_flow_line", lang, q=leak.flow_l_per_h,
                                   k=leak.area_over_length_mm))
            if leak.hole_diameter_mm is not None and wall_mm is not None:
                lines.append("  " + tr("leak_hole_line", lang, d=leak.hole_diameter_mm,
                                       w=wall_mm))
        elif leak.detected:
            lines.append("  " + tr("leak_needs_volume", lang))
        if leak.offset_from_leak is not None:
            lines.append("  " + tr("leak_offset_line", lang, bl=conc(leak.offset_from_leak),
                                   br=conc(leak.offset_rest), e=leak.source_per_volume,
                                   unit=unit))
        if pumping is not None:
            lines += ["  " + line for line in describe_pumping(pumping, leak.lambda_leak, lang)]
    lines.append(f"{tr('checks_title', lang)}:")
    checks = decay.checks + ([offset_check(decay, leak)] if leak is not None else [])
    for check in checks:
        lines.append(f"  [{tr('verdict_' + check.verdict, lang)}] {check.message}")
    return lines


def options_from_args(args: argparse.Namespace) -> DecayOptions:
    """Übersetzt Kommandozeilen-Optionen in :class:`DecayOptions`."""
    offset = args.offset if args.offset in ("free", "zero") else float(args.offset)
    if not isinstance(offset, str):
        offset = float(convert(offset, args.unit, BQ_M3))
    return DecayOptions(start_h=args.fit_start, end_h=args.fit_end, guard_h=args.guard,
                        snr_end=args.snr, offset=offset, thoron=args.thoron,
                        thoron_fraction=args.thoron_fraction)


def breathing_inputs(series_list: list[Series]) -> tuple[Series | None, Series | None]:
    """Druck (Stationsdruck bevorzugt) und Temperatur am Gefäß (keine DWD-Außentemperatur)."""
    pressures = [series for series in series_list if series.quantity == "pressure"]
    pressures.sort(key=lambda series: series.metadata.get("parameter") == "pressure_msl")
    temperatures = [series for series in series_list if series.quantity == "temperature"
                    and series.metadata.get("format") != "dwd"]
    return (pressures[0] if pressures else None, temperatures[0] if temperatures else None)


def breathing(series: Series, decay: DecayResult, pressure: Series | None,
              temperature: Series | None) -> PumpingResult | None:
    """Atem-Rate im Fitfenster, falls Druckwerte und Uhrzeit vorliegen."""
    window = decay_window(series, decay.start_h, decay.end_h)
    if pressure is None or window is None:
        return None
    try:
        return pumping_rate(pressure, temperature, window)
    except RadonlabError:
        return None


def run_decay(args: argparse.Namespace, series_list: list[Series]) -> None:
    """Fit, Text und Plot je Radonreihe. Mitgeladener Luftdruck ergibt die Atem-Rate."""
    from radonlab.cli.patterns import emit

    pressure, temperature = breathing_inputs(series_list)
    series_list = [series for series in series_list if series.quantity == "radon"]
    for series in series_list:
        decay = fit_decay(series, options_from_args(args))
        ambient = None if args.ambient is None else float(convert(args.ambient, args.unit,
                                                                  BQ_M3))
        leak = leak_from_decay(decay, args.volume, args.wall, ambient, args.diffusion)
        pumping = breathing(series, decay, pressure, temperature)
        print(f"{series.name}:")
        lines = describe_decay(decay, leak, args.unit, args.lang, args.wall, pumping)
        print("\n".join("  " + line for line in lines))
        spec = decay_spec(series, decay, args.unit, args.lang, log=args.log)
        emit(spec, args, series.name if len(series_list) > 1 else None)


def describe_correlation(result, lang: str) -> list[str]:
    """Ergebnis einer Korrelation als Textzeilen."""
    level = tr(f"level_{result.level}", lang)
    lines = [tr("correlation_line", lang, a=result.a, b=result.b, level=level, r=result.r,
                rho=result.rho, p=result.p, n=result.n, neff=result.n_eff,
                strength=tr(f"strength_{result.strength}", lang))]
    edge = abs(result.best_lag_h) >= abs(result.lags_h).max() - 1e-9
    if result.best_lag_h > 0:
        meaning = tr("lag_follows", lang, late=result.b, early=result.a, hours=result.best_lag_h)
    elif result.best_lag_h < 0:
        meaning = tr("lag_follows", lang, late=result.a, early=result.b,
                     hours=-result.best_lag_h)
    else:
        meaning = tr("lag_none", lang)
    lag = tr("lag_line", lang, lag=result.best_lag_h, r=result.best_r, meaning=meaning)
    lines.append("  " + lag + (" " + tr("lag_edge", lang) if edge and result.best_lag_h else ""))
    lines.append("  " + tr("regression_line", lang, a=result.a, b=result.b, slope=result.slope,
                           intercept=result.intercept))
    return lines
