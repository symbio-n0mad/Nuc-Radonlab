"""Sitzungsdatei ``.rdeproj``, Ereignis-Tagebuch und angeheftete Notizen.

Eine Sitzung hält alles fest, was zu einer Auswertung gehört: die Messreihen samt Zeitanker,
Markierungen (gesättigt, ausgeschlossen) und Darstellung, das Tagebuch, Notizen und den Zustand
der Ansichten. Wieder geöffnet sieht alles so aus wie beim Speichern.

Aufbau der Datei
----------------

Eine ``.rdeproj``-Datei ist ein ZIP-Archiv. Es lässt sich mit jedem Entpacker öffnen:

``session.json``
   Alles außer den Messwerten, als lesbares JSON. Zeiten stehen als ISO-Text mit Zeitzone darin.
``series/1.csv``, ``series/2.csv``, …
   Je Reihe die Rohwerte (Radon in Bq/m³) und die Markierungen als Zahl (1 gesättigt,
   2 ausgeschlossen, 4 ungültig; Summen bei mehreren). Spalten ``value`` und ``flags``.

Bewusst kein Binärformat: Auch ohne radonlab bleiben die Daten lesbar. Das Feld ``version``
erlaubt spätere Erweiterungen; ältere Dateien werden weiter gelesen.

Tagebuch als CSV
----------------

Das Tagebuch lässt sich als CSV austauschen, mit den Spalten ``start``, ``end``, ``category`` und
``text``. Zeiten in Ortszeit als ``JJJJ-MM-TT HH:MM``; ``end`` bleibt bei Zeitpunkten leer.
Komma oder Semikolon als Trennzeichen. radonlab schreibt die Zeiten mit Abstand zu UTC
(``2025-10-26 02:30+01:00``), damit die doppelte Stunde bei der Zeitumstellung im Herbst
eindeutig bleibt; Zeiten ohne diese Angabe gelten als Ortszeit (in der doppelten Stunde als
Sommerzeit).
"""

from __future__ import annotations

import csv
import io
import json
import math
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from radonlab.core.errors import EmptyMeasurementError, FormatError
from radonlab.core.series import DEFAULT_TZ, Series, TimeAnchor, localize

SUFFIX = ".rdeproj"
FORMAT = "radonlab-session"
VERSION = 1


@dataclass
class Event:
    """Eintrag im Ereignis-Tagebuch: ein Zeitpunkt oder ein Zeitraum.

    Attributes:
        start: Beginn mit Zeitzone.
        end: Ende mit Zeitzone; ``None`` bei einem Zeitpunkt.
        category: Art des Ereignisses, etwa „Lüften“ oder „Urlaub“. Frei wählbar.
        text: Beschreibung.
    """

    start: pd.Timestamp
    end: pd.Timestamp | None = None
    category: str = ""
    text: str = ""

    @property
    def is_range(self) -> bool:
        return self.end is not None

    def seconds(self) -> tuple[float, float | None]:
        """Beginn und Ende als Sekunden seit 1970 (UTC)."""
        start = self.start.timestamp()
        return start, (self.end.timestamp() if self.end is not None else None)

    def label(self) -> str:
        """Kurztext für Plots: Kategorie, sonst Text."""
        return self.category or self.text


@dataclass
class Annotation:
    """Im Verlauf angeheftete Notiz an einem Zeitpunkt und Wert (Bq/m³)."""

    time: pd.Timestamp
    value: float
    text: str


@dataclass
class SessionEntry:
    """Eine Messreihe in der Sitzung mit Darstellung und Kommentar."""

    series: Series
    style: dict = field(default_factory=dict)
    slot: int | None = None
    comment: str = ""


@dataclass
class Session:
    """Alles, was zu einer Auswertung gehört.

    Attributes:
        view: Zustand der Ansichten (x-Achse, Glättung, ausgewählte Reihe, Reiter, Einstellungen
            der Analysen). Frei aufgebaut; unbekannte Schlüssel werden ignoriert.
        gaps: Ausgesparte Zeiträume als ``(beginn, ende)`` mit Zeitzone.
    """

    entries: list[SessionEntry] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    annotations: list[Annotation] = field(default_factory=list)
    notes: str = ""
    gaps: list[tuple[pd.Timestamp, pd.Timestamp]] = field(default_factory=list)
    view: dict = field(default_factory=dict)


