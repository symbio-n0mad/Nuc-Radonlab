r"""Raum-Analysen nach dem BfS-Bericht: Luftwechsel, Quellstärke, Gebäudemittel.

Alle Formeln gehen von der Massenbilanz eines gut durchmischten Raums aus (BfS-Formel 1):

.. math::

   \frac{dC}{dt} = Q + k\,C_a - (k + \lambda)\,C

mit der auf das Raumvolumen bezogenen Quellstärke :math:`Q = E/V` in Bq/(m³·h), dem Luftwechsel
:math:`k` in 1/h, der Außenkonzentration :math:`C_a` und :math:`\lambda = \lambda_\text{Rn}`.

Luftwechsel als Zeitreihe (Formel 3)
------------------------------------

Nach :math:`k` aufgelöst:

.. math::

   k(t) = \frac{dC/dt - Q + \lambda\,C}{C_a - C}

Die Ableitung macht die Formel sehr rauschempfindlich: Zwei benachbarte Stundenwerte schwanken
allein durch die Zählstatistik um 10 bis 20 Bq/m³. radonlab glättet darum vorher mit einem
Hann-Fenster der Breite :math:`w` (Standard 6 h; der Bericht empfiehlt eine Fensterfunktion) und
bildet die Ableitung als zentrale Differenz
:math:`(C_{n+1} - C_{n-1}) / (2\Delta t)`. Das Fenster hat immer eine ungerade Anzahl Werte
(6 h bei Stundenwerten also 7 Werte), damit es symmetrisch um :math:`C_n` liegt; so liegen
geglätteter Wert und Ableitung zeitlich genau beim Wert :math:`C_n`. Die Vorwärtsdifferenz des
Berichts wäre um einen halben Schritt versetzt. Lücken werden nicht
überbrückt: Wo im Fenster Werte fehlen, wird mit den vorhandenen gewichtet.

Wo :math:`C` nahe :math:`C_a` liegt, geht der Nenner gegen null und :math:`k` wird beliebig
unsicher; dort (Abstand unter 5 % von :math:`C` oder unter 5 Bq/m³) bleibt der Wert leer. Werte
unter null sind physikalisch unmöglich, kommen aber durch Rauschen vor und bleiben stehen, damit
das Mittel nicht verzerrt wird.

Quellstärke als Zeitreihe
-------------------------

Bei bekanntem Luftwechsel umgekehrt:

.. math::

   Q(t) = \frac{dC}{dt} + (k + \lambda)\,C - k\,C_a

Quellstärke aus zwei Werten (Formel 10)
---------------------------------------

Steigt die Konzentration bei bekanntem :math:`k` in der Zeit :math:`t` von :math:`c_0` auf
:math:`c_1`, folgt aus der Lösung der Massenbilanz mit :math:`L = k + \lambda`

.. math::

   Q = \frac{L\,c_1\,e^{L t} - L\,c_0 - k\,C_a\,(e^{L t} - 1)}{e^{L t} - 1}

Das ist Formel 10 des Berichts, umgestellt. Sie braucht keinen Fit und funktioniert auch für
kurze Abschnitte.

Volumenstrom (Formeln 7 und 8)
------------------------------

Fördert ein Lüfter den Volumenstrom :math:`\dot V` durch einen Raum mit Volumen :math:`V`, ist
:math:`k = \dot V / V`. Im eingeschwungenen Zustand ist dann :math:`Q = k\,C`, sofern
:math:`k \gg \lambda` und :math:`C_a \ll C`. radonlab rechnet mit der vollständigen Form
:math:`Q = (k + \lambda)\,C - k\,C_a`.

Gebäudemittel (Formeln 12 und 13)
---------------------------------

Mit mehreren Geräten in Räumen der Volumina :math:`V_x`:

.. math::

   \bar Q = \frac{\sum_x Q_x V_x}{\sum_x V_x}, \qquad
   \bar C(t) = \frac{\sum_x C_x(t)\,V_x}{\sum_x V_x}

Der gemittelte Verlauf entsteht auf dem gemeinsamen Raster (siehe
:func:`radonlab.analysis.correlate.align`); zu Zeiten, an denen ein Raum keinen Wert hat, bleibt
er leer. Danach lässt sich mit :math:`\bar Q` und :math:`\bar C(t)` der Luftwechsel des ganzen
Gebäudes rekonstruieren (Formel 14 entspricht Formel 3).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from radonlab.analysis.correlate import align
from radonlab.core.errors import RadonlabError
from radonlab.core.quantities import RADON
from radonlab.core.series import Series, TimeAnchor
from radonlab.physics import constants

DEFAULT_FILTER_H = 6.0
AIR_EXCHANGE = "air_exchange"
SOURCE_RATE = "source_rate"


def smooth(series: Series, width_h: float = DEFAULT_FILTER_H) -> np.ndarray:
    """Glättet mit einem Hann-Fenster der Breite ``width_h``; ungültige Werte zählen nicht.

    Die Anzahl Werte im Fenster wird auf eine ungerade Zahl aufgerundet, damit das Fenster
    symmetrisch um den jeweiligen Wert liegt und das Ergebnis nicht um einen halben Schritt
    versetzt ist. Kürzere Reihen als das Fenster sind erlaubt.
    """
    valid = series.valid_mask()
    count = max(int(round(width_h / series.step_h)), 1)
    count += 1 - count % 2
    if count < 3:
        return np.where(valid, series.values, np.nan)
    window = np.hanning(count + 2)[1:-1]
    values = np.where(valid, series.values, 0.0)
    # Volle Faltung und mittiger Ausschnitt: hat immer die Länge der Reihe, auch wenn sie
    # kürzer als das Fenster ist (mode="same" liefert dann die Fensterlänge).
    offset = (count - 1) // 2
    weighted = np.convolve(values, window, mode="full")[offset:offset + values.size]
    weights = np.convolve(valid.astype(float), window, mode="full")[offset:offset + values.size]
    result = np.full(values.size, np.nan)
    enough = weights > 0.5 * window.sum()
    result[enough] = weighted[enough] / weights[enough]
    return result


def _derivative(values: np.ndarray, step_h: float) -> np.ndarray:
    result = np.full(values.size, np.nan)
    result[1:-1] = (values[2:] - values[:-2]) / (2 * step_h)
    return result


def _derived(series: Series, values: np.ndarray, quantity: str, unit: str, label: str,
             metadata: dict) -> Series:
    return Series(f"{series.name}: {label}", values, series.step_s, quantity=quantity,
                  unit=unit, anchor=series.anchor, stamp_at=series.stamp_at,
                  metadata={"format": "derived", "from": series.name, **metadata})


def air_exchange_series(series: Series, source: float, ambient: float = 0.0,
                        filter_h: float = DEFAULT_FILTER_H) -> Series:
    """Luftwechsel :math:`k(t)` nach BfS-Formel 3 (siehe Modulbeschreibung).

    Args:
        series: Radonreihe in Bq/m³.
        source: Quellstärke :math:`Q` in Bq/(m³·h), etwa aus einem Anstiegsfit.
        ambient: Außenkonzentration in Bq/m³.
        filter_h: Breite des Glättungsfensters.
    """
    _require_radon(series)
    c = smooth(series, filter_h)
    rate = _derivative(c, series.step_h)
    excess = c - ambient
    usable = excess > np.maximum(0.05 * c, 5.0)
    k = np.full(c.size, np.nan)
    k[usable] = (rate[usable] - source + constants.RN222_LAMBDA * c[usable]) / (ambient - c[usable])
    return _derived(series, k, AIR_EXCHANGE, "1/h", "Luftwechsel",
                    {"source": source, "ambient": ambient, "filter_h": filter_h})


def source_series(series: Series, exchange: float, ambient: float = 0.0,
                  filter_h: float = DEFAULT_FILTER_H) -> Series:
    """Quellstärke :math:`Q(t)` bei bekanntem Luftwechsel (siehe Modulbeschreibung)."""
    _require_radon(series)
    c = smooth(series, filter_h)
    q = _derivative(c, series.step_h) + (exchange + constants.RN222_LAMBDA) * c - exchange * ambient
    return _derived(series, q, SOURCE_RATE, "Bq/(m³·h)", "Quellstärke",
                    {"exchange": exchange, "ambient": ambient, "filter_h": filter_h})


def source_two_point(c0: float, c1: float, hours: float, exchange: float,
                     ambient: float = 0.0) -> float:
    """Quellstärke aus Anfangs- und Endwert eines Anstiegs (BfS-Formel 10), in Bq/(m³·h).

    Raises:
        RadonlabError: Zeit nicht positiv.
    """
    if hours <= 0:
        raise RadonlabError("Die Zeit zwischen den beiden Werten muss positiv sein.")
    rate = exchange + constants.RN222_LAMBDA
    # Durch exp(L·t) gekürzt, damit lange Zeiten oder große Luftwechsel nicht überlaufen.
    decay = math.exp(-rate * hours)
    return (rate * c1 - rate * c0 * decay) / -math.expm1(-rate * hours) - exchange * ambient


def source_from_flow(flow_m3_h: float, volume_m3: float, concentration: float,
                     ambient: float = 0.0) -> tuple[float, float]:
    """Luftwechsel und Quellstärke bei bekanntem Volumenstrom (BfS-Formeln 7 und 8).

    Returns:
        :math:`k = \\dot V/V` in 1/h und :math:`Q = (k+\\lambda)C - kC_a` in Bq/(m³·h).
    """
    if volume_m3 <= 0:
        raise RadonlabError("Das Volumen muss positiv sein.")
    k = flow_m3_h / volume_m3
    return k, (k + constants.RN222_LAMBDA) * concentration - k * ambient


def building_source(sources: list[float], volumes: list[float]) -> float:
    """Volumengewichtete Quellstärke des Gebäudes (BfS-Formel 12)."""
    _check_volumes(len(sources), volumes)
    return float(np.dot(sources, volumes) / np.sum(volumes))


def building_mean(series_list: list[Series], volumes: list[float],
                  name: str = "Gebäudemittel") -> Series:
    """Volumengewichteter Verlauf über mehrere Räume (BfS-Formel 13).

    Raises:
        RadonlabError: Volumen fehlen oder sind nicht positiv, keine Uhrzeit oder keine
            Überschneidung.
    """
    _check_volumes(len(series_list), volumes)
    for series in series_list:
        _require_radon(series)
    aligned = align(series_list)
    weights = np.asarray(volumes, dtype=float)
    frame = aligned.values.to_numpy(dtype=float)
    complete = np.isfinite(frame).all(axis=1)
    # Auf ein lückenloses Raster legen: Fehlen in allen Räumen zugleich Werte, darf die Zeitachse
    # danach nicht zusammenrücken.
    slots = np.rint((aligned.times - aligned.times[0]).total_seconds().to_numpy()
                    / aligned.step_s).astype(np.int64)
    values = np.full(int(slots[-1]) + 1, np.nan)
    values[slots[complete]] = frame[complete] @ weights / weights.sum()
    start = aligned.times[0] - pd.Timedelta(seconds=aligned.step_s / 2)
    return Series(name, values, aligned.step_s, quantity=RADON,
                  anchor=TimeAnchor("start", start), stamp_at="interval_start",
                  metadata={"format": "building_mean",
                            "rooms": [series.name for series in series_list],
                            "volumes": [float(volume) for volume in volumes]})


def _check_volumes(count: int, volumes: list[float]) -> None:
    if len(volumes) != count:
        raise RadonlabError(f"Es werden {count} Volumen gebraucht, angegeben sind {len(volumes)}.")
    if any(volume <= 0 for volume in volumes):
        raise RadonlabError("Alle Volumen müssen positiv sein.")


def _require_radon(series: Series) -> None:
    if series.quantity != RADON:
        raise RadonlabError(f"{series.name}: Hier wird eine Radonreihe gebraucht.")
