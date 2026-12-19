r"""Tabellen beliebiger Sensoren lesen, mit speicherbaren Sensorprofilen.

Ein **Sensorprofil** beschreibt, wie die Datei eines Loggers aufgebaut ist: Trennzeichen,
Dezimalzeichen, wo die Zeit steht (oder welcher Abstand gilt, wenn keine Zeit drinsteht) und
welche Spalte welche Größe in welcher Einheit enthält. Einmal angelegt, liest radonlab jede weitere
Datei desselben Loggers ohne Rückfrage. Profile sind kleine JSON-Dateien; neue Größen und
Einheiten lassen sich darin frei festlegen.

Erkennung
---------

:func:`detect_profile` rät ein Profil aus dem Dateiinhalt:

* Trennzeichen: Tabulator, Semikolon, Komma oder Leerraum; Dezimalkomma bei Semikolon-Dateien.
* Spaltennamen aus einer Kopfzeile oder aus einem ``#``-Kommentar, dessen Wortzahl zur
  Spaltenzahl passt (wie in ``sensordata.TXT``: ``#Temp-C Druck-Pa Feucht-% VOC-Ohm``).
* Größe und Einheit aus dem Spaltennamen, etwa „Druck-Pa“ → Luftdruck in Pa, umgerechnet mit
  Faktor 0,01 in hPa.
* Eine Zeitspalte, wenn eine Spalte wie Datum/Uhrzeit oder Unix-Zeit aussieht.

Zeitachse
---------

* **Mit Zeitspalte:** Der Abstand ist die häufigste Zeitdifferenz, auf ganze Sekunden gerundet.
  Jeder Wert kommt auf den nächstgelegenen Rasterplatz; fehlende Plätze werden zu Lücken (NaN),
  doppelte gemittelt. So bleiben auch Logger mit leichtem Taktzittern oder Aussetzern lesbar.
  Gemittelte Zeilen stehen als Hinweis in ``notes``.
* **Datumsangaben:** Tag und Monat werden für die ganze Spalte einheitlich gelesen. Ist in einer
  Zeile die erste Zahl größer als 12, steht der Tag vorn, ist es die zweite, der Monat; sonst gilt
  wie in Deutschland Tag vor Monat (``08/12/2026`` ist der 8. Dezember).
* **Zeitumstellung:** Zeitangaben ohne Zeitzone gelten in der Zeitzone des Profils. Die doppelte
  Stunde im Herbst wird aus der Reihenfolge der Zeilen zugeordnet; geht das nicht, entfallen ihre
  Zeilen mit Hinweis. Zeilen in der übersprungenen Stunde im Frühjahr ergeben ebenfalls einen
  Hinweis: Dann läuft die Uhr des Loggers vermutlich ohne Sommerzeit, und im Profil gehört eine
  feste Zeitzone wie ``Etc/GMT-1`` (MEZ) eingetragen.
* **Ohne Zeitspalte:** Abstand aus dem Profil, Beginn oder Ende wie bei Radon über einen
  :class:`~radonlab.core.series.TimeAnchor`.

Sensorwerte sind Momentaufnahmen (``stamp_at="point"``): Der Zeitstempel gilt für genau diesen
Zeitpunkt, siehe :class:`~radonlab.core.series.Series`. Nur Radonspalten bleiben Intervallwerte mit
dem Stempel am Anfang des Intervalls (``"interval_start"``).

Aufwärmphase: Manche Sensoren brauchen nach dem Einschalten eine Weile (der VOC-Wert in
``sensordata.TXT`` steigt in den ersten Zeilen von 8 kΩ auf über 300 kΩ). Die ersten
``warmup_s`` Sekunden werden ausgeschlossen, bleiben aber in den Rohdaten.
"""

from __future__ import annotations

import io
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from radonlab.core.errors import FormatError
from radonlab.core.quantities import Quantity, quantity, register_quantity
from radonlab.core.series import DEFAULT_TZ, Flag, Series, TimeAnchor

PROFILE_SUFFIX = ".json"
_PREVIEW_LINES = 200


@dataclass
class ColumnSpec:
    """Eine Spalte: Position, Name, Größe, Einheit und Umrechnung ``wert * factor + offset``."""

    index: int
    name: str
    quantity: str = "other"
    unit: str = ""
    factor: float = 1.0
    offset: float = 0.0
    use: bool = True


