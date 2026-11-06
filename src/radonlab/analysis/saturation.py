"""Erkennung der Gerätesättigung.

Ist die Konzentration zu hoch, zeigt das Gerät einen konstanten Höchstwert. Solche Werte
sind nur **Untergrenzen** für die wahre Konzentration.

Normale Messwerte rauschen durch die Zählstatistik: In ``messwerte_buero.txt`` (5944 Werte)
stehen nie mehr als 3 gleiche Werte hintereinander. Ein langes, völlig rauschfreies Plateau
ist also ein sicheres Zeichen. Als gesättigt gilt darum eine Folge mit

* mindestens ``min_run`` exakt gleichen Werten,
* einem Wert größer null,
* einem Wert von mindestens 95 % des Maximums der Messreihe.

Die letzte Bedingung trennt die Sättigung von einem bloßen Hänger auf niedrigem Niveau. Ist
der Sättigungswert des Geräts bekannt, gilt stattdessen jeder Wert ab diesem ``level``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from radonlab.core.series import Flag, Series

DEFAULT_MIN_RUN = 6
TOP_FRACTION = 0.95


@dataclass(frozen=True)
class SaturationRun:
    """Ein gesättigter Abschnitt: Indizes ``start`` bis ausschließlich ``stop``."""

    start: int
    stop: int
    level: float

    def __len__(self) -> int:
        return self.stop - self.start


def _equal_runs(values: np.ndarray) -> list[tuple[int, int]]:
    """Liefert alle Abschnitte gleicher aufeinanderfolgender Werte als (start, stop)."""
    breaks = np.flatnonzero(values[1:] != values[:-1]) + 1
    edges = np.concatenate(([0], breaks, [values.size]))
    return list(zip(edges[:-1].tolist(), edges[1:].tolist(), strict=True))


def detect_saturation(
    values: np.ndarray, min_run: int = DEFAULT_MIN_RUN, level: float | None = None
) -> list[SaturationRun]:
    """Sucht gesättigte Abschnitte.

    Args:
        values: Messwerte.
        min_run: Mindestlänge eines Plateaus. Wird ignoriert, wenn ``level`` gesetzt ist.
        level: Bekannter Sättigungswert des Geräts in der Einheit von ``values``.

    Returns:
        Gefundene Abschnitte in zeitlicher Reihenfolge.
    """
    values = np.asarray(values, dtype=float)
    if values.size == 0 or not np.isfinite(values).any():
        return []

    if level is not None:
        at_limit = np.nan_to_num(values, nan=-np.inf) >= level
        return [
            SaturationRun(start, stop, float(values[start:stop].max()))
            for start, stop in _equal_runs(at_limit)
            if at_limit[start]
        ]

    top = TOP_FRACTION * np.nanmax(values)
    return [
        SaturationRun(start, stop, float(values[start]))
        for start, stop in _equal_runs(values)
        if stop - start >= min_run and values[start] > 0 and values[start] >= top
    ]


def mark_saturation(
    series: Series, min_run: int = DEFAULT_MIN_RUN, level: float | None = None
) -> tuple[Series, list[SaturationRun]]:
    """Setzt :attr:`Flag.SATURATED <radonlab.core.series.Flag.SATURATED>` in einer Kopie.

    Returns:
        Die Kopie der Messreihe und die gefundenen Abschnitte. Die Rohwerte bleiben gleich.
    """
    runs = detect_saturation(series.values, min_run, level)
    flags = series.flags.copy()
    for run in runs:
        flags[run.start : run.stop] |= np.uint8(Flag.SATURATED)
    return replace(series, flags=flags), runs
