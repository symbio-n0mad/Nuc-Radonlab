"""Erkennung der Gerätesättigung.

Ist die Konzentration zu hoch, zeigt das Gerät einen konstanten Höchstwert. Solche Werte
sind nur **Untergrenzen** für die wahre Konzentration.

Normale Messwerte rauschen durch die Zählstatistik: In ``messwerte_buero.txt`` (5944 Werte)
stehen nie mehr als 3 gleiche Werte hintereinander. Ein langes, völlig rauschfreies Plateau
ist also ein sicheres Zeichen. Als gesättigt gilt darum eine Folge mit

* mindestens ``min_run`` exakt gleichen Werten,
* einem Wert größer null,
* einem Wert von mindestens 95 % des Maximums der Messreihe.

Die letzte Bedingung trennt die Sättigung von einem bloßen Hänger auf niedrigem Niveau.

Ist ein Plateau gefunden, zählt **jeder** Wert auf dessen Höhe als gesättigt, auch einzelne.
Das ist nötig, weil der Wert beim Verlassen der Sättigung flackert; in
``HWZ-hermetisch-Fass.txt`` lauten die letzten Werte 3696, 3591, 3696, 3478, 3696.

Das RD200 begrenzt bei :data:`RD200_LIMIT_BQ_M3` (99,9 pCi/L). Diese Grenze gilt für RD200-Daten
automatisch, auch ohne Plateau. Ein abweichender Sättigungswert lässt sich als ``level`` angeben.

Werte knapp unter der Grenze werden nicht markiert. Ob sie noch verlässlich sind, ist offen;
Fits lassen deshalb einen Abstand zur Sättigung (siehe Projektplan, Etappe E6).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from radonlab.core.quantities import quantity
from radonlab.core.series import Flag, Series

DEFAULT_MIN_RUN = 6
TOP_FRACTION = 0.95
#: Anzeigegrenze des RD200, abgelesen aus ``HWZ-hermetisch-Fass.txt``.
RD200_LIMIT_BQ_M3 = 3696.0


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
        min_run: Mindestlänge eines Plateaus.
        level: Bekannter Sättigungswert des Geräts in der Einheit von ``values``. Werte ab
            dieser Höhe gelten immer als gesättigt. Ein tieferes Plateau senkt die Schwelle.

    Returns:
        Gefundene Abschnitte in zeitlicher Reihenfolge.
    """
    values = np.asarray(values, dtype=float)
    if values.size == 0 or not np.isfinite(values).any():
        return []

    top = TOP_FRACTION * np.nanmax(values)
    plateaus = [
        float(values[start])
        for start, stop in _equal_runs(values)
        if stop - start >= min_run and values[start] > 0 and values[start] >= top
    ]
    limits = plateaus + ([level] if level is not None else [])
    if not limits:
        return []

    at_limit = np.nan_to_num(values, nan=-np.inf) >= min(limits)
    return [
        SaturationRun(start, stop, float(values[start:stop].max()))
        for start, stop in _equal_runs(at_limit)
        if at_limit[start]
    ]


def _is_rd200(series: Series) -> bool:
    """Prüft, ob eine Radon-Messreihe von einem RD200 stammt."""
    model = str(series.metadata.get("model", "")).upper()
    return series.quantity == "radon" and model.startswith("RD200")


def _mark_limits(series: Series) -> tuple[Series, list[SaturationRun]]:
    """Markiert Werte auf den Grenzen des Messbereichs einer Größe.

    Wetterdaten des DWD bleiben unmarkiert: Dort ist eine Feuchte von 100 % ein echter Messwert
    (Nebel), keine Grenze eines Sensors.
    """
    if series.metadata.get("format") == "dwd":
        return series, []
    limits = quantity(series.quantity)
    values = np.nan_to_num(series.values, nan=np.inf if limits.lower is not None else -np.inf)
    at_limit = np.zeros(values.size, dtype=bool)
    if limits.upper is not None:
        at_limit |= np.nan_to_num(series.values, nan=-np.inf) >= limits.upper
    if limits.lower is not None:
        at_limit |= values <= limits.lower
    runs = [SaturationRun(start, stop, float(series.values[start]))
            for start, stop in _equal_runs(at_limit) if at_limit[start]]
    flags = series.flags.copy()
    flags[at_limit] |= np.uint8(Flag.SATURATED)
    return replace(series, flags=flags), runs


def mark_saturation(
    series: Series, min_run: int = DEFAULT_MIN_RUN, level: float | None = None
) -> tuple[Series, list[SaturationRun]]:
    """Setzt :attr:`Flag.SATURATED <radonlab.core.series.Flag.SATURATED>` in einer Kopie.

    Andere Größen als Radon werden nur an den Grenzen ihres Messbereichs markiert (siehe
    :mod:`radonlab.core.quantities`), etwa eine Feuchte von 100 %. Die Plateau-Regel gilt dort
    nicht, denn eine gleichbleibende Temperatur ist keine Sättigung.

    Args:
        series: Messreihe.
        min_run: Mindestlänge eines Plateaus.
        level: Sättigungswert. Ohne Angabe gilt bei RD200-Daten :data:`RD200_LIMIT_BQ_M3`.

    Returns:
        Die Kopie der Messreihe und die gefundenen Abschnitte. Die Rohwerte bleiben gleich.
    """
    if series.quantity != "radon":
        return _mark_limits(series)
    if level is None and _is_rd200(series):
        level = RD200_LIMIT_BQ_M3
    runs = detect_saturation(series.values, min_run, level)
    flags = series.flags.copy()
    for run in runs:
        flags[run.start : run.stop] |= np.uint8(Flag.SATURATED)
    return replace(series, flags=flags), runs