@dataclass
class ImportProfile:
    """Aufbau einer Sensordatei.

    Attributes:
        name: Name des Profils, etwa „BME680-Logger“.
        delimiter: ``","``, ``";"``, ``"\\t"`` oder ``"whitespace"``.
        decimal: Dezimalzeichen.
        skip_rows: Zeilen am Anfang, die übersprungen werden.
        header: Die erste gelesene Zeile enthält Spaltennamen.
        time_column: Spalte mit der Zeit oder ``None``.
        time_format: ``"auto"``, ``"epoch"`` (Sekunden seit 1970) oder ein strftime-Muster.
        tz: Zeitzone von Zeitangaben ohne Zeitzone.
        interval_s: Abstand der Zeilen, wenn es keine Zeitspalte gibt.
        warmup_s: Aufwärmphase, die ausgeschlossen wird.
        columns: Spalten mit Messwerten.
        quantities: Eigene Größen, die mit dem Profil bekannt gemacht werden.
        signature: Spaltennamen beim Anlegen; dient zum Wiedererkennen.
    """

    name: str = ""
    delimiter: str = "whitespace"
    decimal: str = "."
    skip_rows: int = 0
    header: bool = False
    time_column: int | None = None
    time_format: str = "auto"
    tz: str = DEFAULT_TZ
    interval_s: float | None = None
    warmup_s: float = 0.0
    columns: list[ColumnSpec] = field(default_factory=list)
    quantities: list[dict] = field(default_factory=list)
    signature: list[str] = field(default_factory=list)


# Erkennung von Größen aus Spaltennamen: (Muster, Größe, Einheit, Faktor auf Standardeinheit)
_GUESSES = (
    (r"radon|\brn\b|bq", "radon", "Bq/m³", 1.0),
    (r"hpa|mbar", "pressure", "hPa", 1.0),
    (r"kpa\b", "pressure", "hPa", 10.0),
    (r"(?<![hk])pa\b|pascal", "pressure", "hPa", 0.01),
    (r"druck|press|baro", "pressure", "hPa", 1.0),
    (r"temp|°c|degc|\bt\b", "temperature", "°C", 1.0),
    (r"feucht|humid|rh|%", "humidity", "%", 1.0),
    (r"voc|gas|ohm|Ω", "voc", "Ω", 1.0),
    (r"co2|ppm", "co2", "ppm", 1.0),
)


def guess_column(name: str, index: int) -> ColumnSpec:
    """Schätzt Größe, Einheit und Faktor aus einem Spaltennamen."""
    lower = name.lower()
    for pattern, key, unit, factor in _GUESSES:
        if re.search(pattern, lower):
            return ColumnSpec(index, name, key, unit, factor)
    return ColumnSpec(index, name or f"Spalte {index + 1}", "other", "")


def _sep(delimiter: str) -> str:
    return r"\s+" if delimiter == "whitespace" else delimiter


def _comment_names(text: str, count: int) -> list[str]:
    for line in text.splitlines()[:20]:
        if "#" in line:
            words = line.split("#", 1)[1].split()
            if len(words) == count:
                return words
    return []


def _looks_like_time(values: pd.Series) -> str | None:
    sample = values.dropna().astype(str).head(20)
    if sample.empty:
        return None
    numeric = pd.to_numeric(sample, errors="coerce")
    if numeric.notna().all() and (numeric > 1e8).all():
        return "epoch"
    if sample.str.contains(r"\d{1,4}[-./]\d{1,2}[-./]\d{1,4}").all():
        return "auto"
    return None


_DATA_CELL = (r"[-+]?\d+([.,]\d+)?([eE][-+]?\d+)?"
              r"|\d{1,4}[-./]\d{1,2}[-./]\d{1,4}([ T]+\d{1,2}:\d{2}(:\d{2}([.,]\d+)?)?)?"
              r"([+-]\d{2}:?\d{2}|Z)?"
              r"|\d{1,2}:\d{2}(:\d{2}([.,]\d+)?)?([+-]\d{2}:?\d{2}|Z)?")


def detect_profile(text: str) -> ImportProfile:
    """Rät ein Profil aus dem Dateiinhalt (siehe Modulbeschreibung)."""
    lines = [line for line in text.splitlines() if line.strip() and not line.lstrip()
             .startswith("#")][:_PREVIEW_LINES]
    if not lines:
        raise FormatError("Die Datei enthält keine Datenzeilen.")
    sample = "\n".join(lines)
    if sample.count("\t") >= len(lines):
        delimiter = "\t"
    elif sample.count(";") >= len(lines):
        delimiter = ";"
    elif sample.count(",") >= len(lines) and not re.search(r"\d,\d+[ \t]+\d", sample):
        delimiter = ","
    else:
        delimiter = "whitespace"
    decimal = "," if delimiter == ";" and re.search(r"\d,\d", sample) else "."

    first = re.split(_sep(delimiter), lines[0].split("#", 1)[0].strip())
    # Eine Zeile aus Zahlen, Datum und Uhrzeit ist schon eine Datenzeile, keine Kopfzeile.
    header = not all(re.fullmatch(_DATA_CELL, cell.strip() or "0") for cell in first)
    frame = _read(text, ImportProfile(delimiter=delimiter, decimal=decimal, header=header))
    names = [str(name) for name in frame.columns] if header else \
        _comment_names(text, frame.shape[1]) or [f"Spalte {i + 1}" for i in range(frame.shape[1])]

    profile = ImportProfile(delimiter=delimiter, decimal=decimal, header=header,
                            signature=names)
    for index, name in enumerate(names):
        kind = _looks_like_time(frame.iloc[:, index])
        if kind and profile.time_column is None:
            profile.time_column, profile.time_format = index, kind
            continue
        profile.columns.append(guess_column(name, index))
    return profile


