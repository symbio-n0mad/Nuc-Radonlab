"""Einheitlicher Einstieg zum Laden von Dateien: :func:`load` erkennt das Format selbst."""

from __future__ import annotations

import io
import re
from pathlib import Path

import numpy as np
import pandas as pd

from radonlab.core.errors import FormatError, RadonlabError
from radonlab.core.series import DEFAULT_TZ, Flag, Series, TimeAnchor
from radonlab.core.units import BQ_M3, convert
from radonlab.device.logger import is_live_log, read_live_log
from radonlab.io.ftlab import parse_ftlab
from radonlab.io.module_dump import parse_module_dump
from radonlab.io.table import ImportProfile, read_table

_MODULE_HINT = re.compile(r"""['"](values_bq_m3|serial)['"]""")
_FTLAB_HINT = re.compile(r"FTLAB|^\s*\d+\s*\)|^\s*;?\s*(start|ende?)\s*:", re.I | re.M)


def read_text(path: Path) -> str:
    """Liest eine Textdatei; ältere Exporte können Latin-1 statt UTF-8 sein."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="latin-1")
    except OSError as error:
        raise RadonlabError(f"{path}: Datei nicht lesbar ({error.strerror}).") from None


def load(path: str | Path, tz: str = DEFAULT_TZ) -> Series:
    """Lädt eine Messdatei.

    Args:
        path: Pfad zur Datei.
        tz: Zeitzone der Datumsangaben in der Datei.

    Returns:
        Die Messreihe, benannt nach dem Dateinamen.

    Raises:
        RadonlabError: Die Datei ist nicht lesbar oder enthält keine Messreihe.
    """
    path = Path(path)
    text = read_text(path)
    if is_live_log(text):
        series = read_live_log(text, path.stem)[0]
    elif _MODULE_HINT.search(text):
        series = parse_module_dump(text, path.stem)
    elif _FTLAB_HINT.search(text):
        series = parse_ftlab(text, path.stem, tz)
    else:
        raise FormatError(f"{path.name}: Unbekanntes Dateiformat.")
    series.source = path
    return series


_EXPORT_HEADER = re.compile(r"^(time_local,time_utc,)?elapsed_h,value,unit")


def _parse_export(text: str, name: str) -> Series:
    """Liest eine mit :func:`radonlab.io.export.write_series_csv` geschriebene Datei."""
    frame = pd.read_csv(io.StringIO(text))
    unit = str(frame["unit"].iloc[0])
    kind = str(frame["quantity"].iloc[0]) if "quantity" in frame else "radon"
    values = frame["value"].to_numpy(dtype=float)
    if kind == "radon":
        values = convert(values, unit, BQ_M3)
        unit = BQ_M3
    elapsed = frame["elapsed_h"].to_numpy(dtype=float)
    if elapsed.size > 1:
        step_h = float(np.median(np.diff(elapsed)))
    else:  # Ein einzelner Wert: Bei Stempel am Intervallende ist elapsed_h der Abstand.
        step_h = float(elapsed[0]) if elapsed.size and elapsed[0] > 0 else 1.0
    flags = np.zeros(values.size, dtype=np.uint8)
    if "saturated" in frame:
        flags[frame["saturated"].astype(bool).to_numpy()] |= np.uint8(Flag.SATURATED)
    invalid = frame["invalid"].astype(bool).to_numpy() if "invalid" in frame else \
        np.zeros(values.size, dtype=bool)
    flags[invalid] |= np.uint8(Flag.INVALID)
    if "excluded" in frame:
        flags[frame["excluded"].astype(bool).to_numpy() & ~invalid] |= np.uint8(Flag.EXCLUDED)
    stamp_at = "interval_end" if elapsed.size and elapsed[0] > 0 else "interval_start"
    if "stamp" in frame and str(frame["stamp"].iloc[0]) in ("interval_end", "interval_start",
                                                            "point"):
        stamp_at = str(frame["stamp"].iloc[0])
    anchor = None
    if "time_utc" in frame:
        first = pd.Timestamp(frame["time_utc"].iloc[0], tz="UTC")
        start = first - pd.Timedelta(hours=elapsed[0])
        anchor = TimeAnchor("start", start)
    return Series(name, values, step_h * 3600, quantity=kind, unit=unit, anchor=anchor,
                  stamp_at=stamp_at, flags=flags, metadata={"format": "radonlab-csv"})


def looks_like_table(path: str | Path) -> bool:
    """Wahr, wenn eine Datei kein bekanntes Radonformat ist, aber nach Tabelle aussieht."""
    try:
        text = read_text(Path(path))
    except RadonlabError:
        return False
    if (_MODULE_HINT.search(text) or _FTLAB_HINT.search(text) or _EXPORT_HEADER.search(text)
            or is_live_log(text)):
        return False
    lines = [line for line in text.splitlines()[:20] if line.strip()]
    return len(lines) >= 2 and sum(any(ch.isdigit() for ch in line) for line in lines) >= 2


def load_many(path: str | Path, tz: str = DEFAULT_TZ,
              profile: ImportProfile | None = None) -> list[Series]:
    """Lädt eine Datei mit einer oder mehreren Messreihen.

    * RadonEYE-Formate und eigene CSV-Exporte: eine Reihe.
    * Sensortabellen: eine Reihe je Spalte, nach ``profile``
      (siehe :mod:`radonlab.io.table`).

    Raises:
        RadonlabError: Unbekanntes Format ohne Profil, oder die Datei passt nicht.
    """
    path = Path(path)
    text = read_text(path)
    if is_live_log(text):
        result = read_live_log(text, path.stem)
        for series in result:
            series.source = path
        return result
    if _EXPORT_HEADER.search(text):
        series = _parse_export(text, path.stem)
        series.source = path
        return [series]
    if profile is not None and not (_MODULE_HINT.search(text) or _FTLAB_HINT.search(text)):
        result = read_table(text, profile, path.stem)
        for series in result:
            series.source = path
        return result
    try:
        return [load(path, tz)]
    except FormatError as error:
        if "Unbekanntes Dateiformat" in str(error):
            raise FormatError(f"{path.name}: Unbekanntes Dateiformat. Sensortabellen lassen sich "
                              "mit einem Sensorprofil (--profile) oder dem Import-Assistenten "
                              "der Oberfläche lesen.") from None
        raise
