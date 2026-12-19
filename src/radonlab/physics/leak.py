r"""Dichtigkeit eines Gefäßes aus der scheinbaren Halbwertszeit.

Herleitung
----------

Die Massenbilanz für das Gasvolumen :math:`V` eines Gefäßes mit Leck lautet (Bezeichnungen wie im
BfS-Bericht und bei Pourkiaei et al.):

.. math::

   \frac{dC}{dt} = \frac{E}{V} + \lambda_L\,C_a - (\lambda_\text{Rn} + \lambda_L)\,C

:math:`\lambda_L` ist die Leckrate (der Luftwechsel des Gefäßes), :math:`C_a` die Konzentration
außen und :math:`E` eine Radonquelle im Gefäß (etwa Exhalation der Wände). Ihre Lösung ist genau
das Modell des Zerfallsfits mit

.. math::

   \lambda_\text{eff} = \lambda_\text{Rn} + \lambda_L, \qquad
   B = \frac{E/V + \lambda_L\,C_a}{\lambda_\text{eff}}

Daraus folgen der Reihe nach:

1. Leckrate :math:`\lambda_L = \lambda_\text{eff} - \lambda_\text{Rn}` und ihre Zeitkonstante
   :math:`T_L = \ln 2 / \lambda_L` (die „Halbwertszeit des Lecks“).
2. Anteil des Lecks am Verlust: :math:`\lambda_L / \lambda_\text{eff}`.
3. Leckfluss :math:`Q = \lambda_L V` (Volumen, das je Stunde ausgetauscht wird).
4. **Diffusion durch das Leck** nach Fick: :math:`Q = D\,A/L_\text{eff}`, also

   .. math::

      \frac{A}{L_\text{eff}} = \frac{\lambda_L\,V}{D}

   mit dem Diffusionskoeffizienten :math:`D \approx 1{,}1 \cdot 10^{-5}\ \mathrm{m^2/s}` von Radon
   in Luft. Das ist ein Kennwert des Lecks: Querschnitt geteilt durch Länge.
5. **Gleichwertiges Loch:** Für ein rundes Loch mit Radius :math:`r` in einer Wand der Dicke
   :math:`L` gilt mit Randkorrektur :math:`L_\text{eff} = L + \pi r / 2`. Mit
   :math:`k = A/L_\text{eff}` ergibt :math:`\pi r^2 = k (L + \pi r/2)`

   .. math::

      r = \frac{k\pi/2 + \sqrt{(k\pi/2)^2 + 4\pi k L}}{2\pi}

   Das ist das Loch, das *allein durch Diffusion* dieselbe Leckrate ergäbe. Ein reales Leck kann
   auch eine undichte Dichtung oder Permeation durch Kunststoff sein; Druck- und
   Temperaturschwankungen pumpen zusätzlich Luft hindurch. Der Wert ist darum eine Einordnung,
   keine Messung des Lochs.
6. **Offset:** Ist :math:`C_a` bekannt, trägt das Leck
   :math:`B_L = \lambda_L C_a/\lambda_\text{eff}` zum Offset bei. Der Rest :math:`B - B_L`
   stammt vom Gerät selbst (Untergrund) oder aus einer Quelle im Gefäß;
   :math:`E/V = \lambda_\text{eff}(B - B_L)`.

**Prüfung des Offsets:** Ist :math:`C_a` angegeben, sollte der Rest :math:`B - B_L` ohne Quelle im
Gefäß nahe null liegen (nur der Untergrund des Geräts). Ein deutlich positiver Rest spricht für
Radon aus Wänden oder Dichtung, ein deutlich negativer für einen zu hoch angesetzten Raumluftwert
(:func:`offset_check`).

Die Unsicherheit der Leckrate ist die gesamte Unsicherheit von :math:`\lambda_\text{eff}`, also
statistische und Fensterunsicherheit zusammen: :math:`\sigma_\lambda = \lambda\,\sigma_T / T`.
Ist das Fenster instabil (:attr:`~radonlab.physics.decay.DecayResult.window_unstable`), ist sie
unendlich; ein Leck gilt dann nicht als nachgewiesen.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from radonlab.physics import constants
from radonlab.physics.constants import RN_DIFFUSION_AIR
from radonlab.physics.decay import Check, DecayResult


@dataclass
class LeakResult:
    """Ergebnis von :func:`leak_from_decay`. ``None`` heißt: nicht berechenbar (Angabe fehlt).

    Attributes:
        detected: Leckrate liegt mehr als zwei Standardabweichungen über null.
        lambda_leak, lambda_leak_sigma: Leckrate in 1/h.
        upper_limit: Obergrenze der Leckrate, falls kein Leck nachweisbar ist:
            :math:`\\max(\\lambda_L, 0) + 2\\sigma` (einseitig rund 98 %).
        leak_half_life_h: :math:`\\ln 2 / \\lambda_L` in Stunden.
        leak_share: Anteil des Lecks am gesamten Verlust.
        flow_l_per_h: Leckfluss in Liter je Stunde.
        area_over_length_mm: :math:`A/L_\\text{eff}` in Millimetern.
        hole_diameter_mm: Gleichwertiger Lochdurchmesser in Millimetern.
        offset_from_leak: Beitrag des Lecks zum Offset in Bq/m³.
        offset_rest: Restlicher Offset (Gerät oder Quelle) in Bq/m³.
        source_per_volume: Quellstärke im Gefäß :math:`E/V` in Bq/(m³·h).
    """

    detected: bool
    lambda_leak: float
    lambda_leak_sigma: float
    upper_limit: float | None
    leak_half_life_h: float | None
    leak_share: float
    flow_l_per_h: float | None
    area_over_length_mm: float | None
    hole_diameter_mm: float | None
    offset_from_leak: float | None
    offset_rest: float | None
    source_per_volume: float | None


def hole_radius_m(area_over_length_m: float, wall_m: float) -> float:
    """Radius eines runden Lochs mit :math:`\\pi r^2 / (L + \\pi r/2) = k`, siehe Modultext."""
    k = area_over_length_m
    half = k * math.pi / 2
    return (half + math.sqrt(half ** 2 + 4 * math.pi * k * wall_m)) / (2 * math.pi)


def leak_from_decay(
    decay: DecayResult,
    volume_l: float | None = None,
    wall_mm: float | None = None,
    ambient: float | None = None,
    diffusion: float = RN_DIFFUSION_AIR,
) -> LeakResult:
    """Leitet die Dichtigkeit aus einem Zerfallsfit ab.

    Args:
        decay: Ergebnis von :func:`radonlab.physics.decay.fit_decay`.
        volume_l: Gasvolumen im Gefäß in Litern (Gefäß minus Gerät).
        wall_mm: Wanddicke für das gleichwertige Loch in Millimetern.
        ambient: Radonkonzentration außerhalb des Gefäßes in Bq/m³.
        diffusion: Diffusionskoeffizient in m²/s.
    """
    lambda_leak = decay.lambda_eff - constants.RN222_LAMBDA
    sigma = decay.lambda_eff * decay.half_life_total_sigma / decay.half_life_h
    detected = lambda_leak > 2 * sigma
    upper = None if detected else max(lambda_leak, 0.0) + 2 * sigma
    usable = max(lambda_leak, 0.0)

    flow = area = diameter = None
    if volume_l is not None and usable > 0:
        flow = usable * volume_l
        area_m = usable / 3600 * (volume_l / 1000) / diffusion
        area = area_m * 1000
        if wall_mm is not None:
            diameter = 2 * hole_radius_m(area_m, wall_mm / 1000) * 1000

    from_leak = rest = source = None
    if ambient is not None:
        from_leak = usable * ambient / decay.lambda_eff
        rest = decay.offset - from_leak
        source = decay.lambda_eff * rest

    return LeakResult(
        detected=detected,
        lambda_leak=lambda_leak,
        lambda_leak_sigma=sigma,
        upper_limit=upper,
        leak_half_life_h=math.log(2) / usable if usable > 0 else None,
        leak_share=usable / decay.lambda_eff,
        flow_l_per_h=flow,
        area_over_length_mm=area,
        hole_diameter_mm=diameter,
        offset_from_leak=from_leak,
        offset_rest=rest,
        source_per_volume=source,
    )


def offset_check(decay: DecayResult, leak: LeakResult) -> Check:
    """Passt der Offset zum Leck und zur angegebenen Raumluft? Siehe Modulbeschreibung."""
    if leak.offset_rest is None:
        return Check("offset", "untestable",
                     "Ohne Radonwert außerhalb des Gefäßes lässt sich der Offset nicht prüfen.")
    if decay.offset_mode != "free":
        return Check("offset", "untestable", "Der Offset ist fest vorgegeben.")
    tolerance = 2 * max(decay.offset_sigma, 1.0)
    rest = leak.offset_rest
    if abs(rest) <= tolerance:
        return Check("offset", "ok",
                     f"Der Offset passt zu Leck und Raumluft (Rest {rest:.1f} ± {tolerance:.1f} "
                     "Bq/m³).")
    if rest > 0:
        return Check(
            "offset", "warning",
            f"Der Offset ist um {rest:.1f} Bq/m³ größer, als das Leck liefern kann. Der Rest "
            "stammt vom Untergrund des Geräts oder aus einer Quelle im Gefäß (Wände, Dichtung).",
        )
    return Check(
        "offset", "warning",
        f"Der Offset ist um {-rest:.1f} Bq/m³ kleiner, als das Leck allein liefern müsste. "
        "Vermutlich ist der Radonwert außen zu hoch angesetzt oder war während des Versuchs "
        "niedriger.",
    )
