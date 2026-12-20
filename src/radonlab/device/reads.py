r"""Frühere Auslesungen eines Geräts: Uhrzeiten nach einem Neustart wiederherstellen.

Das RD200 behält seine Historie über einen Neustart, die Laufzeit beginnt aber bei null (siehe
:mod:`radonlab.device.service`). Die Uhrzeiten der Werte von vor dem Neustart lassen sich aus der
Laufzeit allein nicht bestimmen. radonlab legt jede geladene Historie als FTLAB-Datei mit
Auslesezeit und Laufzeit ab (:func:`~radonlab.device.service.write_ftlab`). Aus einer solchen
früheren Auslesung :math:`R` lassen sich die alten Werte wieder einordnen:

* Ihr letzter Wert endet bei :math:`t_R = t_\text{lesen} - (u_R \bmod 60)`, sofern die Laufzeit
  :math:`u_R` mindestens eine Stunde betrug (sonst stammt er selbst aus einem früheren Betrieb).
* Das Gerät speichert im Stundentakt seit dem Einschalten weiter, auch nach dem Löschen der Daten.
  Kamen nach :math:`R` noch :math:`m` Werte bis zum Ausschalten dazu, endet der letzte alte Wert bei
  :math:`t_R + m` h.

Passend ist eine Auslesung von vor dem Neustart, deren Werte (auf 1 Bq/m³ genau) den Anfang der
alten Werte bilden; genommen wird die jüngste. Der letzte alte Wert darf nicht nach dem Neustart
liegen, sonst gilt die Auslesung als unpassend. Hatte :math:`R` selbst einen Neustart hinter sich,
wird sie mit noch älteren Auslesungen genauso zerlegt. So entsteht je Betriebsabschnitt eine Reihe
mit eigenem Zeitanker; zwischen den Abschnitten verschiebt sich der Stundentakt um die Pause, eine
gemeinsame Reihe gäbe es darum nicht.

Dieselben Auslesungen liefern auch den Einschaltzeitpunkt für den Zeitanker-Dialog: Wer eine
Messung zu einer beliebigen Uhrzeit beendet, hat den letzten Wert zur letzten vollen Stunde seit
dem Einschalten (:func:`last_value_before`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

from radonlab.core.errors import RadonlabError
from radonlab.core.series import DEFAULT_TZ, Series, TimeAnchor

HOUR = pd.Timedelta(hours=1)
#: So viele alte Werte ohne passende Auslesung gelten noch als Zählfehler, nicht als Neustart.
TOLERANCE = 2

_READ_AT = re.compile(r"^#\s*read_at:\s*(\S+)", re.MULTILINE)
_UPTIME = re.compile(r"^#\s*uptime_minutes:\s*(\d+)", re.MULTILINE)


def _serial_key(serial: str) -> str:
    """Die letzten vier Ziffern: `RE22002040489` und `SN0489` gehören zusammen."""
    digits = re.sub(r"\D", "", str(serial))
    return digits[-4:]


@dataclass(frozen=True)
class EarlierRead:
    """Eine gespeicherte Auslesung: Werte, Auslesezeit (UTC) und Laufzeit."""

    path: Path
    serial: str
    read_at: pd.Timestamp
    uptime_minutes: int
    values: np.ndarray = field(repr=False)

    @property
    def started_at(self) -> pd.Timestamp:
        """Einschaltzeitpunkt laut Laufzeit."""
        return self.read_at - pd.Timedelta(minutes=self.uptime_minutes)

    @property
    def last_end(self) -> pd.Timestamp:
        """Ende des letzten Werts (wie der Zeitanker der Historie)."""
        return (self.read_at - pd.Timedelta(minutes=self.uptime_minutes % 60)).floor("min")

    @property
    def own_values(self) -> int:
        """Werte aus dem Betrieb, in dem ausgelesen wurde."""
        return self.uptime_minutes // 60


def read_file(path: str | Path) -> EarlierRead | None:
    """Liest eine von radonlab gespeicherte Historie; `None` für andere Dateien."""
    from radonlab.io.ftlab import parse_ftlab

    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if not text.startswith("FTLAB RADON DATA FILE"):
        return None
    read_at, uptime = _READ_AT.search(text), _UPTIME.search(text)
    if not read_at or not uptime:
        return None
    try:
        series = parse_ftlab(text, path.stem)
        when = pd.Timestamp(read_at[1])
    except (RadonlabError, ValueError):
        return None
    when = when.tz_localize("UTC") if when.tzinfo is None else when.tz_convert("UTC")
    return EarlierRead(path, str(series.metadata.get("serial", "")), when, int(uptime[1]),
                       np.asarray(series.values, dtype=float))


def find_reads(folder: str | Path, serial: str, exclude: str | Path | None = None
               ) -> list[EarlierRead]:
    """Alle gespeicherten Auslesungen eines Geräts im Ordner, älteste zuerst."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    key = _serial_key(serial)
    skip = Path(exclude).resolve() if exclude is not None else None
    reads = []
    for path in sorted(folder.glob("*.txt")):
        if skip is not None and path.resolve() == skip:
            continue
        read = read_file(path)
        if read is not None and key and _serial_key(read.serial) == key:
            reads.append(read)
    return sorted(reads, key=lambda read: read.read_at)


