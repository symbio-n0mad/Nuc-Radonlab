"""Einheiten für die Radon-Aktivitätskonzentration.

Intern rechnet radonlab immer in Bq/m³. pCi/L ist nur eine Anzeigeeinheit.

Umrechnung: 1 Ci = 3,7·10¹⁰ Bq und 1 m³ = 1000 L, daraus folgt

.. math::

   1\\ \\mathrm{pCi/L} = 37\\ \\mathrm{Bq/m^3}
"""

import numpy as np

from radonlab.core.errors import FormatError

BQ_M3 = "Bq/m³"
PCI_L = "pCi/L"
BQ_M3_PER_PCI_L = 37.0

_ALIASES = {
    "bq/m3": BQ_M3,
    "bq/m^3": BQ_M3,
    "bq/m³": BQ_M3,
    "pci/l": PCI_L,
}


def display_unit(quantity: str, radon_unit: str, own_unit: str) -> str:
    """Anzeigeeinheit einer Reihe: für Radon die gewählte, sonst die eigene."""
    return radon_unit if quantity == "radon" else own_unit


def normalize_unit(text: str) -> str:
    """Wandelt eine Einheit in ihre Standardschreibweise um, z. B. ``Bq/m3`` in ``Bq/m³``."""
    try:
        return _ALIASES[text.strip().lower()]
    except KeyError:
        raise FormatError(f"Unbekannte Einheit: {text!r}") from None


def convert(values, source: str, target: str):
    """Rechnet Radonwerte von Einheit ``source`` in Einheit ``target`` um.

    Ist eine der Einheiten keine Radoneinheit (etwa °C), bleiben die Werte unverändert. So
    können Auswertungen für Radon auch Temperatur oder Feuchte zeigen: Sie bekommen deren eigene
    Einheit als Anzeigeeinheit, und nichts wird umgerechnet.

    Args:
        values: Einzelwert oder Array.
        source: Ausgangseinheit.
        target: Zieleinheit.

    Returns:
        Umgerechnete Werte; bei gleicher Einheit unverändert.
    """
    if source == target:
        return values
    try:
        source, target = normalize_unit(source), normalize_unit(target)
    except FormatError:
        return values
    if source == target:
        return values
    factor = BQ_M3_PER_PCI_L if source == PCI_L else 1.0 / BQ_M3_PER_PCI_L
    return np.asarray(values, dtype=float) * factor if np.ndim(values) else values * factor