def _time(text: str | None) -> pd.Timestamp | None:
    return None if text in (None, "") else pd.Timestamp(text)


def _iso(stamp: pd.Timestamp | None) -> str | None:
    return None if stamp is None else stamp.isoformat()


def _plain(value):
    """Macht Metadaten JSON-tauglich."""
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return str(value)


def _json_value(value):
    """Wandelt Werte, die ``json`` nicht kennt, etwa numpy-Zahlen oder Zeitpunkte."""
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    raise TypeError(f"Nicht speicherbar: {type(value).__name__}")


def _series_csv(series: Series) -> str:
    lines = ["value,flags"]
    for value, flag in zip(series.values, series.flags, strict=True):
        lines.append(f"{'' if not math.isfinite(value) else repr(float(value))},{int(flag)}")
    return "\n".join(lines) + "\n"


def _series_from_csv(text: str, meta: dict) -> Series:
    frame = pd.read_csv(io.StringIO(text), dtype={"value": float, "flags": int})
    anchor = meta.get("anchor")
    return Series(
        name=meta["name"],
        values=frame["value"].to_numpy(dtype=float),
        step_s=float(meta["step_s"]),
        quantity=meta.get("quantity", "radon"),
        unit=meta.get("unit", "Bq/m³"),
        anchor=TimeAnchor(anchor["kind"], pd.Timestamp(anchor["when"])) if anchor else None,
        stamp_at=meta.get("stamp_at", "interval_end"),
        flags=frame["flags"].to_numpy(dtype=np.uint8),
        source=Path(meta["source"]) if meta.get("source") else None,
        metadata=meta.get("metadata", {}),
        notes=list(meta.get("notes", [])),
    )


def save_session(session: Session, path: str | Path) -> Path:
    """Schreibt eine Sitzung. Die Endung ``.rdeproj`` wird bei Bedarf ergänzt.

    Geschrieben wird zuerst in eine Hilfsdatei, die erst am Ende die alte ersetzt. Bricht das
    Speichern ab, bleibt die alte Sitzung erhalten.
    """
    path = Path(path)
    if path.suffix != SUFFIX:
        path = path.with_suffix(SUFFIX)
    document = {
        "format": FORMAT,
        "version": VERSION,
        "saved": pd.Timestamp.now(tz="UTC").isoformat(),
        "notes": session.notes,
        "view": session.view,
        "gaps": [[_iso(start), _iso(end)] for start, end in session.gaps],
        "events": [{"start": _iso(event.start), "end": _iso(event.end),
                    "category": event.category, "text": event.text}
                   for event in session.events],
        "annotations": [{"time": _iso(item.time), "value": item.value, "text": item.text}
                        for item in session.annotations],
        "series": [],
    }
    temporary = path.with_name(path.name + ".tmp")
    try:
        _write_archive(temporary, session, document)
    except (TypeError, ValueError) as error:
        temporary.unlink(missing_ok=True)
        raise FormatError(f"{path.name}: Sitzung nicht speicherbar ({error}).") from None
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    temporary.replace(path)
    return path


def _write_archive(temporary: Path, session: Session, document: dict) -> None:
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for number, entry in enumerate(session.entries, start=1):
            series = entry.series
            name = f"series/{number}.csv"
            archive.writestr(name, _series_csv(series))
            anchor = series.anchor
            document["series"].append({
                "file": name,
                "name": series.name,
                "quantity": series.quantity,
                "unit": series.unit,
                "step_s": series.step_s,
                "anchor": {"kind": anchor.kind, "when": _iso(anchor.when)} if anchor else None,
                "stamp_at": series.stamp_at,
                "source": str(series.source) if series.source else None,
                "metadata": {key: _plain(value) for key, value in series.metadata.items()},
                "notes": list(series.notes),
                "comment": entry.comment,
                "style": entry.style,
                "slot": entry.slot,
            })
        archive.writestr("session.json", json.dumps(document, indent=2, ensure_ascii=False,
                                                    default=_json_value))


