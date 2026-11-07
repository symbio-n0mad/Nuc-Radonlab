r"""Periodogramm: Welche Perioden stecken in einer Messreihe, und wie stark?

Die Messreihe wird linear vom Trend befreit und mit der schnellen Fourier-Transformation
zerlegt. Angezeigt wird die **Amplitude** in der Einheit der Messwerte. Eine reine Schwingung
:math:`A\sin(2\pi t/P)` ergibt bei der Periode :math:`P` die Amplitude :math:`A`:

.. math::

   A(f_k) = \frac{2}{n}\left|\sum_{j=0}^{n-1} C_j\,e^{-2\pi i f_k t_j}\right|

Für ein feineres Raster wird mit Nullen auf das Vierfache verlängert. Lücken werden vorher
linear überbrückt; ihr Anteil steht in :attr:`Spectrum.filled_fraction`.

**Gipfel erkennen:** Radonreihen haben „rotes Rauschen“, lange Perioden haben immer mehr Energie.
Ein Gipfel zählt deshalb nur, wenn er deutlich über seiner Umgebung liegt. Als Umgebung dient
der gleitende Median der logarithmierten Leistung über ±0,25 Dekaden der Periode. Ein Gipfel
braucht mindestens die fünffache Leistung seiner Umgebung (:data:`MIN_RATIO`) und mindestens drei
volle Perioden in der Messung. Das ist eine Faustregel, kein Signifikanztest; dafür dient der
:func:`~radonlab.analysis.fold.rotation_test`.

Oft erscheinen Obertöne: Ein Wochenmuster mit kurzem Wochenend-Hoch erzeugt auch Gipfel bei
84 h und 56 h.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.ndimage import median_filter
from scipy.signal import detrend

from radonlab.core.errors import RadonlabError
from radonlab.core.series import Series

MIN_RATIO = 5.0
PADDING = 4
LOG_BINS = 600
#: Häufig gesuchte Perioden in Stunden: halber Tag, Tag, Woche.
REFERENCE_PERIODS_H = (12.0, 24.0, 168.0)


@dataclass
class Peak:
    """Ein Gipfel im Periodogramm."""

    period_h: float
    amplitude: float
    ratio: float


@dataclass
class Spectrum:
    """Ergebnis von :func:`amplitude_spectrum`, nach Periode aufsteigend sortiert."""

    name: str
    period_h: np.ndarray
    amplitude: np.ndarray
    background: np.ndarray
    peaks: list[Peak]
    filled_fraction: float


def amplitude_spectrum(
    series: Series, max_period_h: float | None = None, max_peaks: int = 5
) -> Spectrum:
    """Berechnet das Amplitudenspektrum und seine Gipfel.

    Args:
        series: Messreihe.
        max_period_h: Längste dargestellte Periode. Standard: halbe Messdauer.
        max_peaks: Höchstzahl gemeldeter Gipfel.

    Raises:
        RadonlabError: Zu wenige gültige Werte.
    """
    valid = series.valid_mask()
    if valid.sum() < 16:
        raise RadonlabError(f"{series.name}: Zu wenige Werte für ein Periodogramm.")
    filled = pd.Series(np.where(valid, series.values, np.nan)).interpolate(
        limit_direction="both"
    )
    values = detrend(filled.to_numpy())
    count = values.size

    spectrum = np.fft.rfft(values, PADDING * count)
    frequency = np.fft.rfftfreq(PADDING * count, series.step_h)[1:]
    amplitude = 2.0 * np.abs(spectrum[1:]) / count
    period = 1.0 / frequency

    longest = min(max_period_h or np.inf, series.duration_h / 2)
    keep = (period >= 2 * series.step_h) & (period <= longest)
    if keep.sum() < 8:
        raise RadonlabError(f"{series.name}: Die Messung ist für ein Periodogramm zu kurz.")
    period, amplitude = period[keep], amplitude[keep]

    # Auf ein logarithmisches Raster verdichten; je Rasterzelle zählt der höchste Wert.
    edges = np.geomspace(period.min(), period.max() * (1 + 1e-9), LOG_BINS + 1)
    cell = np.digitize(period, edges)
    best = pd.Series(amplitude).groupby(cell).idxmax().to_numpy()
    order = np.argsort(period[best])
    period, amplitude = period[best][order], amplitude[best][order]

    decades = np.log10(period[-1] / period[0])
    window = max(3, int(len(period) * 0.5 / max(decades, 1e-9)) | 1)
    log_power = np.log10(np.maximum(amplitude, 1e-12) ** 2)
    background = np.sqrt(10 ** median_filter(log_power, size=window, mode="nearest"))
    ratio = (amplitude / background) ** 2

    inner = amplitude[1:-1]
    local_max = np.r_[False, (inner >= amplitude[:-2]) & (inner >= amplitude[2:]), False]
    candidates = np.flatnonzero(
        local_max & (ratio >= MIN_RATIO) & (period <= series.duration_h / 3)
    )
    peaks: list[Peak] = []
    for index in candidates[np.argsort(amplitude[candidates])[::-1]]:
        if all(abs(np.log(period[index] / peak.period_h)) > np.log(1.15) for peak in peaks):
            peaks.append(Peak(float(period[index]), float(amplitude[index]), float(ratio[index])))
        if len(peaks) == max_peaks:
            break

    return Spectrum(
        name=series.name,
        period_h=period,
        amplitude=amplitude,
        background=background,
        peaks=peaks,
        filled_fraction=float(1 - valid.mean()),
    )
