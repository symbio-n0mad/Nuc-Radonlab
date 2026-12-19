r"""Halbwertszeit aus einem Abklingversuch.

Im Versuch wird radonhaltige Luft mit dem Messgerät in ein dicht verschlossenes Gefäß gegeben,
ohne Radonquelle. Ist das Gefäß wirklich dicht, nimmt die Konzentration nur durch den Zerfall ab.

Modell
------

Aus der Massenbilanz (siehe Doku „Physik“) folgt für konstante Bedingungen

.. math::

   C(t) = A\,e^{-\lambda_\text{eff}\,(t - t_0)} + B

mit der scheinbaren Zerfallskonstante :math:`\lambda_\text{eff}`, der Amplitude :math:`A` und dem
Offset :math:`B`. Der Offset ist der Wert, gegen den die Kurve strebt: Untergrund des Geräts,
Radon aus den Gefäßwänden oder Radon, das durch ein Leck von außen nachkommt. Die scheinbare
Halbwertszeit ist

.. math::

   T_\text{app} = \frac{\ln 2}{\lambda_\text{eff}}

Fitfenster
----------

* **Beginn:** nach dem letzten gesättigten Wert plus ein Schutzabstand (Standard 6 h), weil das
  Gerät knapp unter der Grenze noch flackert. Ohne Sättigung beginnt das Fenster am Maximum.
  Gibt es mehrere gesättigte Abschnitte, gilt der längste ungesättigte Abschnitt dazwischen; das
  Fenster endet dann spätestens einen Schutzabstand vor der nächsten Sättigung. Liegt der längste
  Abschnitt vor der ersten Sättigung, beginnt es dort am Maximum.
* **Ende:** dort, wo der abklingende Anteil :math:`A e^{-\lambda t}` nur noch so groß ist wie
  das Rauschen eines Einzelwerts beim Offset (Signal-Rausch-Verhältnis 1). Danach misst das Gerät
  nur noch Hintergrund. Diese Werte bestimmen fast nur noch :math:`B` und zeigen beim Büro- und
  Fass-Datensatz systematische Abweichungen. Das Ende wird iterativ mit dem Fit bestimmt.

Beide Grenzen lassen sich auch von Hand setzen.

Gewichtung
----------

Jeder Wert hat die Unsicherheit aus der Zählstatistik
(:func:`radonlab.analysis.stats.counting_sigma`). Sie wird aus dem **Modell** berechnet, nicht aus
dem Messwert: Sonst bekämen zufällig niedrige Werte zu viel Gewicht. Dafür wird zweimal gefittet.
Am Fass-Datensatz ergibt das :math:`\chi^2_\text{red} \approx 1{,}1`. Das ist keine unabhängige
Bestätigung der Gewichte: Die wirksame Empfindlichkeit
(:data:`~radonlab.analysis.stats.DEFAULT_SENSITIVITY_CPM_PER_PCI_L`) wurde am Rauschen eben dieses
Datensatzes bestimmt.

Unsicherheit
------------

* **Statistisch:** aus der Kovarianzmatrix des Fits, skaliert mit :math:`\chi^2_\text{red}`, und
  fortgepflanzt: :math:`\sigma_T = T\,\sigma_\lambda / \lambda`.
* **Korrelierte Abweichungen:** Die Kovarianzmatrix setzt unabhängige Werte voraus. Sind
  aufeinanderfolgende Abweichungen korreliert, wird die statistische Unsicherheit mit
  :math:`f = \sqrt{\tau}` vergrößert, :math:`\tau = 1 + 2\sum_k \rho_k`
  (:func:`autocorrelation_factor`). :math:`\rho_k` ist die Autokorrelation der normierten
  Abweichungen beim Abstand von :math:`k` Werten; die Summe bricht nach Geyer ab, sobald die Summe
  zweier aufeinanderfolgender Glieder :math:`\rho_{2m} + \rho_{2m+1}` nicht mehr positiv ist.
  :math:`f` ist nie kleiner als 1. Das ist eine Näherung für langsam veränderliche Modelle; am
  Fass ergibt sie :math:`f \approx 1{,}24`.
* **Fensterwahl:** Der Fit wird mit um 10, 20 und 30 % später beginnendem Fenster wiederholt. Ein
  späteres Fenster enthält weniger Werte; schon das Rauschen verschiebt :math:`T_\text{app}` dann
  im Mittel um :math:`\sqrt{\sigma_s^2 - \sigma^2}` (:math:`\sigma_s` statistische Unsicherheit
  des späteren, :math:`\sigma` des ganzen Fensters). Als Fensterunsicherheit zählt nur der
  Überschuss der Abweichungen :math:`d` darüber: :math:`d^2 - (\sigma_s^2 - \sigma^2)`, über die
  drei Fenster nach ihrer Genauigkeit gewichtet gemittelt, davon die Wurzel, falls positiv
  (:func:`window_excess`). Ohne echte Fensterabhängigkeit ist sie darum meist klein oder null.
  Fällt die Kurve in einem späteren Fenster
  nicht mehr deutlich ab (Rate nicht größer als ihre Unsicherheit) oder ist die
  Fensterunsicherheit größer als :math:`T_\text{app}` selbst, heißt das Ergebnis
  „Fenster instabil“ statt einer Zahl, die beliebig groß werden kann.
* **Thoron, bekannter Anteil:** In den späteren Fenstern bleibt die Pb-212-Amplitude die des
  ganzen Fensters, abgeklungen bis zum späteren Beginn.

Prüfungen
---------

* **Residuen:** Der Wald-Wolfowitz-Lauftest prüft, ob die Vorzeichen der Abweichungen zufällig
  wechseln. Lange Läufe auf einer Seite heißen: Das Modell beschreibt die Daten nicht vollständig.
* **Thoron:** Ein Folgeprodukt von Thoron (Pb-212, gut 10 h) würde am Anfang eine zweite, schnelle
  Komponente erzeugen. Ob das prüfbar ist, hängt davon ab, wie früh das Fenster beginnt: Nach fünf
  Pb-212-Halbwertszeiten (gut 50 h) wäre ein Rest auf unter 3 % abgeklungen und nicht mehr
  sichtbar.
* **Halbwertszeit über der von Radon-222:** physikalisch nur mit Nachlieferung möglich, etwa einer
  Quelle im Gefäß, oder mit falschem Offset.
* **Zerfallsprodukte:** Nach einer schnellen Änderung der Konzentration brauchen die kurzlebigen
  Folgeprodukte im Gerät (Po-218, Pb-214, Bi-214) etwa 3 h bis zum Gleichgewicht. Weichen die
  Messwerte in den ersten 3 h des Fensters im Mittel deutlich vom Fit ab (mehr als drei
  Standardabweichungen des Mittels), schwingen sie vermutlich noch ein; das Fenster sollte dann
  später beginnen. Beginnt das Fenster mehr als 3 h nach dem letzten gesättigten Wert, ist das
  Einschwingen vorbei und nicht mehr prüfbar, stört aber auch nicht.

Die Halbwertszeiten von Rn-222 und Pb-212 kommen aus der Nukliddatenbank
(:mod:`radonlab.physics.nuclides`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from scipy import stats
from scipy.optimize import curve_fit

from radonlab.analysis.stats import DEFAULT_SENSITIVITY_CPM_PER_PCI_L, counting_sigma
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Flag, Series
from radonlab.physics import constants, nuclides

DEFAULT_GUARD_H = 6.0
DEFAULT_SNR_END = 1.0
MIN_POINTS = 8
#: Startverschiebungen für die Fensterunsicherheit, als Anteil der Fensterlänge.
WINDOW_SHIFTS = (0.1, 0.2, 0.3)
#: Nach so vielen Pb-212-Halbwertszeiten ist ein Thoron-Rest nicht mehr sichtbar (unter 3 %).
THORON_VISIBLE_HALF_LIVES = 5
#: Zeit, bis die kurzlebigen Folgeprodukte im Gerät eingeschwungen sind.
PROGENY_H = 3.0


@dataclass
class DecayOptions:
    """Einstellungen des Zerfallsfits.

    Attributes:
        start_h, end_h: Fenster in Stunden seit Messbeginn; ``None`` bestimmt es automatisch.
        guard_h: Schutzabstand nach der Sättigung.
        snr_end: Signal-Rausch-Verhältnis, bei dem das automatische Fenster endet.
        offset: ``"free"`` (wird gefittet), ``"zero"`` oder ein fester Wert in Bq/m³.
        thoron: ``"none"`` (Quelle ohne Thoron), ``"unknown"`` (Pb-212-Anteil wird mitgefittet)
            oder ``"known"`` (Anteil ``thoron_fraction`` am Signal zu Fensterbeginn).
        thoron_fraction: Bekannter Anteil, 0 bis unter 1.
        sensitivity: Empfindlichkeit für die Gewichte, siehe :func:`counting_sigma`.
    """

    start_h: float | None = None
    end_h: float | None = None
    guard_h: float = DEFAULT_GUARD_H
    snr_end: float = DEFAULT_SNR_END
    offset: Literal["free", "zero"] | float = "free"
    thoron: Literal["none", "unknown", "known"] = "none"
    thoron_fraction: float = 0.0
    sensitivity: float = DEFAULT_SENSITIVITY_CPM_PER_PCI_L


@dataclass
class Check:
    """Ergebnis einer Plausibilitätsprüfung.

    Attributes:
        name: Kurzname, etwa ``"residuals"``.
        verdict: ``"ok"``, ``"warning"`` oder ``"untestable"``.
        message: Erklärung für Anwender.
    """

    name: str
    verdict: Literal["ok", "warning", "untestable"]
    message: str


@dataclass
class DecayResult:
    """Ergebnis von :func:`fit_decay`. Zeiten in Stunden seit Messbeginn."""

    name: str
    start_h: float
    end_h: float
    auto_start: bool
    auto_end: bool
    lambda_eff: float
    lambda_sigma: float
    half_life_h: float
    half_life_sigma: float
    half_life_window_sigma: float
    amplitude: float
    offset: float
    offset_sigma: float
    offset_mode: str
    thoron_amplitude: float
    thoron_sigma: float
    chi2_red: float
    n_points: int
    runs_z: float
    t: np.ndarray
    values: np.ndarray
    used: np.ndarray
    model: np.ndarray
    residuals: np.ndarray
    checks: list[Check] = field(default_factory=list)
    #: Faktor, um den die statistischen Unsicherheiten wegen korrelierter Abweichungen vergrößert
    #: sind (siehe :func:`autocorrelation_factor`).
    sigma_factor: float = 1.0

    @property
    def half_life_total_sigma(self) -> float:
        """Statistische und Fensterunsicherheit quadratisch addiert."""
        return math.hypot(self.half_life_sigma, self.half_life_window_sigma)

    @property
    def window_unstable(self) -> bool:
        """Ein späterer Fensterbeginn verschiebt T½ um mehr als T½ selbst.

        Dann fällt die Kurve im späteren Teil des Fensters kaum noch ab, und die
        Fensterunsicherheit ist keine sinnvolle Zahl mehr (sie kann beliebig groß werden).
        """
        return not math.isfinite(self.half_life_window_sigma) or \
            self.half_life_window_sigma > self.half_life_h

    @property
    def ratio_to_radon(self) -> float:
        """Scheinbare Halbwertszeit im Verhältnis zur Halbwertszeit von Radon-222."""
        return constants.RN222_LAMBDA / self.lambda_eff

    def curve(self, t: np.ndarray) -> np.ndarray:
        """Fitkurve zu beliebigen Zeiten (Stunden seit Messbeginn)."""
        dt = np.asarray(t, dtype=float) - self.start_h
        return (self.amplitude * np.exp(-self.lambda_eff * dt) + self.offset
                + self.thoron_amplitude * np.exp(-constants.PB212_LAMBDA * dt))


def model_sigma(values, step_h: float, sensitivity: float) -> np.ndarray:
    """Zählstatistik als Fitgewicht; Werte unter 1 Bq/m³ zählen wie 1 Bq/m³."""
    return counting_sigma(np.maximum(values, 1.0), step_h, sensitivity)


def _auto_start(series: Series, guard_h: float) -> tuple[float, float]:
    """Automatischer Fensterbeginn und spätestes Fensterende (siehe Modulbeschreibung)."""
    t = series.elapsed_h
    valid = series.valid_mask()
    saturated = np.flatnonzero((series.flags & Flag.SATURATED) != 0)
    stop, end = t.size, float(t[-1])
    if saturated.size:
        bounds = np.concatenate(([-1], saturated, [t.size]))
        k = int(np.argmax(np.diff(bounds)))  # längster ungesättigter Abschnitt
        before, after = int(bounds[k]), int(bounds[k + 1])
        if after < t.size:
            end = float(t[after] - guard_h)
        if before >= 0:
            return float(t[before] + guard_h), end
        stop = after
    smoothed = np.convolve(np.where(valid, series.values, 0), np.ones(6) / 6, mode="same")
    inside = valid & (np.arange(t.size) < stop)
    return float(t[int(np.argmax(np.where(inside, smoothed, -np.inf)))]), end


class _Model:
    """Fitfunktion je nach Offset- und Thoron-Einstellung."""

    def __init__(self, options: DecayOptions, first_value: float,
                 thoron_amplitude: float | None = None) -> None:
        self.options = options
        self.fixed_offset = 0.0 if options.offset == "zero" else (
            None if options.offset == "free" else float(options.offset))
        if options.thoron != "known":
            self.fixed_thoron = 0.0
        elif thoron_amplitude is not None:
            self.fixed_thoron = float(thoron_amplitude)
        else:
            self.fixed_thoron = options.thoron_fraction * first_value
        self.free_thoron = options.thoron == "unknown"

    def names(self) -> list[str]:
        names = ["A", "lambda"]
        if self.fixed_offset is None:
            names.append("B")
        if self.free_thoron:
            names.append("a")
        return names

    def unpack(self, params) -> tuple[float, float, float, float]:
        values = dict(zip(self.names(), params, strict=True))
        offset = values.get("B", self.fixed_offset)
        thoron = values.get("a", self.fixed_thoron)
        return values["A"], values["lambda"], offset, thoron

    def __call__(self, dt, *params):
        amplitude, rate, offset, thoron = self.unpack(params)
        thoron_part = thoron * np.exp(-constants.PB212_LAMBDA * dt)
        return amplitude * np.exp(-rate * dt) + offset + thoron_part


def _fit_window(t, y, step_h, options: DecayOptions, thoron_amplitude: float | None = None):
    """Gewichteter Fit in einem Fenster; liefert Parameter, Kovarianz und Modell.

    ``thoron_amplitude`` legt beim bekannten Thoron-Anteil die Pb-212-Amplitude zu Fensterbeginn
    fest (für spätere Fenster); sonst gilt der Anteil am ersten Wert.
    """
    model = _Model(options, float(y[0]), thoron_amplitude)
    dt = t - t[0]
    tail = float(np.median(y[-max(3, y.size // 10):]))
    guess = {"A": max(float(y[0]) - tail, 1.0), "lambda": constants.RN222_LAMBDA,
             "B": max(tail, 0.0), "a": 0.0}
    params = [guess[name] for name in model.names()]
    # Amplituden und Zerfallskonstante sind physikalisch nicht negativ, der Offset schon
    # (etwa wenn der Untergrund des Geräts abgezogen wird).
    lower = {"A": 0.0, "lambda": 0.0, "B": -np.inf, "a": 0.0}
    bounds = ([lower[name] for name in model.names()], [np.inf] * len(params))
    for attempt in range(2):  # erst mit Messwerten, dann mit Modellwerten gewichten
        weights_from = y if attempt == 0 else model(dt, *params)
        params, covariance = curve_fit(
            model, dt, y, p0=params,
            sigma=model_sigma(weights_from, step_h, options.sensitivity), absolute_sigma=False,
            bounds=bounds, max_nfev=20000,
        )
    return params, covariance, model


def autocorrelation_factor(residuals: np.ndarray) -> float:
    r"""Vergrößerungsfaktor der statistischen Unsicherheit bei korrelierten Abweichungen.

    :math:`f = \sqrt{\tau}` mit :math:`\tau = -1 + 2\sum_{m \ge 0} \Gamma_m`,
    :math:`\Gamma_m = \rho_{2m} + \rho_{2m+1}` (:math:`\rho_0 = 1`), summiert, solange
    :math:`\Gamma_m > 0` (Geyers „initial positive sequence“), höchstens bis zum Abstand
    :math:`n/4`. Für unabhängige Abweichungen ist :math:`\tau = 1`. Lücken im Fenster werden
    übergangen, die Abstände zählen in Werten. Nie kleiner als 1.
    """
    values = np.asarray(residuals, dtype=float)
    values = values[np.isfinite(values)]
    n = values.size
    if n < 10:
        return 1.0
    values = values - values.mean()
    norm = float((values * values).sum())
    if norm <= 0:
        return 1.0

    def rho(k: int) -> float:
        return 1.0 if k == 0 else float((values[:-k] * values[k:]).sum() / norm)

    tau, m = -1.0, 0
    while 2 * m + 1 <= n // 4:
        gamma = rho(2 * m) + rho(2 * m + 1)
        if gamma <= 0:
            break
        tau += 2 * gamma
        m += 1
    return float(math.sqrt(max(tau, 1.0)))


def window_excess(value: float, sigma: float, shifted: list[tuple[float, float]]) -> float:
    r"""Fensterunsicherheit: Überschuss der Abweichungen über das Rauschen späterer Fenster.

    Je späterem Fenster ist :math:`d_i^2 - v_i` mit :math:`v_i = \sigma_i^2 - \sigma^2` ein
    erwartungstreuer Schätzwert für das Quadrat einer echten Fensterabhängigkeit; ohne sie
    streut er mit der Varianz :math:`2 v_i^2`. Die Werte werden darum mit :math:`1/v_i^2`
    gewichtet gemittelt, und die Wurzel des (nicht negativen) Mittels ist die Fensterunsicherheit.
    :math:`v_i` ist mindestens :math:`(0{,}1\,\sigma)^2`.

    Args:
        value, sigma: Ergebnis und statistische Unsicherheit im ganzen Fenster.
        shifted: Ergebnis und statistische Unsicherheit je späterem Fenster.
    """
    if not shifted:
        return 0.0
    floor = max((0.1 * sigma) ** 2, 1e-300)
    weighted = total = 0.0
    for other, other_sigma in shifted:
        expected = max(other_sigma ** 2 - sigma ** 2, floor)
        weight = 1 / expected ** 2
        weighted += weight * ((other - value) ** 2 - expected)
        total += weight
    return math.sqrt(max(weighted / total, 0.0))


def runs_z(residuals: np.ndarray) -> float:
    """Wald-Wolfowitz-Lauftest: z-Wert der Anzahl Vorzeichenwechsel."""
    signs = np.sign(residuals[residuals != 0])
    positive, negative = int((signs > 0).sum()), int((signs < 0).sum())
    if positive < 2 or negative < 2:
        return 0.0
    runs = 1 + int(np.count_nonzero(np.diff(signs)))
    total = positive + negative
    expected = 2 * positive * negative / total + 1
    variance = (expected - 1) * (expected - 2) / (total - 1)
    return float((runs - expected) / math.sqrt(variance))


def fit_decay(series: Series, options: DecayOptions | None = None) -> DecayResult:
    """Bestimmt die scheinbare Halbwertszeit eines Abklingversuchs.

    Args:
        series: Messreihe; gesättigte und ausgeschlossene Werte werden nie verwendet.
        options: Einstellungen, siehe :class:`DecayOptions`.

    Raises:
        RadonlabError: Zu wenige Werte im Fenster oder der Fit konvergiert nicht.
    """
    options = options or DecayOptions()
    if options.thoron == "known" and not 0 <= options.thoron_fraction < 1:
        raise RadonlabError("Der Thoron-Anteil muss zwischen 0 und 1 liegen.")
    if len(series) < MIN_POINTS:
        raise RadonlabError(f"{series.name}: Zu wenige Werte im Fitfenster.")
    t = series.elapsed_h
    valid = series.valid_mask()
    auto_start = options.start_h is None
    latest = float(t[-1])
    if auto_start:
        start, latest = _auto_start(series, options.guard_h)
    else:
        start = float(options.start_h)
    auto_end = options.end_h is None
    end = latest if auto_end else float(options.end_h)

    def select(low: float, high: float) -> np.ndarray:
        return valid & (t >= low) & (t <= high)

    try:
        for _ in range(4):
            used = select(start, end)
            if used.sum() < MIN_POINTS:
                raise RadonlabError(f"{series.name}: Zu wenige Werte im Fitfenster.")
            params, covariance, model = _fit_window(t[used], series.values[used],
                                                    series.step_h, options)
            amplitude, rate, offset, thoron = model.unpack(params)
            if not auto_end or rate <= 0 or amplitude <= 0:
                break
            noise = float(model_sigma(max(offset, 0.0), series.averaging_h, options.sensitivity))
            new_end = start + math.log(amplitude / (options.snr_end * noise)) / rate
            new_end = float(min(latest, max(new_end, start + MIN_POINTS * series.step_h)))
            if abs(new_end - end) < series.step_h:
                break
            end = new_end
    except (RuntimeError, ValueError) as error:
        message = f"{series.name}: Der Zerfallsfit konvergiert nicht ({error})."
        raise RadonlabError(message) from None

    used = select(start, end)
    names = model.names()
    errors = np.sqrt(np.clip(np.diag(covariance), 0, None))
    dt = t - t[used][0]
    fitted = model(dt[used], *params)
    weights = model_sigma(fitted, series.averaging_h, options.sensitivity)
    residuals = (series.values[used] - fitted) / weights
    chi2_red = float((residuals ** 2).sum() / max(used.sum() - len(params), 1))
    factor = autocorrelation_factor(residuals)
    sigma = {name: float(value) * factor for name, value in zip(names, errors, strict=True)}
    if rate <= 0:
        raise RadonlabError(f"{series.name}: Im Fenster nimmt die Konzentration nicht ab.")
    half_life = math.log(2) / rate
    half_life_sigma = half_life * sigma["lambda"] / rate

    # Fensterunsicherheit: später beginnen, gleiches Ende. Es zählt nur der Überschuss über das
    # Rauschen des kürzeren Fensters (siehe Modulbeschreibung).
    shifted = []
    unstable = False
    for share in WINDOW_SHIFTS:
        later = select(start + share * (end - start), end)
        if later.sum() >= MIN_POINTS:
            lead = float(t[later][0] - t[used][0])
            thoron_later = (thoron * math.exp(-constants.PB212_LAMBDA * lead)
                            if options.thoron == "known" else None)
            try:
                other, other_covariance, other_model = _fit_window(
                    t[later], series.values[later], series.step_h, options, thoron_later)
            except (RuntimeError, ValueError):
                continue
            other_rate = other_model.unpack(other)[1]
            other_sigma = math.sqrt(max(float(other_covariance[1, 1]), 0.0)) * factor
            if not other_rate > 0 or not other_sigma < other_rate:
                unstable = True  # im späteren Fenster fällt die Kurve nicht mehr deutlich ab
                continue
            other_half_life = math.log(2) / other_rate
            shifted.append((other_half_life, other_half_life * other_sigma / other_rate))
    window_sigma = math.inf if unstable else window_excess(half_life, half_life_sigma, shifted)

    result = DecayResult(
        name=series.name, start_h=float(t[used][0]), end_h=float(t[used][-1]),
        auto_start=auto_start, auto_end=auto_end,
        lambda_eff=float(rate), lambda_sigma=float(sigma["lambda"]),
        half_life_h=half_life, half_life_sigma=half_life_sigma,
        half_life_window_sigma=window_sigma,
        amplitude=float(amplitude), offset=float(offset),
        offset_sigma=float(sigma.get("B", 0.0)), offset_mode=str(options.offset),
        thoron_amplitude=float(thoron), thoron_sigma=float(sigma.get("a", 0.0)),
        chi2_red=chi2_red, n_points=int(used.sum()), runs_z=runs_z(residuals),
        t=t, values=series.values, used=used, model=np.empty(0), residuals=residuals,
        sigma_factor=factor,
    )
    result.model = result.curve(t)
    result.checks = _checks(series, result, options)
    return result


def pb212_text() -> str:
    """Halbwertszeit von Pb-212 für Prüftexte, etwa „10,630(7) h, DDEP“."""
    value = nuclides.half_life("Pb-212")
    return f"{value.text}, {value.source}"

def _thoron_check(series: Series, result: DecayResult, options: DecayOptions) -> Check:
    if options.thoron != "none":
        return Check("thoron", "ok", "Thoron-Anteil wird im Modell berücksichtigt.")
    lead = THORON_VISIBLE_HALF_LIVES * constants.PB212_HALF_LIFE_H
    if result.start_h - float(series.elapsed_h[0]) > lead:
        return Check(
            "thoron", "untestable",
            f"Das Fenster beginnt erst {result.start_h:.0f} h nach Messbeginn. Ein Thoron-Rest "
            f"(Pb-212, {pb212_text()}) wäre dann längst abgeklungen: nicht prüfbar.",
        )
    with_thoron = DecayOptions(**{**options.__dict__, "thoron": "unknown",
                                  "start_h": result.start_h, "end_h": result.end_h})
    try:
        alternative = fit_decay(series, with_thoron)
    except RadonlabError:
        return Check("thoron", "untestable", "Der Vergleichsfit mit Thoron-Anteil gelingt nicht.")
    k = result.n_points
    aic_simple = k * math.log(result.chi2_red * (k - 3)) + 2 * 3
    aic_thoron = k * math.log(alternative.chi2_red * (k - 4)) + 2 * 4
    significant = alternative.thoron_amplitude > 3 * max(alternative.thoron_sigma, 1e-9)
    if aic_simple - aic_thoron > 10 and significant:
        return Check(
            "thoron", "warning",
            f"Eine schnelle Komponente mit {pb212_text()} passt deutlich besser "
            f"(Amplitude {alternative.thoron_amplitude:.0f} Bq/m³). Das spricht gegen „ohne "
            "Thoron“ oder für einen anderen schnellen Effekt am Anfang.",
        )
    return Check("thoron", "ok", "Kein Hinweis auf einen Thoron-Anteil.")


#: Ab diesem Faktor nennt die Residuenprüfung die korrelierten Abweichungen.
CORRELATION_NOTE_FACTOR = 1.1


def residual_check(z: float, factor: float = 1.0) -> Check:
    """Lauftest auf die Vorzeichen der Abweichungen (gemeinsam für alle Fits).

    Args:
        z: z-Wert des Lauftests, siehe :func:`runs_z`.
        factor: Faktor aus :func:`autocorrelation_factor`; ab
            :data:`CORRELATION_NOTE_FACTOR` wird er im Text genannt.
    """
    p = 2 * stats.norm.sf(abs(z))
    note = ""
    if factor >= CORRELATION_NOTE_FACTOR:
        note = (f" Aufeinanderfolgende Abweichungen sind korreliert; die statistischen "
                f"Unsicherheiten sind darum um den Faktor {factor:.2f} vergrößert.")
    if p < 0.01:
        return Check(
            "residuals", "warning",
            f"Die Abweichungen vom Fit wechseln zu selten das Vorzeichen (Lauftest p = {p:.3f}). "
            "Das Modell beschreibt die Daten nicht vollständig, etwa wegen schwankender "
            "Dichtigkeit, Temperatur oder eines nicht konstanten Untergrunds." + note,
        )
    if note:
        return Check("residuals", "ok",
                     f"Vorzeichenwechsel unauffällig (Lauftest p = {p:.2f})." + note)
    return Check("residuals", "ok", f"Abweichungen zufällig verteilt (p = {p:.2f}).")


def chi2_check(chi2_red: float) -> Check | None:
    """Warnung, wenn die Streuung deutlich größer ist als die Zählstatistik."""
    if chi2_red > 2:
        return Check("chi2", "warning",
                     f"χ²_red = {chi2_red:.1f}: Die Streuung ist größer als die Zählstatistik.")
    return None


def progeny_check(series: Series, used: np.ndarray, residuals: np.ndarray) -> Check:
    """Schwingen die Folgeprodukte am Fensteranfang noch ein? Siehe Modulbeschreibung.

    Args:
        series: Messreihe.
        used: Maske der Werte im Fit.
        residuals: Normierte Abweichungen der Werte in ``used``, in derselben Reihenfolge.
    """
    t = series.elapsed_h
    start = float(t[used][0])
    saturated = np.flatnonzero(((series.flags & Flag.SATURATED) != 0) & (t < start))
    if saturated.size and start - float(t[saturated[-1]]) > PROGENY_H:
        return Check(
            "progeny", "untestable",
            f"Das Fenster beginnt {start - float(t[saturated[-1]]):.0f} h nach dem letzten "
            "gesättigten Wert. Die Zerfallsprodukte im Gerät sind dann eingeschwungen: nicht "
            "prüfbar, stört aber auch nicht.",
        )
    first = t[used] < start + PROGENY_H
    count = int(first.sum())
    if count < 2:
        return Check("progeny", "untestable",
                     "Zu wenige Werte in den ersten 3 h des Fensters für diese Prüfung.")
    z = float(residuals[first].mean() * math.sqrt(count))
    if abs(z) > 3:
        return Check(
            "progeny", "warning",
            f"In den ersten {PROGENY_H:.0f} h des Fensters liegen die Werte im Mittel "
            f"{'über' if z > 0 else 'unter'} dem Fit ({z:+.1f} σ). Vermutlich schwingen die "
            "Zerfallsprodukte im Gerät noch ein; das Fenster etwas später beginnen lassen.",
        )
    return Check("progeny", "ok", "Kein Einschwingen der Zerfallsprodukte am Fensteranfang.")


def _checks(series: Series, result: DecayResult, options: DecayOptions) -> list[Check]:
    checks = [residual_check(result.runs_z, result.sigma_factor)]
    if result.window_unstable:
        checks.append(Check(
            "window", "warning",
            "Das Ergebnis hängt stark vom Fenster ab: Beginnt es etwas später, fällt die Kurve "
            "kaum noch ab. Fenster auf den eigentlichen Abklingversuch begrenzen.",
        ))
    radon = nuclides.half_life("Rn-222")
    if result.half_life_h - 2 * result.half_life_total_sigma > radon.hours:
        checks.append(Check(
            "half_life", "warning",
            f"Die scheinbare Halbwertszeit ist länger als die von Radon-222 ({radon.hours:.2f} h, "
            f"{radon.source}). Das geht nur mit Nachlieferung (Quelle im Gefäß) oder einem "
            "falschen Offset.",
        ))
    chi2 = chi2_check(result.chi2_red)
    if chi2 is not None:
        checks.append(chi2)
    checks.append(_thoron_check(series, result, options))
    checks.append(progeny_check(series, result.used, result.residuals))
    return checks
