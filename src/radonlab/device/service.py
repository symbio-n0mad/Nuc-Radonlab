r"""Gerätezugriffe mit Ergebnis als Messreihe.

Zeitanker der Historie
----------------------

Die Historie hat keine Zeitstempel. Bekannt sind nur der Zeitpunkt des Auslesens
:math:`t_\text{lesen}` und die Laufzeit :math:`u` des Geräts in Minuten. Ein Stundenwert
entsteht jeweils nach einer vollen Stunde Laufzeit; der letzte endet also bei

.. math::

   t_\text{Ende} = t_\text{lesen} - (u \bmod 60)\ \text{min}

Das ist der Zeitanker (Art „Ende“), auf die Minute genau. Bei einer Urlaubsmessung kam der erste
Wert etwa 1,5 h nach dem Start; darum ist das Ende verlässlicher als der Start.

Passt die Anzahl der Werte :math:`n` nicht zur Laufzeit (mehr als zwei Werte Unterschied zu
:math:`\lfloor u/60 \rfloor`), stammen Historie und Laufzeit vielleicht aus verschiedenen
Messungen. Der Anker wird dann trotzdem gesetzt, die Reihe bekommt aber einen Hinweis.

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

HISTORY_STEP_S = 3600.0
#: So viele Werte darf die Historie von der Laufzeit abweichen, ohne Hinweis.
TOLERANCE = 2


def history_anchor(count: int, status: DeviceStatus) -> tuple[TimeAnchor, str | None]:
    """Zeitanker der Historie und gegebenenfalls ein Hinweis (siehe Modulbeschreibung)."""
    end = (status.read_at - pd.Timedelta(minutes=status.uptime_minutes % 60)).floor("min")
    expected = status.uptime_minutes // 60
    note = None
    if abs(count - expected) > TOLERANCE:
        note = (f"Die Historie hat {count} Werte, die Laufzeit von {status.uptime_minutes} min "
                f"ließe {expected} erwarten. Zeitanker prüfen.")
    return TimeAnchor("end", end), note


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


async def read_status(backend: Backend, address: str) -> DeviceStatus:
    """Liest den Status eines Geräts."""
    async with backend.client(address) as client:
        raw = await client.status()
        return DeviceStatus(backend.now(), raw)


async def read_history(backend: Backend, address: str) -> tuple[Series, DeviceStatus]:
    """Liest Status und Historie in einer Verbindung und baut daraus die Messreihe."""
    async with backend.client(address) as client:
        raw = await client.status()
        status = DeviceStatus(backend.now(), raw)
        history = await client.history()
    return history_series(history, status, address), status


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
    return [
        f"Gerät: {status.model} {status.serial}, Firmware {raw.get('firmware_version', '?')}",
        f"Aktuell: {status.latest:.0f} Bq/m³ (Impulse {raw.get('counts_str', '?')})",
        f"Mittel 24 h: {raw.get('day_avg_bq_m3', 0):.0f} Bq/m³, 30 Tage: "
        f"{raw.get('month_avg_bq_m3', 0):.0f} Bq/m³, Spitze: {raw.get('peak_bq_m3', 0):.0f} Bq/m³",
        f"Laufzeit: {raw.get('uptime_str', '?')} (Start etwa "
        f"{status.started_at.tz_convert(tz):%d.%m.%Y %H:%M})",
        f"Anzeige: {raw.get('display_unit', '?')}, Alarm: {alarm}",
        f"Ausgelesen: {status.read_at.tz_convert(tz):%d.%m.%Y %H:%M:%S}",
    ]