def _read(text: str, profile: ImportProfile) -> pd.DataFrame:
    try:
        return pd.read_csv(io.StringIO(text), sep=_sep(profile.delimiter),
                           decimal=profile.decimal, comment="#", skiprows=profile.skip_rows,
                           header=0 if profile.header else None, engine="python",
                           skip_blank_lines=True)
    except (ValueError, pd.errors.ParserError) as error:
        raise FormatError(f"Tabelle nicht lesbar: {error}") from None


def _day_first(text: pd.Series) -> bool:
    """Steht in Datumsangaben wie ``08/12/2026`` der Tag vorn? Für die ganze Spalte einheitlich.

    Raises:
        FormatError: Die Spalte mischt beide Reihenfolgen.
    """
    parts = text.str.extract(r"^(\d{1,2})[-./](\d{1,2})[-./]\d{2,4}\b")
    if parts.isna().any().any():
        return False  # ISO-Datum (Jahr vorn) oder anderes Format
    first, second = parts[0].astype(int), parts[1].astype(int)
    if (first > 12).any() and (second > 12).any():
        raise FormatError("Die Zeitspalte mischt Tag/Monat und Monat/Tag.")
    return not (second > 12).any()


def _parse_times(values: pd.Series, profile: ImportProfile,
                 notes: list[str] | None = None) -> pd.DatetimeIndex:
    if profile.time_format == "epoch":
        numbers = pd.to_numeric(values, errors="coerce")
        unit = "ms" if numbers.median() > 1e11 else "s"
        return pd.DatetimeIndex(pd.to_datetime(numbers, unit=unit, utc=True))
    text = values.astype(str).str.strip()
    if profile.time_format == "auto":
        times = pd.to_datetime(text, errors="coerce", dayfirst=_day_first(text), format="mixed")
    else:
        times = pd.to_datetime(text, errors="coerce", format=profile.time_format)
    times = pd.DatetimeIndex(times)
    if times.isna().all():
        raise FormatError("Die Zeitspalte ist nicht lesbar.")
    if times.tz is None:
        times = _localize_column(times, profile.tz, notes if notes is not None else [])
    return times.tz_convert("UTC")


def _localize_column(times: pd.DatetimeIndex, tz: str, notes: list[str]) -> pd.DatetimeIndex:
    """Ortszeiten einer Spalte mit Zeitzone versehen; Zeitumstellung siehe Modulbeschreibung."""
    skipped = int(times.tz_localize(tz, ambiguous="NaT", nonexistent="NaT").isna().sum()
                  - times.tz_localize(tz, ambiguous="NaT", nonexistent="shift_forward")
                  .isna().sum())
    try:
        result = times.tz_localize(tz, ambiguous="infer", nonexistent="shift_forward")
    except ValueError:  # auch pytz.AmbiguousTimeError
        result = times.tz_localize(tz, ambiguous="NaT", nonexistent="shift_forward")
        dropped = int(result.isna().sum() - times.isna().sum())
        if dropped:
            notes.append(f"{dropped} Zeitangaben in der doppelten Stunde der Zeitumstellung ließen "
                         "sich nicht zuordnen und fehlen.")
    if skipped:
        notes.append(f"{skipped} Zeitangaben liegen in der Stunde, die es bei der Zeitumstellung "
                     f"nicht gibt ({tz}). Läuft die Uhr des Loggers ohne Sommerzeit, im Profil "
                     "eine feste Zeitzone wie Etc/GMT-1 wählen.")
    return result


