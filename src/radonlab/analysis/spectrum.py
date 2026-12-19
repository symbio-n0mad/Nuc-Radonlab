r"""Periodogramm: Welche Perioden stecken in einer Messreihe, und wie stark?

Die Messreihe wird linear vom Trend befreit und mit der schnellen Fourier-Transformation
zerlegt. Angezeigt wird die **Amplitude** in der Einheit der Messwerte. Eine reine Schwingung
:math:`A\sin(2\pi t/P)` ergibt bei der Periode :math:`P` die Amplitude :math:`A`:

.. math::

   A(f) = \frac{2}{m}\left|\sum_{j\,\text{gültig}} C_j\,e^{-2\pi i f t_j}\right|

Summiert wird nur über die :math:`m` gültigen Werte; Lücken werden nicht überbrückt, sondern
fehlen in der Summe. Dadurch bleibt die Amplitude einer Schwingung auch bei Lücken richtig (eine
lineare Überbrückung würde sie um den Lückenanteil verkleinern). Der Anteil fehlender Werte steht
in :attr:`Spectrum.filled_fraction`. Für ein feineres Raster wird mit Nullen auf das Vierfache
verlängert.

**Rauschgrenze:** Radonreihen haben „rotes Rauschen“: lange Perioden haben immer mehr Energie.
Als Hintergrund dient darum ein Modell aus rotem Rauschen (AR(1)-Prozess mit Autokorrelation
:math:`\rho` je Messabstand) plus weißem Zählrauschen:

.. math::

   S(f) = a\,\frac{1 - \rho^2}{1 - 2\rho\cos(2\pi f \Delta t) + \rho^2} + b

Die Parameter :math:`a, b, \rho` werden mit der Whittle-Likelihood an die unabhängigen
Fourier-Frequenzen angepasst (zweimal, im zweiten Durchgang ohne die auffälligen Punkte). Echte
Radonreihen folgen diesem Modell nur ungefähr (im Büro liegt es bei langen Perioden zu tief).
Darum wird es örtlich nachgeeicht: Je Frequenz wird es mit dem Median von :math:`A^2/S` über
±0,25 Dekaden (mindestens 15 unabhängige Frequenzen) geteilt durch :math:`\ln 2`
multipliziert; der Median einer Exponentialverteilung ist :math:`\ln 2` mal ihr Mittel. Ohne
Signal ist :math:`A^2/S` dann exponentialverteilt mit Mittel 1. Ein Gipfel zählt, wenn er die
Grenze

.. math::

   A^2 \ge S(f)\,\bigl(-\ln(1 - c^{1/M})\bigr)

überschreitet; :math:`M` ist die Zahl der geprüften Rasterpunkte, :math:`c` =
:data:`CONFIDENCE` (95 %). Bei 5944 Stunden sind das rund 12-mal die mittlere
Rauschleistung. In einer Simulation mit rotem Rauschen wie im Büro (Korrelationszeit 78 h plus
Zählrauschen) zeigten 4,8 % von 400 Messreihen überhaupt einen Gipfel. Dazu braucht ein Gipfel
mindestens drei volle Perioden in der Messung. Breite Muster wie ein Wochenend-Hoch verteilen
ihre Energie auf mehrere Obertöne und erreichen die Grenze oft nicht; ob ein solches Muster echt
ist, prüft der :func:`~radonlab.analysis.fold.rotation_test` besser.
:attr:`Peak.ratio` ist :math:`A^2/S`, also die Leistung im Verhältnis zum mittleren Rauschen.

**Darstellung:** Für den Plot wird auf 600 logarithmische Zellen verdichtet. Je Zelle zählt genau
ein Rasterpunkt: die unabhängige Fourier-Frequenz nächst der Zellmitte, wo es keine gibt der
nächste verfeinerte Punkt. Gefundene Gipfel kommen immer hinzu.

**Tagesgang gegen die Uhr:** Überschreitet die stärkste Linie zwischen 22 und 26 h die
Rauschgrenze, liegt sie mehr als eine halbe Auflösung (:math:`24^2/T` Stunden) neben 24,00 h und
ist die Amplitude bei genau 24 h kleiner als die Hälfte, folgt das Tagesmuster nicht der Uhr der
Zeitachse (:attr:`Spectrum.daily_line`). Mögliche Ursachen: ein Neustart oder eine Pause des
Geräts (ältere Uhrzeiten verschoben) oder ein Rhythmus im Raum, der wandert. Ein gefaltetes
Tagesprofil über die ganze Messung verwischt das Muster dann; Tagesprofile je Monat zeigen es.

Oft erscheinen Obertöne: Ein Wochenmuster mit kurzem Wochenend-Hoch erzeugt auch Gipfel bei
84 h und 56 h.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize

from radonlab.core.errors import RadonlabError
from radonlab.core.series import Series

#: Vertrauensniveau der Rauschgrenze für die ganze Messreihe.
CONFIDENCE = 0.95
PADDING = 4
LOG_BINS = 600
#: Häufig gesuchte Perioden in Stunden: halber Tag, Tag, Woche.
REFERENCE_PERIODS_H = (12.0, 24.0, 168.0)
#: Suchbereich für die Tageslinie in Stunden.
DAILY_BAND_H = (22.0, 26.0)
#: Mindestdauer für die Prüfung der Tageslinie in Tagen.
DAILY_MIN_DAYS = 10
#: Breite des Fensters für die örtliche Nacheichung der Rauschgrenze, in Dekaden der Periode.
WINDOW_DECADES = 0.5
#: Mindestzahl unabhängiger Frequenzen im Fenster.
MIN_WINDOW = 15


@dataclass
class Peak:
    """Ein Gipfel im Periodogramm; ``ratio`` ist die Leistung relativ zum mittleren Rauschen."""

    period_h: float
    amplitude: float
    ratio: float


@dataclass
class DailyLine:
    """Stärkste Linie nahe 24 h, siehe Modulbeschreibung.

    Attributes:
        period_h: Periode der Linie.
        amplitude: Amplitude der Linie.
        amplitude_24: Amplitude bei genau 24 h.
        shifted: Wahr, wenn die Linie deutlich neben 24 h liegt (dann Hinweis ausgeben).
    """

    period_h: float
    amplitude: float
    amplitude_24: float
    shifted: bool


@dataclass
class Spectrum:
    """Ergebnis von :func:`amplitude_spectrum`, nach Periode aufsteigend sortiert.

    Attributes:
        background: Mittlere Rauschamplitude (Wurzel aus dem Rauschmodell S, örtlich geeicht).
        threshold: Rauschgrenze als Amplitude beim Niveau ``confidence``.
        filled_fraction: Anteil fehlender Werte.
        rho: Autokorrelation des roten Rauschens je Messabstand.
        daily_line: Prüfung der Tageslinie oder ``None`` (zu kurz oder keine Linie).
    """

    name: str
    period_h: np.ndarray
    amplitude: np.ndarray
    background: np.ndarray
    peaks: list[Peak]
    filled_fraction: float
    threshold: np.ndarray | None = None
    confidence: float = CONFIDENCE
    rho: float = float("nan")
    daily_line: DailyLine | None = None


def _red_noise(frequency: np.ndarray, step_h: float, parameters: np.ndarray) -> np.ndarray:
    log_a, log_b, z = parameters
    rho = 0.9999 / (1 + np.exp(-z))
    shape = (1 - rho**2) / (1 - 2 * rho * np.cos(2 * np.pi * frequency * step_h) + rho**2)
    return np.exp(log_a) * shape + np.exp(log_b)


def _fit_noise(frequency: np.ndarray, power: np.ndarray, step_h: float,
               start_rho: float) -> np.ndarray:
    """Whittle-Anpassung von a, b und ρ, zweimal, beim zweiten Mal ohne Ausreißer."""
    start_rho = float(np.clip(start_rho, 0.05, 0.995))
    level = max(float(np.mean(power)), 1e-12)
    floor = max(float(np.median(power[-max(1, power.size // 10):])), level * 1e-4)
    parameters = np.array([np.log(level), np.log(floor), np.log(start_rho / (1 - start_rho))])
    keep = np.ones(power.size, dtype=bool)
    for _ in range(2):
        def cost(p: np.ndarray, use=keep) -> float:
            model = _red_noise(frequency[use], step_h, p)
            return float(np.sum(np.log(model) + power[use] / model))

        parameters = minimize(cost, parameters, method="Nelder-Mead",
                              options={"maxiter": 2000, "xatol": 1e-4, "fatol": 1e-6}).x
        ratio = power / _red_noise(frequency, step_h, parameters)
        keep = ratio < -np.log(1 - CONFIDENCE ** (1 / max(power.size, 1)))
    return parameters


def _local_correction(frequency: np.ndarray, power: np.ndarray, model: np.ndarray) -> np.ndarray:
    """Örtliche Nacheichung des Modells: Median von Leistung/Modell über ±0,25 Dekaden.

    Ein Fenster umfasst mindestens :data:`MIN_WINDOW` unabhängige Frequenzen. Der Median einer
    Exponentialverteilung ist ln 2 mal ihr Mittel, daher die Division durch ln 2.
    """
    ratio = power / model
    logs = np.log10(frequency)
    low = np.searchsorted(logs, logs - WINDOW_DECADES / 2)
    high = np.searchsorted(logs, logs + WINDOW_DECADES / 2, side="right")
    result = np.empty(ratio.size)
    for position in range(ratio.size):
        first, last = low[position], high[position]
        missing = MIN_WINDOW - (last - first)
        if missing > 0:
            first = max(0, first - (missing + 1) // 2)
            last = min(ratio.size, first + MIN_WINDOW)
            first = max(0, last - MIN_WINDOW)
        result[position] = np.median(ratio[first:last]) / np.log(2)
    return np.maximum(result, 1e-12)


def _limit(points: int) -> float:
    """Schwelle für :math:`A^2/S` bei ``points`` geprüften Punkten und Niveau CONFIDENCE."""
    return float(-np.log(1 - CONFIDENCE ** (1 / max(points, 1))))


def _daily_line(residual: np.ndarray, valid: np.ndarray, step_h: float, background,
                limit: float) -> DailyLine | None:
    """Sucht die stärkste Linie zwischen 22 und 26 h, siehe Modulbeschreibung.

    Sie muss die Rauschgrenze der ganzen Messreihe (``limit``) überschreiten, sonst ``None``.
    """
    duration = residual.size * step_h
    if duration < DAILY_MIN_DAYS * 24 or step_h > 6:
        return None
    resolution = 24.0**2 / duration
    periods = np.arange(DAILY_BAND_H[0], DAILY_BAND_H[1], resolution / 8)
    times = (np.flatnonzero(valid) + 0.5) * step_h
    values = residual[valid]

    def amplitude(period: np.ndarray) -> np.ndarray:
        phases = np.exp(-2j * np.pi * np.outer(1 / period, times))
        return 2 * np.abs(phases @ values) / values.size

    amplitudes = amplitude(periods)
    best = int(np.argmax(amplitudes))
    noise = background(np.array([1 / periods[best]]))[0]
    if amplitudes[best] ** 2 / noise < limit:
        return None
    at_24 = float(amplitude(np.array([24.0]))[0])
    shifted = abs(periods[best] - 24.0) > resolution / 2 and at_24 < amplitudes[best] / 2
    return DailyLine(float(periods[best]), float(amplitudes[best]), at_24, bool(shifted))


def amplitude_spectrum(
    series: Series, max_period_h: float | None = None, max_peaks: int = 5
) -> Spectrum:
    """Berechnet das Amplitudenspektrum, die Rauschgrenze und die Gipfel.

    Args:
        series: Messreihe.
        max_period_h: Längste dargestellte Periode. Standard: halbe Messdauer.
        max_peaks: Höchstzahl gemeldeter Gipfel.

    Raises:
        RadonlabError: Zu wenige gültige Werte.
    """
    valid = series.valid_mask()
    count = int(valid.sum())
    if count < 16:
        raise RadonlabError(f"{series.name}: Zu wenige Werte für ein Periodogramm.")
    index = np.arange(series.values.size, dtype=float)
    trend = np.polyfit(index[valid], series.values[valid], 1)
    residual = np.where(valid, series.values - np.polyval(trend, index), 0.0)

    spectrum = np.fft.rfft(residual, PADDING * residual.size)
    frequency = np.fft.rfftfreq(PADDING * residual.size, series.step_h)[1:]
    amplitude = 2.0 * np.abs(spectrum[1:]) / count
    independent = (np.arange(1, frequency.size + 1) % PADDING) == 0
    period = 1.0 / frequency

    longest = min(max_period_h or np.inf, series.duration_h / 2)
    keep = (period >= 2 * series.step_h) & (period <= longest)
    if keep.sum() < 8 or (keep & independent).sum() < 4:
        raise RadonlabError(f"{series.name}: Die Messung ist für ein Periodogramm zu kurz.")

    tested = keep & independent
    parameters = _fit_noise(frequency[tested], amplitude[tested] ** 2, series.step_h,
                            _lag1(residual, valid))
    correction = _local_correction(frequency[tested], amplitude[tested] ** 2,
                                   _red_noise(frequency[tested], series.step_h, parameters))
    log_tested = np.log(frequency[tested])

    def background_power(values: np.ndarray) -> np.ndarray:
        factor = np.exp(np.interp(np.log(values), log_tested, np.log(correction)))
        return _red_noise(values, series.step_h, parameters) * factor

    period, amplitude, frequency = period[keep], amplitude[keep], frequency[keep]
    independent = independent[keep]
    noise = background_power(frequency)
    ratio = amplitude**2 / noise
    limit = _limit(period.size)

    inner = amplitude[1:-1]
    local_max = np.r_[False, (inner >= amplitude[:-2]) & (inner >= amplitude[2:]), False]
    candidates = np.flatnonzero(
        local_max & (ratio >= limit) & (period <= series.duration_h / 3)
    )
    peaks: list[Peak] = []
    peak_index: list[int] = []
    for position in candidates[np.argsort(amplitude[candidates])[::-1]]:
        if all(abs(np.log(period[position] / peak.period_h)) > np.log(1.15) for peak in peaks):
            peaks.append(Peak(float(period[position]), float(amplitude[position]),
                              float(ratio[position])))
            peak_index.append(int(position))
        if len(peaks) == max_peaks:
            break

    # Darstellung: je logarithmischer Zelle genau ein Rasterpunkt, bevorzugt eine unabhängige
    # Fourier-Frequenz, sonst der Punkt nächst der Zellmitte.
    edges = np.geomspace(period.min(), period.max() * (1 + 1e-9), LOG_BINS + 1)
    centers = np.sqrt(edges[:-1] * edges[1:])
    cell = np.clip(np.digitize(period, edges) - 1, 0, LOG_BINS - 1)
    distance = np.abs(np.log(period / centers[cell]))
    order = np.lexsort((distance, ~independent, cell))
    first = order[np.r_[True, cell[order][1:] != cell[order][:-1]]]
    shown = np.union1d(first, np.array(peak_index, dtype=int))
    shown = shown[np.argsort(period[shown])]

    daily = _daily_line(residual, valid, series.step_h, background_power, limit)
    return Spectrum(
        name=series.name,
        period_h=period[shown],
        amplitude=amplitude[shown],
        background=np.sqrt(noise[shown]),
        peaks=peaks,
        filled_fraction=float(1 - valid.mean()),
        threshold=np.sqrt(noise[shown] * limit),
        rho=float(0.9999 / (1 + np.exp(-parameters[2]))),
        daily_line=daily,
    )


def _lag1(residual: np.ndarray, valid: np.ndarray) -> float:
    """Autokorrelation beim Abstand eins aus aufeinanderfolgenden gültigen Werten (Startwert)."""
    both = valid[1:] & valid[:-1]
    if both.sum() < 3:
        return 0.5
    first, second = residual[:-1][both], residual[1:][both]
    if first.std() == 0 or second.std() == 0:
        return 0.5
    return float(np.corrcoef(first, second)[0, 1])
