r"""Luftdruck und Temperatur: Wie viel Leck kann „Atmen“ des Gefäßes erklären?

Ein starres Gefäß mit kleinem Leck gleicht seinen Innendruck dem Außendruck an. Die Gasmenge im
Gefäß ist dann :math:`n \propto p/T` (ideales Gas, :math:`p` Außendruck, :math:`T` Temperatur des
Gases im Gefäß). Sinkt :math:`p/T`, strömt Gas *hinaus* und nimmt Radon mit; steigt es, strömt
Raumluft hinein. Der Radonverlust durch dieses Atmen ist

.. math::

   \lambda_\text{Atmen}(t) = \max\left(0,\; -\frac{d}{dt}\ln\frac{p}{T}\right)

und sein Mittel :math:`\bar\lambda_\text{Atmen}` lässt sich direkt mit der Leckrate
:math:`\lambda_L` vergleichen. Getrennt ausgewiesen werden die Beiträge von Druck allein und
Temperatur allein (ihre Summe ist nicht genau die gemeinsame Rate, weil sich Phasen
gegenseitig aufheben können).

Deutung
-------

* :math:`\bar\lambda_\text{Atmen} \ll \lambda_L`: Das Leck ist vor allem Diffusion oder
  Permeation; das gleichwertige Loch aus :mod:`radonlab.physics.leak` ist eine passende
  Einordnung.
* :math:`\bar\lambda_\text{Atmen}` in der Größenordnung von :math:`\lambda_L`: Ein Teil des
  Verlusts ist Konvektion durch Atmen. Dann wirkt schon ein sehr feiner Spalt; das gleichwertige
  Loch überschätzt die Öffnung.

Hinweise
--------

* Der Druck kann vom DWD kommen (Stationsdruck ``pressure``); für die Änderung spielt die
  Höhendifferenz zur Station keine Rolle. Die Temperatur muss die *am Gefäß* sein, also ein
  Sensor im Raum, nicht die Außentemperatur.
* Mit Stundenwerten fehlen schnellere Schwankungen; der Wert ist eine Untergrenze.
* Lücken bis :data:`MAX_GAP_H` werden überbrückt: Die Änderung zwischen den Werten vor und nach
  der Lücke zählt einmal, geteilt durch die echte Zeit dazwischen. So wird eine Lücke weder
  gestaucht noch fällt die Änderung darin weg. Längere Lücken zählen weder als Änderung noch als
  Zeit.
* Verglichen wird über das Fitfenster des Abklingversuchs, wenn es angegeben ist.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from radonlab.analysis.correlate import align
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Series

KELVIN = 273.15
#: Längere Lücken werden nicht überbrückt, Stunden.
MAX_GAP_H = 24.0


@dataclass
class PumpingResult:
    """Ergebnis von :func:`pumping_rate`; Raten in 1/h."""

    rate: float
    rate_pressure: float
    rate_temperature: float | None
    hours: float
    pressure_range: float

    def share_of(self, lambda_leak: float) -> float | None:
        """Anteil der Atem-Rate an einer Leckrate."""
        return self.rate / lambda_leak if lambda_leak > 0 else None


def _loss(log_values: np.ndarray, hours: np.ndarray) -> tuple[float, float]:
    """Mittlere Verlustrate in 1/h und die überdeckte Zeit in Stunden.

    Verglichen werden aufeinanderfolgende gültige Werte mit ihrem echten Zeitabstand; Lücken bis
    :data:`MAX_GAP_H` zählen mit ihrer Dauer, längere gar nicht (siehe Modulbeschreibung).
    """
    finite = np.isfinite(log_values) & np.isfinite(hours)
    values, times = log_values[finite], hours[finite]
    if values.size < 2:
        return float("nan"), 0.0
    gaps = np.diff(times)
    loss = np.maximum(-np.diff(values), 0.0)
    keep = (gaps > 0) & (gaps <= MAX_GAP_H + 1e-9)
    covered = float(gaps[keep].sum())
    if covered <= 0:
        return float("nan"), 0.0
    return float(loss[keep].sum() / covered), covered


def pumping_rate(pressure: Series, temperature: Series | None = None,
                 window: tuple[pd.Timestamp, pd.Timestamp] | None = None) -> PumpingResult:
    """Mittlere Atem-Rate aus Druck und optional Temperatur (siehe Modulbeschreibung).

    Args:
        pressure: Luftdruck (beliebige Einheit, nur relative Änderungen zählen).
        temperature: Temperatur am Gefäß in °C (Einheit ``K`` wird erkannt).
        window: Zeitraum in UTC, etwa das Fitfenster eines Abklingversuchs.

    Raises:
        RadonlabError: Keine Uhrzeit, keine Überschneidung oder zu wenige Werte.
    """
    series = [pressure] + ([temperature] if temperature is not None else [])
    aligned = align(series) if len(series) > 1 else align(series * 2)
    times = aligned.times
    keep = np.ones(times.size, dtype=bool)
    if window is not None:
        keep = (times >= window[0]) & (times <= window[1])
    frame = aligned.values.to_numpy(dtype=float)[keep]
    if np.isfinite(frame[:, 0]).sum() < 3:
        raise RadonlabError("Im Zeitraum liegen zu wenige Druckwerte.")
    hours = np.asarray((times[keep] - times[0]) / pd.Timedelta(hours=1), dtype=float)
    log_p = np.log(frame[:, 0])
    rate_p, covered = _loss(log_p, hours)
    rate_t = None
    rate = rate_p
    if temperature is not None:
        offset = 0.0 if temperature.unit.strip() == "K" else KELVIN
        log_t = np.log(frame[:, 1] + offset)
        rate_t = _loss(-log_t, hours)[0]
        rate, covered = _loss(log_p - log_t, hours)
    if covered <= 0:
        raise RadonlabError("Druck und Temperatur überschneiden sich im Zeitraum nicht.")
    return PumpingResult(
        rate=rate,
        rate_pressure=rate_p,
        rate_temperature=rate_t,
        hours=covered,
        pressure_range=float(np.nanmax(frame[:, 0]) - np.nanmin(frame[:, 0])),
    )


def decay_window(series: Series, start_h: float, end_h: float) -> tuple[pd.Timestamp,
                                                                       pd.Timestamp] | None:
    """Zeitraum eines Fitfensters (Stunden seit Messbeginn) in UTC, ``None`` ohne Uhrzeit."""
    begin = series.start_time
    if begin is None:
        return None
    return begin + pd.Timedelta(hours=start_h), begin + pd.Timedelta(hours=end_h)
