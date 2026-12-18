r"""Was wäre, wenn …? Wirkung des Lüftens auf die mittlere Radonkonzentration.

Der Rechner nutzt die Massenbilanz eines Raums (siehe :mod:`radonlab.physics.room`) mit einem
Luftwechsel, der sich im Lauf des Tages ändert:

* Grundluftwechsel :math:`k_0` (Fenster zu, aus einem Anstiegsfit),
* dauerhaft zusätzlicher Luftwechsel :math:`k_+` (etwa gekipptes Fenster, Lüftungsanlage),
* Stoßlüften: :math:`n` mal am Tag für :math:`t_L` Minuten mit dem Luftwechsel :math:`k_L`.
  Ohne feste Uhrzeiten verteilen sich die Lüftungen gleichmäßig zwischen erster und letzter
  Uhrzeit.

Rechnung
--------

Der Tag wird in Minuten zerlegt. In jeder Minute ist :math:`k` konstant, und die Massenbilanz
hat die exakte Lösung

.. math::

   C_{i+1} = C_{\infty,i} + (C_i - C_{\infty,i})\,e^{-(k_i + \lambda)\Delta t}, \qquad
   C_{\infty,i} = \frac{Q + k_i C_a}{k_i + \lambda}

Ein ganzer Tag ist damit eine lineare Abbildung :math:`C_\text{Ende} = \alpha C_\text{Anfang} +
\beta`. Wiederholt sich der Tag, stellt sich der Zustand :math:`C^* = \beta/(1-\alpha)` ein; ab
ihm wird der Tagesverlauf berechnet. Das Tagesmittel ist der exakte Mittelwert der Lösung, nicht
nur der Minutenwerte.

Zum Vergleich: ohne Lüften wäre :math:`C = (Q + k_0 C_a)/(k_0 + \lambda)`.

Grenzen
-------

* Der Raum gilt als gut durchmischt; nach dem Lüften gleicht sich die Luft sofort aus.
* :math:`k_L` hängt stark von Fenstergröße, Wind und Temperaturdifferenz ab. Stoßlüften mit weit
  offenem Fenster liegt grob bei 5 bis 40 1/h, ein gekipptes Fenster bei 0,3 bis 1,5 1/h.
* Die Stundenwerte des Geräts zeigen eine kurze Lüftung nur flach; darum zeigt der Rechner
  zusätzlich die Stundenmittel.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from radonlab.core.errors import RadonlabError
from radonlab.physics import constants

MINUTES = 24 * 60


@dataclass
class Scenario:
    """Ein Lüftungsszenario. Konzentrationen in Bq/m³, Raten in 1/h.

    Attributes:
        source: Quellstärke :math:`Q = E/V` in Bq/(m³·h).
        base_exchange: Grundluftwechsel :math:`k_0`.
        ambient: Außenkonzentration.
        extra_exchange: Dauerhaft zusätzlicher Luftwechsel :math:`k_+`.
        vent_exchange: Luftwechsel beim Stoßlüften :math:`k_L`.
        vent_minutes: Dauer einer Lüftung.
        per_day: Anzahl Lüftungen am Tag.
        first_hour, last_hour: Zeitraum, über den sie sich verteilen.
        hours: Feste Uhrzeiten (Stunden, auch gebrochen); ersetzt ``per_day`` und den Zeitraum.
    """

    source: float
    base_exchange: float
    ambient: float = 0.0
    extra_exchange: float = 0.0
    vent_exchange: float = 10.0
    vent_minutes: float = 10.0
    per_day: int = 0
    first_hour: float = 7.0
    last_hour: float = 21.0
    hours: tuple[float, ...] | None = None

    def vent_times(self) -> list[float]:
        """Beginn jeder Lüftung in Stunden nach Mitternacht."""
        if self.hours is not None:
            return sorted(hour % 24 for hour in self.hours)
        if self.per_day <= 0:
            return []
        if self.per_day == 1:
            return [self.first_hour]
        return list(np.linspace(self.first_hour, self.last_hour, self.per_day))


@dataclass
class WhatIfResult:
    """Ergebnis von :func:`simulate`: Tagesverlauf in Minuten und Kennzahlen."""

    scenario: Scenario
    hours: np.ndarray
    concentration: np.ndarray
    hourly: np.ndarray
    mean: float
    minimum: float
    maximum: float
    without: float

    @property
    def reduction(self) -> float:
        """Anteil, um den das Tagesmittel gegenüber „nicht lüften“ sinkt."""
        return 1 - self.mean / self.without if self.without > 0 else 0.0


def steady_state(source: float, exchange: float, ambient: float = 0.0) -> float:
    """Gleichgewicht :math:`(Q + kC_a)/(k + \\lambda)` in Bq/m³."""
    return (source + exchange * ambient) / (exchange + constants.RN222_LAMBDA)


def _exchange_profile(scenario: Scenario) -> np.ndarray:
    k = np.full(MINUTES, scenario.base_exchange + scenario.extra_exchange, dtype=float)
    length = int(round(scenario.vent_minutes))
    for hour in scenario.vent_times():
        first = int(round(hour * 60))
        indices = np.arange(first, first + length) % MINUTES
        k[indices] += scenario.vent_exchange
    return k


def simulate(scenario: Scenario) -> WhatIfResult:
    """Tagesverlauf im eingeschwungenen Zustand (siehe Modulbeschreibung).

    Raises:
        RadonlabError: Negative Raten oder Quellstärke.
    """
    if min(scenario.source, scenario.base_exchange, scenario.extra_exchange,
           scenario.vent_exchange, scenario.vent_minutes) < 0:
        raise RadonlabError("Quellstärke, Luftwechsel und Dauer dürfen nicht negativ sein.")
    k = _exchange_profile(scenario)
    rate = k + constants.RN222_LAMBDA
    dt = 1 / 60
    decay = np.exp(-rate * dt)
    target = (scenario.source + k * scenario.ambient) / rate
    alpha, beta = 1.0, 0.0
    for e, c_inf in zip(decay, target, strict=True):
        alpha, beta = alpha * e, beta * e + (1 - e) * c_inf
    start = beta / (1 - alpha) if alpha < 1 else scenario.source / constants.RN222_LAMBDA
    values = np.empty(MINUTES + 1)
    means = np.empty(MINUTES)
    values[0] = start
    for index in range(MINUTES):
        current = values[index]
        values[index + 1] = target[index] + (current - target[index]) * decay[index]
        means[index] = target[index] + (current - target[index]) * (1 - decay[index]) \
            / (rate[index] * dt)
    return WhatIfResult(
        scenario=scenario,
        hours=np.arange(MINUTES + 1) / 60,
        concentration=values,
        hourly=means.reshape(24, 60).mean(axis=1),
        mean=float(means.mean()),
        minimum=float(values.min()),
        maximum=float(values.max()),
        without=steady_state(scenario.source, scenario.base_exchange, scenario.ambient),
    )


def required_per_day(scenario: Scenario, target: float, limit: int = 48) -> int | None:
    """Wie oft am Tag muss gelüftet werden, damit das Tagesmittel höchstens ``target`` ist?

    Returns:
        Kleinste Anzahl bis ``limit`` oder ``None``, wenn auch das nicht reicht.
    """
    for count in range(limit + 1):
        trial = Scenario(**{**scenario.__dict__, "per_day": count, "hours": None})
        if simulate(trial).mean <= target:
            return count
    return None
