r"""Gerätezugriffe mit Ergebnis als Messreihe.

Zeitanker der Historie
----------------------

Die Historie hat keine Zeitstempel. Bekannt sind nur der Zeitpunkt des Auslesens
:math:`t_\text{lesen}` und die Laufzeit :math:`u` des Geräts in Minuten. Ein Stundenwert
entsteht jeweils nach einer vollen Stunde Laufzeit; der letzte endet also bei

.. math::

   t_\text{Ende} = t_\text{lesen} - (u \bmod 60)\ \text{min}

Das ist der Zeitanker (Art „Ende“), auf die Minute genau. Der erste Wert endet eine Stunde nach dem
Einschalten (am RD200 geprüft). Ein von Hand notiertes Ende ist dagegen nur der Zeitpunkt des
Exports, bis zu 60 min nach dem letzten Wert (siehe :mod:`radonlab.io.ftlab`).

Nach dem Laden liest radonlab den Status ein zweites Mal. Hat in der Zwischenzeit eine neue Stunde
Laufzeit begonnen, kann das Gerät während des Ladens einen Wert angehängt haben; die Reihe bekommt
dann einen Hinweis, die Historie besser noch einmal zu laden.

Ein Neustart setzt nur die Laufzeit zurück, nicht die Historie: Das Gerät hängt neue Werte an die
alten an (am RD200 geprüft, Firmware V1.2.4). Hat die Historie deutlich mehr als
:math:`\lfloor u/60 \rfloor` Werte, gilt der Anker nur für die Werte seit dem Neustart. Die älteren
liegen um die unbekannte Pause früher als angezeigt. Die Reihe bekommt dann einen Hinweis. Liegt
eine frühere Auslesung von vor dem Neustart vor, stellt :func:`split_history` ihre Uhrzeiten
wieder her (:mod:`radonlab.device.reads`).

Löschen der Daten (Handy-App) leert nur die Historie. Die Laufzeit läuft weiter, und das Gerät
speichert weiter im Stundentakt seit dem Einschalten (am RD200 geprüft, 19.12.2026: gelöscht um
22:20, Werte um 22:50, 23:50 und 0:50 Uhr, der dritte kam bei Laufzeit 2280 min). Der Anker stimmt
dann; die Historie hat nur weniger Werte, als die Laufzeit erwarten ließe. Der erste Wert nach dem
Löschen ist das Mittel der vollen Stunde davor, enthält also noch Impulse von vor dem Löschen.
Auch das steht als Hinweis bei der Reihe (Toleranz für beide Hinweise: zwei Werte).

Speichern
---------

:func:`write_ftlab` schreibt die Historie im Format des offiziellen Exports
(``FTLAB RADON DATA FILE``) mit ``Meas-End`` in Ortszeit. radonlab liest die Datei wie jeden
Export; zusätzliche Angaben (Adresse, Laufzeit, Auslesezeit) stehen in Kommentarzeilen.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from radonlab.core.errors import EmptyMeasurementError
from radonlab.core.series import DEFAULT_TZ, Series, TimeAnchor
from radonlab.device.base import Backend, DeviceStatus, RadonUnit
from radonlab.device.reads import EarlierRead, split_after_restart

HISTORY_STEP_S = 3600.0
#: So viele Werte darf die Historie von der Laufzeit abweichen, ohne Hinweis.
TOLERANCE = 2


def history_anchor(count: int, status: DeviceStatus) -> tuple[TimeAnchor, str | None]:
    """Zeitanker der Historie und gegebenenfalls ein Hinweis (siehe Modulbeschreibung)."""
    end = (status.read_at - pd.Timedelta(minutes=status.uptime_minutes % 60)).floor("min")
    expected = status.uptime_minutes // 60
    note = None
    if count - expected > TOLERANCE:
        note = (f"Die Historie hat {count} Werte, aber nur etwa {expected} stammen aus der "
                f"laufenden Messung (Laufzeit {status.uptime_minutes} min). Das Gerät behält "
                "ältere Werte über einen Neustart; wie lange es davor aus war, ist unbekannt. "
                "Die Uhrzeiten der älteren Werte liegen darum um diese Pause zu spät. "
                "Zeitanker prüfen.")
    elif expected - count > TOLERANCE:
        note = (f"Die Historie hat {count} Werte, die Laufzeit von {status.uptime_minutes} min "
                f"ließe {expected} erwarten. So ist es nach dem Löschen der Daten: Das Gerät "
                "zählt die Laufzeit weiter und speichert im alten Stundentakt, die Uhrzeiten "
                "stimmen dann. Der erste Wert danach mittelt noch über die Stunde vor dem "
                "Löschen. Wurde nichts gelöscht, Zeitanker prüfen.")
    return TimeAnchor("end", end), note


def hour_change_note(before: DeviceStatus, after: DeviceStatus) -> str | None:
    """Hinweis, wenn zwischen zwei Statusabfragen eine neue Stunde Laufzeit begann."""
    if before.uptime_minutes // 60 == after.uptime_minutes // 60:
        return None
    return (f"Während des Ladens wechselte die Laufzeit von {before.uptime_minutes} auf "
            f"{after.uptime_minutes} min, über eine volle Stunde hinweg. Das Gerät kann dabei "
            "einen Stundenwert angehängt haben; dann stimmen Anzahl oder Zeitanker nicht. "
            "Historie am besten erneut laden.")


def history_series(history: dict, status: DeviceStatus, address: str = "",
                   name: str | None = None) -> Series:
    """Messreihe aus Historie und Status, mit Zeitanker und Geräteangaben.

    Raises:
        EmptyMeasurementError: Die Historie ist leer.
    """
    values = np.asarray(history.get("values_bq_m3", []), dtype=float)
    if not values.size:
        raise EmptyMeasurementError(f"{status.serial or address}: Die Historie ist leer.")
    anchor, note = history_anchor(values.size, status)
    serial = status.serial[-4:] if status.serial else ""
    day = f"{anchor.when.tz_convert(DEFAULT_TZ):%Y-%m-%d}"
    series = Series(
        name or f"{status.model or 'RD200'} SN{serial} {day}",
        values, HISTORY_STEP_S, anchor=anchor,
        metadata={"format": "radoneye-device", "model": status.model, "serial": status.serial,
                  "address": address, "read_at": status.read_at.isoformat(),
                  "uptime_minutes": status.uptime_minutes},
    )
    if note:
        series.notes.append(note)
    return series


def split_history(series: Series, status: DeviceStatus, reads: list[EarlierRead],
                  tz: str = DEFAULT_TZ) -> list[Series]:
    """Teilt eine Historie nach einem Neustart mit früheren Auslesungen in Abschnitte.

    Siehe :mod:`radonlab.device.reads`. Ohne passende Auslesung bleibt es bei einer Reihe.
    """
    _, note = history_anchor(len(series), status)
    return split_after_restart(series, status.read_at, status.uptime_minutes, reads,
                               (note,) if note else (), tz)


async def read_status(backend: Backend, address: str) -> DeviceStatus:
    """Liest den Status eines Geräts."""
    async with backend.client(address) as client:
        raw = await client.status()
        return DeviceStatus(backend.now(), raw)


async def read_history(backend: Backend, address: str) -> tuple[Series, DeviceStatus]:
    """Liest Status und Historie in einer Verbindung und baut daraus die Messreihe.

    Danach liest es den Status noch einmal (siehe :func:`hour_change_note`).
    """
    async with backend.client(address) as client:
        raw = await client.status()
        status = DeviceStatus(backend.now(), raw)
        history = await client.history()
        after = DeviceStatus(backend.now(), await client.status())
    series = history_series(history, status, address)
    if note := hour_change_note(status, after):
        series.notes.append(note)
    return series, status


async def beep(backend: Backend, address: str) -> None:
    async with backend.client(address) as client:
        await client.beep()


async def set_unit(backend: Backend, address: str, unit: RadonUnit) -> None:
    async with backend.client(address) as client:
        await client.set_unit(unit)


async def set_alarm(backend: Backend, address: str, enabled: bool, level: float,
                    unit: RadonUnit, interval: int) -> None:
    async with backend.client(address) as client:
        await client.set_alarm(enabled, level, unit, interval)


async def apply_settings(backend: Backend, address: str, unit: RadonUnit, enabled: bool,
                         level: float, interval: int) -> DeviceStatus:
    """Setzt Einheit und Alarm (Schwelle in Bq/m³) und liest den Status zur Kontrolle zurück."""
    async with backend.client(address) as client:
        await client.set_unit(unit)
        await client.set_alarm(enabled, level, "bq/m3", interval)
        raw = await client.status()
        return DeviceStatus(backend.now(), raw)


def write_ftlab(series: Series, path: str | Path, tz: str = DEFAULT_TZ) -> Path:
    """Schreibt eine Historie im FTLAB-Format (siehe Modulbeschreibung)."""
    path = Path(path)
    end = series.end_time.tz_convert(tz) if series.anchor is not None else None
    serial = str(series.metadata.get("serial", ""))
    lines = [
        "FTLAB RADON DATA FILE",
        f"MODEL NAME:\t{series.metadata.get('model') or 'RD200'}",
        f"S/N:\tSN{serial[-4:]}" if serial else "S/N:\t",
        "Unit:\tBq/m3",
        "Time step:\t1hour" + (f"; Meas-End: {end:%d.%m.%Y, %H:%M}" if end is not None else ""),
        f"Data No :\t{len(series)}",
    ]
    if end is not None:
        # Meas-End steht in Ortszeit ohne Versatz; in der doppelten Herbststunde wäre es mehrdeutig.
        lines.insert(-1, f"# meas_end_utc: {series.end_time.tz_convert('UTC').isoformat()}")
    for key in ("address", "read_at", "uptime_minutes"):
        if key in series.metadata:
            lines.insert(-1, f"# {key}: {series.metadata[key]}")
    lines += [f"{index})\t{value:>3.0f}" for index, value in enumerate(series.values, start=1)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def format_status(status: DeviceStatus, tz: str = DEFAULT_TZ) -> list[str]:
    """Status als Textzeilen (Deutsch; die Schlüssel sind die von radoneye)."""
    raw = status.raw
    alarm = (f"{raw.get('alarm_level_bq_m3', 0):.0f} Bq/m³ alle "
             f"{raw.get('alarm_interval_minutes', 0)} min") if raw.get("alarm_enabled") else "aus"

    def mean(key: str, minutes: int) -> str:
        # Vor 24 h bzw. 30 Tagen Laufzeit meldet das Gerät 0: noch kein Mittel
        value = raw.get(key, 0)
        if not value and raw.get("uptime_minutes", 0) < minutes:
            return "–"
        return f"{value:.0f} Bq/m³"

    return [
        f"Gerät: {status.model} {status.serial}, Firmware {raw.get('firmware_version', '?')}",
        f"Aktuell: {status.latest:.0f} Bq/m³ (Impulse {raw.get('counts_str', '?')})",
        f"Mittel 24 h: {mean('day_avg_bq_m3', 24 * 60)}, 30 Tage: "
        f"{mean('month_avg_bq_m3', 30 * 24 * 60)}, Spitze: {raw.get('peak_bq_m3', 0):.0f} Bq/m³",
        f"Laufzeit: {raw.get('uptime_str', '?')} (Start etwa "
        f"{status.started_at.tz_convert(tz):%d.%m.%Y %H:%M})",
        f"Anzeige: {raw.get('display_unit', '?')}, Alarm: {alarm}",
        f"Ausgelesen: {status.read_at.tz_convert(tz):%d.%m.%Y %H:%M:%S}",
    ]
