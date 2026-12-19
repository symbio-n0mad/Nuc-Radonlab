r"""Mittelwerte über Kalenderzeiträume: Tag, Woche, Monat, Jahr.

Ein Zeitraum enthält alle Werte, deren Intervallmitte in Ortszeit hineinfällt. Wochen laufen von
Montag bis Sonntag. Die Abdeckung ist der Anteil gültiger Werte an den möglichen:

.. math::

   \text{Abdeckung} = \frac{n_\text{gültig}}{T_\text{Zeitraum} / \Delta t}

mit :math:`T_\text{Zeitraum}` in echten Stunden: Der Tag der Zeitumstellung hat 23 bzw. 25 Stunden.

Angebrochene Zeiträume am Anfang und Ende einer Messung haben daher eine kleine Abdeckung. Ihr
Mittelwert ist weniger aussagekräftig und wird im Plot blass gezeichnet.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import month_names, tr
from radonlab.core.series import DEFAULT_TZ, Series

FREQUENCIES = {"day": "D", "week": "W-SUN", "month": "M", "year": "Y"}
#: Mittlere Tage je Kalendermonat, Februar mit Schaltjahresanteil.
DAYS_PER_MONTH = np.array([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
MIN_COVERAGE = 0.5


@dataclass
class PeriodMeans:
    """Mittelwerte je Zeitraum. ``start`` und ``end`` sind Ortszeit mit Zeitzone."""

    name: str
    freq: str
    labels: list[str]
    start: pd.DatetimeIndex
    end: pd.DatetimeIndex
    mean: np.ndarray
    median: np.ndarray
    n: np.ndarray
    coverage: np.ndarray
    quantity: str = "radon"


@dataclass
class AnnualEstimate:
    """Ergebnis von :func:`annual_mean_estimate`.

    Attributes:
        value: Geschätztes Jahresmittel in Bq/m³ oder ``None``.
        months: Anzahl der Kalendermonate mit ausreichender Abdeckung.
    """

    value: float | None
    months: int


def _label(period: pd.Period, freq: str, lang: str) -> str:
    if freq == "day":
        return period.strftime("%d.%m.%Y")
    if freq == "week":
        iso = period.start_time.isocalendar()
        return tr("week_label", lang, week=iso.week, year=iso.year)
    if freq == "month":
        return f"{month_names(lang)[period.month - 1]} {period.year}"
    return str(period.year)


def period_means(
    series: Series, freq: str = "month", tz: str = DEFAULT_TZ, lang: str = "de"
) -> PeriodMeans:
    """Berechnet Mittelwerte je Tag, Woche, Monat oder Jahr.

    Args:
        series: Messreihe mit Zeitanker.
        freq: ``day``, ``week``, ``month`` oder ``year``.
        tz: Zeitzone, nach der die Kalendergrenzen liegen.
        lang: Sprache der Beschriftung.

    Raises:
        RadonlabError: Kein Zeitanker oder keine gültigen Werte.
    """
    if freq not in FREQUENCIES:
        raise RadonlabError(f"Unbekannter Zeitraum: {freq}")
    mids = series.local_mid_times(tz)
    if mids is None:
        raise RadonlabError(f"{series.name}: Zeiträume brauchen einen Start oder ein Ende.")
    valid = series.valid_mask()
    if not valid.any():
        raise RadonlabError(f"{series.name}: Keine gültigen Messwerte.")

    code = FREQUENCIES[freq]
    ordinals = np.asarray(mids.tz_localize(None)[valid].to_period(code).asi8)
    table = pd.Series(series.values[valid]).groupby(ordinals).agg(["mean", "median", "count"])
    periods = [pd.Period(ordinal=int(key), freq=code) for key in table.index]
    starts = pd.DatetimeIndex([period.start_time for period in periods])
    ends = pd.DatetimeIndex([(period + 1).start_time for period in periods])
    count = table["count"].to_numpy()

    def localize(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
        return index.tz_localize(tz, ambiguous=True, nonexistent="shift_forward")

    # Echte Stunden je Zeitraum: Der Tag der Umstellung hat 23 oder 25 Stunden.
    possible = ((localize(ends) - localize(starts)) / pd.Timedelta(hours=1)).to_numpy()
    possible = possible / series.step_h

    return PeriodMeans(
        name=series.name,
        freq=freq,
        labels=[_label(period, freq, lang) for period in periods],
        start=localize(starts),
        end=localize(ends),
        mean=table["mean"].to_numpy(),
        median=table["median"].to_numpy(),
        n=count,
        coverage=np.minimum(1.0, count / possible),
        quantity=series.quantity,
    )


def annual_mean_estimate(
    series: Series, tz: str = DEFAULT_TZ, min_coverage: float = MIN_COVERAGE
) -> AnnualEstimate:
    r"""Schätzt das Jahresmittel, wenn jeder Kalendermonat ausreichend gemessen wurde.

    Referenzwerte wie 300 Bq/m³ beziehen sich auf Jahresmittel. Eine Messung über Sommer und
    Herbst würde das Jahresmittel meist unterschätzen, weil im Winter seltener gelüftet wird.
    Darum gibt es nur dann eine Schätzung, wenn alle zwölf Kalendermonate mit mindestens
    ``min_coverage`` Abdeckung vorliegen. Dann gilt

    .. math::

       \bar C_\text{Jahr} = \frac{\sum_{m=1}^{12} d_m\,\bar C_m}{\sum_m d_m}

    mit :math:`\bar C_m` als Mittel des Kalendermonats :math:`m` (über mehrere Jahre gemittelt)
    und :math:`d_m` seiner Tageszahl. Jahreszeitliche Korrekturfaktoren für kürzere Messungen
    sind noch nicht eingebaut.
    """
    try:
        months = period_means(series, "month", tz)
    except RadonlabError:
        return AnnualEstimate(None, 0)
    good = months.coverage >= min_coverage
    calendar_month = np.asarray(months.start.month)[good] - 1
    if np.unique(calendar_month).size < 12:
        return AnnualEstimate(None, int(np.unique(calendar_month).size))
    monthly = pd.Series(months.mean[good]).groupby(calendar_month).mean().to_numpy()
    value = float(np.sum(DAYS_PER_MONTH * monthly) / DAYS_PER_MONTH.sum())
    return AnnualEstimate(value, 12)