def _on_grid(times: pd.DatetimeIndex, frame: pd.DataFrame,
             notes: list[str] | None = None) -> tuple[pd.Timestamp, float, pd.DataFrame]:
    """Legt Werte mit Zeitstempel auf ein gleichmäßiges Raster (siehe Modulbeschreibung)."""
    keep = ~times.isna()
    times, frame = times[keep], frame[keep]
    seconds = np.asarray((times - pd.Timestamp(0, tz="UTC")) / pd.Timedelta(seconds=1))
    order = np.argsort(seconds, kind="stable")
    seconds, frame = seconds[order], frame.iloc[order]
    steps = np.diff(seconds)
    steps = steps[steps > 0]
    if steps.size == 0:
        raise FormatError("Zu wenige verschiedene Zeitpunkte.")
    rounded = np.round(steps)
    values, counts = np.unique(rounded, return_counts=True)
    step = max(1.0, float(values[np.argmax(counts)]))  # häufigster Abstand, robust gegen Lücken
    slot = np.round((seconds - seconds[0]) / step).astype(int)
    merged = slot.size - np.unique(slot).size
    if merged and notes is not None:
        notes.append(f"{merged} Zeilen fielen auf einen schon belegten Rasterplatz "
                     f"({step:g} s) und wurden gemittelt.")
    gridded = frame.groupby(slot).mean().reindex(range(slot[-1] + 1))
    return pd.Timestamp(seconds[0], unit="s", tz="UTC"), step, gridded


def read_table(text: str, profile: ImportProfile, name: str = "",
               anchor: TimeAnchor | None = None) -> list[Series]:
    """Liest eine Sensortabelle nach einem Profil.

    Args:
        text: Dateiinhalt.
        profile: Aufbau der Datei.
        name: Vorsilbe der Reihennamen, meist der Dateiname.
        anchor: Zeitanker, wenn die Datei keine Zeitspalte hat.

    Returns:
        Eine Messreihe je verwendeter Spalte.

    Raises:
        FormatError: Datei passt nicht zum Profil oder ohne Zeitspalte fehlt der Abstand.
    """
    for definition in profile.quantities:
        register_quantity(Quantity(**definition))
    frame = _read(text, profile)
    columns = [column for column in profile.columns if column.use]
    if not columns:
        raise FormatError("Im Profil ist keine Spalte ausgewählt.")
    if max(column.index for column in columns) >= frame.shape[1]:
        raise FormatError(f"Die Datei hat nur {frame.shape[1]} Spalten, das Profil erwartet mehr.")
    values = frame.iloc[:, [column.index for column in columns]].apply(
        pd.to_numeric, errors="coerce")

    notes: list[str] = []
    if profile.time_column is not None:
        start, step, values = _on_grid(
            _parse_times(frame.iloc[:, profile.time_column], profile, notes), values, notes)
        anchor = TimeAnchor("start", start)
    elif profile.interval_s:
        step = float(profile.interval_s)
    else:
        raise FormatError("Ohne Zeitspalte braucht das Profil den Abstand der Zeilen.")

    warmup = int(np.ceil(profile.warmup_s / step)) if profile.warmup_s else 0
    result = []
    for position, column in enumerate(columns):
        data = values.iloc[:, position].to_numpy(dtype=float) * column.factor + column.offset
        flags = np.zeros(data.size, dtype=np.uint8)
        flags[:warmup] |= np.uint8(Flag.EXCLUDED)
        label = f"{name} {column.name}".strip() if name else column.name
        result.append(Series(
            label, data, step, quantity=column.quantity,
            unit=column.unit or quantity(column.quantity).unit, anchor=anchor,
            stamp_at="interval_start" if column.quantity == "radon" else "point", flags=flags,
            metadata={"format": "table", "profile": profile.name, "column": column.name},
            notes=list(notes),
        ))
    return result


def profile_matches(profile: ImportProfile, text: str) -> bool:
    """Prüft, ob ein gespeichertes Profil zu einer Datei passt (gleiche Spaltennamen)."""
    try:
        return bool(profile.signature) and detect_profile(text).signature == profile.signature
    except FormatError:
        return False


def save_profile(profile: ImportProfile, path: str | Path) -> Path:
    """Speichert ein Profil als JSON."""
    path = Path(path)
    if path.suffix != PROFILE_SUFFIX:
        path = path.with_suffix(PROFILE_SUFFIX)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(profile), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_profile(path: str | Path) -> ImportProfile:
    """Liest ein Profil.

    Raises:
        FormatError: Datei fehlt oder ist kein Profil.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        data["columns"] = [ColumnSpec(**column) for column in data.get("columns", [])]
        return ImportProfile(**data)
    except (OSError, ValueError, TypeError) as error:
        raise FormatError(f"{Path(path).name}: Kein gültiges Sensorprofil ({error}).") from None


def list_profiles(folder: str | Path) -> list[ImportProfile]:
    """Alle Profile in einem Ordner; unlesbare werden übergangen."""
    profiles = []
    for path in sorted(Path(folder).glob(f"*{PROFILE_SUFFIX}")):
        try:
            profiles.append(load_profile(path))
        except FormatError:
            continue
    return profiles
