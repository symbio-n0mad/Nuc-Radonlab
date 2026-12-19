r"""Lüftungsereignisse in einer Raum-Messreihe erkennen und auswerten.

Lüften senkt die Radonkonzentration schnell, danach steigt sie über Stunden wieder an. Gesucht
wird darum ein **schneller, deutlicher Abfall**:

1. **Ausgangsniveau** :math:`C_\text{vor}`: Mittel der Werte in den 3 h davor.
2. **Tiefpunkt** :math:`C_\text{min}`: kleinster Wert in den folgenden 3 h (einstellbar).
3. **Deutlich** ist der Abfall :math:`\Delta = C_\text{vor} - C_\text{min}`, wenn er
   mindestens 25 % des Ausgangsniveaus beträgt *und* das Mittel aus Tiefpunkt und folgendem Wert
   um mehr als das Dreifache der Zählstatistik unter dem Ausgangsniveau liegt. Nach einer Lüftung
   ist auch der folgende Wert noch niedrig, nach einem zufällig tiefen Einzelwert nicht.
4. **Beginn** ist der erste Wert, der mehr als die Hälfte des Abfalls unter dem Ausgangsniveau
   liegt. Seine Intervallmitte ergibt die Uhrzeit des Ereignisses.
5. **Erholung:** Zeit vom Tiefpunkt, bis das gleitende Mittel über 3 Werte wieder 63 % des
   Abfalls aufgeholt hat. Liegt das Ausgangsniveau beim Sättigungswert des Raums, entspricht
   das ungefähr der Zeitkonstante :math:`\tau = 1/(k + \lambda)` des Anstiegs. Weil der
   Tiefpunkt ein Stundenmittel ist, das gleitende Mittel nachläuft und die Zeit auf ganze
   Messschritte fällt, ist der Wert eher eine **Obergrenze** von :math:`\tau`: Bei
   :math:`\tau = 3{,}3` h und Stundenwerten ergibt er etwa 4 h, nach einer einstündigen
   Lüftung etwa 5 h. Genauer ist ein Anstiegsfit. Kommt vorher das nächste Ereignis oder endet
   die Reihe, bleibt sie leer.

Kennzahlen je Ereignis
----------------------

* Tiefe :math:`\Delta` absolut und relativ.
* **Luftaustausch** :math:`n = \ln\frac{C_\text{vor} - C_a}{C_\text{min} - C_a}`: so viele
  Raumvolumina wurden bei vollständiger Durchmischung mindestens ausgetauscht. Daraus mit der
  Falldauer :math:`t_f` ein **Mindest-Luftwechsel** :math:`k \geq n/t_f - \lambda`.

Beides sind **Untergrenzen:** Ein Stundenwert mittelt über die ganze Stunde. Eine 10-minütige
Stoßlüftung erscheint darum flacher und länger, als sie war. Genauer wird es mit der
Live-Aufzeichnung (10-Minuten-Werte).

Zusammenfassung
---------------

Anzahl, Häufigkeit je Woche (bezogen auf die Dauer gültiger Werte), Mediane von Tiefe, Erholung
und Luftaustausch, Verteilung über die Uhrzeit (Ortszeit) und die Wochentage sowie die häufigste
Uhrzeit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from radonlab.analysis.stats import counting_sigma
from radonlab.core.errors import RadonlabError
from radonlab.core.series import DEFAULT_TZ, Series
from radonlab.physics import constants

DEFAULT_MIN_DROP = 0.25
DEFAULT_MAX_FALL_H = 3.0
PRE_H = 3.0
Z_NOISE = 3.0
RECOVERY_SHARE = 1 - math.exp(-1)


@dataclass
class VentilationEvent:
    """Ein erkanntes Lüftungsereignis. Zeiten in Stunden seit Messbeginn."""

    index: int
    trough_index: int
    start_h: float
    trough_h: float
    time: pd.Timestamp | None
    pre_level: float
    trough: float
    fall_h: float
    recovery_h: float | None
    air_changes: float | None

    @property
    def depth(self) -> float:
        return self.pre_level - self.trough

    @property
    def relative_depth(self) -> float:
        return self.depth / self.pre_level

    @property
    def min_exchange(self) -> float | None:
        """Mindest-Luftwechsel während des Abfalls in 1/h."""
        if self.air_changes is None:
            return None
        return max(self.air_changes / self.fall_h - constants.RN222_LAMBDA, 0.0)


@dataclass
class VentilationSummary:
    """Ergebnis von :func:`detect_ventilation`."""

    name: str
    events: list[VentilationEvent]
    valid_days: float
    hour_counts: np.ndarray | None
    weekday_counts: np.ndarray | None
    settings: dict = field(default_factory=dict)

    @property
    def count(self) -> int:
        return len(self.events)

    @property
    def per_week(self) -> float:
        return self.count / self.valid_days * 7 if self.valid_days else 0.0

    def median(self, attribute: str) -> float | None:
        """Median einer Kennzahl über alle Ereignisse, in denen sie bekannt ist."""
        values = [getattr(event, attribute) for event in self.events]
        values = [value for value in values if value is not None]
        return float(np.median(values)) if values else None

    @property
    def typical_hour(self) -> int | None:
        """Häufigste Stunde (Ortszeit), zu der gelüftet wird."""
        if self.hour_counts is None or not self.count:
            return None
        return int(np.argmax(self.hour_counts))


def detect_ventilation(series: Series, min_drop: float = DEFAULT_MIN_DROP,
                       max_fall_h: float = DEFAULT_MAX_FALL_H, ambient: float = 0.0,
                       tz: str = DEFAULT_TZ) -> VentilationSummary:
    """Sucht Lüftungsereignisse (siehe Modulbeschreibung).

    Args:
        series: Radonreihe eines Raums.
        min_drop: Mindesttiefe als Anteil des Ausgangsniveaus.
        max_fall_h: Längste Dauer vom Ausgangsniveau bis zum Tiefpunkt.
        ambient: Außenkonzentration für den Luftaustausch.
        tz: Zeitzone für Uhrzeit und Wochentag.

    Raises:
        RadonlabError: Keine Radonreihe oder zu kurz.
    """
    if series.quantity != "radon":
        raise RadonlabError(f"{series.name}: Lüftungen lassen sich nur in Radonreihen finden.")
    step = series.step_h
    pre_count = max(int(round(PRE_H / step)), 1)
    fall_count = max(int(round(max_fall_h / step)), 1)
    y = np.where(series.valid_mask(), series.values, np.nan)
    if np.isfinite(y).sum() < pre_count + fall_count + 2:
        raise RadonlabError(f"{series.name}: Zu wenige Werte für die Lüftungserkennung.")
    t = series.elapsed_h
    rolling = pd.Series(y).rolling(3, center=True, min_periods=2).mean().to_numpy()

    events: list[VentilationEvent] = []
    i = pre_count
    while i < y.size - 1:
        before = y[i - pre_count:i]
        window = y[i:i + fall_count + 1]
        if np.isfinite(before).sum() < max(pre_count // 2, 1) or not np.isfinite(window).any():
            i += 1
            continue
        pre = float(np.nanmean(before))
        trough_index = i + int(np.nanargmin(window))
        trough = float(y[trough_index])
        depth = pre - trough
        # Für die Signifikanz zählt das Mittel aus Tiefpunkt und folgendem Wert: Nach einer
        # Lüftung ist auch dieser noch niedrig, nach einem zufällig tiefen Einzelwert nicht.
        pair = y[trough_index:trough_index + 2]
        pair = pair[np.isfinite(pair)]
        level = float(pair.mean())
        noise = math.sqrt(float(counting_sigma(max(pre, 1.0), step)) ** 2 / pre_count
                          + float(counting_sigma(max(level, 1.0), step)) ** 2 / pair.size)
        if pre <= 0 or depth < min_drop * pre or pre - level < Z_NOISE * noise:
            i += 1
            continue
        segment = y[i:trough_index + 1]
        start = i + int(np.argmax(np.nan_to_num(segment, nan=np.inf) < pre - depth / 2))
        changes = None
        if trough > ambient and pre > ambient:
            changes = math.log((pre - ambient) / (trough - ambient))
        events.append(VentilationEvent(
            index=start, trough_index=trough_index, start_h=float(t[start]),
            trough_h=float(t[trough_index]), time=None, pre_level=pre, trough=trough,
            fall_h=(trough_index - start + 1) * step, recovery_h=None, air_changes=changes,
        ))
        # Das nächste Ausgangsniveau darf den Tiefpunkt nicht enthalten, sonst zählte der
        # Wiederanstieg nach einer Lüftung gleich als zweite.
        i = trough_index + pre_count

    for number, event in enumerate(events):
        limit = events[number + 1].index if number + 1 < len(events) else y.size
        goal = event.trough + RECOVERY_SHARE * event.depth
        after = rolling[event.trough_index + 1:limit]
        reached = np.flatnonzero(after >= goal)
        if reached.size:
            event.recovery_h = float((reached[0] + 1) * step)

    hours = weekdays = None
    mid = series.local_mid_times(tz)
    if mid is not None:
        hours, weekdays = np.zeros(24, dtype=int), np.zeros(7, dtype=int)
        for event in events:
            event.time = mid[event.index]
            hours[event.time.hour] += 1
            weekdays[event.time.day_of_week] += 1
    return VentilationSummary(
        name=series.name, events=events,
        valid_days=float(np.isfinite(y).sum() * step / 24),
        hour_counts=hours, weekday_counts=weekdays,
        settings={"min_drop": min_drop, "max_fall_h": max_fall_h, "ambient": ambient},
    )
