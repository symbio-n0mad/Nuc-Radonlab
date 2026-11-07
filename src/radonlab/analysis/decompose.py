r"""Zerlegung in Trend, periodischen Anteil und Rest.

Das ist die klassische additive Zerlegung, wie sie auch der BfS-Bericht mit R verwendet:

.. math::

   C(t) = T(t) + S(t) + R(t)

1. **Trend** :math:`T`: gleitendes Mittel über genau eine Periode :math:`P`. Bei gerader
   Fensterlänge :math:`m = P/\Delta t` wird ein „2×m“-Mittel genommen: :math:`m+1` Werte, die
   beiden äußeren mit halbem Gewicht. So bleibt das Fenster zentriert.
2. **Periodischer Anteil** :math:`S`: Mittel von :math:`C - T` je Position im Zyklus
   (etwa je Uhrzeit), auf Mittelwert null gesetzt.
3. **Rest** :math:`R = C - T - S`.

Am Anfang und Ende fehlt jeweils eine halbe Periode, dort ist der Trend nicht bestimmbar.

Die Anteile an der Streuung zeigen, was die Messreihe prägt:
:math:`\operatorname{Var}(T)`, :math:`\operatorname{Var}(S)` und :math:`\operatorname{Var}(R)`
im Verhältnis zu ihrer Summe. Ist der periodische Anteil klein, lohnt ein Tagesprofil wenig.

Für Korrelationen mit anderen Größen empfiehlt der BfS-Bericht Rohdaten oder Trend, nicht den
periodischen Anteil: Zwei Größen mit Tagesgang korrelieren sonst immer.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from radonlab.analysis.fold import FoldSpec, position_bins
from radonlab.core.errors import RadonlabError
from radonlab.core.series import DEFAULT_TZ, Series

MIN_WEIGHT = 0.9


@dataclass
class Decomposition:
    """Ergebnis von :func:`decompose`; alle Arrays so lang wie die Messreihe."""

    name: str
    period_h: float
    times: pd.DatetimeIndex
    data: np.ndarray
    trend: np.ndarray
    seasonal: np.ndarray
    remainder: np.ndarray

    def variance_shares(self) -> dict[str, float]:
        """Anteile von Trend, periodischem Anteil und Rest an der Summe ihrer Varianzen."""
        usable = np.isfinite(self.trend) & np.isfinite(self.remainder)
        parts = {
            "trend": np.var(self.trend[usable]),
            "seasonal": np.var(self.seasonal[usable]),
            "rest": np.var(self.remainder[usable]),
        }
        total = sum(parts.values())
        return {key: float(value / total) if total else 0.0 for key, value in parts.items()}


def moving_average(values: np.ndarray, window: int) -> np.ndarray:
    """Zentriertes gleitendes Mittel, bei gerader Fensterlänge als 2×m-Mittel.

    Lücken (NaN) werden übergangen. Liegen weniger als 90 % des Fenstergewichts auf gültigen
    Werten, ist das Ergebnis NaN.
    """
    if window % 2 == 0:
        weights = np.r_[0.5, np.ones(window - 1), 0.5] / window
    else:
        weights = np.ones(window) / window
    valid = np.isfinite(values)
    numerator = np.convolve(np.where(valid, values, 0.0), weights, mode="same")
    weight = np.convolve(valid.astype(float), weights, mode="same")
    result = np.where(weight >= MIN_WEIGHT, numerator / np.maximum(weight, 1e-12), np.nan)
    half = len(weights) // 2
    result[:half] = np.nan
    result[len(result) - half :] = np.nan
    return result


def decompose(series: Series, period_h: float = 24.0, tz: str = DEFAULT_TZ) -> Decomposition:
    """Zerlegt eine Messreihe mit der Periode ``period_h``.

    24 h und 168 h folgen der Uhr (Ortszeit), andere Perioden laufen ab Messbeginn.

    Raises:
        RadonlabError: Kein Zeitanker, die Periode ist kein Vielfaches des Messabstands oder
            die Messung ist kürzer als zwei Perioden.
    """
    window = period_h / series.step_h
    if abs(window - round(window)) > 1e-6 or round(window) < 2:
        raise RadonlabError("Die Periode muss ein Vielfaches des Messabstands sein.")
    if series.duration_h < 2 * period_h:
        raise RadonlabError(f"{series.name}: Die Messung ist kürzer als zwei Perioden.")
    if series.times is None:
        raise RadonlabError(f"{series.name}: Die Zerlegung braucht einen Start oder ein Ende.")

    if period_h == 24:
        spec = FoldSpec("hour_of_day", bin_h=series.step_h)
    elif period_h == 168:
        spec = FoldSpec("hour_of_week", bin_h=series.step_h)
    else:
        spec = FoldSpec("custom", bin_h=series.step_h, period_h=period_h)
    bins, _, axis = position_bins(series, spec, tz)

    data = np.where(series.valid_mask(), series.values, np.nan)
    trend = moving_average(data, int(round(window)))
    detrended = data - trend
    usable = np.isfinite(detrended)
    sums = np.bincount(bins[usable], weights=detrended[usable], minlength=axis.centers.size)
    counts = np.bincount(bins[usable], minlength=axis.centers.size)
    profile = np.where(counts > 0, sums / np.maximum(counts, 1), 0.0)
    profile -= profile[counts > 0].mean() if (counts > 0).any() else 0.0
    seasonal = profile[bins]

    return Decomposition(
        name=series.name,
        period_h=period_h,
        times=series.times,
        data=data,
        trend=trend,
        seasonal=seasonal,
        remainder=data - trend - seasonal,
    )
