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


def normalize_unit(text: str) -> str:
    """Wandelt eine Einheit in ihre Standardschreibweise um, z. B. ``Bq/m3`` in ``Bq/m³``."""
    try:
        return _ALIASES[text.strip().lower()]
    except KeyError:
        raise FormatError(f"Unbekannte Einheit: {text!r}") from None


def convert(values, source: str, target: str):
    """Rechnet Radonwerte von Einheit ``source`` in Einheit ``target`` um.

    Args:
        values: Einzelwert oder Array.
        source: Ausgangseinheit.
        target: Zieleinheit.

    Returns:
        Umgerechnete Werte; bei gleicher Einheit unverändert.
    """
    source, target = normalize_unit(source), normalize_unit(target)
    if source == target:
        return values
    factor = BQ_M3_PER_PCI_L if source == PCI_L else 1.0 / BQ_M3_PER_PCI_L
    return np.asarray(values, dtype=float) * factor if np.ndim(values) else values * factor
