r"""Ausgesparte Zeiträume auf der Zeitachse.

Ein ausgesparter Zeitraum, etwa ein Urlaub, wird aus der Achse herausgeschnitten: Alles danach
rückt um seine Länge nach links. Mit den Lücken :math:`[a_i, b_i)` (sortiert, ohne Überlappung)
und den Längen :math:`L_i = b_i - a_i` gilt für einen Zeitpunkt :math:`t` außerhalb der Lücken

.. math::

   t' = t - \sum_{i:\,b_i \le t} L_i

Zeitpunkte innerhalb einer Lücke fallen auf die Schnittstelle und werden nicht gezeichnet. Die
Umkehrung :meth:`AxisGaps.expand` braucht die Achsenbeschriftung, die echte Daten zeigt.
Alle Zeiten sind Sekunden seit 1970 (UTC).
"""

from __future__ import annotations

import numpy as np


class AxisGaps:
    """Menge ausgesparter Zeiträume mit Umrechnung zwischen echter und gestauchter Zeit."""

    def __init__(self, ranges=()) -> None:
        merged: list[list[float]] = []
        for start, end in sorted((min(a, b), max(a, b)) for a, b in ranges):
            if end <= start:
                continue
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        self.starts = np.array([item[0] for item in merged], dtype=float)
        self.ends = np.array([item[1] for item in merged], dtype=float)
        self._before = np.concatenate(([0.0], np.cumsum(self.ends - self.starts)))

    @property
    def ranges(self) -> list[tuple[float, float]]:
        """Die Lücken als Liste ``(beginn, ende)``."""
        return list(zip(self.starts.tolist(), self.ends.tolist(), strict=True))

    def __bool__(self) -> bool:
        return bool(self.starts.size)

    def _gap_index(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        index = np.searchsorted(self.starts, x, side="right") - 1
        inside = (index >= 0) & (x < self.ends[np.maximum(index, 0)])
        return index, inside

    def hidden(self, x) -> np.ndarray:
        """Wahr für Zeitpunkte innerhalb einer Lücke."""
        x = np.asarray(x, dtype=float)
        if not self:
            return np.zeros(x.shape, dtype=bool)
        return self._gap_index(x)[1]

    def compress(self, x) -> np.ndarray:
        """Echte Zeit → gestauchte Achsenposition."""
        x = np.asarray(x, dtype=float)
        if not self:
            return x.copy()
        index, inside = self._gap_index(x)
        full_before = np.where(inside, index, index + 1)
        shifted = x - self._before[full_before]
        at_cut = self.starts[np.maximum(index, 0)] - self._before[np.maximum(index, 0)]
        return np.where(inside, at_cut, shifted)

    def cuts(self) -> np.ndarray:
        """Achsenpositionen der Schnittstellen."""
        return self.starts - self._before[:-1]

    def expand(self, x) -> np.ndarray:
        """Gestauchte Achsenposition → echte Zeit."""
        x = np.asarray(x, dtype=float)
        if not self:
            return x.copy()
        return x + self._before[np.searchsorted(self.cuts(), x, side="right")]
