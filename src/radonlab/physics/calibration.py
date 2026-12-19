r"""Kalibrierkurve aus einer Reihe von Abklingversuchen mit bekannten Lecks.

Idee
----

Man bohrt nacheinander Löcher bekannter Größe in einen Deckel (oder setzt Kapillaren ein) und
misst jedes Mal die Leckrate :math:`\lambda_L` (:mod:`radonlab.physics.leak`). Nach Fick hängt
sie linear von der Kennzahl :math:`x = A/L_\text{eff}` des Lecks ab:

.. math::

   \lambda_L = s\,x + \lambda_0, \qquad s = \frac{D}{V}

:math:`\lambda_0` ist die Grunddichtigkeit des Gefäßes ohne gebohrtes Loch (Dichtung,
Permeation). Die Steigung :math:`s` prüft das Diffusionsmodell: Mit bekanntem Gasvolumen ergibt
sie einen *effektiven* Diffusionskoeffizienten :math:`D = s\,V`, der nahe
:math:`1{,}1 \cdot 10^{-5}\ \mathrm{m^2/s}` liegen sollte. Liegt er deutlich darüber, pumpen
Druck- und Temperaturschwankungen zusätzlich Luft durch die Löcher.

Kennzahl eines runden Lochs
---------------------------

Für ein Loch mit Durchmesser :math:`d` in einer Wand der Dicke :math:`L` mit Randkorrektur:

.. math::

   x = \frac{A}{L_\text{eff}} = \frac{\pi d^2/4}{L + \pi d/4}

Fit
---

Gewichtete lineare Regression mit :math:`w_i = 1/\sigma_i^2`. Die Kovarianz der Parameter wird
mit :math:`\chi^2_\text{red}` skaliert, falls dieses über 1 liegt (die Punkte streuen dann mehr,
als ihre Unsicherheiten sagen). Das Band ist das 95-%-Konfidenzband der Geraden:

.. math::

   \sigma_\text{Gerade}^2(x) = x^2\sigma_s^2 + \sigma_0^2 + 2x\,\mathrm{cov}(s, \lambda_0)

Einordnung eines unbekannten Lecks
----------------------------------

Aus einer neu gemessenen Leckrate :math:`\lambda` folgt :math:`x = (\lambda - \lambda_0)/s` mit

.. math::

   \sigma_x^2 = \frac{\sigma_\lambda^2 + \sigma_0^2 + x^2\sigma_s^2 + 2x\,\mathrm{cov}(s,
   \lambda_0)}{s^2}

und daraus der gleichwertige Lochdurchmesser für eine gegebene Wanddicke.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from radonlab.core.errors import RadonlabError
from radonlab.physics.constants import RN_DIFFUSION_AIR
from radonlab.physics.leak import hole_radius_m


@dataclass
class CalibrationPoint:
    """Ein Versuch der Reihe: Leckrate in 1/h und Kennzahl :math:`A/L_\\text{eff}` in mm."""

    label: str
    x_mm: float
    lambda_leak: float
    sigma: float


def area_over_length_mm(diameter_mm: float, wall_mm: float) -> float:
    """Kennzahl :math:`A/L_\\text{eff}` eines runden Lochs in mm (siehe Modulbeschreibung)."""
    if diameter_mm < 0 or wall_mm < 0:
        raise RadonlabError("Durchmesser und Wanddicke dürfen nicht negativ sein.")
    return math.pi * diameter_mm ** 2 / 4 / (wall_mm + math.pi * diameter_mm / 4) \
        if diameter_mm > 0 else 0.0


def slope_for(volume_l: float, diffusion: float = RN_DIFFUSION_AIR) -> float:
    """Steigung :math:`s = D/V` in 1/(h·mm), die reine Diffusion erwarten lässt."""
    return diffusion * 3600 / (volume_l / 1000) / 1000


@dataclass
class Calibration:
    """Ergebnis von :func:`fit_calibration`."""

    points: list[CalibrationPoint]
    slope: float
    intercept: float
    covariance: np.ndarray
    chi2_red: float | None

    @property
    def slope_sigma(self) -> float:
        return float(math.sqrt(self.covariance[0, 0]))

    @property
    def intercept_sigma(self) -> float:
        return float(math.sqrt(self.covariance[1, 1]))

    def line(self, x_mm) -> tuple[np.ndarray, np.ndarray]:
        """Gerade und ihre Standardabweichung an den Stellen ``x_mm``."""
        x = np.asarray(x_mm, dtype=float)
        variance = (x ** 2 * self.covariance[0, 0] + self.covariance[1, 1]
                    + 2 * x * self.covariance[0, 1])
        return self.slope * x + self.intercept, np.sqrt(np.maximum(variance, 0.0))

    def diffusion(self, volume_l: float) -> tuple[float, float]:
        """Effektiver Diffusionskoeffizient :math:`D = sV` in m²/s mit Unsicherheit."""
        factor = (volume_l / 1000) * 1000 / 3600
        return self.slope * factor, self.slope_sigma * factor

    def invert(self, lambda_leak: float, sigma: float = 0.0) -> tuple[float, float]:
        """Kennzahl :math:`x` in mm zu einer gemessenen Leckrate, mit Unsicherheit."""
        if self.slope <= 0:
            raise RadonlabError("Die Kalibrierkurve steigt nicht; keine Einordnung möglich.")
        x = (lambda_leak - self.intercept) / self.slope
        variance = (sigma ** 2 + self.covariance[1, 1] + x ** 2 * self.covariance[0, 0]
                    + 2 * x * self.covariance[0, 1]) / self.slope ** 2
        return float(x), float(math.sqrt(max(variance, 0.0)))

    def hole_diameter_mm(self, x_mm: float, wall_mm: float) -> float:
        """Gleichwertiger Lochdurchmesser zu einer Kennzahl."""
        if x_mm <= 0:
            return 0.0
        return 2 * hole_radius_m(x_mm / 1000, wall_mm / 1000) * 1000


def fit_calibration(points: list[CalibrationPoint], through_origin: bool = False) -> Calibration:
    """Gewichtete Gerade durch die Punkte (siehe Modulbeschreibung).

    Args:
        points: Mindestens zwei Versuche mit verschiedenen Kennzahlen.
        through_origin: Grunddichtigkeit :math:`\\lambda_0 = 0` festhalten.

    Raises:
        RadonlabError: Zu wenige Punkte, gleiche Kennzahlen oder Unsicherheit nicht positiv.
    """
    needed = 1 if through_origin else 2
    if len(points) < needed or len({point.x_mm for point in points}) < needed:
        raise RadonlabError(f"Für die Kalibrierkurve werden mindestens {needed} Versuche mit "
                            "verschiedenen Lecks gebraucht.")
    if any(point.sigma <= 0 for point in points):
        raise RadonlabError("Jeder Punkt braucht eine positive Unsicherheit.")
    x = np.array([point.x_mm for point in points])
    y = np.array([point.lambda_leak for point in points])
    w = 1 / np.array([point.sigma for point in points]) ** 2
    if through_origin and not np.any(x != 0):
        raise RadonlabError("Für eine Gerade durch den Ursprung wird mindestens ein Versuch mit "
                            "Loch gebraucht (Kennzahl größer null).")
    if through_origin:
        slope = float((w * x * y).sum() / (w * x * x).sum())
        covariance = np.array([[1 / float((w * x * x).sum()), 0.0], [0.0, 0.0]])
        intercept, free = 0.0, 1
    else:
        matrix = np.column_stack([x, np.ones_like(x)])
        normal = matrix.T @ (matrix * w[:, None])
        covariance = np.linalg.inv(normal)
        slope, intercept = (covariance @ (matrix.T @ (w * y))).tolist()
        free = 2
    dof = len(points) - free
    chi2 = float((w * (y - slope * x - intercept) ** 2).sum() / dof) if dof > 0 else None
    if chi2 is not None and chi2 > 1:
        covariance = covariance * chi2
    return Calibration(points=list(points), slope=float(slope), intercept=float(intercept),
                       covariance=covariance, chi2_red=chi2)