def load_session(path: str | Path) -> Session:
    """Liest eine Sitzung.

    Raises:
        FormatError: Die Datei ist keine radonlab-Sitzung oder beschädigt.
    """
    path = Path(path)
    try:
        with zipfile.ZipFile(path) as archive:
            document = json.loads(archive.read("session.json").decode("utf-8"))
            if document.get("format") != FORMAT:
                raise FormatError(f"{path.name}: Keine radonlab-Sitzung.")
            if int(document.get("version", 0)) > VERSION:
                raise FormatError(f"{path.name}: Sitzung aus einer neueren radonlab-Version.")
            entries = []
            for meta in document.get("series", []):
                text = archive.read(meta["file"]).decode("utf-8")
                entries.append(SessionEntry(_series_from_csv(text, meta),
                                            meta.get("style", {}), meta.get("slot"),
                                            meta.get("comment", "")))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise FormatError(f"{path.name}: Sitzung nicht lesbar ({error}).") from None
    return Session(
        entries=entries,
        events=[Event(_time(item["start"]), _time(item.get("end")), item.get("category", ""),
                      item.get("text", "")) for item in document.get("events", [])],
        annotations=[Annotation(_time(item["time"]), float(item["value"]), item.get("text", ""))
                     for item in document.get("annotations", [])],
        notes=document.get("notes", ""),
        gaps=[(_time(start), _time(end)) for start, end in document.get("gaps", [])],
        view=document.get("view", {}),
    )


def event_from_empty_file(error: EmptyMeasurementError, name: str) -> Event | None:
    """Macht aus einer Datei ohne Messwerte, aber mit Start und Ende, einen Tagebuch-Eintrag.

    So wird eine Notiz wie ``messwerte_urlaub.txt`` (nur „Start: … Ende: …“) zum Zeitraum
    „messwerte_urlaub“ im Tagebuch.
    """
    if error.start is None:
        return None
    return Event(error.start, error.end, category=name)


def write_events_csv(events: list[Event], path: str | Path, tz: str = DEFAULT_TZ) -> None:
    """Schreibt das Tagebuch als CSV in Ortszeit mit Abstand zu UTC (siehe Modulbeschreibung)."""
    def local(stamp: pd.Timestamp | None) -> str:
        if stamp is None:
            return ""
        offset = stamp.tz_convert(tz).strftime("%z")
        return stamp.tz_convert(tz).strftime("%Y-%m-%d %H:%M") + f"{offset[:3]}:{offset[3:]}"

    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["start", "end", "category", "text"])
        for event in events:
            writer.writerow([local(event.start), local(event.end), event.category, event.text])


def read_events_csv(path: str | Path, tz: str = DEFAULT_TZ) -> list[Event]:
    """Liest ein Tagebuch aus CSV. Zeiten ohne Zeitzone gelten als Ortszeit ``tz``.

    Raises:
        FormatError: Spalte ``start`` fehlt oder eine Zeit ist unlesbar.
    """
    text = Path(path).read_text(encoding="utf-8-sig")
    delimiter = ";" if text.count(";") > text.count(",") else ","
    events = []
    for number, row in enumerate(csv.DictReader(io.StringIO(text), delimiter=delimiter),
                                 start=2):
        try:
            start = localize(row["start"].strip(), tz)
            end_text = (row.get("end") or "").strip()
            end = localize(end_text, tz) if end_text else None
        except (KeyError, ValueError, AttributeError):
            raise FormatError(f"{Path(path).name}, Zeile {number}: Zeit nicht lesbar.") from None
        events.append(Event(start, end, (row.get("category") or "").strip(),
                            (row.get("text") or "").strip()))
    return events


def event_tuples(events: list[Event]) -> tuple[tuple[float, float | None, str], ...]:
    """Ereignisse als ``(beginn, ende, kategorie)`` in Sekunden, wie die Faltung sie braucht."""
    return tuple((*event.seconds(), event.label()) for event in events)
