"""Messreihen als CSV exportieren, etwa für eine Tabellenkalkulation."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from radonlab.core.series import DEFAULT_TZ, Flag, Series
from radonlab.core.units import BQ_M3


def series_frame(series: Series, unit: str = BQ_M3, tz: str = DEFAULT_TZ) -> pd.DataFrame:
    """Tabelle einer Messreihe: Zeit (Ortszeit und UTC, falls bekannt), Messdauer, Wert, Flags.

    Spalten: ``time_local``, ``time_utc``, ``elapsed_h``, ``value``, ``unit``, ``quantity``,
    ``saturated``, ``excluded``, ``invalid``, ``stamp``. Ausgeschlossene Werte bleiben in der
    Tabelle und sind markiert; ``excluded`` ist auch bei ungültigen Werten wahr, ``invalid`` nur bei
    diesen.
    ``stamp`` ist die Lage des Zeitstempels (``interval_end``, ``interval_start`` oder ``point``,
    siehe :class:`~radonlab.core.series.Series`). radonlab liest solche Dateien wieder ein
    (:func:`radonlab.io.loader.load_many`).
    """
    frame = pd.DataFrame({"elapsed_h": series.elapsed_h, "value": series.values_in(unit)})
    times = series.times
    if times is not None:
        frame.insert(0, "time_utc", times.strftime("%Y-%m-%d %H:%M:%S"))
        frame.insert(0, "time_local", times.tz_convert(tz).strftime("%Y-%m-%d %H:%M:%S"))
    frame["unit"] = series.display_unit(unit)
    frame["quantity"] = series.quantity
    frame["saturated"] = (series.flags & Flag.SATURATED) != 0
    frame["excluded"] = (series.flags & (Flag.EXCLUDED | Flag.INVALID)) != 0
    frame["invalid"] = (series.flags & Flag.INVALID) != 0
    frame["stamp"] = series.stamp_at
    frame.loc[~np.isfinite(frame["value"]), "value"] = np.nan
    return frame


def write_series_csv(series: Series, path: str | Path, unit: str = BQ_M3,
                     tz: str = DEFAULT_TZ) -> Path:
    """Schreibt eine Messreihe als CSV (Komma als Trenner, Punkt als Dezimalzeichen)."""
    path = Path(path)
    series_frame(series, unit, tz).to_csv(path, index=False)
    return path
