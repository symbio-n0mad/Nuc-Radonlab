"""Arbeitsbereich: alle geladenen Messreihen mit Darstellung und Auswahl.

Der Arbeitsbereich ist das gemeinsame Modell aller Ansichten. Ändert sich etwas, sendet er ein
Signal, und jede Ansicht holt sich die neuen Daten. Rechnen tut er nicht selbst.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6.QtCore import QObject, Signal

from radonlab.analysis.saturation import mark_saturation
from radonlab.analysis.stats import Summary
from radonlab.core.errors import EmptyMeasurementError, RadonlabError
from radonlab.core.series import DEFAULT_TZ, Flag, Series, TimeAnchor, epoch_seconds
from radonlab.io.loader import load_many
from radonlab.io.session import (
    Annotation,
    Event,
    Session,
    SessionEntry,
    event_from_empty_file,
)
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
    comment: str = ""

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
        diary_changed: Tagebuch oder angeheftete Notizen geändert.
        notes_changed: Notizen der Sitzung oder ein Kommentar geändert.
        modified: Irgendetwas wurde geändert, das in der Sitzung gespeichert wird.
    """

    entries_changed = Signal()
    entry_updated = Signal(int)
    current_changed = Signal(int)
    gaps_changed = Signal()
    diary_changed = Signal()
    notes_changed = Signal()
    modified = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._entries: dict[int, Entry] = {}
        self._next_key = 1
        self.current: int | None = None
        self.gaps: list[tuple[float, float]] = []
        self.events: list[Event] = []
        self.annotations: list[Annotation] = []
        self.notes = ""
        for signal in (self.entries_changed, self.entry_updated, self.gaps_changed,
                       self.diary_changed, self.notes_changed):
            signal.connect(self.modified)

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

        Eine Datei ohne Messwerte, aber mit Start und Ende (wie ``messwerte_urlaub.txt``),
        landet als Zeitraum im Tagebuch.

        Returns:
            Neu geladene Einträge und Meldungen für Anwender.
        """
        added, messages = [], []
        for path in paths:
            try:
                loaded = [mark_saturation(series)[0] for series in load_many(Path(path), tz)]
            except EmptyMeasurementError as error:
                event = event_from_empty_file(error, Path(path).stem)
                if event is None:
                    messages.append(str(error))
                else:
                    self.add_event(event)
                    messages.append(f"{Path(path).stem}: keine Messwerte, aber Start und Ende. "
                                    "Als Zeitraum ins Tagebuch übernommen.")
                continue
            except RadonlabError as error:
                messages.append(str(error))
                continue
            added.extend(self.add_series(series) for series in loaded)
        return added, messages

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

    def replace_series(self, key: int, series: Series) -> None:
        """Ersetzt die Messreihe eines Eintrags, etwa wenn eine Aufzeichnung wächst."""
        self._update(key, series)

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

    # Tagebuch, Anmerkungen, Notizen
    def add_event(self, event: Event) -> None:
        self.events.append(event)
        self.events.sort(key=lambda item: item.start)
        self.diary_changed.emit()

    def replace_event(self, index: int, event: Event) -> None:
        self.events[index] = event
        self.events.sort(key=lambda item: item.start)
        self.diary_changed.emit()

    def remove_event(self, index: int) -> None:
        del self.events[index]
        self.diary_changed.emit()

    def add_annotation(self, annotation: Annotation) -> None:
        self.annotations.append(annotation)
        self.diary_changed.emit()

    def replace_annotation(self, index: int, annotation: Annotation) -> None:
        self.annotations[index] = annotation
        self.diary_changed.emit()

    def remove_annotation(self, index: int) -> None:
        del self.annotations[index]
        self.diary_changed.emit()

    def set_notes(self, text: str) -> None:
        if text != self.notes:
            self.notes = text
            self.notes_changed.emit()

    def set_comment(self, key: int, text: str) -> None:
        entry = self._entries[key]
        if text != entry.comment:
            entry.comment = text
            self.notes_changed.emit()

    # Sitzung
    def clear(self) -> None:
        """Leert den Arbeitsbereich (neue Sitzung)."""
        self._entries.clear()
        self.current = None
        self.gaps, self.events, self.annotations, self.notes = [], [], [], ""
        self.entries_changed.emit()
        self.gaps_changed.emit()
        self.diary_changed.emit()
        self.notes_changed.emit()
        self.current_changed.emit(-1)

    def to_session(self, view: dict | None = None) -> Session:
        """Alles Speicherbare als :class:`radonlab.io.session.Session`."""
        entries = [SessionEntry(entry.series,
                                {"color": entry.style.color, "width": entry.style.width,
                                 "line": entry.style.line, "visible": entry.style.visible},
                                entry.slot, entry.comment)
                   for entry in self._entries.values()]
        to_time = [pd.Timestamp(value, unit="s", tz="UTC") for gap in self.gaps for value in gap]
        gaps = list(zip(to_time[::2], to_time[1::2], strict=True))
        view = dict(view or {})
        keys = list(self._entries)
        view["current"] = keys.index(self.current) if self.current in keys else None
        return Session(entries, list(self.events), list(self.annotations), self.notes, gaps, view)

    def load_session(self, session: Session) -> None:
        """Ersetzt den Inhalt durch eine gespeicherte Sitzung."""
        self.blockSignals(True)
        self._entries.clear()
        self.current = None
        for item in session.entries:
            style = SeriesStyle(**{key: value for key, value in item.style.items()
                                   if key in SeriesStyle.__dataclass_fields__})
            entry = Entry(self._next_key, item.series, style,
                          item.slot if item.slot is not None else len(self._entries) % MAX_SERIES,
                          comment=item.comment)
            self._entries[entry.key] = entry
            self._next_key += 1
        keys = list(self._entries)
        index = session.view.get("current")
        self.current = keys[index] if isinstance(index, int) and index < len(keys) else (
            keys[0] if keys else None)
        self.gaps = [(start.timestamp(), end.timestamp()) for start, end in session.gaps]
        self.events = sorted(session.events, key=lambda item: item.start)
        self.annotations = list(session.annotations)
        self.notes = session.notes
        self.blockSignals(False)
        self.entries_changed.emit()
        self.gaps_changed.emit()
        self.diary_changed.emit()
        self.notes_changed.emit()
        self.current_changed.emit(self.current if self.current is not None else -1)

    def add_gap(self, start_s: float, end_s: float) -> None:
        """Spart einen Zeitraum auf der Zeitachse aus."""
        self.gaps.append((min(start_s, end_s), max(start_s, end_s)))
        self.gaps_changed.emit()

    def clear_gaps(self) -> None:
        if self.gaps:
            self.gaps.clear()
            self.gaps_changed.emit()
