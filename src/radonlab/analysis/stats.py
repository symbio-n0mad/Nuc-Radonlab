"""Kennzahlen einer Messreihe. Die Formeln stehen in der Doku unter „Kennzahlen“.

Sättigung: Bei Radon zählen gesättigte Werte als „mindestens so hoch wie das Plateau“. Sie gehen
mit der Plateauhöhe in Mittelwert, geometrisches Mittel, Perzentile, Zeitanteile über den Schwellen
und Exposition ein. Diese Zahlen sind dann Untergrenzen; das zeigen ``mean_is_lower_bound``,
``max_is_lower_bound`` und ``lower_bounds`` an. Perzentile unterhalb der gesättigten Werte
bleiben exakt. Standardabweichung und GSD stammen nur aus den ungesättigten Werten.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from radonlab.analysis.fold import FoldSpec, fold
from radonlab.analysis.periods import annual_mean_estimate
from radonlab.core.errors import RadonlabError
from radonlab.core.series import DEFAULT_TZ, Flag, Series

#: Wirksame Empfindlichkeit für die Messunsicherheit, in Impulsen pro Minute je pCi/L. Gemessen am
#: Rauschen von ``HWZ-hermetisch-Fass.txt`` zwischen 25 und 3400 Bq/m³ (Einzelbereiche 0,29 bis
#: 0,42); das Rauschen der 3747 Stundenwerte vom 17.12.2026 ergibt 0,40. Sie ist kleiner als
#: :data:`COUNTS_CPM_PER_PCI_L`, weil die Werte stärker streuen, als die Zählung allein erklärt.
#: Gilt für das RD200 SN0489 (siehe Doku, Seite „Geräte“).
DEFAULT_SENSITIVITY_CPM_PER_PCI_L = 0.35
#: Umrechnung der Impulse in eine Konzentration, in Impulsen pro Minute je pCi/L: ein Impuls in
#: 10 Minuten entspricht 37 / (0,58 · 10) ≈ 6,4 Bq/m³. Gemessen am 17./18.12.2026 am RD200 SN0489
#: (Stundenwerte gegen Impulse, 6,1 bis 6,7 Bq/m³ je Impuls). Nur für Impulse, nicht für die
#: Unsicherheit.
COUNTS_CPM_PER_PCI_L = 0.58
NIGHT_HOURS = (22, 6)
#: Durchläufe des Rotationstests für Tages- und Wochengang in der Übersicht.
SUMMARY_PERMUTATIONS = 199


@dataclass
class Summary:
    """Ergebnis von :func:`summarize`. Konzentrationen in Bq/m³, Zeiten in UTC."""

    name: str
    n_total: int
    n_valid: int
    n_saturated: int
    n_excluded: int
    n_gaps: int
    coverage: float
    step_h: float
    duration_h: float
    start: pd.Timestamp | None
    end: pd.Timestamp | None
    mean: float
    mean_is_lower_bound: bool
    median: float
    std: float
    geo_mean: float
    geo_std: float
    p5: float
    p25: float
    p75: float
    p95: float
    iqr: float
    min: float
    min_at_h: float
    min_at: pd.Timestamp | None
    max: float
    max_is_lower_bound: bool
    max_at_h: float
    max_at: pd.Timestamp | None
    slope_window_h: float
    max_rise_per_h: float | None
    max_rise_at: pd.Timestamp | None
    max_rise_at_h: float | None
    max_fall_per_h: float | None
    max_fall_at: pd.Timestamp | None
    max_fall_at_h: float | None
    exposure_bq_h_m3: float
    above: dict[float, float]
    counting_sigma_at_mean: float
    decorrelation_h: float | None
    night_day_ratio: float | None
    weekend_weekday_ratio: float | None
    annual_mean: float | None = None
    annual_months: int = 0
    daily_span: float | None = None
    daily_p: float | None = None
    weekly_span: float | None = None
    weekly_p: float | None = None
    quantity: str = "radon"
    unit: str = "Bq/m³"
    #: Namen weiterer Kennzahlen, die wegen Sättigung nur Untergrenzen sind, etwa ``"median"``,
    #: ``"p95"``, ``"iqr"``, ``"geo_mean"``, ``"exposure"`` oder ``"above"`` (alle Zeitanteile).
    lower_bounds: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        """Wörterbuch für die JSON-Ausgabe; Zeitpunkte als ISO-Text."""
        data = asdict(self)
        for key, value in data.items():
            if isinstance(value, pd.Timestamp):
                data[key] = value.isoformat()
            elif isinstance(value, float) and not np.isfinite(value):
                data[key] = None
        data["above"] = {str(limit): share for limit, share in self.above.items()}
        data["lower_bounds"] = list(self.lower_bounds)
        return data


def counting_sigma(
    concentration, step_h: float, sensitivity: float = DEFAULT_SENSITIVITY_CPM_PER_PCI_L
):
    r"""Standardabweichung eines Messwerts aus der Zählstatistik in Bq/m³.

    Das Gerät zählt in der Messzeit :math:`\Delta t` im Mittel
    :math:`N = S\,\Delta t\,C/37` Impulse (:math:`S` in Impulsen/min je pCi/L, :math:`\Delta t`
    in Minuten, :math:`C` in Bq/m³). Für Zählraten gilt :math:`\sigma_N = \sqrt{N}`, daraus folgt

    .. math::

       \sigma_C = \frac{C}{\sqrt{N}} = \sqrt{\frac{37\,C}{S\,\Delta t}}

    Args:
        concentration: Konzentration in Bq/m³.
        step_h: Messzeit je Wert in Stunden.
        sensitivity: Wirksame Empfindlichkeit :math:`S` (Standard
            :data:`DEFAULT_SENSITIVITY_CPM_PER_PCI_L`, nicht der Umrechnungsfaktor
            :data:`COUNTS_CPM_PER_PCI_L`).
    """
    minutes = step_h * 60.0
    return np.sqrt(37.0 * np.asarray(concentration, dtype=float) / (sensitivity * minutes))


def steepest_slopes(
    series: Series, window_h: float = 3.0
) -> tuple[tuple[float, int] | None, tuple[float, int] | None]:
    r"""Sucht den steilsten Anstieg und Abfall.

    Ein Einzelwert darf die Steigung nicht bestimmen, sonst gewinnt das Rauschen. Darum wird der
    Mittelwert von :math:`w` Werten mit dem der folgenden :math:`w` Werte verglichen:

    .. math::

       s_i = \frac{\bar C_{i+1 \dots i+w} - \bar C_{i-w+1 \dots i}}{w\,\Delta t}

    Mit ``window_h`` gleich dem Messabstand ist das die einfache Differenz benachbarter Werte.

    Args:
        series: Messreihe.
        window_h: Fensterbreite :math:`w\,\Delta t` in Stunden.

    Returns:
        ``(anstieg, abfall)``, je als ``(steigung pro Stunde, index i)`` oder ``None``, wenn die
        Messreihe zu kurz ist. Die Steigung gilt am Übergang von Wert ``i`` zu ``i + 1``.
    """
    width = max(1, round(window_h / series.step_h))
    values = pd.Series(np.where(series.valid_mask(), series.values, np.nan))
    means = values.rolling(width, min_periods=width).mean().to_numpy()
    if means.size <= width:
        return None, None
    slopes = (means[width:] - means[:-width]) / (width * series.step_h)
    if not np.isfinite(slopes).any():
        return None, None
    rise, fall = int(np.nanargmax(slopes)), int(np.nanargmin(slopes))
    return (float(slopes[rise]), rise), (float(slopes[fall]), fall)


def decorrelation_time_h(values: np.ndarray, step_h: float) -> float | None:
    r"""Zeit, bis die Autokorrelation auf :math:`1/e` gefallen ist, in Stunden.

    Sie zeigt, wie lange ein Messwert den nächsten noch „kennt“. Stundenwerte sind also
    keine unabhängigen Stichproben. Lücken werden linear überbrückt.

    Returns:
        Die Zeit oder ``None``, wenn die Autokorrelation den Wert nie unterschreitet.
    """
    filled = pd.Series(values).interpolate(limit_direction="both").to_numpy()
    centered = filled - filled.mean()
    if centered.size < 3 or not np.any(centered):
        return None
    spectrum = np.fft.rfft(centered, 2 * centered.size)
    autocorrelation = np.fft.irfft(spectrum * np.conj(spectrum))[: centered.size]
    below = np.flatnonzero(autocorrelation < autocorrelation[0] / np.e)
    return float(below[0] * step_h) if below.size else None


def _at(series: Series, index: int) -> pd.Timestamp | None:
    times = series.times
    return None if times is None else times[index]


def _count_runs(mask: np.ndarray) -> int:
    """Zählt zusammenhängende Abschnitte, in denen ``mask`` wahr ist."""
    return int(mask[0]) + int(np.count_nonzero(mask[1:] & ~mask[:-1])) if mask.size else 0


def _time_of_week_ratios(series: Series, tz: str) -> tuple[float | None, float | None]:
    """Berechnet Nacht/Tag- und Wochenende/Werktag-Verhältnis in Ortszeit.

    Maßgeblich ist wie bei der Faltung die Mitte des Messintervalls.
    """
    times = series.local_mid_times(tz)
    if times is None:
        return None, None
    valid = series.valid_mask()
    hours = np.asarray(times.hour)
    weekend = np.asarray(times.day_of_week) >= 5
    is_night = (hours >= NIGHT_HOURS[0]) | (hours < NIGHT_HOURS[1])

    def ratio(first: np.ndarray, second: np.ndarray) -> float | None:
        first, second = first & valid, second & valid
        if not first.any() or not second.any():
            return None
        return float(series.values[first].mean() / series.values[second].mean())

    return ratio(is_night, ~is_night), ratio(weekend, ~weekend)


def pattern_strength(
    series: Series, position: str, tz: str = DEFAULT_TZ, min_days: float = 2.0
) -> tuple[float | None, float | None]:
    """Spanne und p-Wert eines Tages- oder Wochengangs, siehe :mod:`radonlab.analysis.fold`.

    Returns:
        ``(spanne, p)``; beides ``None`` ohne Zeitanker oder bei weniger als ``min_days``.
    """
    if series.anchor is None or series.duration_h < 24 * min_days:
        return None, None
    try:
        curve = fold(series, FoldSpec(position), tz, permutations=SUMMARY_PERMUTATIONS).curves[0]
    except RadonlabError:
        return None, None
    return curve.span, curve.p_value


def summarize(
    series: Series,
    slope_window_h: float = 3.0,
    thresholds: tuple[float, ...] = (100.0, 300.0),
    sensitivity: float = DEFAULT_SENSITIVITY_CPM_PER_PCI_L,
    tz: str = DEFAULT_TZ,
) -> Summary:
    """Berechnet alle Kennzahlen.

    Tages- und Wochengang werden mit dem Rotationstest bewertet (199 Durchläufe), das
    Jahresmittel nur bei ausreichender Abdeckung aller Monate geschätzt.

    Args:
        series: Messreihe. Für Sättigung vorher
            :func:`~radonlab.analysis.saturation.mark_saturation` anwenden.
        slope_window_h: Fenster für :func:`steepest_slopes`.
        thresholds: Schwellen in Bq/m³ für den Zeitanteil darüber.
        sensitivity: Empfindlichkeit für :func:`counting_sigma`.
        tz: Zeitzone für Nacht/Tag und Wochenende.

    Raises:
        RadonlabError: Es gibt keinen gültigen Wert.
    """
    valid = series.valid_mask()
    data = series.values[valid]
    if data.size == 0:
        raise RadonlabError(f"{series.name}: Keine gültigen Messwerte.")

    saturated = (series.flags & Flag.SATURATED) != 0
    excluded = (series.flags & Flag.EXCLUDED) != 0
    n_saturated = int(saturated.sum())

    indices = np.flatnonzero(valid)
    low_index = int(indices[np.argmin(data)])
    # Für das Maximum zählen gesättigte Werte mit: Sie sind die höchste bekannte Untergrenze.
    invalid = (series.flags & Flag.INVALID) != 0
    missing = ~np.isfinite(series.values) | invalid
    upper = np.flatnonzero(np.isfinite(series.values) & ~excluded & ~invalid)
    high_index = int(upper[np.argmax(series.values[upper])])

    radon = series.quantity == "radon"
    # Radon: gesättigte Werte zählen mit ihrer Plateauhöhe als Untergrenze (Messbereich oben).
    level_data = series.values[upper] if radon else data
    level_saturated = saturated[upper] if radon else np.zeros(data.size, dtype=bool)
    censored = bool(level_saturated.any())
    positive = level_data[level_data > 0]
    logs = np.log(positive)
    valid_logs = np.log(data[data > 0])
    shares = (5, 25, 50, 75, 95)
    p5, p25, median, p75, p95 = np.percentile(level_data, shares)
    bounds = []
    if censored:
        ordered = np.sort(level_data)
        first_saturated = int(np.searchsorted(ordered, level_data[level_saturated].min()))
        for name, share in zip(("p5", "p25", "median", "p75", "p95"), shares, strict=True):
            if math.ceil(share / 100 * (ordered.size - 1)) >= first_saturated:
                bounds.append(name)
        if "p75" in bounds:
            bounds.append("iqr")
        bounds += ["geo_mean", "exposure", "above"]
    mean = float(level_data.mean())
    night_day, weekend_weekday = _time_of_week_ratios(series, tz)
    rise, fall = steepest_slopes(series, slope_window_h)
    elapsed = series.elapsed_h

    def slope_time(result):
        # Die Steigung gilt an der Grenze zwischen Intervall i und i + 1, also am Ende von
        # Intervall i: (i + 1) Δt nach Messbeginn, unabhängig von der Lage der Stempel.
        if result is None:
            return None, None
        boundary_h = (result[1] + 1) * series.step_h
        start = series.start_time
        when = None if start is None else start + pd.Timedelta(hours=boundary_h)
        return when, float(boundary_h)

    rise_at, rise_at_h = slope_time(rise)
    fall_at, fall_at_h = slope_time(fall)
    annual = annual_mean_estimate(series, tz) if radon else None
    daily_span, daily_p = pattern_strength(series, "hour_of_day", tz, min_days=2)
    weekly_span, weekly_p = pattern_strength(series, "day_of_week", tz, min_days=14)

    return Summary(
        name=series.name,
        n_total=len(series),
        n_valid=int(data.size),
        n_saturated=n_saturated,
        n_excluded=int(excluded.sum()),
        n_gaps=_count_runs(missing),
        coverage=data.size / len(series),
        step_h=series.step_h,
        duration_h=series.duration_h,
        start=series.start_time,
        end=series.end_time,
        mean=mean,
        mean_is_lower_bound=censored,
        median=float(median),
        std=float(data.std(ddof=1)) if data.size > 1 else 0.0,
        geo_mean=float(np.exp(logs.mean())) if logs.size else float("nan"),
        geo_std=float(np.exp(valid_logs.std(ddof=1))) if valid_logs.size > 1 else float("nan"),
        p5=float(p5),
        p25=float(p25),
        p75=float(p75),
        p95=float(p95),
        iqr=float(p75 - p25),
        min=float(series.values[low_index]),
        min_at_h=float(elapsed[low_index]),
        min_at=_at(series, low_index),
        max=float(series.values[high_index]),
        max_is_lower_bound=n_saturated > 0,
        max_at_h=float(elapsed[high_index]),
        max_at=_at(series, high_index),
        slope_window_h=max(1, round(slope_window_h / series.step_h)) * series.step_h,
        max_rise_per_h=rise[0] if rise else None,
        max_rise_at=rise_at,
        max_rise_at_h=rise_at_h,
        max_fall_per_h=fall[0] if fall else None,
        max_fall_at=fall_at,
        max_fall_at_h=fall_at_h,
        exposure_bq_h_m3=float(level_data.sum() * series.step_h) if radon else float("nan"),
        above={limit: float((level_data > limit).mean()) if radon else float("nan")
               for limit in thresholds},
        counting_sigma_at_mean=(float(counting_sigma(mean, series.averaging_h, sensitivity))
                                if radon else float("nan")),
        decorrelation_h=decorrelation_time_h(
            np.where(valid, series.values, np.nan), series.step_h
        ),
        night_day_ratio=night_day,
        weekend_weekday_ratio=weekend_weekday,
        annual_mean=annual.value if annual else None,
        annual_months=annual.months if annual else 0,
        daily_span=daily_span,
        daily_p=daily_p,
        weekly_span=weekly_span,
        weekly_p=weekly_p,
        quantity=series.quantity,
        unit=series.unit,
        lower_bounds=tuple(bounds),
    )
