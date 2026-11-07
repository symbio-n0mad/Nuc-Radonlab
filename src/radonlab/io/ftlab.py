"""Parser für das Textformat ``FTLAB RADON DATA FILE``.

Aufbau einer solchen Datei::

    FTLAB RADON DATA FILE
    MODEL NAME:  RD200
    S/N:         SN0489
    Unit:        Bq/m3
    Time step:   1hour; Meas-End: 28.7.2025, 12:03 Uhr
    Data No :    5944
    1)    97
    2)   149

Start und Ende sind keine Felder des Geräts, sondern von Hand ergänzt. Sie werden darum
großzügig erkannt: ``Meas-End:``, ``Ende:`` oder ``Start:``, in deutscher Schreibweise
(``28.7.2025, 12:03``) oder als ISO-Datum. Eine Angabe ohne Jahr (``29.7 18:15``) übernimmt
das Jahr der anderen Angabe. Alle Kopfzeilen dürfen mit ``#`` oder ``;`` beginnen.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from radonlab.core.errors import EmptyMeasurementError, FormatError
from radonlab.core.series import DEFAULT_TZ, Series, TimeAnchor, localize
from radonlab.core.units import BQ_M3, PCI_L, convert, normalize_unit

DEFAULT_STEP_S = 3600.0

_DATA_LINE = re.compile(r"^\s*(\d+)\s*\)\s*(-?\d+(?:[.,]\d+)?)\s*$", re.MULTILINE)
_MARK = r"^[\s#;]*"  # Kopfzeilen dürfen mit # oder ; auskommentiert sein.
_UNIT = re.compile(_MARK + r"unit\s*:\s*(\S+)", re.IGNORECASE | re.MULTILINE)
_STEP = re.compile(r"time\s*step\s*:\s*(\d+)\s*(hours?|h|minutes?|min|m|seconds?|sec|s)\b", re.I)
_COUNT = re.compile(_MARK + r"data\s*no\s*:\s*(\d+)", re.IGNORECASE | re.MULTILINE)
_MODEL = re.compile(_MARK + r"model\s*name\s*:\s*(\S+)", re.I | re.M)
_SERIAL = re.compile(_MARK + r"s/n\s*:\s*(\S+)", re.IGNORECASE | re.MULTILINE)

_DATE = (
    r"(?:(?P<iso>\d{4}-\d{2}-\d{2})[ T]+"
    r"|(?P<day>\d{1,2})\.(?P<month>\d{1,2})\.?(?P<year>\d{4})?[,\s]+)"
    r"(?P<hour>\d{1,2}):(?P<minute>\d{2})"
)
_START = re.compile(r"(?:meas-?\s*)?(?:start|beginn?)\s*:\s*" + _DATE, re.IGNORECASE)
_END = re.compile(r"(?:meas-?\s*)?(?:end|ende)\s*:\s*" + _DATE, re.IGNORECASE)

_STEP_SECONDS = {"h": 3600.0, "m": 60.0, "s": 1.0}


def _wall_clock(match: re.Match, default_year: int | None) -> pd.Timestamp | None:
    """Liest eine erkannte Datumsangabe als Ortszeit ohne Zeitzone."""
    time = f"{int(match['hour']):02d}:{match['minute']}"
    if match["iso"]:
        return pd.Timestamp(f"{match['iso']} {time}")
    year = match["year"] or default_year
    if year is None:
        return None
    return pd.Timestamp(f"{year}-{int(match['month']):02d}-{int(match['day']):02d} {time}")


def _read_dates(header: str) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    """Sucht Start und Ende im Kopf; fehlende Jahre kommen von der jeweils anderen Angabe."""
    start_match, end_match = _START.search(header), _END.search(header)
    end = _wall_clock(end_match, None) if end_match else None
    start = _wall_clock(start_match, end.year if end is not None else None) if start_match else None
    if end_match and end is None and start is not None:
        end = _wall_clock(end_match, start.year)
    if start is not None and end is not None and start > end and not start_match["iso"]:
        start = start - pd.DateOffset(years=1)
    return start, end


def parse_ftlab(text: str, name: str, tz: str = DEFAULT_TZ) -> Series:
    """Liest den Inhalt einer FTLAB-Datei.

    Args:
        text: Dateiinhalt.
        name: Name der Messreihe.
        tz: Zeitzone der Datumsangaben in der Datei.

    Returns:
        Messreihe in Bq/m³. Enthält die Datei Start oder Ende, ist der Zeitanker gesetzt.
        Stehen beide drin, gilt das Ende, und eine Abweichung landet in ``notes``. Das Ende ist
        verlässlicher, weil der erste Wert später kommt: Bei den Urlaubsdaten liegen zwischen
        Start und Ende 144,5 h, aber nur 143 Stundenwerte.

    Raises:
        EmptyMeasurementError: Die Datei enthält keine Messwerte.
        FormatError: Der Kopf ist unbrauchbar.
    """
    matches = list(_DATA_LINE.finditer(text))
    header = text[: matches[0].start()] if matches else text
    start, end = _read_dates(header)

    if not matches:
        found = [f"{label} {stamp:%d.%m.%Y %H:%M}"
                 for label, stamp in (("Start", start), ("Ende", end)) if stamp is not None]
        extra = f" Gefunden wurde nur: {', '.join(found)}." if found else ""
        raise EmptyMeasurementError(
            f"{name}: Die Datei enthält keine Messwerte.{extra}"
            " Vermutlich ist der Export unvollständig.",
            start=localize(start, tz) if start is not None else None,
            end=localize(end, tz) if end is not None else None,
        )

    values = np.array([float(m[2].replace(",", ".")) for m in matches])
    notes: list[str] = []

    unit_match = _UNIT.search(header)
    unit = normalize_unit(unit_match[1]) if unit_match else BQ_M3
    if not unit_match:
        notes.append("Keine Einheit im Dateikopf, Bq/m³ angenommen.")
    if unit == PCI_L:
        values = convert(values, PCI_L, BQ_M3)

    step_match = _STEP.search(header)
    if step_match:
        step_s = int(step_match[1]) * _STEP_SECONDS[step_match[2][0].lower()]
        if step_s <= 0:
            raise FormatError(f"{name}: Ungültiger Zeitabstand im Dateikopf.")
    else:
        step_s = DEFAULT_STEP_S
        notes.append("Kein Zeitabstand im Dateikopf, 1 h angenommen.")

    count_match = _COUNT.search(header)
    if count_match and int(count_match[1]) != values.size:
        notes.append(
            f"Dateikopf nennt {count_match[1]} Werte, gefunden wurden {values.size}."
        )

    anchor = None
    if end is not None:
        anchor = TimeAnchor("end", localize(end, tz))
    elif start is not None:
        anchor = TimeAnchor("start", localize(start, tz))
    if start is not None and end is not None:
        span_s = (localize(end, tz) - localize(start, tz)).total_seconds()
        if abs(span_s - values.size * step_s) > step_s:
            notes.append(
                f"Start und Ende passen nicht zur Anzahl der Werte: {span_s / 3600:.1f} h"
                f" gegenüber {values.size * step_s / 3600:.1f} h. Verwendet wird das Ende."
            )

    metadata = {"format": "ftlab", "source_unit": unit}
    for key, pattern in (("model", _MODEL), ("serial", _SERIAL)):
        if found := pattern.search(header):
            metadata[key] = found[1]
    return Series(name, values, step_s, anchor=anchor, metadata=metadata, notes=notes)
