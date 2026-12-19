r"""Faltung: Messwerte nach ihrer Lage in einem Zyklus zusammenfassen.

Ein Tagesverlauf, ein Wochenverlauf und ein frei gewählter 10-Tage-Rhythmus sind dieselbe
Rechnung mit anderen Einstellungen. :class:`FoldSpec` legt zwei Dinge fest:

**Position** (die x-Achse): Wo im Zyklus liegt ein Messwert?

=================  ==============================  ==========================
``position``       Bins                            Zyklus (für Statistik)
=================  ==============================  ==========================
``hour_of_day``    Stunde 0–23 (Breite wählbar)    Kalendertag
``hour_of_week``   Stunde 0–167 ab Montag 0 Uhr    Kalenderwoche
``day_of_week``    Montag bis Sonntag              Kalenderwoche
``day_of_month``   Tag 1–31                        Kalendermonat
``week_of_year``   Kalenderwoche 1–53 (ISO)        Jahr
``month_of_year``  Januar bis Dezember             Jahr
``custom``         frei: Periode und Bin-Breite    Zyklusnummer
=================  ==============================  ==========================

**Gruppierung**: Welche Werte bilden eine eigene Kurve? ``all`` (eine Kurve), ``weekday``,
``workday`` (Werktag/Wochenende), ``month_of_year`` (Monat, über Jahre zusammengefasst),
``day``, ``week``, ``month``, ``year`` (jeder Zeitraum einzeln), ``cycle`` (jeder Durchlauf
einer freien Periode), ``cycle_day`` (Tag innerhalb einer freien Periode) sowie nach dem
Ereignis-Tagebuch: ``event`` (Werte innerhalb eines Zeitraums der jeweiligen Kategorie, sonst
„ohne Ereignis“) und ``event_day`` (ganze Kalendertage, an denen ein Ereignis der Kategorie liegt,
etwa „Tage mit Lüften“).

Zuordnung: Maßgeblich ist die Mitte des Messintervalls in Ortszeit, siehe
:attr:`~radonlab.core.series.Series.mid_times`. Kalender-Positionen folgen der Uhr, inklusive
Zeitumstellung. Freie Perioden zählen dagegen physikalische Stunden ab ``origin``, denn ein
Experiment läuft nicht nach der Uhr.

Je Bin werden berechnet: Mittelwert :math:`\bar C_b`, Median, Quartile, Standardabweichung,
Anzahl der Werte und ein 95-%-Vertrauensbereich. Für Letzteren wird zuerst je Zyklus
(etwa je Tag) gemittelt, denn aufeinanderfolgende Stundenwerte sind nicht unabhängig. Mit den
:math:`k` Zyklus-Mitteln :math:`m_1 \dots m_k` und ihrer Standardabweichung :math:`s_m` gilt

.. math::

   \bar C_b \pm t_{0{,}975;\,k_\text{eff}-1}\,\frac{s_m}{\sqrt{k_\text{eff}}}, \qquad
   k_\text{eff} = k\,\frac{1 - \rho}{1 + \rho}

Auch aufeinanderfolgende Zyklen hängen zusammen (Korrelationszeit im Büro: rund 3 Tage). Darum
geht die Autokorrelation :math:`\rho` der Zyklus-Mittel beim Abstand eines Zyklus ein, gemeinsam
geschätzt über alle Bins einer Kurve und auf 0 bis 0,9 begrenzt. Im Büro ist sie 0,66 von Tag zu
Tag und 0,52 von Woche zu Woche; der Bereich wird dadurch etwa 2,2- bzw. 1,8-mal so breit wie
ohne Korrektur. Für die Frage „Ist das Muster echt?“ dient der :func:`Rotationstest
<rotation_test>`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from radonlab.core.durations import format_hours
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import month_names, tr, weekday_names
from radonlab.core.series import DEFAULT_TZ, Series, epoch_seconds

POSITIONS = (
    "hour_of_day",
    "hour_of_week",
    "day_of_week",
    "day_of_month",
    "week_of_year",
    "month_of_year",
    "custom",
)
GROUPS = (
    "all",
    "weekday",
    "workday",
    "month_of_year",
    "day",
    "week",
    "month",
    "year",
    "cycle",
    "cycle_day",
    "event",
    "event_day",
)
_HOUR_BASED = ("hour_of_day", "hour_of_week", "custom")
_NEEDS_PERIOD = ("custom",)
_GROUPS_NEEDING_PERIOD = ("cycle", "cycle_day")
DEFAULT_PERMUTATIONS = 999
#: Obergrenze für die Autokorrelation der Zyklus-Mittel im Vertrauensbereich.
MAX_CYCLE_CORRELATION = 0.9
#: Ab dieser Datenmenge wird der Rotationstest auf 199 Durchläufe begrenzt.
LARGE_DATA = 200_000


@dataclass(frozen=True)
class FoldSpec:
    """Einstellungen einer Faltung.

    Attributes:
        position: Lage im Zyklus, siehe Modulbeschreibung.
        group: Gruppierung, siehe Modulbeschreibung.
        bin_h: Bin-Breite in Stunden; nur für stundenbasierte Positionen. Standard: 1 h,
            bei freien Perioden ab 3 Tagen 1 Tag.
        period_h: Länge der freien Periode in Stunden (für ``custom``, ``cycle``, ``cycle_day``).
        origin: Beginn des ersten Zyklus einer freien Periode. Standard: Messbeginn.
        events: Tagebuch für ``event`` und ``event_day`` als ``(beginn, ende, kategorie)`` in
            Sekunden seit 1970; ``ende`` ist ``None`` bei Zeitpunkten. Siehe
            :func:`radonlab.io.session.event_tuples`.
    """

    position: str = "hour_of_day"
    group: str = "all"
    bin_h: float | None = None
    period_h: float | None = None
    origin: pd.Timestamp | None = None
    events: tuple = ()

    def __post_init__(self) -> None:
        if self.position not in POSITIONS:
            raise RadonlabError(f"Unbekannte Position: {self.position}")
        if self.group not in GROUPS:
            raise RadonlabError(f"Unbekannte Gruppierung: {self.group}")
        needs_period = self.position in _NEEDS_PERIOD or self.group in _GROUPS_NEEDING_PERIOD
        if needs_period and not self.period_h:
            raise RadonlabError("Für eine freie Periode muss die Periodenlänge angegeben sein.")
        if self.group == "cycle_day" and self.period_h < 48:
            raise RadonlabError("Tage im Zyklus gibt es erst ab einer Periode von 2 Tagen.")
        if self.bin_h is not None and self.position not in _HOUR_BASED:
            raise RadonlabError("Die Bin-Breite gilt nur für stundenbasierte Positionen.")
        if self.origin is not None and self.origin.tzinfo is None:
            raise RadonlabError("Der Zyklusbeginn braucht eine Zeitzone.")
        if self.group in ("event", "event_day") and not self.events:
            raise RadonlabError("Diese Gruppierung braucht Einträge im Ereignis-Tagebuch.")


@dataclass
class FoldAxis:
    """Beschreibung der x-Achse einer Faltung.

    Attributes:
        centers: Mitte jedes Bins in Achseneinheiten.
        edges: Bin-Grenzen, eine mehr als ``centers``.
        ticks: Achsenbeschriftung als ``(position, text)``.
        label: Achsentitel.
        period: Länge des ganzen Zyklus in Achseneinheiten, etwa 24 oder 7.
        title: Kurzer Titel der Faltung, etwa „Tagesverlauf“.
        unit: Einheit der Achse für Bin-Namen, etwa ``h`` oder ``d``.
    """

    centers: np.ndarray
    edges: np.ndarray
    ticks: list[tuple[float, str]]
    label: str
    period: float
    title: str
    unit: str = ""


@dataclass
class FoldCurve:
    r"""Ergebnis für eine Gruppe. Alle Arrays haben einen Eintrag je Bin, leere Bins sind NaN.

    Attributes:
        strength: Standardabweichung der Bin-Mittel nach Abzug der Zyklus-Mittel.
        span: Differenz zwischen größtem und kleinstem Bin-Mittel.
        p_value: Ergebnis von :func:`rotation_test`, ``None`` wenn nicht prüfbar.
        n: Anzahl der Werte je Bin.
        n_cycles: Anzahl der Zyklen je Bin.
        cycle_correlation: Autokorrelation :math:`\rho` der Zyklus-Mittel, mit der der
            Vertrauensbereich verbreitert wurde.
    """

    label: str
    mean: np.ndarray
    median: np.ndarray
    p25: np.ndarray
    p75: np.ndarray
    std: np.ndarray
    ci_low: np.ndarray
    ci_high: np.ndarray
    n: np.ndarray
    n_cycles: np.ndarray
    strength: float
    span: float
    p_value: float | None
    cycle_correlation: float = 0.0

    def peak_bin(self) -> int:
        """Index des Bins mit dem höchsten Mittelwert."""
        return int(np.nanargmax(self.mean))

    def low_bin(self) -> int:
        """Index des Bins mit dem niedrigsten Mittelwert."""
        return int(np.nanargmin(self.mean))


@dataclass
class FoldResult:
    """Ergebnis von :func:`fold`."""

    name: str
    spec: FoldSpec
    axis: FoldAxis
    curves: list[FoldCurve]
    permutations: int
    quantity: str = "radon"

    def bin_label(self, index: int) -> str:
        """Lesbarer Name eines Bins, etwa „Sa“ oder „14–15 h“."""
        for position, text in self.axis.ticks:
            if abs(position - self.axis.centers[index]) < 1e-9:
                return text
        low, high = self.axis.edges[index], self.axis.edges[index + 1]
        return f"{low:g}–{high:g} {self.axis.unit}".strip()


def _bin_count(span: float, width: float) -> int:
    count = span / width
    if count < 1 or abs(count - round(count)) > 1e-6:
        raise RadonlabError(f"Die Bin-Breite {width:g} h muss {span:g} h glatt teilen.")
    return int(round(count))


def _local(series: Series, tz: str) -> pd.DatetimeIndex:
    """Intervallmitten als Ortszeit ohne Zeitzonenangabe (Wanduhr)."""
    mids = series.local_mid_times(tz)
    if mids is None:
        raise RadonlabError(
            f"{series.name}: Zeitliche Muster brauchen einen Start oder ein Ende."
        )
    return mids.tz_localize(None)


def _ordinals(local: pd.DatetimeIndex, freq: str) -> np.ndarray:
    return np.asarray(local.to_period(freq).asi8)


def _cycles(series: Series, spec: FoldSpec) -> tuple[np.ndarray, np.ndarray]:
    """Zyklusnummer und Phase in Stunden für eine freie Periode."""
    origin = spec.origin if spec.origin is not None else series.start_time
    elapsed = (series.mid_times - origin.tz_convert("UTC")) / pd.Timedelta(hours=1)
    elapsed = np.asarray(elapsed, dtype=float)
    return np.floor(elapsed / spec.period_h).astype(int), np.mod(elapsed, spec.period_h)


def position_bins(
    series: Series, spec: FoldSpec, tz: str = DEFAULT_TZ, lang: str = "de"
) -> tuple[np.ndarray, np.ndarray, FoldAxis]:
    """Ordnet jedem Messwert einen Bin und einen Zyklus zu.

    Returns:
        ``(bins, zyklen, achse)``: Bin-Index und Zyklus-Kennung je Wert, dazu die Achse.
    """
    local = _local(series, tz)
    position = spec.position
    days = weekday_names(lang)

    if position in ("hour_of_day", "hour_of_week"):
        span = 24.0 if position == "hour_of_day" else 168.0
        width = spec.bin_h or max(1.0, series.step_h)
        count = _bin_count(span, width)
        hours = np.asarray(local.hour + local.minute / 60 + local.second / 3600, dtype=float)
        if position == "hour_of_week":
            hours = hours + 24.0 * np.asarray(local.day_of_week)
            ticks = [(24.0 * day + 12.0, name) for day, name in enumerate(days)]
            cycles = _ordinals(local, "W-SUN")
        else:
            ticks = [(float(hour), f"{hour}") for hour in range(0, 24, 3)]
            cycles = _ordinals(local, "D")
        bins = np.minimum((hours // width).astype(int), count - 1)
        axis = FoldAxis(
            centers=(np.arange(count) + 0.5) * width,
            edges=np.arange(count + 1) * width,
            ticks=ticks,
            label=tr(f"axis_{position}", lang),
            period=span,
            title=tr(f"title_{position}", lang),
            unit="h",
        )
        return bins, cycles, axis

    if position == "custom":
        period = spec.period_h
        width = spec.bin_h or (24.0 if period >= 72 else max(1.0, series.step_h))
        count = _bin_count(period, width)
        cycles, phase = _cycles(series, spec)
        bins = np.minimum((phase // width).astype(int), count - 1)
        scale = 24.0 if period >= 48 else 1.0
        stride = max(1, int(np.ceil(period / scale / 12)))
        ticks = [(float(mark), f"{mark:g}") for mark in np.arange(0, period / scale, stride)]
        axis = FoldAxis(
            centers=(np.arange(count) + 0.5) * width / scale,
            edges=np.arange(count + 1) * width / scale,
            ticks=ticks,
            label=tr("axis_cycle_d" if scale == 24 else "axis_cycle_h", lang),
            period=period / scale,
            title=tr("title_custom", lang, period=format_hours(period)),
            unit="d" if scale == 24 else "h",
        )
        return bins, cycles, axis

    if position == "day_of_week":
        bins = np.asarray(local.day_of_week)
        centers = np.arange(7, dtype=float)
        ticks = list(zip(centers.tolist(), days, strict=True))
        cycles, period = _ordinals(local, "W-SUN"), 7.0
    elif position == "day_of_month":
        bins = np.asarray(local.day) - 1
        centers = np.arange(1, 32, dtype=float)
        ticks = [(float(day), str(day)) for day in (1, 5, 10, 15, 20, 25, 31)]
        cycles, period = _ordinals(local, "M"), 31.0
    elif position == "week_of_year":
        bins = np.asarray(local.isocalendar().week, dtype=int) - 1
        centers = np.arange(1, 54, dtype=float)
        ticks = [(float(week), str(week)) for week in (1, 10, 20, 30, 40, 50)]
        cycles, period = np.asarray(local.isocalendar().year, dtype=int), 53.0
    else:  # month_of_year
        bins = np.asarray(local.month) - 1
        centers = np.arange(1, 13, dtype=float)
        ticks = list(zip(centers.tolist(), month_names(lang), strict=True))
        cycles, period = np.asarray(local.year), 12.0
    axis = FoldAxis(
        centers=centers,
        edges=np.append(centers - 0.5, centers[-1] + 0.5),
        ticks=ticks,
        label=tr(f"axis_{position}", lang),
        period=period,
        title=tr(f"title_{position}", lang),
    )
    return bins, cycles, axis


def _period_labels(local: pd.DatetimeIndex, freq: str, keys: np.ndarray, lang: str) -> dict:
    labels = {}
    for key in np.unique(keys):
        period = pd.Period(ordinal=int(key), freq=freq)
        if freq == "D":
            labels[key] = period.strftime("%d.%m.%Y")
        elif freq == "M":
            labels[key] = f"{month_names(lang)[period.month - 1]} {period.year}"
        else:
            iso = period.start_time.isocalendar()
            labels[key] = tr("week_label", lang, week=iso.week, year=iso.year)
    return labels


def _event_keys(series: Series, spec: FoldSpec, tz: str, lang: str) -> tuple[np.ndarray, dict]:
    """Gruppen aus dem Tagebuch. Schlüssel 0 ist „ohne Ereignis“, danach je Kategorie einer.

    Liegt ein Wert in mehreren Ereignissen, zählt das erste im Tagebuch.
    """
    categories = sorted({category for _, _, category in spec.events})
    code = {category: number for number, category in enumerate(categories, start=1)}
    keys = np.zeros(len(series), dtype=int)
    if spec.group == "event":
        seconds = epoch_seconds(series.mid_times)
        for start, end, category in reversed(spec.events):
            if end is not None:
                keys[(seconds >= start) & (seconds < end)] = code[category]
    else:
        days = _local(series, tz).normalize()
        zone = days.tz if days.tz is not None else None
        for start, end, category in reversed(spec.events):
            first = pd.Timestamp(start, unit="s", tz="UTC").tz_convert(tz).tz_localize(zone)
            last = pd.Timestamp(end if end is not None else start, unit="s", tz="UTC")
            last = last.tz_convert(tz).tz_localize(zone)
            inside = (days >= first.normalize()) & (days <= last.normalize())
            keys[np.asarray(inside)] = code[category]
    labels = {0: tr("no_event", lang)}
    labels.update({number: category for category, number in code.items()})
    return keys, labels


def group_keys(
    series: Series, spec: FoldSpec, tz: str = DEFAULT_TZ, lang: str = "de"
) -> tuple[np.ndarray, dict]:
    """Ordnet jedem Messwert eine Gruppe zu.

    Returns:
        ``(schlüssel, namen)``: Ganzzahliger Gruppenschlüssel je Wert und ein Wörterbuch
        Schlüssel → Anzeigename.
    """
    group = spec.group
    if group == "all":
        return np.zeros(len(series), dtype=int), {0: series.name}
    if group in ("cycle", "cycle_day"):
        cycles, phase = _cycles(series, spec)
        if group == "cycle":
            return cycles, {key: f"{tr('cycle', lang)} {key + 1}" for key in np.unique(cycles)}
        days = (phase // 24).astype(int)
        return days, {key: f"{tr('day', lang)} {key + 1}" for key in np.unique(days)}

    if group in ("event", "event_day"):
        return _event_keys(series, spec, tz, lang)
    local = _local(series, tz)
    if group == "weekday":
        keys = np.asarray(local.day_of_week)
        return keys, dict(enumerate(weekday_names(lang)))
    if group == "workday":
        keys = (np.asarray(local.day_of_week) >= 5).astype(int)
        return keys, {0: tr("workday", lang), 1: tr("weekend_day", lang)}
    if group == "month_of_year":
        keys = np.asarray(local.month) - 1
        return keys, dict(enumerate(month_names(lang)))
    if group == "year":
        keys = np.asarray(local.year)
        return keys, {key: str(key) for key in np.unique(keys)}
    freq = {"day": "D", "week": "W-SUN", "month": "M"}[group]
    keys = _ordinals(local, freq)
    return keys, _period_labels(local, freq, keys, lang)


def rotation_test(
    groups: np.ndarray,
    bins: np.ndarray,
    cycles: np.ndarray,
    values: np.ndarray,
    n_bins: int,
    permutations: int = DEFAULT_PERMUTATIONS,
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray]:
    r"""Prüft, ob ein Muster fest an die Position im Zyklus gebunden ist.

    **Idee:** Ist der Sonntag wirklich der Radon-Tag, dann liegt das Hoch in fast jeder Woche
    am Sonntag. Verdreht man jede Woche einzeln um einen zufälligen Betrag gegen den Kalender,
    landen die Hochs auf verschiedenen Tagen, und das gemittelte Muster wird flach. Ist das
    beobachtete Muster nur Zufall, ändert das Verdrehen nichts Wesentliches.

    **Ablauf:**

    1. Jeder Wert wird um das Mittel seines Zyklus vermindert. Damit zählt nur die Form
       innerhalb des Zyklus, nicht ob eine Woche insgesamt hoch oder niedrig lag.
    2. Musterstärke :math:`S` = Standardabweichung der Bin-Mittelwerte.
    3. Innerhalb jedes Zyklus werden die Werte um eine zufällige Zahl von Plätzen im Kreis
       verschoben, die Bins bleiben stehen. Dann wird :math:`S` neu berechnet.
    4. Nach :math:`N` Wiederholungen mit :math:`r` Fällen :math:`S_\text{zufällig} \ge S`:

       .. math::

          p = \frac{1 + r}{1 + N}

    Ein kleines :math:`p` heißt: Zufälliges Verdrehen erzeugt fast nie ein so starkes Muster.

    **Warum nicht die ganze Reihe verschieben?** Eine Verschiebung der ganzen Zeitreihe dreht
    ein echtes Tagesmuster nur mit, seine Stärke bleibt gleich. Ein solcher Test findet nie
    etwas. Deshalb wird jeder Zyklus einzeln verdreht.

    In einer Simulation mit rotem Rauschen ohne Muster (Korrelationszeit 78 h wie im Büro) ergab
    der Test bei einer Schwelle von 5 % nur 0 bis 2,5 % Fehlalarme. Er ist also eher vorsichtig.
    Der Zufallsgenerator hat einen festen Startwert, gleiche Daten ergeben gleiche p-Werte.

    Args:
        groups: Gruppenindex 0 … G−1 je Wert.
        bins: Bin-Index je Wert.
        cycles: Zyklus-Kennung je Wert. Verdreht wird je Kombination aus Gruppe und Zyklus.
        values: Messwerte, nur gültige.
        n_bins: Anzahl der Bins.
        permutations: Anzahl :math:`N` der Wiederholungen.
        seed: Startwert des Zufallsgenerators.

    Returns:
        ``(stärke, p)`` je Gruppe. ``p`` ist NaN, wenn weniger als 3 Zyklen mit mindestens
        2 Werten oder weniger als 2 belegte Bins vorliegen.
    """
    n_groups = int(groups.max()) + 1 if groups.size else 0
    pairs = np.stack([groups, cycles])
    _, units = np.unique(pairs, axis=1, return_inverse=True)
    units = units.ravel()

    unit_count = np.bincount(units)
    centered = values - (np.bincount(units, weights=values) / unit_count)[units]

    order = np.argsort(units, kind="stable")
    units, centered = units[order], centered[order]
    flat = groups[order] * n_bins + bins[order]
    starts = np.concatenate(([0], np.cumsum(unit_count)[:-1]))
    offset = np.arange(units.size) - starts[units]

    occupancy = np.bincount(flat, minlength=n_groups * n_bins).reshape(n_groups, n_bins)
    occupied = occupancy > 0

    def strength(sample: np.ndarray) -> np.ndarray:
        sums = np.bincount(flat, weights=sample, minlength=n_groups * n_bins)
        means = np.where(occupied, sums.reshape(n_groups, n_bins) / np.maximum(occupancy, 1), 0)
        count = occupied.sum(axis=1)
        mean_of_means = means.sum(axis=1) / np.maximum(count, 1)
        variance = (np.where(occupied, (means - mean_of_means[:, None]) ** 2, 0)).sum(axis=1)
        return np.sqrt(variance / np.maximum(count, 1))

    observed = strength(centered)
    rng = np.random.default_rng(seed)
    exceed = np.zeros(n_groups)
    for _ in range(permutations):
        shift = rng.integers(0, unit_count)
        rotated = starts[units] + (offset + shift[units]) % unit_count[units]
        exceed += strength(centered[rotated]) >= observed - 1e-12
    p_values = (1 + exceed) / (1 + permutations)

    unit_group = np.zeros(unit_count.size, dtype=int)
    unit_group[units] = groups[order]
    usable_units = np.bincount(unit_group[unit_count >= 2], minlength=n_groups)
    testable = (usable_units >= 3) & (occupied.sum(axis=1) >= 2)
    return observed, np.where(testable, p_values, np.nan)


def _cycle_correlation(table: pd.Series) -> dict[int, float]:
    """Autokorrelation der Zyklus-Mittel beim Abstand eines Zyklus, je Gruppe über alle Bins.

    Verglichen wird jedes Zyklus-Mittel eines Bins mit dem des nächsten vorhandenen Zyklus
    desselben Bins, beide als Abweichung vom Bin-Mittel. Unter drei Paaren gilt 0.
    """
    deviation = table - table.groupby(level=[0, 1]).transform("mean")
    following = deviation.groupby(level=[0, 1]).shift(-1)
    numerator = (deviation * following).groupby(level=0).sum()
    denominator = (deviation**2).groupby(level=0).sum()
    pairs = following.notna().groupby(level=0).sum()
    result = {}
    for group in denominator.index:
        if pairs[group] < 3 or denominator[group] <= 0:
            result[int(group)] = 0.0
            continue
        value = numerator[group] / denominator[group]
        result[int(group)] = float(np.clip(value, 0.0, MAX_CYCLE_CORRELATION))
    return result


def fold(
    series: Series,
    spec: FoldSpec,
    tz: str = DEFAULT_TZ,
    lang: str = "de",
    permutations: int = DEFAULT_PERMUTATIONS,
    seed: int = 0,
) -> FoldResult:
    """Faltet eine Messreihe und prüft jedes Muster mit :func:`rotation_test`.

    Args:
        series: Messreihe mit Zeitanker.
        spec: Einstellungen.
        tz: Zeitzone für Kalender-Positionen und -Gruppen.
        lang: Sprache der Beschriftungen.
        permutations: Durchläufe des Rotationstests; 0 schaltet ihn ab. Bei mehr als
            :data:`LARGE_DATA` Werten höchstens 199.
        seed: Startwert des Zufallsgenerators.

    Raises:
        RadonlabError: Kein Zeitanker, ungültige Einstellungen oder keine gültigen Werte.
    """
    bins, cycles, axis = position_bins(series, spec, tz, lang)
    keys, labels = group_keys(series, spec, tz, lang)
    valid = series.valid_mask()
    if not valid.any():
        raise RadonlabError(f"{series.name}: Keine gültigen Messwerte.")
    values = series.values[valid]
    bins, cycles, keys = bins[valid], cycles[valid], keys[valid]

    present = np.unique(keys)
    group_index = np.searchsorted(present, keys)
    n_bins = axis.centers.size
    if values.size > LARGE_DATA:
        permutations = min(permutations, 199)
    if permutations > 0:
        strengths, p_values = rotation_test(
            group_index, bins, cycles, values, n_bins, permutations, seed
        )
    else:
        strengths, _ = rotation_test(group_index, bins, cycles, values, n_bins, 0, seed)
        p_values = np.full(present.size, np.nan)

    frame = pd.DataFrame({"g": group_index, "b": bins, "c": cycles, "v": values})
    per_bin = frame.groupby(["g", "b"]).v
    summary = per_bin.agg(["mean", "median", "std", "count"])
    quartiles = per_bin.quantile([0.25, 0.75]).unstack()
    cycle_table = frame.groupby(["g", "b", "c"]).v.mean()
    cycle_means = cycle_table.groupby(level=[0, 1]).agg(["std", "count"])
    correlation = _cycle_correlation(cycle_table)

    def spread(index: int, column, table: pd.DataFrame) -> np.ndarray:
        result = np.full(n_bins, np.nan)
        if index in table.index.get_level_values(0):
            part = table.xs(index, level=0)[column]
            result[part.index.to_numpy()] = part.to_numpy()
        return result

    curves = []
    for index, key in enumerate(present):
        mean = spread(index, "mean", summary)
        k = spread(index, "count", cycle_means)
        rho = correlation.get(index, 0.0)
        k_eff = k * (1 - rho) / (1 + rho)
        t_value = stats.t.ppf(0.975, np.maximum(k_eff - 1, 1))
        half = np.where(
            k >= 2, t_value * spread(index, "std", cycle_means) / np.sqrt(k_eff), np.nan
        )
        span = float(np.nanmax(mean) - np.nanmin(mean)) if np.isfinite(mean).any() else np.nan
        p_value = None if np.isnan(p_values[index]) else float(p_values[index])
        curves.append(
            FoldCurve(
                label=labels[key],
                mean=mean,
                median=spread(index, "median", summary),
                p25=spread(index, 0.25, quartiles),
                p75=spread(index, 0.75, quartiles),
                std=spread(index, "std", summary),
                ci_low=mean - half,
                ci_high=mean + half,
                n=np.nan_to_num(spread(index, "count", summary)).astype(int),
                n_cycles=np.nan_to_num(k).astype(int),
                strength=float(strengths[index]),
                span=span,
                p_value=p_value,
                cycle_correlation=rho,
            )
        )
    return FoldResult(series.name, spec, axis, curves, permutations, series.quantity)
