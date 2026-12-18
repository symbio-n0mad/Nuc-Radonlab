"""Nukliddaten aus der Datenbank NucDB.

radonlab trägt keine Halbwertszeiten selbst ein. Alle Werte kommen aus dem Paket ``nucdb``, das
die Datenbank mitbringt. Gefunden wird sie in dieser Reihenfolge (NucDB-Spezifikation,
Abschnitt 2):

#. der Pfad aus der Einstellung „Nukliddatenbank“ (Oberfläche) bzw. ``--nucdb`` (Kommandozeile),
#. der gemeinsame NucOffice-Datenordner, falls dort eine Datenbank liegt,
#. die Momentaufnahme im Paket ``nucdb``.

Die Datenbank wird erst beim ersten Zugriff geöffnet und dann für den ganzen Programmlauf
behalten. Eigene Einträge aus der gemeinsamen Ergänzungsdatenbank (Overlay) der NucOffice-Tools
gelten mit; radonlab schreibt selbst nie hinein.

Die Daten stehen unter CC BY 4.0. Wer Werte anzeigt, nennt die Quelle (:func:`attribution`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from radonlab.core.errors import RadonlabError

if TYPE_CHECKING:
    from nucdb import NucDB

#: Pflicht-Quellennennung nach NucDB-Integration, Abschnitt 1.4.
ATTRIBUTION = {
    "de": "Nukliddaten: NucDB (CC BY 4.0), nach DDEP (LNHB), ENSDF (IAEA LiveChart), "
          "NUBASE2020 und AME2020.",
    "en": "Nuclear data: NucDB (CC BY 4.0), based on DDEP (LNHB), ENSDF (IAEA LiveChart), "
          "NUBASE2020 and AME2020.",
}

#: Nuklide, die radonlab rechnet. Sie stehen in „Über radonlab“ samt Quelle.
USED = ("Rn-222", "Pb-212")

_path: str | None = None
_overlay: bool | str | os.PathLike = True
_db: NucDB | None = None
_values: dict[tuple[str, str], float] = {}


@dataclass(frozen=True)
class HalfLife:
    """Halbwertszeit eines Nuklids, wie sie radonlab verwendet."""

    nuclide: str
    hours: float
    text: str
    source: str


def configure(path: str | os.PathLike | None = None,
              overlay: bool | str | os.PathLike | None = None) -> None:
    """Legt fest, welche Datenbank beim nächsten Zugriff geöffnet wird.

    Args:
        path: Datenbankordner; ``None`` oder leer = automatisch suchen.
        overlay: ``False`` schaltet die Ergänzungsdatenbank ab (Tests), ein Pfad wählt eine
            andere, ``True`` die gemeinsame. ``None`` lässt die bisherige Wahl.
    """
    global _path, _overlay, _db
    _path = str(path) if path else None
    if overlay is not None:
        _overlay = overlay
    _db = None
    _values.clear()


def configured_path() -> str | None:
    """Der eingestellte Pfad oder ``None`` bei automatischer Suche."""
    return _path


def _open(path: str | None) -> NucDB:
    try:
        from nucdb import IncompatibleSchemaError, NucDB
    except ImportError as error:
        raise RadonlabError("Das Paket „nucdb“ fehlt. Bitte radonlab neu installieren "
                            "(siehe Doku, Installation).") from error
    try:
        return NucDB(path, overlay=_overlay)
    except FileNotFoundError as error:
        where = f" in {path}" if path else ""
        raise RadonlabError(f"Keine Nukliddatenbank gefunden{where}: {error}") from error
    except IncompatibleSchemaError as error:
        raise RadonlabError(f"Die Nukliddatenbank passt nicht: {error}") from error


def database() -> NucDB:
    """Die geöffnete Datenbank; öffnet sie beim ersten Aufruf.

    Raises:
        RadonlabError: Paket fehlt, Ordner ist keine NucDB-Datenbank oder die Datenbank passt
            nicht zu dieser Version von ``nucdb``.
    """
    global _db
    if _db is None:
        _db = _open(_path)
    return _db


def check(path: str | os.PathLike) -> NucDB:
    """Öffnet eine Datenbank zur Probe, ohne die eingestellte zu ändern.

    Raises:
        RadonlabError: wie bei :func:`database`, oder es fehlt ein Nuklid, das radonlab braucht.
    """
    db = _open(str(path))
    for name in USED:
        try:
            if not db.nuclide(name).half_life_s:
                raise KeyError(name)
        except (KeyError, ValueError) as error:
            raise RadonlabError(
                f"Die Nukliddatenbank in {path} nennt keine Halbwertszeit für {name}.") from error
    return db


def refresh() -> None:
    """Übernimmt Änderungen anderer Programme an der Ergänzungsdatenbank (für die Oberfläche)."""
    if _db is not None and _db.reload_if_changed():
        _values.clear()


def _value(name: str, kind: str) -> float:
    key = (name, kind)
    if key not in _values:
        db = database()
        try:
            nuclide = db.nuclide(name)
        except (KeyError, ValueError) as error:
            raise RadonlabError(
                f"{name} fehlt in der Nukliddatenbank {db.location}.") from error
        value = nuclide.half_life("h") if kind == "half_life" else nuclide.decay_constant("1/h")
        if not value or value == float("inf"):
            raise RadonlabError(
                f"Die Nukliddatenbank {db.location} nennt für {name} keine Halbwertszeit.")
        _values[key] = value
    return _values[key]


def half_life_h(name: str) -> float:
    """Halbwertszeit in Stunden.

    Raises:
        RadonlabError: Nuklid oder Halbwertszeit fehlt.
    """
    return _value(name, "half_life")


def decay_constant_h(name: str) -> float:
    """Zerfallskonstante λ = ln 2 / T½ in 1/h.

    Raises:
        RadonlabError: Nuklid oder Halbwertszeit fehlt.
    """
    return _value(name, "lambda")


def half_life(name: str, lang: str = "de") -> HalfLife:
    """Halbwertszeit samt Schreibweise mit Unsicherheit und Quelle, etwa ``3,8232(8) d``."""
    nuclide = database().nuclide(name)
    hours = half_life_h(name)
    unit = "d" if hours > 48 else "h"
    value = nuclide.preferred("half_life_s")
    source = value.source if value is not None else "?"
    if nuclide.user or (value is not None and value.user):
        source += " (eigener Eintrag)" if lang == "de" else " (own entry)"
    return HalfLife(name, hours, nuclide.format_half_life(unit, decimal_comma=lang == "de"),
                    source)


def attribution(lang: str = "de") -> str:
    """Die vorgeschriebene Quellennennung (CC BY 4.0)."""
    return ATTRIBUTION["en" if lang == "en" else "de"]


def describe(lang: str = "de") -> str:
    """Mehrzeiliger Text: welche Datenbank geladen ist, die verwendeten Werte, die Quellen.

    Raises:
        RadonlabError: Die Datenbank lässt sich nicht öffnen.
    """
    db = database()
    location = Path(db.location)
    if lang == "en":
        lines = [f"Nuclear database: {location}", f"Data version {db.data_version}, "
                 f"schema {db.schema_version}" + ("" if _path else " (found automatically)")]
    else:
        lines = [f"Nukliddatenbank: {location}", f"Datenstand {db.data_version}, "
                 f"Schema {db.schema_version}" + ("" if _path else " (automatisch gefunden)")]
    for name in USED:
        value = half_life(name, lang)
        lines.append(f"{name}: T½ = {value.text} ({value.source})")
    lines.append(attribution(lang))
    return "\n".join(lines)
