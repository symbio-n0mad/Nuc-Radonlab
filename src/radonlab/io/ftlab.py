r"""Parser für das Textformat ``FTLAB RADON DATA FILE``.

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
großzügig erkannt: ``Meas-End:``, ``Ende:``, ``Messende:``, ``Start:`` oder ``Beginn:``, in
deutscher Schreibweise (``28.7.2025, 12:03``, auch mit zweistelligem Jahr ``28.7.25``) oder als
ISO-Datum. Wörter wie „Neustart:“ zählen nicht. Eine Angabe ohne Jahr (``29.7 18:15``) übernimmt
das Jahr der anderen Angabe; liegt der Start dann nach dem Ende, war ein Jahreswechsel dazwischen.
Eine Angabe, die sich nicht lesen lässt, steht als Hinweis in ``notes``. Alle Kopfzeilen dürfen mit
``#`` oder ``;`` beginnen.

Von Hand notiert ist meist die Uhrzeit des Auslesens, nicht das Ende des letzten Stundenwerts. Das
Gerät schließt einen Stundenwert nach jeder vollen Stunde Laufzeit ab. Stehen Start und Ende in der
Datei, wird das Ende darum auf :math:`t_\mathrm{Start} + k\,\Delta t` mit
:math:`k = \lfloor (t_\mathrm{Ende} - t_\mathrm{Start}) / \Delta t \rfloor` zurückgesetzt, sofern
:math:`k` höchstens zwei Werte über der Anzahl liegt. Bei den Urlaubsdaten (Start 29.7. 18:15,
Ende 4.8. 18:44, 143 Werte) endet der letzte Wert so um 18:15 statt 18:44; ein Wert fehlt, und zwar
vermutlich am Anfang.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from radonlab.core.durations import format_hours
from radonlab.core.errors import EmptyMeasurementError, FormatError
from radonlab.core.series import DEFAULT_TZ, Series, TimeAnchor, localize
from radonlab.core.units import BQ_M3, PCI_L, convert, normalize_unit

DEFAULT_STEP_S = 3600.0

_DATA_LINE = re.compile(r"^\s*(\d+)\s*\)\s*(-?\d+(?:[.,]\d+)?)\s*$", re.MULTILINE)
_MARK = r"^[\s#;]*"  # Kopfzeilen dürfen mit # oder ; auskommentiert sein.
_UNIT = re.compile(_MARK + r"unit\s*:\s*(\S+)", re.IGNORECASE | re.MULTILINE)
_STEP = re.compile(r"time\s*step\s*:\s*(\d+)\s*(days?|d|hours?|h|minutes?|min|m|seconds?|sec|s)\b",
                   re.I)
_STEP_TEXT = re.compile(_MARK + r"time\s*step\s*:[ \t]*([^;\n]*)", re.I | re.M)
_COUNT = re.compile(_MARK + r"data\s*no\s*:\s*(\d+)", re.IGNORECASE | re.MULTILINE)
_MODEL = re.compile(_MARK + r"model\s*name\s*:\s*(\S+)", re.I | re.M)
_SERIAL = re.compile(_MARK + r"s/n\s*:\s*(\S+)", re.IGNORECASE | re.MULTILINE)

_DATE = (
    r"(?:(?P<iso>\d{4}-\d{2}-\d{2})[ T]+"
    r"|(?P<day>\d{1,2})\.(?P<month>\d{1,2})\.?(?P<year>\d{4}|\d{2}(?!:))?[,\s]+)"
    r"(?P<hour>\d{1,2}):(?P<minute>\d{2})"
)
_START_WORD = r"\b(?:meas-?\s*|mess-?)?(?:start|beginn?)\s*:"
_END_WORD = r"\b(?:meas-?\s*|mess-?)?(?:end|ende)\s*:"
_START = re.compile(_START_WORD + r"\s*" + _DATE, re.IGNORECASE)
_END = re.compile(_END_WORD + r"\s*" + _DATE, re.IGNORECASE)
_START_TEXT = re.compile(_START_WORD + r"[ \t]*([^;\n]*)", re.IGNORECASE)
_END_TEXT = re.compile(_END_WORD + r"[ \t]*([^;\n]*)", re.IGNORECASE)

_STEP_SECONDS = {"d": 86400.0, "h": 3600.0, "m": 60.0, "s": 1.0}
#: So viele Werte darf die Laufzeit zwischen Start und Ende über der Anzahl liegen, damit das Ende
#: auf volle Stunden seit dem Start gesetzt wird (wie bei der Historie aus dem Gerät).
SNAP_TOLERANCE = 2


def _wall_clock(match: re.Match, default_year: int | None) -> pd.Timestamp | None:
    """Liest eine erkannte Datumsangabe als Ortszeit ohne Zeitzone."""
    time = f"{int(match['hour']):02d}:{match['minute']}"
    if match["iso"]:
        return pd.Timestamp(f"{match['iso']} {time}")
    year = match["year"] or default_year
    if year is None:
        return None
    if len(str(year)) == 2:
        year = 2000 + int(year)
    return pd.Timestamp(f"{year}-{int(match['month']):02d}-{int(match['day']):02d} {time}")


def _read_dates(header: str) -> tuple[pd.Timestamp | None, pd.Timestamp | None, list[str]]:
    """Sucht Start und Ende im Kopf; fehlende Jahre kommen von der jeweils anderen Angabe.

    Returns:
        Start, Ende (Ortszeit ohne Zeitzone oder ``None``) und Hinweise zu Angaben, die sich nicht
        verwenden ließen.
    """
    start_match, end_match = _START.search(header), _END.search(header)
    end = _wall_clock(end_match, None) if end_match else None
    start = _wall_clock(start_match, end.year if end is not None else None) if start_match else None
    start_borrowed = start is not None and not start_match["iso"] and not start_match["year"]
    end_borrowed = False
    if end_match and end is None and start is not None:
        end = _wall_clock(end_match, start.year)
        end_borrowed = True
    if start is not None and end is not None and start > end:
        # Jahreswechsel: Die Angabe, deren Jahr übernommen wurde, liegt im anderen Jahr.
        if end_borrowed:
            end = end + pd.DateOffset(years=1)
        elif start_borrowed:
            start = start - pd.DateOffset(years=1)
    notes = []
    for label, match, found, pattern in (("Start", start_match, start, _START_TEXT),
                                         ("Ende", end_match, end, _END_TEXT)):
        if found is not None:
            continue
        loose = pattern.search(header)
        if match is not None:
            notes.append(f"{label} „{loose[1].strip() if loose else ''}“ ohne Jahr; die andere "
                         "Angabe nennt auch keines. Ignoriert.")
        elif loose is not None:
            notes.append(f"{label} „{loose[1].strip()}“ ist keine lesbare Zeitangabe "
                         "(Beispiel: 28.7.2025, 12:03). Ignoriert.")
    return start, end, notes


_EXACT_END = re.compile(r"^#\s*meas_end_utc:\s*(\S+)", re.MULTILINE)


def parse_ftlab(text: str, name: str, tz: str = DEFAULT_TZ) -> Series:
    """Liest den Inhalt einer FTLAB-Datei.

    Args:
        text: Dateiinhalt.
        name: Name der Messreihe.
        tz: Zeitzone der Datumsangaben in der Datei.

    Returns:
        Messreihe in Bq/m³. Enthält die Datei Start oder Ende, ist der Zeitanker gesetzt.
        Stehen beide drin, gilt das Ende, auf volle Stunden seit dem Start zurückgesetzt (siehe
        Modulbeschreibung); das und jede Abweichung landen in ``notes``.

    Raises:
        EmptyMeasurementError: Die Datei enthält keine Messwerte.
        FormatError: Der Kopf ist unbrauchbar.
    """
    matches = list(_DATA_LINE.finditer(text))
    header = text[: matches[0].start()] if matches else text
    start, end, date_notes = _read_dates(header)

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
    notes: list[str] = list(date_notes)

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
        step_text = _STEP_TEXT.search(header)
        if step_text and step_text[1].strip():
            notes.append(f"Zeitabstand „{step_text[1].strip()}“ im Dateikopf nicht lesbar, "
                         "1 h angenommen.")
        else:
            notes.append("Kein Zeitabstand im Dateikopf, 1 h angenommen.")

    count_match = _COUNT.search(header)
    if count_match and int(count_match[1]) != values.size:
        notes.append(
            f"Dateikopf nennt {count_match[1]} Werte, gefunden wurden {values.size}."
        )

    anchor = None
    exact_end = _EXACT_END.search(header)  # von radonlab geschrieben, eindeutig in UTC
    if exact_end:
        anchor = TimeAnchor("end", pd.Timestamp(exact_end[1]).tz_convert("UTC"))
    elif end is not None:
        anchor = TimeAnchor("end", localize(end, tz))
    elif start is not None:
        anchor = TimeAnchor("start", localize(start, tz))
    if start is not None and end is not None:
        begin = localize(start, tz)
        span_s = (anchor.when - begin).total_seconds()
        full = int(np.floor(span_s / step_s)) if span_s >= 0 else -1
        if values.size <= full <= values.size + SNAP_TOLERANCE:
            snapped = (begin.tz_convert("UTC") + pd.Timedelta(seconds=full * step_s)).tz_convert(tz)
            if snapped != anchor.when:
                missing = ""
                if full > values.size:
                    missing = (f" Die Laufzeit ergibt {full} Werte, die Datei enthält "
                               f"{values.size}; die fehlenden liegen vermutlich am Anfang.")
                notes.append(
                    f"Ende {anchor.when:%d.%m.%Y %H:%M} auf {snapped:%d.%m.%Y %H:%M} gesetzt "
                    f"(Start + {full} × {format_hours(step_s / 3600)} Laufzeit): Notiert ist "
                    "meist die Uhrzeit des Auslesens, der letzte Wert endet mit der letzten vollen "
                    f"Stunde.{missing}"
                )
                anchor = TimeAnchor("end", snapped)
        elif abs(span_s - values.size * step_s) > step_s:
            notes.append(
                f"Start und Ende passen nicht zur Anzahl der Werte: {span_s / 3600:.1f} h"
                f" gegenüber {values.size * step_s / 3600:.1f} h. Verwendet wird das Ende."
            )

    metadata = {"format": "ftlab", "source_unit": unit}
    for key, pattern in (("model", _MODEL), ("serial", _SERIAL)):
        if found := pattern.search(header):
            metadata[key] = found[1]
    return Series(name, values, step_s, anchor=anchor, metadata=metadata, notes=notes)
