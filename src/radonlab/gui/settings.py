"""Dauerhafte Einstellungen der Oberfläche (Sprache, Farbschema, Einheit, Grenzwerte, …).

Gespeichert wird mit ``QSettings`` im üblichen Ort des Betriebssystems.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QSettings, Signal

from radonlab.core.errors import RadonlabError
from radonlab.core.series import DEFAULT_TZ
from radonlab.core.units import BQ_M3, normalize_unit

DEFAULTS = {
    "language": "de",
    "theme": "system",
    "unit": BQ_M3,
    "thresholds": "100,300",
    "tz": DEFAULT_TZ,
    "last_dir": "",
    "clean_exit": "1",
    "device_simulate": "0",
    "device_keep_open": "1",
    "device_background": "1",
    "log_dir": "",
    "nucdb_path": "",
}


def parse_thresholds(text: str) -> tuple[float, ...]:
    """Liest ``"100, 300"`` als ``(100.0, 300.0)``. Leerer Text ergibt keine Linien.

    Raises:
        ValueError: Ein Teil ist keine Zahl.
    """
    return tuple(float(part.replace(",", ".")) for part in text.replace(";", ",").split(",")
                 if part.strip())


class Settings(QObject):
    """Einstellungen mit Signal ``changed(name)`` bei jeder Änderung."""

    changed = Signal(str)

    def __init__(self, store: QSettings | None = None) -> None:
        super().__init__()
        self._store = store if store is not None else QSettings("radonlab", "radonlab")

    def get(self, key: str) -> str:
        """Liefert den gespeicherten Wert oder den Standard."""
        return str(self._store.value(key, DEFAULTS[key]))

    def set(self, key: str, value: str) -> None:
        """Speichert einen Wert und meldet die Änderung."""
        if self.get(key) == str(value):
            return
        self._store.setValue(key, str(value))
        self.changed.emit(key)

    @property
    def language(self) -> str:
        return "en" if self.get("language") == "en" else "de"

    @property
    def unit(self) -> str:
        try:
            return normalize_unit(self.get("unit"))
        except RadonlabError:  # unbekannte Einheit in den gespeicherten Einstellungen
            return BQ_M3

    @property
    def tz(self) -> str:
        return self.get("tz")

    @property
    def thresholds(self) -> tuple[float, ...]:
        try:
            return parse_thresholds(self.get("thresholds"))
        except ValueError:
            return parse_thresholds(DEFAULTS["thresholds"])

    def store(self) -> QSettings:
        """Der zugrunde liegende Speicher, etwa für die Fenstergeometrie."""
        return self._store
