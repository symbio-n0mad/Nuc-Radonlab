r"""Anstiegskurve: Quellstärke und Luftwechsel aus einem Anstieg.

Zwei Versuche liefern denselben Kurvenverlauf:

* **Raum nach dem Lüften** (BfS-Bericht, „Quellstärkenberechnung über Aufbaukurve nach
  Durchlüftung“): Fenster schließen, danach steigt die Konzentration wieder an.
* **Gefäß mit Quelle:** Eine Radonquelle wird mit dem Messgerät in ein Gefäß gegeben und bleibt
  darin.

Modell
------

Für konstante Quelle :math:`E/V`, konstanten Luftwechsel :math:`k` (im Gefäß: Leckrate
:math:`\lambda_L`) und konstante Außenkonzentration :math:`C_a` hat die Massenbilanz (BfS-Formel 1)

.. math::

   \frac{dC}{dt} = \frac{E}{V} + k\,C_a - (k + \lambda_\text{Rn})\,C

die Lösung (BfS-Formel 5)

.. math::

   C(t) = C_\infty + (C_0 - C_\infty)\,e^{-\Lambda (t - t_0)}, \qquad
   \Lambda = \frac{1}{\tau} = k + \lambda_\text{Rn}

Gefittet werden Anfangswert :math:`C_0`, Endwert :math:`C_\infty` und die Rate :math:`\Lambda`.
Daraus folgen

.. math::

   k = \Lambda - \lambda_\text{Rn}, \qquad
   \frac{E}{V} = \frac{C_\infty}{\tau} - C_a\left(\frac{1}{\tau} - \lambda_\text{Rn}\right)
              = \Lambda\,C_\infty - k\,C_a

Das ist BfS-Formel 6. Ohne Angabe von :math:`C_a` rechnet radonlab mit :math:`C_a = 0`; die
Quellstärke ist dann eine **Obergrenze**, weil sie mit wachsendem :math:`C_a` abnimmt.

Thoron
------

Bleibt eine Quelle mit Thoron (Rn-220) im Gefäß, ist Thoron selbst nach Minuten im Gleichgewicht.
Spricht das Gerät auf Thoron an, ist dieser Anteil vom Fensterbeginn an konstant; er steckt darum
in :math:`C_0` **und** in :math:`C_\infty` und erhöht die berechnete Radonquelle :math:`E/V` um
:math:`\Lambda` mal diesen Anteil. Sein langlebigstes Folgeprodukt Pb-212 (gut 10 h) wächst
dagegen mit

.. math::

   a\,\left(1 - e^{-\lambda_\text{Pb}(t - t_0)}\right)

heran. Die drei Fälle wie beim Zerfall: ohne Thoron (:math:`a = 0`), unbekannter Anteil
(:math:`a` frei) und bekannter Anteil :math:`f` am Endwert (:math:`a = f\,C_\infty/(1-f)`, damit
:math:`a` genau den Anteil :math:`f` am gesamten Endsignal ausmacht).

Fitfenster
----------

* **Beginn:** am Minimum der leicht geglätteten Reihe (gleitendes Mittel über 6 Werte).
* **Ende:** vor dem ersten gesättigten Wert nach dem Beginn, mit Schutzabstand (Standard 6 h),
  sonst am Ende der Reihe.

In einem Raum mit vielen Lüftungen wählt man das Fenster besser von Hand: vom Schließen des
Fensters bis zur nächsten Störung. Steigt die Konzentration im Fenster nicht an oder ist der
Anstieg praktisch linear (Zeitkonstante über ein Jahr), meldet der Fit einen Fehler statt
unsinniger Werte.

Startwerte
----------

Bei fester Rate ist das Modell linear in :math:`C_0`, :math:`C_\infty` und :math:`a`. radonlab
probiert darum Raten von 0,001 bis 30 1/h durch, löst jeweils das lineare Problem und startet den
eigentlichen Fit bei der besten. So konvergiert er für ein Gefäß (:math:`\Lambda \approx 0{,}01`
1/h) ebenso wie für einen Raum (:math:`\Lambda \approx 0{,}5` 1/h).

Gewichtung, Unsicherheiten (auch die Vergrößerung bei korrelierten Abweichungen und die
Fensterunsicherheit als Überschuss über das Rauschen der späteren Fenster) und Residuentest wie
beim Zerfallsfit (:mod:`radonlab.physics.decay`). Für die Fensterunsicherheit zählen nur spätere
Fenster, die selbst einen Anstieg mit Sättigungsverlauf zeigen (:math:`C_\infty > C_0`, Rate
mindestens :data:`MIN_RATE`); in ihnen wächst Pb-212 weiter, statt neu zu beginnen.

Prüfungen
---------

* **Residuen** und :math:`\chi^2_\text{red}` wie beim Zerfall.
* **Rate kleiner als der Zerfall:** :math:`\Lambda < \lambda_\text{Rn}` ist physikalisch
  unmöglich. Dann war die Quelle nicht konstant oder das Fenster ist zu kurz.
* **Erreichter Anteil:** Wie weit ist die Kurve im Fenster auf dem Weg zur Sättigung,
  :math:`1 - e^{-\Lambda(t_1 - t_0)}`? Unter 50 % hängen :math:`C_\infty` und :math:`\Lambda`
  stark voneinander ab.
* **Endwert über der Messgrenze:** Ein :math:`C_\infty` über 3696 Bq/m³ ist eine reine
  Extrapolation.
* **Thoron:** Vergleich mit freiem Pb-212-Anteil per AIC, sofern das Fenster mindestens zwei
  Pb-212-Halbwertszeiten lang ist.
* **Zerfallsprodukte:** wie beim Zerfall.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from scipy.optimize import curve_fit

from radonlab.analysis.saturation import RD200_LIMIT_BQ_M3
from radonlab.analysis.stats import DEFAULT_SENSITIVITY_CPM_PER_PCI_L
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Flag, Series
from radonlab.physics import constants
from radonlab.physics.decay import (
    DEFAULT_GUARD_H,
    MIN_POINTS,
    WINDOW_SHIFTS,
    Check,
    autocorrelation_factor,
    chi2_check,
    model_sigma,
    pb212_text,
    progeny_check,
    residual_check,
    runs_z,
    window_excess,
)

#: Raten für die Startwertsuche in 1/h.
RATE_GRID = np.geomspace(1e-3, 30.0, 60)
#: Langsamer als das (über ein Jahr Zeitkonstante) ist kein Sättigungsverlauf mehr erkennbar.
MIN_RATE = 1e-4


@dataclass
class BuildupOptions:
    """Einstellungen des Anstiegsfits.

    Attributes:
        start_h, end_h: Fenster in Stunden seit Messbeginn; ``None`` bestimmt es automatisch.
        guard_h: Schutzabstand vor der Sättigung.
        thoron: ``"none"``, ``"unknown"`` oder ``"known"`` (Anteil ``thoron_fraction`` am
            Endwert).
        thoron_fraction: Bekannter Anteil, 0 bis unter 1.
        sensitivity: Empfindlichkeit für die Gewichte.
    """

    start_h: float | None = None
    end_h: float | None = None
    guard_h: float = DEFAULT_GUARD_H
    thoron: Literal["none", "unknown", "known"] = "none"
    thoron_fraction: float = 0.0
    sensitivity: float = DEFAULT_SENSITIVITY_CPM_PER_PCI_L


@dataclass
class BuildupResult:
    """Ergebnis von :func:`fit_buildup`. Zeiten in Stunden seit Messbeginn, Werte in Bq/m³."""

    name: str
    start_h: float
    end_h: float
    auto_start: bool
    auto_end: bool
    rate: float
    rate_sigma: float
    rate_window_sigma: float
    c0: float
    c0_sigma: float
    c_inf: float
    c_inf_sigma: float
    cov_rate_cinf: float
    thoron_amplitude: float
    thoron_sigma: float
    thoron_mode: str
    chi2_red: float
    n_points: int
    runs_z: float
    t: np.ndarray
    values: np.ndarray
    used: np.ndarray
    model: np.ndarray
    residuals: np.ndarray
    checks: list[Check] = field(default_factory=list)
    #: Faktor für korrelierte Abweichungen,
    #: siehe :func:`radonlab.physics.decay.autocorrelation_factor`.
    sigma_factor: float = 1.0

    @property
    def rate_total_sigma(self) -> float:
        """Statistische und Fensterunsicherheit der Rate quadratisch addiert."""
        return math.hypot(self.rate_sigma, self.rate_window_sigma)

    @property
    def tau_h(self) -> float:
        """Zeitkonstante :math:`\\tau = 1/\\Lambda` in Stunden."""
        return 1 / self.rate

    @property
    def reached(self) -> float:
        """Anteil des Wegs zur Sättigung, der im Fenster zurückgelegt ist."""
        return 1 - math.exp(-self.rate * (self.end_h - self.start_h))

    def curve(self, t: np.ndarray) -> np.ndarray:
        """Fitkurve zu beliebigen Zeiten (Stunden seit Messbeginn)."""
        dt = np.asarray(t, dtype=float) - self.start_h
        return (self.c_inf + (self.c0 - self.c_inf) * np.exp(-self.rate * dt)
                + self.thoron_amplitude * (1 - np.exp(-constants.PB212_LAMBDA * dt)))


@dataclass
class SourceResult:
    """Deutung eines Anstiegs, siehe :func:`source_from_buildup`.

    Attributes:
        exchange, exchange_sigma: Luftwechsel :math:`k` (Raum) bzw. Leckrate (Gefäß) in 1/h.
        source_per_volume, source_sigma: :math:`E/V` in Bq/(m³·h).
        upper_bound: Wahr, wenn :math:`C_a` unbekannt war (Quellstärke ist dann eine Obergrenze).
        source_bq_per_h: :math:`E` in Bq/h, falls das Volumen bekannt ist.
        ambient: Verwendete Außenkonzentration in Bq/m³.
    """

    exchange: float
    exchange_sigma: float
    source_per_volume: float
    source_sigma: float
    upper_bound: bool
    source_bq_per_h: float | None
    ambient: float


class _Model:
    def __init__(self, options: BuildupOptions, lead: float = 0.0) -> None:
        """``lead``: Stunden, die Pb-212 zu Fensterbeginn schon wächst (spätere Fenster)."""
        self.mode = options.thoron
        self.lead = lead
        self.factor = (options.thoron_fraction / (1 - options.thoron_fraction)
                       if options.thoron == "known" else 0.0)

    def growth(self, dt):
        """Anteil des Pb-212-Gleichgewichts, gezählt ab dem Beginn des ganzen Fensters."""
        return 1 - np.exp(-constants.PB212_LAMBDA * (dt + self.lead))

    def names(self) -> list[str]:
        return ["c0", "cinf", "rate"] + (["a"] if self.mode == "unknown" else [])

    def unpack(self, params) -> tuple[float, float, float, float]:
        values = dict(zip(self.names(), params, strict=True))
        thoron = values.get("a", self.factor * values["cinf"])
        return values["c0"], values["cinf"], values["rate"], thoron

    def __call__(self, dt, *params):
        c0, cinf, rate, thoron = self.unpack(params)
        return cinf + (c0 - cinf) * np.exp(-rate * dt) + thoron * self.growth(dt)

    def basis(self, dt: np.ndarray, rate: float) -> np.ndarray:
        """Spalten des linearen Problems bei fester Rate: c0, cinf und gegebenenfalls a."""
        decay = np.exp(-rate * dt)
        columns = [decay, 1 - decay + self.factor * self.growth(dt)]
        if self.mode == "unknown":
            columns.append(self.growth(dt))
        return np.column_stack(columns)


def _start_guess(model: _Model, dt: np.ndarray, y: np.ndarray, sigma: np.ndarray) -> list[float]:
    best, best_cost = None, np.inf
    for rate in RATE_GRID:
        matrix = model.basis(dt, rate) / sigma[:, None]
        coefficients, *_ = np.linalg.lstsq(matrix, y / sigma, rcond=None)
        cost = float(((matrix @ coefficients - y / sigma) ** 2).sum())
        if cost < best_cost:
            best, best_cost = (rate, coefficients), cost
    rate, coefficients = best
    guess = [float(coefficients[0]), max(float(coefficients[1]), 1.0), float(rate)]
    if model.mode == "unknown":
        guess.append(max(float(coefficients[2]), 0.0))
    return guess


def _fit_window(t, y, step_h, options: BuildupOptions, lead: float = 0.0):
    model = _Model(options, lead)
    dt = t - t[0]
    params = _start_guess(model, dt, y, model_sigma(y, step_h, options.sensitivity))
    lower = {"c0": -np.inf, "cinf": 0.0, "rate": 1e-6, "a": 0.0}
    bounds = ([lower[name] for name in model.names()], [np.inf] * len(params))
    params[0] = float(np.clip(params[0], -1e9, 1e9))
    for attempt in range(2):
        weights_from = y if attempt == 0 else model(dt, *params)
        params, covariance = curve_fit(
            model, dt, y, p0=params,
            sigma=model_sigma(weights_from, step_h, options.sensitivity), absolute_sigma=False,
            bounds=bounds, max_nfev=20000,
        )
    return params, covariance, model


def _auto_window(series: Series, options: BuildupOptions) -> tuple[float, float]:
    t = series.elapsed_h
    valid = series.valid_mask()
    saturated = (series.flags & Flag.SATURATED) != 0
    smoothed = np.convolve(np.where(valid, series.values, 0), np.ones(6), mode="same")
    counts = np.convolve(valid.astype(float), np.ones(6), mode="same")
    level = np.where(counts > 0, smoothed / np.maximum(counts, 1), np.inf)
    end = float(t[-1]) if options.end_h is None else float(options.end_h)
    if options.start_h is None:
        before_saturation = np.flatnonzero(saturated)
        limit = before_saturation[0] if before_saturation.size else t.size
        candidates = np.where(valid & (t <= end) & (np.arange(t.size) < limit), level, np.inf)
        start = float(t[int(np.argmin(candidates))])
    else:
        start = float(options.start_h)
    if options.end_h is None:
        later = np.flatnonzero(saturated & (t > start))
        if later.size:
            end = float(t[later[0]] - options.guard_h)
    return start, end


def fit_buildup(series: Series, options: BuildupOptions | None = None) -> BuildupResult:
    """Fittet einen Anstieg nach BfS-Formel 5 (siehe Modulbeschreibung).

    Raises:
        RadonlabError: Zu wenige Werte im Fenster oder der Fit konvergiert nicht.
    """
    options = options or BuildupOptions()
    if options.thoron == "known" and not 0 <= options.thoron_fraction < 1:
        raise RadonlabError("Der Thoron-Anteil muss zwischen 0 und 1 liegen.")
    if len(series) < MIN_POINTS:
        raise RadonlabError(f"{series.name}: Zu wenige Werte im Fitfenster.")
    t = series.elapsed_h
    valid = series.valid_mask()
    start, end = _auto_window(series, options)

    def select(low: float, high: float) -> np.ndarray:
        return valid & (t >= low) & (t <= high)

    used = select(start, end)
    if used.sum() < MIN_POINTS:
        raise RadonlabError(f"{series.name}: Zu wenige Werte im Fitfenster.")
    try:
        params, covariance, model = _fit_window(t[used], series.values[used], series.step_h,
                                                options)
    except (RuntimeError, ValueError) as error:
        raise RadonlabError(f"{series.name}: Der Anstiegsfit konvergiert nicht ({error}).") \
            from None
    c0, cinf, rate, thoron = model.unpack(params)
    if cinf <= c0:
        raise RadonlabError(f"{series.name}: Im Fenster steigt die Konzentration nicht an. "
                            "Für einen Abfall ist der Reiter bzw. Befehl „Halbwertszeit“ da.")
    if rate < MIN_RATE:
        raise RadonlabError(f"{series.name}: Im Fenster ist kein Sättigungsverlauf erkennbar, "
                            "der Anstieg ist praktisch linear. Fenster verlängern oder dort "
                            "beginnen lassen, wo der Anstieg beginnt.")
    names = model.names()
    dt = t - t[used][0]
    fitted = model(dt[used], *params)
    residuals = (series.values[used] - fitted) / model_sigma(fitted, series.averaging_h,
                                                             options.sensitivity)
    chi2_red = float((residuals ** 2).sum() / max(used.sum() - len(params), 1))
    factor = autocorrelation_factor(residuals)
    covariance = covariance * factor ** 2
    errors = dict(zip(names, np.sqrt(np.clip(np.diag(covariance), 0, None)), strict=True))

    # Fensterunsicherheit wie beim Zerfall: nur der Überschuss über das Rauschen des kürzeren
    # Fensters, und nur aus späteren Fenstern, die die Prüfungen des Hauptfits bestehen.
    rate_index = names.index("rate")
    shifted = []
    for share in WINDOW_SHIFTS:
        later = select(start + share * (end - start), end)
        if later.sum() >= MIN_POINTS:
            lead = float(t[later][0] - t[used][0])
            try:
                other, other_covariance, other_model = _fit_window(
                    t[later], series.values[later], series.step_h, options, lead)
            except (RuntimeError, ValueError):
                continue
            other_c0, other_cinf, other_rate, _ = other_model.unpack(other)
            if other_cinf <= other_c0 or other_rate < MIN_RATE:
                continue
            other_sigma = math.sqrt(max(float(other_covariance[rate_index, rate_index]), 0.0))
            shifted.append((other_rate, other_sigma * factor))
    window_sigma = window_excess(rate, errors["rate"], shifted)

    result = BuildupResult(
        name=series.name, start_h=float(t[used][0]), end_h=float(t[used][-1]),
        auto_start=options.start_h is None, auto_end=options.end_h is None,
        rate=float(rate), rate_sigma=float(errors["rate"]), rate_window_sigma=window_sigma,
        c0=float(c0), c0_sigma=float(errors["c0"]), c_inf=float(cinf),
        c_inf_sigma=float(errors["cinf"]),
        cov_rate_cinf=float(covariance[names.index("rate"), names.index("cinf")]),
        thoron_amplitude=float(thoron), thoron_sigma=float(errors.get("a", 0.0)),
        thoron_mode=options.thoron, chi2_red=chi2_red, n_points=int(used.sum()),
        runs_z=runs_z(residuals), t=t, values=series.values, used=used, model=np.empty(0),
        residuals=residuals, sigma_factor=factor,
    )
    result.model = np.where(t >= result.start_h, result.curve(t), np.nan)
    result.checks = _checks(series, result, options)
    return result


def source_from_buildup(result: BuildupResult, ambient: float | None = None,
                        volume_m3: float | None = None) -> SourceResult:
    """Luftwechsel und Quellstärke aus einem Anstieg (BfS-Formel 6).

    Args:
        result: Ergebnis von :func:`fit_buildup`.
        ambient: Außenkonzentration :math:`C_a` in Bq/m³; ohne Angabe 0 (Obergrenze).
        volume_m3: Raum- oder Gasvolumen in m³ für :math:`E` in Bq/h.
    """
    ca = 0.0 if ambient is None else float(ambient)
    rate, sigma = result.rate, result.rate_total_sigma
    excess = result.c_inf - ca
    source = rate * excess + constants.RN222_LAMBDA * ca
    # Fehlerfortpflanzung mit der Kovarianz von Rate und Endwert; die Fensterunsicherheit
    # steckt in der Gesamtunsicherheit der Rate.
    variance = (excess * sigma) ** 2 + (rate * result.c_inf_sigma) ** 2 \
        + 2 * rate * excess * result.cov_rate_cinf
    return SourceResult(
        exchange=rate - constants.RN222_LAMBDA,
        exchange_sigma=sigma,
        source_per_volume=float(source),
        source_sigma=float(math.sqrt(max(variance, 0.0))),
        upper_bound=ambient is None,
        source_bq_per_h=None if volume_m3 is None else float(source * volume_m3),
        ambient=ca,
    )


def _thoron_check(series: Series, result: BuildupResult, options: BuildupOptions) -> Check:
    if options.thoron != "none":
        return Check("thoron", "ok", "Thoron-Anteil wird im Modell berücksichtigt.")
    if result.end_h - result.start_h < 2 * constants.PB212_HALF_LIFE_H:
        return Check(
            "thoron", "untestable",
            "Das Fenster ist kürzer als zwei Pb-212-Halbwertszeiten "
            f"({2 * constants.PB212_HALF_LIFE_H:.0f} h). Ein Thoron-Anteil wäre vom Anstieg "
            "nicht zu trennen: nicht prüfbar.",
        )
    alternative_options = BuildupOptions(**{**options.__dict__, "thoron": "unknown",
                                            "start_h": result.start_h, "end_h": result.end_h})
    try:
        alternative = fit_buildup(series, alternative_options)
    except RadonlabError:
        return Check("thoron", "untestable", "Der Vergleichsfit mit Thoron-Anteil gelingt nicht.")
    n = result.n_points
    aic_simple = n * math.log(result.chi2_red * (n - 3)) + 2 * 3
    aic_thoron = n * math.log(alternative.chi2_red * (n - 4)) + 2 * 4
    significant = alternative.thoron_amplitude > 3 * max(alternative.thoron_sigma, 1e-9)
    if aic_simple - aic_thoron > 10 and significant:
        return Check(
            "thoron", "warning",
            f"Eine mit {pb212_text()} anwachsende Komponente passt deutlich besser "
            f"(Amplitude {alternative.thoron_amplitude:.0f} Bq/m³). Das spricht für Thoron in "
            "der Quelle.",
        )
    return Check("thoron", "ok", "Kein Hinweis auf einen Thoron-Anteil.")


def _checks(series: Series, result: BuildupResult, options: BuildupOptions) -> list[Check]:
    checks = [residual_check(result.runs_z, result.sigma_factor)]
    chi2 = chi2_check(result.chi2_red)
    if chi2 is not None:
        checks.append(chi2)
    if result.rate + 2 * result.rate_total_sigma < constants.RN222_LAMBDA:
        checks.append(Check(
            "rate", "warning",
            "Der Anstieg ist langsamer, als es der Zerfall von Radon allein erlaubt. Die Quelle "
            "war wohl nicht konstant, oder das Fenster ist zu kurz.",
        ))
    if result.reached < 0.5:
        checks.append(Check(
            "reached", "warning",
            f"Im Fenster ist erst {result.reached:.0%} des Wegs zur Sättigung zurückgelegt. "
            "Endwert und Zeitkonstante hängen dann stark voneinander ab; länger messen.",
        ))
    else:
        checks.append(Check("reached", "ok",
                            f"Im Fenster sind {result.reached:.0%} des Wegs zur Sättigung "
                            "zurückgelegt."))
    if result.c_inf + result.thoron_amplitude > RD200_LIMIT_BQ_M3:
        checks.append(Check(
            "limit", "warning",
            f"Der Endwert liegt über der Messgrenze des RD200 ({RD200_LIMIT_BQ_M3:.0f} Bq/m³) "
            "und ist nur hochgerechnet.",
        ))
    checks.append(_thoron_check(series, result, options))
    checks.append(progeny_check(series, result.used, result.residuals))
    return checks
