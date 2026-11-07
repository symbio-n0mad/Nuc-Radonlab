"""Physikalische Konstanten mit Quelle.

Alle Zerfallskonstanten in 1/h, damit sie direkt zu Stundenwerten passen.
"""

import math

#: Halbwertszeit von Radon-222 in Stunden: 3,8235 Tage (Pourkiaei et al. 2026, npj Clean Air).
RN222_HALF_LIFE_H = 3.8235 * 24
#: Zerfallskonstante von Radon-222: λ = ln 2 / T½ ≈ 0,00755 1/h.
RN222_LAMBDA = math.log(2) / RN222_HALF_LIFE_H
#: Halbwertszeit von Blei-212, dem langlebigsten Folgeprodukt von Thoron (Rn-220): 10,64 h.
PB212_HALF_LIFE_H = 10.64
PB212_LAMBDA = math.log(2) / PB212_HALF_LIFE_H
#: Diffusionskoeffizient von Radon in Luft in m²/s. Literaturwerte liegen bei 1,0–1,2·10⁻⁵.
RN_DIFFUSION_AIR = 1.1e-5
