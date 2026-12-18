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
Am Fass-Datensatz ergibt das :math:`\chi^2_\text{red} \approx 1{,}1`; die Gewichte passen also.

Unsicherheit
------------

* **Statistisch:** aus der Kovarianzmatrix des Fits, skaliert mit :math:`\chi^2_\text{red}`, und
  fortgepflanzt: :math:`\sigma_T = T\,\sigma_\lambda / \lambda`.
* **Fensterwahl:** Der Fit wird mit um 10, 20 und 30 % später beginnendem Fenster wiederholt. Die
  größte Abweichung von :math:`T_\text{app}` ist die Fensterunsicherheit. Sie ist meist größer als
  die statistische. Ist sie größer als :math:`T_\text{app}` selbst, fällt die Kurve im späteren
  Teil des Fensters kaum noch ab; dann heißt das Ergebnis „Fenster instabil“ statt einer Zahl,
  die beliebig groß werden kann.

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
        thoron_fraction: Bekannter Anteil, 0 bis 1.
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


def _auto_start(series: Series, guard_h: float) -> float:
    t = series.elapsed_h
    saturated = np.flatnonzero((series.flags & Flag.SATURATED) != 0)
    if saturated.size:
        return float(t[saturated[-1]] + guard_h)
    valid = series.valid_mask()
    smoothed = np.convolve(np.where(valid, series.values, 0), np.ones(6) / 6, mode="same")
    return float(t[int(np.argmax(np.where(valid, smoothed, -np.inf)))])


class _Model:
    """Fitfunktion je nach Offset- und Thoron-Einstellung."""

    def __init__(self, options: DecayOptions, first_value: float) -> None:
        self.options = options
        self.fixed_offset = 0.0 if options.offset == "zero" else (
            None if options.offset == "free" else float(options.offset))
        self.fixed_thoron = (options.thoron_fraction * first_value
                             if options.thoron == "known" else 0.0)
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


def _fit_window(t, y, step_h, options: DecayOptions):
    """Gewichteter Fit in einem Fenster; liefert Parameter, Kovarianz und Modell."""
    model = _Model(options, float(y[0]))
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
    t = series.elapsed_h
    valid = series.valid_mask()
    auto_start = options.start_h is None
    start = _auto_start(series, options.guard_h) if auto_start else float(options.start_h)
    auto_end = options.end_h is None
    end = float(t[-1]) if auto_end else float(options.end_h)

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
            noise = float(model_sigma(max(offset, 0.0), series.step_h, options.sensitivity))
            new_end = start + math.log(amplitude / (options.snr_end * noise)) / rate
            new_end = float(min(t[-1], max(new_end, start + MIN_POINTS * series.step_h)))
            if abs(new_end - end) < series.step_h:
                break
            end = new_end
    except (RuntimeError, ValueError) as error:
        message = f"{series.name}: Der Zerfallsfit konvergiert nicht ({error})."
        raise RadonlabError(message) from None

    used = select(start, end)
    names = model.names()
    errors = np.sqrt(np.clip(np.diag(covariance), 0, None))
    sigma = dict(zip(names, errors, strict=True))
    dt = t - t[used][0]
    fitted = model(dt[used], *params)
    weights = model_sigma(fitted, series.step_h, options.sensitivity)
    residuals = (series.values[used] - fitted) / weights
    chi2_red = float((residuals ** 2).sum() / max(used.sum() - len(params), 1))
    if rate <= 0:
        raise RadonlabError(f"{series.name}: Im Fenster nimmt die Konzentration nicht ab.")
    half_life = math.log(2) / rate
    half_life_sigma = half_life * sigma["lambda"] / rate

    # Fensterunsicherheit: später beginnen, gleiches Ende.
    shifted = []
    for share in WINDOW_SHIFTS:
        later = select(start + share * (end - start), end)
        if later.sum() >= MIN_POINTS:
            try:
                other, _, other_model = _fit_window(t[later], series.values[later],
                                                    series.step_h, options)
                other_rate = other_model.unpack(other)[1]
                if other_rate > 0:
                    shifted.append(math.log(2) / other_rate)
            except (RuntimeError, ValueError):
                continue
    window_sigma = max((abs(value - half_life) for value in shifted), default=0.0)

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


def residual_check(z: float) -> Check:
    """Lauftest auf die Vorzeichen der Abweichungen (gemeinsam für alle Fits)."""
    p = 2 * stats.norm.sf(abs(z))
    if p < 0.01:
        return Check(
            "residuals", "warning",
            f"Die Abweichungen vom Fit wechseln zu selten das Vorzeichen (Lauftest p = {p:.3f}). "
            "Das Modell beschreibt die Daten nicht vollständig, etwa wegen schwankender "
            "Dichtigkeit, Temperatur oder eines nicht konstanten Untergrunds.",
        )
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
    checks = [residual_check(result.runs_z)]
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
