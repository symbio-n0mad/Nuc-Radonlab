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


def _loss(log_values: np.ndarray, step_h: float) -> np.ndarray:
    change = np.diff(log_values) / step_h
    return np.where(np.isfinite(change), np.maximum(-change, 0.0), np.nan)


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
    step_h = aligned.step_s / 3600
    log_p = np.log(frame[:, 0])
    rate_p = _loss(log_p, step_h)
    rate_t = None
    combined = rate_p
    if temperature is not None:
        offset = 0.0 if temperature.unit.strip() == "K" else KELVIN
        log_t = np.log(frame[:, 1] + offset)
        rate_t = float(np.nanmean(_loss(-log_t, step_h)))
        combined = _loss(log_p - log_t, step_h)
    finite = np.isfinite(combined)
    if finite.sum() < 2:
        raise RadonlabError("Druck und Temperatur überschneiden sich im Zeitraum nicht.")
    return PumpingResult(
        rate=float(np.nanmean(combined)),
        rate_pressure=float(np.nanmean(rate_p)),
        rate_temperature=rate_t,
        hours=float(finite.sum() * step_h),
        pressure_range=float(np.nanmax(frame[:, 0]) - np.nanmin(frame[:, 0])),
    )


def decay_window(series: Series, start_h: float, end_h: float) -> tuple[pd.Timestamp,
                                                                       pd.Timestamp] | None:
    """Zeitraum eines Fitfensters (Stunden seit Messbeginn) in UTC, ``None`` ohne Uhrzeit."""
    begin = series.start_time
    if begin is None:
        return None
    return begin + pd.Timedelta(hours=start_h), begin + pd.Timedelta(hours=end_h)
