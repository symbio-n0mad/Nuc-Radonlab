"""Arbeitsbereich: alle geladenen Messreihen mit Darstellung und Auswahl.

Der Arbeitsbereich ist das gemeinsame Modell aller Ansichten. Ändert sich etwas, sendet er ein
Signal, und jede Ansicht holt sich die neuen Daten. Rechnen tut er nicht selbst.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal

from radonlab.analysis.saturation import mark_saturation
from radonlab.analysis.stats import Summary
from radonlab.core.errors import RadonlabError
from radonlab.core.series import DEFAULT_TZ, Flag, Series, TimeAnchor, epoch_seconds
from radonlab.io.loader import load
from radonlab.plotting.spec import MAX_SERIES

LINE_STYLES = ("solid", "dash", "dot")


@dataclass
class SeriesStyle:
    """Darstellung einer Reihe. ``color`` ``None`` heißt: Farbe des festen Platzes."""

    color: str | None = None
    width: float = 1.2
    line: str = "solid"
    visible: bool = True


@dataclass
class Entry:
    """Eine geladene Messreihe im Arbeitsbereich.

    Attributes:
        key: Feste Kennung, bleibt beim Umbenennen gleich.
        slot: Platz in der Farbpalette (0 bis 7).
        summary: Kennzahlen, sobald im Hintergrund berechnet.
    """

    key: int
    series: Series
    style: SeriesStyle = field(default_factory=SeriesStyle)
    slot: int = 0
    summary: Summary | None = None

    @property
    def name(self) -> str:
        return self.series.name


class Workspace(QObject):
    """Alle geladenen Messreihen, die ausgewählte Reihe und ausgesparte Zeiträume.

    Signale:
        entries_changed: Reihen hinzugefügt, entfernt oder umbenannt.
        entry_updated(key): Daten, Zeitanker oder Darstellung einer Reihe geändert.
        current_changed(key): Andere Reihe ausgewählt (``-1`` für keine).
        gaps_changed: Ausgesparte Zeiträume geändert.
    """

    entries_changed = Signal()
    entry_updated = Signal(int)
    current_changed = Signal(int)
    gaps_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._entries: dict[int, Entry] = {}
        self._next_key = 1
        self.current: int | None = None
        self.gaps: list[tuple[float, float]] = []

    # Lesen
    def entries(self) -> list[Entry]:
        """Alle Reihen in Ladereihenfolge."""
        return list(self._entries.values())

    def visible(self) -> list[Entry]:
        """Sichtbare Reihen."""
        return [entry for entry in self._entries.values() if entry.style.visible]

    def get(self, key: int) -> Entry:
        return self._entries[key]

    def current_entry(self) -> Entry | None:
        """Die ausgewählte Reihe oder, falls keine gewählt ist, die erste."""
        if self.current in self._entries:
            return self._entries[self.current]
        return next(iter(self._entries.values()), None)

    # Laden und Entfernen
    def _free_slot(self) -> tuple[int, str]:
        used = {entry.slot for entry in self._entries.values()}
        for slot in range(MAX_SERIES):
            if slot not in used:
                return slot, "solid"
        # Mehr als acht Reihen: Farben wiederholen sich, die Linienart unterscheidet.
        return len(self._entries) % MAX_SERIES, "dash"

    def add_series(self, series: Series) -> Entry:
        """Nimmt eine fertige Messreihe auf."""
        slot, line = self._free_slot()
        entry = Entry(self._next_key, series, SeriesStyle(line=line), slot)
        self._entries[entry.key] = entry
        self._next_key += 1
        if self.current is None:
            self.current = entry.key
        self.entries_changed.emit()
        return entry

    def load_files(self, paths, tz: str = DEFAULT_TZ) -> tuple[list[Entry], list[str]]:
        """Lädt Dateien wie die Kommandozeile: Format erkennen, Sättigung markieren.

        Returns:
            Neu geladene Einträge und Fehlermeldungen für Anwender.
        """
        added, errors = [], []
        for path in paths:
            try:
                series = load(Path(path), tz)
                series, _ = mark_saturation(series)
            except RadonlabError as error:
                errors.append(str(error))
                continue
            added.append(self.add_series(series))
        return added, errors

    def remove(self, key: int) -> None:
        if self._entries.pop(key, None) is None:
            return
        if self.current == key:
            self.current = next(iter(self._entries), None)
            self.current_changed.emit(self.current if self.current is not None else -1)
        self.entries_changed.emit()

    def set_current(self, key: int | None) -> None:
        if key == self.current or (key is not None and key not in self._entries):
            return
        self.current = key
        self.current_changed.emit(key if key is not None else -1)

    # Ändern
    def _update(self, key: int, series: Series | None = None, **changes) -> None:
        entry = self._entries[key]
        if series is not None:
            entry.series = series
            entry.summary = None
        for name, value in changes.items():
            setattr(entry, name, value)
        self.entry_updated.emit(key)

    def set_anchor(self, key: int, anchor: TimeAnchor | None, stamp_at: str) -> None:
        """Setzt Start oder Ende einer Reihe."""
        self._update(key, self._entries[key].series.with_anchor(anchor, stamp_at))

    def set_style(self, key: int, style: SeriesStyle, name: str | None = None) -> None:
        """Ändert Darstellung und optional den Namen."""
        entry = self._entries[key]
        renamed = name is not None and name.strip() and name.strip() != entry.name
        if renamed:
            entry.series = replace(entry.series, name=name.strip())
            if entry.summary is not None:
                entry.summary.name = name.strip()
        self._update(key, style=style)
        if renamed:
            self.entries_changed.emit()

    def set_visible(self, key: int, visible: bool) -> None:
        style = replace(self._entries[key].style, visible=visible)
        self._update(key, style=style)

    def set_summary(self, key: int, summary: Summary) -> None:
        if key in self._entries:
            self._entries[key].summary = summary
            self.entry_updated.emit(key)

    def mark_mask(self, key: int, mask: np.ndarray, exclude: bool) -> int:
        """Schließt die Werte unter ``mask`` aus (``exclude``) oder wieder ein.

        Die Rohwerte bleiben unverändert, nur die Markierung „ausgeschlossen“ ändert sich.

        Returns:
            Anzahl der betroffenen Werte.
        """
        series = self._entries[key].series
        flags = series.flags.copy()
        if exclude:
            flags[mask] |= np.uint8(Flag.EXCLUDED)
        else:
            flags[mask] &= np.uint8(~Flag.EXCLUDED & 0xFF)
        self._update(key, replace(series, flags=flags))
        return int(np.count_nonzero(mask))

    def mark_range(self, key: int, start_s: float, end_s: float, exclude: bool) -> int:
        """Schließt Werte einer Reihe im Zeitraum aus oder wieder ein.

        Args:
            key: Reihe.
            start_s: Beginn in Sekunden seit 1970 (UTC).
            end_s: Ende in Sekunden seit 1970 (UTC).
            exclude: ``True`` setzt, ``False`` entfernt die Markierung „ausgeschlossen“.

        Returns:
            Anzahl der betroffenen Werte.
        """
        series = self._entries[key].series
        times = series.mid_times
        if times is None:
            raise RadonlabError(f"{series.name}: Ohne Uhrzeit lässt sich kein Zeitraum wählen.")
        seconds = epoch_seconds(times)
        inside = (seconds >= min(start_s, end_s)) & (seconds <= max(start_s, end_s))
        return self.mark_mask(key, inside, exclude)

    def add_gap(self, start_s: float, end_s: float) -> None:
        """Spart einen Zeitraum auf der Zeitachse aus."""
        self.gaps.append((min(start_s, end_s), max(start_s, end_s)))
        self.gaps_changed.emit()

    def clear_gaps(self) -> None:
        if self.gaps:
            self.gaps.clear()
            self.gaps_changed.emit()
