"""Messgrößen: Radon und alles, was Sensoren sonst liefern.

Jede Messreihe hat eine Größe (``Series.quantity``). Das Register kennt Name, Standardeinheit und
physikalische Grenzen. Unbekannte Größen funktionieren trotzdem: Sie heißen dann so wie ihr
Schlüssel. Neue Größen lassen sich ohne Codeänderung anlegen, etwa im Import-Assistenten; sie
werden mit dem Sensorprofil gespeichert (siehe :mod:`radonlab.io.table`).

Grenzen: Eine relative Feuchte von 100 % ist der Endanschlag des Sensors, nicht unbedingt der
wahre Wert. Werte auf einer Grenze werden darum wie gesättigte Radonwerte markiert und gehen
nicht in die Statistik ein.
"""

from __future__ import annotations

from dataclasses import dataclass

RADON = "radon"


@dataclass(frozen=True)
class Quantity:
    """Eine Messgröße.

    Attributes:
        key: Kurzname, etwa ``temperature``.
        label_de, label_en: Anzeigename.
        unit: Standardeinheit.
        lower, upper: Messbereich des Sensors; Werte darauf gelten als gesättigt.
    """

    key: str
    label_de: str
    label_en: str
    unit: str
    lower: float | None = None
    upper: float | None = None

    def label(self, lang: str = "de") -> str:
        return self.label_de if lang == "de" else self.label_en


_REGISTRY: dict[str, Quantity] = {
    item.key: item
    for item in (
        Quantity(RADON, "Radonkonzentration", "Radon concentration", "Bq/m³"),
        Quantity("temperature", "Temperatur", "Temperature", "°C"),
        Quantity("humidity", "Relative Feuchte", "Relative humidity", "%", 0.0, 100.0),
        Quantity("pressure", "Luftdruck", "Air pressure", "hPa"),
        Quantity("voc", "VOC (Gaswiderstand)", "VOC (gas resistance)", "Ω"),
        Quantity("co2", "CO₂", "CO₂", "ppm"),
        Quantity("wind_speed", "Windgeschwindigkeit", "Wind speed", "m/s"),
        Quantity("precipitation", "Niederschlag", "Precipitation", "mm"),
        Quantity("air_exchange", "Luftwechsel", "Air exchange rate", "1/h"),
        Quantity("source_rate", "Quellstärke", "Source strength", "Bq/(m³·h)"),
    )
}


def quantities() -> list[Quantity]:
    """Alle bekannten Größen."""
    return list(_REGISTRY.values())


def quantity(key: str) -> Quantity:
    """Die Größe zu ``key``; unbekannte Schlüssel ergeben eine Größe gleichen Namens."""
    return _REGISTRY.get(key) or Quantity(key, key, key, "")


def register_quantity(item: Quantity) -> None:
    """Macht eine neue Größe bekannt, etwa aus einem Sensorprofil."""
    _REGISTRY.setdefault(item.key, item)


def axis_label(key: str, unit: str, lang: str = "de") -> str:
    """Achsentitel wie „Temperatur [°C]“."""
    name = quantity(key).label(lang)
    return f"{name} [{unit}]" if unit else name