@dataclass(frozen=True)
class Segment:
    """Ein Betriebsabschnitt der Historie: Werte `start:stop`, letzter endet bei `end`.

    `source` ist die Auslesung, aus der die Zeiten stammen (`None`: aktuelle Laufzeit).
    `uncertain` zählt Werte am Anfang, die aus einem noch früheren Betrieb ohne passende
    Auslesung stammen; ihre Uhrzeiten liegen um dessen Pause zu spät.
    """

    start: int
    stop: int
    end: pd.Timestamp
    source: EarlierRead | None = None
    uncertain: int = 0


def segments(values: np.ndarray, read_at: pd.Timestamp, uptime_minutes: int,
             reads: list[EarlierRead]) -> list[Segment]:
    """Zerlegt eine Historie in Betriebsabschnitte (siehe Modulbeschreibung)."""
    values = np.asarray(values, dtype=float)
    count = values.size
    expected = uptime_minutes // 60
    end_now = (read_at - pd.Timedelta(minutes=uptime_minutes % 60)).floor("min")
    started = read_at - pd.Timedelta(minutes=uptime_minutes)
    old = count - expected
    if old <= 0:
        return [Segment(0, count, end_now)]
    candidates = [
        read for read in reads
        if read.read_at < started and read.own_values >= 1 and 0 < read.values.size <= old
        and np.allclose(values[:read.values.size], read.values, atol=1.0)
    ]
    best = max(candidates, key=lambda read: read.read_at, default=None)
    if best is not None:
        old_end = best.last_end + (old - best.values.size) * HOUR
        if old_end > started + pd.Timedelta(minutes=1):  # Gerät liefe über den Neustart hinaus
            best = None
    if best is None:
        return [Segment(0, count, end_now, uncertain=old if old > TOLERANCE else 0)]
    earlier = segments(best.values, best.read_at, best.uptime_minutes,
                       [read for read in reads if read.read_at < best.started_at])
    last = earlier[-1]
    parts = [*earlier[:-1], replace(last, stop=old, end=old_end, source=best)]
    if expected > 0:
        parts.append(Segment(old, count, end_now))
    return parts


def split_after_restart(series: Series, read_at: pd.Timestamp, uptime_minutes: int,
                        reads: list[EarlierRead], drop_notes: tuple[str, ...] = (),
                        tz: str = DEFAULT_TZ) -> list[Series]:
    """Teilt eine Historie mit Werten von vor einem Neustart in Reihen je Betriebsabschnitt.

    Ohne passende frühere Auslesung kommt die Reihe unverändert zurück. Sonst bekommt jeder
    Abschnitt seinen Zeitanker; `drop_notes` (der Hinweis auf unbekannte Uhrzeiten) entfällt.
    """
    parts = segments(series.values, read_at, uptime_minutes, reads)
    if len(parts) == 1 and parts[0].source is None:
        return [series]
    kept = [note for note in series.notes if note not in drop_notes]
    result = []
    for index, part in enumerate(parts):
        newest = index == len(parts) - 1 and part.source is None
        end_local = part.end.tz_convert(tz)
        suffix = "seit Neustart" if newest else f"bis {end_local:%d.%m. %H:%M}"
        base = series.name.rsplit(" ", 1)[0] if series.name.count(" ") >= 2 else series.name
        notes = list(kept) if newest else []
        if part.source is not None:
            src = part.source
            added = part.stop - src.values.size
            after = (f" Danach kamen bis zum Ausschalten noch {added} Werte dazu, im selben "
                     "Stundentakt." if added else "")
            notes.append(
                f"Uhrzeiten aus der Auslesung vom {src.read_at.tz_convert(tz):%d.%m.%Y %H:%M} "
                f"({src.path.name}).{after}")
        if part.uncertain:
            notes.append(
                f"Die ersten {part.uncertain} Werte stammen aus einem noch früheren Betrieb "
                "ohne gespeicherte Auslesung. Ihre Uhrzeiten liegen um die unbekannte Pause "
                "danach zu spät.")
        metadata = dict(series.metadata, segment=f"{part.start + 1}-{part.stop}")
        if part.source is not None:
            metadata["anchor_from"] = str(part.source.path)
        result.append(Series(f"{base} {end_local:%Y-%m-%d} {suffix}",
                             series.values[part.start:part.stop], series.step_s,
                             quantity=series.quantity, unit=series.unit,
                             anchor=TimeAnchor("end", part.end), stamp_at=series.stamp_at,
                             flags=series.flags[part.start:part.stop], metadata=metadata,
                             notes=notes, source=series.source))
    return result


def last_value_before(stop: pd.Timestamp, power_on: pd.Timestamp,
                      step: pd.Timedelta = HOUR) -> pd.Timestamp | None:
    """Ende des letzten Werts vor `stop` im Takt seit `power_on`; `None` vor dem ersten."""
    full = int((stop - power_on) // step)
    if full < 1:
        return None
    return power_on + full * step
