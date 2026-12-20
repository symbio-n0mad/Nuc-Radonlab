"""Zeitachse für pyqtgraph mit Zeitzone und ausgesparten Zeiträumen.

pyqtgraph rechnet Datumsachsen in der Zeitzone des Rechners. Diese Achse nutzt stattdessen die
eingestellte Zeitzone (Standard Europe/Berlin) und deutsche oder englische Monatsnamen. Mit
:class:`~radonlab.plotting.gaps.AxisGaps` werden Beschriftungen zwischen gestauchter Achse
und echter Zeit umgerechnet.

Unter den Ticks steht auf Wunsch eine Beschriftung mit dem sichtbaren Datum und dem Format der
Uhrzeit (:func:`axis_caption`). Weit hineingezoomt ist sonst kein Datum mehr zu sehen, und
„12:05“ ließe sich auch als Minuten und Sekunden lesen.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QTimer

from radonlab.core.i18n import month_names, weekday_names
from radonlab.plotting.gaps import AxisGaps


def _date_range(first: datetime, last: datetime, lang: str) -> str:
    """Datum oder Datumsbereich, so knapp wie eindeutig möglich."""
    months = month_names(lang)
    if lang == "de":
        if first.date() == last.date():
            return f"{weekday_names(lang)[first.weekday()]} {first:%d.%m.%Y}"
        if (first.year, first.month) == (last.year, last.month):
            return f"{first.day}.–{last:%d.%m.%Y}"
        if first.year == last.year:
            return f"{first.day}.{first.month}.–{last.day}.{last.month}.{last.year}"
        return f"{first.day}.{first.month}.{first.year}–{last.day}.{last.month}.{last.year}"
    if first.date() == last.date():
        return (f"{weekday_names(lang)[first.weekday()]} {first.day} {months[first.month - 1]} "
                f"{first.year}")
    if (first.year, first.month) == (last.year, last.month):
        return f"{first.day}–{last.day} {months[last.month - 1]} {last.year}"
    if first.year == last.year:
        return (f"{first.day} {months[first.month - 1]} – {last.day} {months[last.month - 1]} "
                f"{last.year}")
    return (f"{first.day} {months[first.month - 1]} {first.year} – "
            f"{last.day} {months[last.month - 1]} {last.year}")


def axis_caption(first: datetime, last: datetime, formats: list[str], lang: str = "de") -> str:
    """Beschriftung unter der Zeitachse: sichtbares Datum und Format der Uhrzeit.

    Args:
        first, last: Anfang und Ende des sichtbaren Bereichs in Ortszeit.
        formats: strftime-Formate der Ticks, das feinste zuletzt.
        lang: ``de`` oder ``en``.
    """
    text = _date_range(first, last, lang)
    fine = formats[-1] if formats else ""
    if "%S" in fine:
        clock = "hh:mm:ss"
    elif "%H" in fine:
        clock = "hh:mm"
    else:
        return text
    return f"{text} · {'Uhrzeit' if lang == 'de' else 'time'} {clock}"


class TimeAxis(pg.DateAxisItem):
    """Datumsachse mit fester Zeitzone und Aussparungen.

    Mit ``caption`` steht darunter das sichtbare Datum samt Format der Uhrzeit.
    """

    def __init__(self, tz: str, gaps: AxisGaps | None = None, lang: str = "de",
                 caption: bool = False) -> None:
        super().__init__(orientation="bottom")
        self.tz = ZoneInfo(tz)
        self.gaps = gaps or AxisGaps()
        self.lang = lang
        self.caption = caption
        self.caption_text = ""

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
        if self.caption:
            self._update_caption(real_min, real_max)
        return result

    def _update_caption(self, real_min: float, real_max: float) -> None:
        try:
            first = datetime.fromtimestamp(real_min, self.tz)
            last = datetime.fromtimestamp(real_max, self.tz)
        except (OverflowError, OSError, ValueError):
            return
        formats = [spec.format for spec in self.zoomLevel.tickSpecs]
        text = axis_caption(first, last, formats, self.lang)
        if text != self.caption_text:
            self.caption_text = text
            # Nicht mitten im Zeichnen: setLabel ändert die Höhe der Achse.
            QTimer.singleShot(0, self._apply_caption)

    def _apply_caption(self) -> None:
        try:
            self.setLabel(self.caption_text)
        except RuntimeError:  # Achse inzwischen ersetzt und gelöscht
            pass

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
