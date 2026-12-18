"""Physikalische Konstanten mit Quelle.

Alle Zerfallskonstanten in 1/h, damit sie direkt zu Stundenwerten passen.

Die Halbwertszeiten stehen nicht hier, sondern kommen aus der Nukliddatenbank NucDB
(:mod:`radonlab.physics.nuclides`). Die Namen ``RN222_HALF_LIFE_H``, ``RN222_LAMBDA``,
``PB212_HALF_LIFE_H`` und ``PB212_LAMBDA`` liefern die Werte erst beim Zugriff
(``constants.RN222_LAMBDA``), damit die Datenbank nur geöffnet wird, wenn eine Rechnung sie
braucht, und eine andere Datenbank aus den Einstellungen gilt. Pb-212 ist das langlebigste
Folgeprodukt von Thoron (Rn-220).
"""

from radonlab.physics import nuclides

#: Diffusionskoeffizient von Radon in Luft in m²/s. Literaturwerte liegen bei 1,0–1,2·10⁻⁵.
RN_DIFFUSION_AIR = 1.1e-5

_FROM_NUCDB = {
    "RN222_HALF_LIFE_H": (nuclides.half_life_h, "Rn-222"),
    "RN222_LAMBDA": (nuclides.decay_constant_h, "Rn-222"),
    "PB212_HALF_LIFE_H": (nuclides.half_life_h, "Pb-212"),
    "PB212_LAMBDA": (nuclides.decay_constant_h, "Pb-212"),
}


def __getattr__(name: str) -> float:
    try:
        function, nuclide = _FROM_NUCDB[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    return function(nuclide)


def __dir__() -> list[str]:
    return sorted([*globals(), *_FROM_NUCDB])
