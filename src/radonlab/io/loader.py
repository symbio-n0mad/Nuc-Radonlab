"""Einheitlicher Einstieg zum Laden von Dateien: :func:`load` erkennt das Format selbst."""

from __future__ import annotations

import re
from pathlib import Path

from radonlab.core.errors import FormatError, RadonlabError
from radonlab.core.series import DEFAULT_TZ, Series
from radonlab.io.ftlab import parse_ftlab
from radonlab.io.module_dump import parse_module_dump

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
    if _MODULE_HINT.search(text):
        series = parse_module_dump(text, path.stem)
    elif _FTLAB_HINT.search(text):
        series = parse_ftlab(text, path.stem, tz)
    else:
        raise FormatError(f"{path.name}: Unbekanntes Dateiformat.")
    series.source = path
    return series
