"""Zeitachse für pyqtgraph mit Zeitzone und ausgesparten Zeiträumen.

pyqtgraph rechnet Datumsachsen in der Zeitzone des Rechners. Diese Achse nutzt stattdessen die
eingestellte Zeitzone (Standard Europe/Berlin) und deutsche oder englische Monatsnamen. Mit
:class:`~radonlab.plotting.gaps.AxisGaps` werden Beschriftungen zwischen gestauchter Achse
und echter Zeit umgerechnet.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pyqtgraph as pg

from radonlab.core.i18n import month_names, weekday_names
from radonlab.plotting.gaps import AxisGaps


class TimeAxis(pg.DateAxisItem):
    """Datumsachse mit fester Zeitzone und Aussparungen."""

    def __init__(self, tz: str, gaps: AxisGaps | None = None, lang: str = "de") -> None:
        super().__init__(orientation="bottom")
        self.tz = ZoneInfo(tz)
        self.gaps = gaps or AxisGaps()
        self.lang = lang

    def configure(self, tz: str, gaps: AxisGaps, lang: str) -> None:
        self.tz, self.gaps, self.lang = ZoneInfo(tz), gaps, lang
        self.picture = None
        self.update()

    def tickValues(self, minVal, maxVal, size):  # noqa: N802, N803 - Qt-Namensschema
        real_min, real_max = (float(value) for value in self.gaps.expand([minVal, maxVal]))
        middle = datetime.fromtimestamp((real_min + real_max) / 2, self.tz)
        used = middle.utcoffset().total_seconds()
        # pyqtgraph erwartet den Versatz in Sekunden westlich von UTC.
        self.utcOffset = -used
        self.setZoomLevelForDensity((maxVal - minVal) / max(size, 1))
        result = []
        for spacing, ticks in self.zoomLevel.tickValues(real_min, real_max,
                                                        minSpc=self.minSpacing):
            ticks = np.asarray(ticks, dtype=float)
            if spacing >= 3600:
                ticks = ticks + used - self._offsets(ticks)
            ticks = ticks[~self.gaps.hidden(ticks)]
            result.append((spacing, self.gaps.compress(ticks).tolist()))
        return result

    def _offsets(self, seconds: np.ndarray) -> np.ndarray:
        """Versatz zu UTC je Zeitpunkt. pyqtgraph setzt alle Ticks mit einem Versatz; über
        die Zeitumstellung hinweg lägen Monatsanfänge sonst eine Stunde daneben."""
        return np.array([datetime.fromtimestamp(float(value), self.tz).utcoffset().total_seconds()
                         for value in seconds])

    def tickStrings(self, values, scale, spacing):  # noqa: N802 - Qt-Namensschema
        spec = next((item for item in self.zoomLevel.tickSpecs if item.spacing == spacing), None)
        pattern = spec.format if spec is not None else "%d.%m.%Y %H:%M"
        months = month_names(self.lang)
        days = weekday_names(self.lang)
        labels = []
        for value in self.gaps.expand(values):
            try:
                moment = datetime.fromtimestamp(float(value), self.tz)
            except (OverflowError, OSError, ValueError):
                labels.append("")
                continue
            local = pattern.replace("%b", months[moment.month - 1]).replace(
                "%a", days[moment.weekday()])
            text = moment.strftime(local)
            if "%f" in pattern:
                text = text[:-3]
            elif "%Y" in pattern:
                text = text.lstrip("0")
            labels.append(text)
        return labels

    def real_time(self, x: float) -> datetime:
        """Echte Ortszeit zu einer Achsenposition."""
        return datetime.fromtimestamp(float(self.gaps.expand([x])[0]), self.tz)
