"""Datenmodell einer Messreihe.

Die zentrale Klasse ist :class:`Series`. Drei Regeln bestimmen ihren Aufbau:

* **Rohwerte bleiben unverändert.** Ausschlüsse und Sättigung werden nur als
  :class:`Flag` vermerkt.
* **Zeitachse:** Das RadonEYE liefert keine Zeitstempel, sondern nur Werte im festen
  Abstand. Ein :class:`TimeAnchor` legt nachträglich Start oder Ende fest, daraus ergibt
  sich jeder Zeitpunkt. Ohne Anker gibt es nur die relative Zeit.
* **Zeitzonen:** Zeitpunkte werden intern in UTC geführt, denn der Messabstand ist
  physikalisch immer gleich, auch über die Zeitumstellung hinweg. Erst für die Anzeige
  und für Tagesprofile wird in Ortszeit umgerechnet.

Zeitstempel-Konvention: Ein Wert ist der Mittelwert eines Messintervalls. Bei
``stamp_at="interval_end"`` (Standard) trägt er die Zeit vom *Ende* dieses Intervalls:

.. math::

   t_i = t_\\mathrm{Start} + (i + 1)\\,\\Delta t, \\quad i = 0, 1, \\dots, n - 1

Der letzte Wert liegt dann genau am Messende. Bei ``"interval_start"`` trägt er die Zeit vom
Anfang des Intervalls. ``"point"`` steht für Momentaufnahmen (Sensorwert, Temperatur des DWD
zur vollen Stunde): Der Stempel liegt wie bei ``"interval_start"``, gilt aber für genau diesen
Zeitpunkt; :attr:`Series.mid_times` ist dann der Stempel selbst.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd

from radonlab.core.errors import RadonlabError
from radonlab.core.units import BQ_M3, convert

DEFAULT_TZ = "Europe/Berlin"
StampAt = Literal["interval_end", "interval_start", "point"]


class Flag(enum.IntFlag):
    """Markierungen je Messwert. Sie lassen sich kombinieren."""

    NONE = 0
    SATURATED = 1  #: Gerät war gesättigt, wahrer Wert ist mindestens so hoch.
    EXCLUDED = 2  #: Vom Anwender ausgeschlossen.
    INVALID = 4  #: Ungültiger Wert.


def epoch_seconds(times: pd.DatetimeIndex) -> np.ndarray:
    """Zeitpunkte als Sekunden seit 1.1.1970 UTC.

    Unabhängig davon, ob pandas intern in Nano- oder Mikrosekunden speichert.
    """
    return np.asarray((times - pd.Timestamp(0, tz="UTC")) / pd.Timedelta(seconds=1), dtype=float)


def localize(value: str | pd.Timestamp, tz: str = DEFAULT_TZ) -> pd.Timestamp:
    """Macht aus einer Ortszeit ohne Zeitzone einen eindeutigen Zeitpunkt.

    Trägt ``value`` schon eine Zeitzone, bleibt diese erhalten. Eine Uhrzeit, die es bei
    der Umstellung doppelt gibt, gilt als Sommerzeit. Eine, die es nicht gibt, wird nach
    vorn geschoben.
    """
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is not None:
        return stamp
    return stamp.tz_localize(tz, ambiguous=True, nonexistent="shift_forward")


def range_bound(value: str, tz: str = DEFAULT_TZ, end: bool = False) -> pd.Timestamp:
    """Grenze eines Zeitraums wie ``--from``/``--to``, als Ortszeit (siehe :func:`localize`).

    Ein reines Datum als Ende (``end=True``, etwa ``2025-06-30``) meint den ganzen Tag: Die Grenze
    ist dann das Ende dieses Tages, nicht seine Mitternacht am Anfang.
    """
    stamp = localize(value, tz)
    if end and ":" not in str(value) and stamp == stamp.normalize():
        stamp = localize(stamp.tz_localize(None) + pd.Timedelta(days=1), tz) - pd.Timedelta(1, "ns")
    return stamp


@dataclass(frozen=True)
class TimeAnchor:
    """Bekannter Zeitpunkt einer Messung.

    Attributes:
        kind: ``"start"`` für den Messbeginn, ``"end"`` für das Messende.
        when: Zeitpunkt mit Zeitzone, siehe :func:`localize`.
    """

    kind: Literal["start", "end"]
    when: pd.Timestamp

    def __post_init__(self) -> None:
        if self.when.tzinfo is None:
            raise ValueError("TimeAnchor braucht einen Zeitpunkt mit Zeitzone")
        if self.kind not in ("start", "end"):
            raise ValueError(f"Unbekannte Anker-Art: {self.kind}")


@dataclass
class Series:
    """Eine Messreihe mit festem Zeitabstand.

    Attributes:
        name: Anzeigename.
        values: Rohwerte; Radon immer in Bq/m³, siehe :mod:`radonlab.core.units`.
        step_s: Abstand der Werte in Sekunden.
        quantity: Messgröße, z. B. ``"radon"``.
        unit: Einheit von ``values``.
        anchor: Zeitanker oder ``None``, wenn nur die relative Zeit bekannt ist.
        stamp_at: Lage des Zeitstempels im Messintervall.
        flags: Markierungen je Wert, siehe :class:`Flag`.
        source: Herkunftsdatei.
        metadata: Weitere Angaben aus der Datei, z. B. Gerät und Seriennummer.
        notes: Hinweise, die beim Einlesen aufgefallen sind.
    """

    name: str
    values: np.ndarray
    step_s: float
    quantity: str = "radon"
    unit: str = BQ_M3
    anchor: TimeAnchor | None = None
    stamp_at: StampAt = "interval_end"
    flags: np.ndarray | None = None
    source: Path | None = None
    metadata: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.values = np.asarray(self.values, dtype=float)
        if self.flags is None:
            self.flags = np.full(self.values.size, int(Flag.NONE), dtype=np.uint8)
        if self.flags.size != self.values.size:
            raise ValueError("flags und values müssen gleich lang sein")

    def __len__(self) -> int:
        return self.values.size

    @property
    def step_h(self) -> float:
        """Abstand der Werte in Stunden."""
        return self.step_s / 3600.0

    @property
    def averaging_s(self) -> float:
        """Über wie viele Sekunden ein Wert mittelt; meist der Messabstand.

        Der Live-Wert des RD200 ist ein gleitendes Stundenmittel, alle 10 min neu
        (``metadata["averaging_s"] = 3600``). Für Zählrauschen und Intervallmitte zählt diese Dauer.
        """
        return float(self.metadata.get("averaging_s", self.step_s))

    @property
    def averaging_h(self) -> float:
        """:attr:`averaging_s` in Stunden."""
        return self.averaging_s / 3600.0

    @property
    def duration_h(self) -> float:
        """Gesamte Messdauer in Stunden: :math:`T = n\\,\\Delta t`."""
        return len(self) * self.step_h

    @property
    def elapsed_h(self) -> np.ndarray:
        """Relative Zeit in Stunden seit Messbeginn, gemäß ``stamp_at``."""
        offset = 1 if self.stamp_at == "interval_end" else 0
        return (np.arange(len(self)) + offset) * self.step_h

    @property
    def start_time(self) -> pd.Timestamp | None:
        """Messbeginn in UTC oder ``None`` ohne Zeitanker."""
        if self.anchor is None:
            return None
        when = self.anchor.when.tz_convert("UTC")
        if self.anchor.kind == "start":
            return when
        return when - pd.Timedelta(seconds=self.step_s * len(self))

    @property
    def end_time(self) -> pd.Timestamp | None:
        """Messende in UTC oder ``None`` ohne Zeitanker."""
        start = self.start_time
        return None if start is None else start + pd.Timedelta(seconds=self.step_s * len(self))

    @property
    def times(self) -> pd.DatetimeIndex | None:
        """Zeitpunkt jedes Werts in UTC oder ``None`` ohne Zeitanker."""
        start = self.start_time
        if start is None:
            return None
        offset = 1 if self.stamp_at == "interval_end" else 0
        step = pd.Timedelta(seconds=self.step_s)
        return pd.date_range(start + offset * step, periods=len(self), freq=step)

    def local_times(self, tz: str = DEFAULT_TZ) -> pd.DatetimeIndex | None:
        """Wie :attr:`times`, aber in der Zeitzone ``tz``."""
        times = self.times
        return None if times is None else times.tz_convert(tz)

    @property
    def mid_times(self) -> pd.DatetimeIndex | None:
        """Mitte jedes Messintervalls in UTC oder ``None`` ohne Zeitanker.

        Für die Zuordnung zu Uhrzeit oder Wochentag zählt die Intervallmitte: Ein Stundenwert
        mit Stempel 01:03 beschreibt die Zeit von 00:03 bis 01:03 und gehört damit zur
        Stunde 0 Uhr, nicht zu 1 Uhr. Eine Momentaufnahme (``stamp_at="point"``) gilt für ihren
        Stempel. Mittelt ein Wert über mehr als einen Messabstand (:attr:`averaging_s`), liegt die
        Mitte eine halbe Mittelungsdauer vor dem Intervallende.
        """
        times = self.times
        if times is None or self.stamp_at == "point":
            return times
        step = pd.Timedelta(seconds=self.step_s)
        ends = times if self.stamp_at == "interval_end" else times + step
        return ends - pd.Timedelta(seconds=self.averaging_s / 2)

    def local_mid_times(self, tz: str = DEFAULT_TZ) -> pd.DatetimeIndex | None:
        """Wie :attr:`mid_times`, aber in der Zeitzone ``tz``."""
        times = self.mid_times
        return None if times is None else times.tz_convert(tz)

    def valid_mask(self) -> np.ndarray:
        """Wahr für Werte, die in die Statistik eingehen: endlich und ohne Flag."""
        return np.isfinite(self.values) & (self.flags == Flag.NONE)

    def values_in(self, unit: str) -> np.ndarray:
        """Rohwerte in der Einheit ``unit``; andere Größen als Radon bleiben unverändert."""
        return self.values if self.quantity != "radon" else convert(self.values, self.unit, unit)

    def display_unit(self, radon_unit: str) -> str:
        """Anzeigeeinheit: für Radon ``radon_unit``, sonst die eigene Einheit."""
        return radon_unit if self.quantity == "radon" else self.unit

    def with_anchor(self, anchor: TimeAnchor | None, stamp_at: str | None = None) -> Series:
        """Kopie mit anderem Zeitanker und optional anderer Zeitstempel-Lage."""
        return replace(self, anchor=anchor, stamp_at=stamp_at or self.stamp_at)

    def crop(self, start: pd.Timestamp | None = None, end: pd.Timestamp | None = None) -> Series:
        """Schneidet auf die Werte zu, deren Intervallmitte im Bereich ``start <= t <= end`` liegt.

        Es zählt die Mitte wie bei :attr:`mid_times`, nicht der Stempel: Sonst käme bei Stempeln
        am Intervallende vorn ein Wert hinzu, der vor ``start`` gemessen wurde.

        Raises:
            RadonlabError: Ohne Zeitanker oder wenn kein Wert im Bereich liegt.
        """
        times = self.mid_times
        if times is None:
            raise RadonlabError(f"{self.name}: Zuschneiden braucht einen Start oder ein Ende.")
        keep = np.ones(len(self), dtype=bool)
        if start is not None:
            keep &= times >= start
        if end is not None:
            keep &= times <= end
        if not keep.any():
            raise RadonlabError(f"{self.name}: Im gewählten Zeitraum liegen keine Werte.")
        first = int(np.argmax(keep))
        last = len(self) - int(np.argmax(keep[::-1]))
        step = pd.Timedelta(seconds=self.step_s)
        new_start = self.start_time + first * step
        return replace(
            self,
            values=self.values[first:last].copy(),
            flags=self.flags[first:last].copy(),
            anchor=TimeAnchor("start", new_start),
        )
