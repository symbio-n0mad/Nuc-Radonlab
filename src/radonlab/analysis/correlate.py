r"""Zusammenhänge zwischen Messreihen: gemeinsames Raster, Korrelation mit Zeitversatz.

Gemeinsames Raster
------------------

Radon kommt stündlich, ein Klimasensor vielleicht minütlich. :func:`align` mittelt beide auf ein
gemeinsames Raster, standardmäßig das gröbere der beiden (meist die Stunde). Maßgeblich ist die
Intervallmitte jedes Werts; die Rasterzellen beginnen zur vollen Stunde (UTC). Das Raster ist
lückenlos: Zellen ohne Wert in allen Reihen bleiben als leere Zeilen (NaN) stehen, damit eine
Zeile immer genau einen Rasterschritt bedeutet. Gesättigte und ausgeschlossene Werte fehlen auch
hier.

Drei Ebenen
-----------

Der BfS-Bericht warnt: Zwei Größen mit Tagesgang korrelieren immer, auch wenn die eine die andere
gar nicht beeinflusst; beide folgen dann nur der Tageszeit (Heizung, Nutzung, Sonne). Darum gibt
es drei Ebenen:

``raw``
   Rohdaten auf dem gemeinsamen Raster.
``deseasoned``
   Rohdaten ohne mittleren Tagesgang: Von jedem Wert wird das Mittel seiner Stunde (Ortszeit)
   abgezogen. Übrig bleiben Schwankungen, die nicht an der Tageszeit hängen, etwa durch Wetter.
``daily``
   Tagesmittel (Ortszeit), nur Tage mit mindestens 50 % Abdeckung. Der Bericht nutzt diese
   Ebene für Wettereinflüsse.

Korrelation
-----------

* Pearson-Korrelation :math:`r` (linearer Zusammenhang) und Spearman :math:`\rho`
  (monotoner Zusammenhang, unempfindlich gegen Ausreißer).
* **Effektive Stichprobengröße:** Aufeinanderfolgende Stunden sind nicht unabhängig. Mit den
  Autokorrelationen :math:`\rho_a(k), \rho_b(k)` beim Abstand :math:`k` gilt (Bretherton et
  al. 1999)

  .. math::

     n_\text{eff} = \frac{n}{1 + 2\sum_{k=1}^{K} (1 - k/N)\,\rho_a(k)\,\rho_b(k)}

  mit :math:`N` Rasterzeilen. Summiert wird bis vor den Abstand :math:`K + 1`, an dem eine der
  beiden Autokorrelationen erstmals null oder negativ wird. Die einfachere Form mit nur
  :math:`\rho(1)` unterschätzt bei Radon das Gedächtnis: Das Zählrauschen drückt
  :math:`\rho(1)` (Büro: 0,91, entspräche 11 h), die Werte hängen aber rund 78 h zusammen.

  Der p-Wert kommt aus :math:`t = r\sqrt{(n_\text{eff}-2)/(1-r^2)}`. Ohne diese Korrektur wäre
  bei Tausenden Stundenwerten fast jede Korrelation „signifikant“.
* **Zeitversatz:** :math:`r(k)` zwischen :math:`A(t)` und :math:`B(t + k)`. Ein positiver Versatz
  heißt: B folgt A nach. Als bester Versatz gilt der mit der stärksten Korrelation *desselben
  Vorzeichens* wie ohne Versatz; bei periodischen Signalen gäbe es sonst ein Gegenstück im halben
  Takt. Der BfS-Bericht fand zwischen Außentemperatur und Radon bis zu einen Tag Verzögerung.
* **Stärke** nach Cohen: unter 0,1 kein, unter 0,3 schwacher, unter 0,5 mittlerer, sonst starker
  Zusammenhang.

Eine Korrelation zeigt einen Zusammenhang, keine Ursache.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from radonlab.core.errors import RadonlabError
from radonlab.core.series import DEFAULT_TZ, Series, TimeAnchor, epoch_seconds

LEVELS = ("raw", "deseasoned", "daily")
MIN_POINTS = 10


@dataclass
class Aligned:
    """Zwei oder mehr Reihen auf gemeinsamem Raster. ``values`` hat eine Spalte je Reihe."""

    times: pd.DatetimeIndex
    values: pd.DataFrame
    step_s: float


@dataclass
class Correlation:
    """Ergebnis von :func:`correlate`. ``x`` gehört zu A, ``y`` zu B, beide auf der Ebene."""

    a: str
    b: str
    level: str
    n: int
    n_eff: float
    r: float
    p: float
    rho: float
    slope: float
    intercept: float
    lag_step_h: float
    lags_h: np.ndarray
    r_lags: np.ndarray
    best_lag_h: float
    best_r: float
    x: np.ndarray
    y: np.ndarray

    @property
    def strength(self) -> str:
        """Schlüssel für die Stärke nach Cohen: ``none``, ``weak``, ``medium``, ``strong``."""
        value = abs(self.r)
        return "none" if value < 0.1 else "weak" if value < 0.3 else \
            "medium" if value < 0.5 else "strong"


def _binned(series: Series, step_s: float) -> pd.Series:
    times = series.mid_times
    if times is None:
        raise RadonlabError(f"{series.name}: Für den Vergleich wird die Uhrzeit gebraucht.")
    valid = series.valid_mask()
    keys = np.floor(epoch_seconds(times)[valid] / step_s).astype(np.int64)
    return pd.Series(series.values[valid]).groupby(keys).mean()


def align(series_list: list[Series], step_s: float | None = None) -> Aligned:
    """Bringt Reihen auf ein gemeinsames Raster (siehe Modulbeschreibung).

    Args:
        series_list: Reihen mit Zeitanker.
        step_s: Rasterweite; Standard ist der größte Messabstand der Reihen.

    Raises:
        RadonlabError: Eine Reihe ohne Uhrzeit oder keine gemeinsamen Zeitpunkte.
    """
    step = float(step_s or max(series.step_s for series in series_list))
    # Spalten nach Position, nicht nach Name: Zwei Reihen dürfen gleich heißen.
    columns = {index: _binned(series, step) for index, series in enumerate(series_list)}
    frame = pd.DataFrame(columns).sort_index()
    if frame.dropna().shape[0] < 2:
        raise RadonlabError("Die Reihen überschneiden sich zeitlich nicht.")
    # Lückenloses Raster: Eine Zeile ist immer genau ein Schritt, auch über gemeinsame Lücken.
    frame = frame.reindex(np.arange(frame.index.min(), frame.index.max() + 1))
    times = pd.to_datetime((frame.index.to_numpy() + 0.5) * step, unit="s", utc=True)
    return Aligned(pd.DatetimeIndex(times), frame.reset_index(drop=True), step)


def at_level(aligned: Aligned, level: str, tz: str = DEFAULT_TZ) -> tuple[pd.DataFrame, float]:
    """Werte auf der gewünschten Ebene und deren Schrittweite in Stunden."""
    if level not in LEVELS:
        raise RadonlabError(f"Unbekannte Ebene: {level}")
    local = aligned.times.tz_convert(tz)
    frame = aligned.values.copy()
    if level == "raw":
        return frame, aligned.step_s / 3600
    if level == "deseasoned":
        hours = np.asarray(local.hour)
        return frame - frame.groupby(hours).transform("mean"), aligned.step_s / 3600
    days = np.asarray(local.tz_localize(None).normalize())
    per_day = 86400 / aligned.step_s
    counts = frame.groupby(days).count()
    means = frame.groupby(days).mean().where(counts >= 0.5 * per_day)
    full = pd.date_range(means.index.min(), means.index.max(), freq="D")
    return means.reindex(full).reset_index(drop=True), 24.0


def _autocorrelation(values: np.ndarray) -> np.ndarray:
    """Autokorrelation je Abstand 0 … N−1; Lücken (NaN) zählen nicht mit."""
    finite = np.isfinite(values)
    if finite.sum() < 3:
        return np.ones(1)
    centered = np.where(finite, values - values[finite].mean(), 0.0)
    size = 2 * values.size
    products = np.fft.irfft(np.abs(np.fft.rfft(centered, size)) ** 2, size)[: values.size]
    mask = np.fft.rfft(finite.astype(float), size)
    pairs = np.rint(np.fft.irfft(np.abs(mask) ** 2, size)[: values.size])
    covariance = np.where(pairs > 0, products / np.maximum(pairs, 1), 0.0)
    if covariance[0] <= 0:
        return np.ones(1)
    return covariance / covariance[0]


def _effective_n(n: int, x: np.ndarray, y: np.ndarray) -> float:
    """Effektive Zahl unabhängiger Wertepaare nach Bretherton, siehe Modulbeschreibung."""
    rows = min(x.size, y.size)
    a, b = _autocorrelation(x)[: rows // 2], _autocorrelation(y)[: rows // 2]
    lags = min(a.size, b.size)
    if lags < 2:
        return float(max(n, 3))
    a, b = a[1:lags], b[1:lags]
    stop = np.flatnonzero((a <= 0) | (b <= 0))
    count = int(stop[0]) if stop.size else a.size
    k = np.arange(1, count + 1)
    inflation = 1 + 2 * np.sum((1 - k / rows) * a[:count] * b[:count])
    return float(np.clip(n / max(inflation, 1e-9), 3, n))


def _p_value(r: float, n_eff: float) -> float:
    if abs(r) >= 1:
        return 0.0
    t = r * math.sqrt((n_eff - 2) / (1 - r * r))
    return float(2 * stats.t.sf(abs(t), n_eff - 2))


def correlate(a: Series, b: Series, level: str = "raw", max_lag_h: float = 48.0,
              tz: str = DEFAULT_TZ, step_s: float | None = None) -> Correlation:
    """Korrelation zwischen A und B auf einer Ebene, mit Zeitversatz bis ``max_lag_h``.

    Raises:
        RadonlabError: Keine Uhrzeit, keine Überschneidung oder zu wenige gemeinsame Werte.
    """
    frame, step_h = at_level(align([a, b], step_s), level, tz)
    x_all, y_all = frame.iloc[:, 0].to_numpy(dtype=float), frame.iloc[:, 1].to_numpy(dtype=float)
    both = np.isfinite(x_all) & np.isfinite(y_all)
    if both.sum() < MIN_POINTS:
        raise RadonlabError(f"Zu wenige gemeinsame Werte ({int(both.sum())}) auf dieser Ebene.")
    x, y = x_all[both], y_all[both]
    r = float(stats.pearsonr(x, y)[0])
    rho = float(stats.spearmanr(x, y)[0])
    n_eff = _effective_n(int(both.sum()), x_all, y_all)
    slope, intercept = np.polyfit(x, y, 1)

    steps = int(max_lag_h // step_h)
    lags = np.arange(-steps, steps + 1)
    r_lags = np.full(lags.size, np.nan)
    for index, lag in enumerate(lags):
        if lag >= 0:
            first, second = x_all[: x_all.size - lag], y_all[lag:]
        else:
            first, second = x_all[-lag:], y_all[: y_all.size + lag]
        usable = np.isfinite(first) & np.isfinite(second)
        if usable.sum() >= MIN_POINTS:
            r_lags[index] = np.corrcoef(first[usable], second[usable])[0, 1]
    # Bester Versatz: stärkste Korrelation mit demselben Vorzeichen wie ohne Versatz. Bei
    # periodischen Signalen gäbe es sonst ein gleich starkes Gegenstück im halben Takt.
    signed = np.where(np.isfinite(r_lags), r_lags * np.sign(r or 1.0), -np.inf)
    best = int(np.argmax(signed)) if np.isfinite(r_lags).any() else steps
    return Correlation(
        a=a.name, b=b.name, level=level, n=int(both.sum()), n_eff=n_eff, r=r,
        p=_p_value(r, n_eff), rho=rho, slope=float(slope), intercept=float(intercept),
        lag_step_h=step_h, lags_h=lags * step_h, r_lags=r_lags,
        best_lag_h=float(lags[best] * step_h), best_r=float(r_lags[best]), x=x, y=y,
    )


def correlation_matrix(series_list: list[Series], level: str = "raw", tz: str = DEFAULT_TZ,
                       step_s: float | None = None) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Paarweise Korrelation ohne Versatz.

    Returns:
        Namen, Matrix der :math:`r` und Matrix der p-Werte (mit effektiver Stichprobengröße).
    """
    frame, _ = at_level(align(series_list, step_s), level, tz)
    names = [series.name for series in series_list]
    count = len(names)
    r_matrix, p_matrix = np.eye(count), np.zeros((count, count))
    for i in range(count):
        for j in range(i + 1, count):
            x, y = frame.iloc[:, i].to_numpy(float), frame.iloc[:, j].to_numpy(float)
            both = np.isfinite(x) & np.isfinite(y)
            if both.sum() < MIN_POINTS:
                r_matrix[i, j] = r_matrix[j, i] = np.nan
                p_matrix[i, j] = p_matrix[j, i] = np.nan
                continue
            r = float(np.corrcoef(x[both], y[both])[0, 1])
            p = _p_value(r, _effective_n(int(both.sum()), x, y))
            r_matrix[i, j] = r_matrix[j, i] = r
            p_matrix[i, j] = p_matrix[j, i] = p
    return names, r_matrix, p_matrix


def difference(a: Series, b: Series, name: str | None = None,
               step_s: float | None = None) -> Series:
    """Neue Reihe A − B auf gemeinsamem Raster, etwa Temperatur innen minus außen.

    Die Temperaturdifferenz treibt den Kamineffekt: Ist es drinnen wärmer, entsteht unten im Haus
    Unterdruck, der Bodenluft ansaugt (BfS-Bericht).
    """
    aligned = align([a, b], step_s)
    values = (aligned.values.iloc[:, 0] - aligned.values.iloc[:, 1]).to_numpy(dtype=float)
    start = aligned.times[0] - pd.Timedelta(seconds=aligned.step_s / 2)
    kind = a.quantity if a.quantity == b.quantity else "other"
    return Series(name or f"{a.name} − {b.name}", values, aligned.step_s, quantity=kind,
                  unit=a.unit, anchor=TimeAnchor("start", start), stamp_at="interval_start",
                  metadata={"format": "difference", "a": a.name, "b": b.name})
