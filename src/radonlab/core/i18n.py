"""Texte auf Deutsch und Englisch.

Jeder Eintrag ist ``schlüssel: (deutsch, englisch)``. Neue Texte kommen immer in beiden Sprachen.
"""

from __future__ import annotations

_TEXTS = {
    # Kennzahlen
    "n_total": ("Anzahl Werte", "Number of values"),
    "n_valid": ("Gültige Werte", "Valid values"),
    "n_saturated": ("Gesättigte Werte", "Saturated values"),
    "n_excluded": ("Ausgeschlossene Werte", "Excluded values"),
    "n_gaps": ("Lücken", "Gaps"),
    "coverage": ("Abdeckung", "Coverage"),
    "step": ("Messabstand", "Sampling interval"),
    "start": ("Messbeginn", "Start"),
    "end": ("Messende", "End"),
    "duration": ("Messdauer", "Duration"),
    "mean": ("Mittelwert", "Mean"),
    "median": ("Median", "Median"),
    "std": ("Standardabweichung", "Standard deviation"),
    "geo_mean": ("Geometrisches Mittel", "Geometric mean"),
    "geo_std": ("Geometrische Std.-Abw. (GSD)", "Geometric std. dev. (GSD)"),
    "p5": ("Perzentil 5 %", "5th percentile"),
    "p25": ("Perzentil 25 %", "25th percentile"),
    "p75": ("Perzentil 75 %", "75th percentile"),
    "p95": ("Perzentil 95 %", "95th percentile"),
    "iqr": ("Interquartilsabstand", "Interquartile range"),
    "min": ("Minimum", "Minimum"),
    "min_at": ("Minimum am", "Minimum at"),
    "max": ("Maximum", "Maximum"),
    "max_at": ("Maximum am", "Maximum at"),
    "max_rise": ("Steilster Anstieg", "Steepest rise"),
    "max_rise_at": ("Steilster Anstieg am", "Steepest rise at"),
    "max_fall": ("Steilster Abfall", "Steepest fall"),
    "max_fall_at": ("Steilster Abfall am", "Steepest fall at"),
    "exposure": ("Integrierte Exposition", "Integrated exposure"),
    "above": ("Zeitanteil über", "Time above"),
    "sigma": ("Zählstatistik beim Mittelwert (1σ)", "Counting statistics at mean (1σ)"),
    "decorrelation": ("Korrelationszeit", "Decorrelation time"),
    "night_day": ("Nacht/Tag-Verhältnis", "Night/day ratio"),
    "weekend": ("Wochenende/Werktag-Verhältnis", "Weekend/weekday ratio"),
    "annual_mean": ("Jahresmittel (geschätzt)", "Annual mean (estimated)"),
    "annual_missing": ("nur {months} von 12 Monaten", "only {months} of 12 months"),
    "daily_pattern": ("Tagesgang (Spanne)", "Daily pattern (range)"),
    "weekly_pattern": ("Wochengang (Spanne)", "Weekly pattern (range)"),
    "key": ("Kennzahl", "Metric"),
    # Bewertung des Rotationstests
    "span": ("Spanne", "Range"),
    "p_strong": ("deutlich", "clear"),
    "p_likely": ("wahrscheinlich", "likely"),
    "p_none": ("nicht nachweisbar", "not detectable"),
    "test_note": (
        "p: Rotationstest mit {n} Durchläufen",
        "p: rotation test with {n} runs",
    ),
    # Achsen und Titel
    "axis_radon": ("Radonkonzentration", "Radon concentration"),
    "axis_time": ("Zeit", "Time"),
    "axis_elapsed_h": ("Messdauer [h]", "Elapsed time [h]"),
    "axis_elapsed_d": ("Messdauer [d]", "Elapsed time [d]"),
    "axis_hour_of_day": ("Uhrzeit [h]", "Time of day [h]"),
    "axis_hour_of_week": ("Wochentag und Uhrzeit", "Day and hour of week"),
    "axis_day_of_week": ("Wochentag", "Day of week"),
    "axis_day_of_month": ("Tag im Monat", "Day of month"),
    "axis_week_of_year": ("Kalenderwoche", "Calendar week"),
    "axis_month_of_year": ("Monat", "Month"),
    "axis_cycle_d": ("Zeit im Zyklus [d]", "Time in cycle [d]"),
    "axis_cycle_h": ("Zeit im Zyklus [h]", "Time in cycle [h]"),
    "axis_period": ("Periode", "Period"),
    "axis_amplitude": ("Amplitude", "Amplitude"),
    "axis_date": ("Datum", "Date"),
    "title": ("Radonverlauf", "Radon time series"),
    "title_hour_of_day": ("Tagesverlauf", "Daily profile"),
    "title_hour_of_week": ("Wochenverlauf, stündlich", "Weekly profile, hourly"),
    "title_day_of_week": ("Wochenverlauf", "Weekly profile"),
    "title_day_of_month": ("Verlauf im Monat", "Monthly profile"),
    "title_week_of_year": ("Verlauf im Jahr nach Wochen", "Yearly profile by week"),
    "title_month_of_year": ("Jahresverlauf", "Yearly profile"),
    "title_custom": ("Verlauf im Zyklus von {period}", "Profile over a {period} cycle"),
    "title_means_day": ("Tagesmittel", "Daily means"),
    "title_means_week": ("Wochenmittel", "Weekly means"),
    "title_means_month": ("Monatsmittel", "Monthly means"),
    "title_means_year": ("Jahresmittel", "Yearly means"),
    "title_heatmap": ("Radon nach Datum und Uhrzeit", "Radon by date and time of day"),
    "title_spectrum": ("Periodogramm", "Periodogram"),
    "title_decompose": ("Zerlegung mit Periode {period}", "Decomposition with period {period}"),
    "panel_data": ("Messwerte", "Data"),
    "panel_trend": ("Trend (gleitendes Mittel über eine Periode)", "Trend (moving average)"),
    "panel_seasonal": ("Periodischer Anteil", "Periodic component"),
    "panel_remainder": ("Rest", "Remainder"),
    "share_line": (
        "Anteil an der Streuung: Trend {trend:.0%}, periodisch {seasonal:.0%}, Rest {rest:.0%}",
        "Share of variance: trend {trend:.0%}, periodic {seasonal:.0%}, remainder {rest:.0%}",
    ),
    # Zerfall und Dichtigkeit
    "title_decay": ("Abklingversuch", "Decay experiment"),
    "fit_window": ("Fitfenster", "Fit window"),
    "fit_curve": ("Fit", "Fit"),
    "data_used": ("Messwerte im Fenster", "Data in window"),
    "data_other": ("übrige Messwerte", "other data"),
    "residuals": ("Abweichung [σ]", "Residual [σ]"),
    "offset_line": ("Offset", "Offset"),
    "half_life_line": (
        "Scheinbare Halbwertszeit: {t:.2f} h ± {stat:.2f} (stat.) ± {win:.2f} (Fenster)",
        "Apparent half-life: {t:.2f} h ± {stat:.2f} (stat.) ± {win:.2f} (window)",
    ),
    "radon_ratio_line": (
        "Radon-222 allein: 91,76 h; gemessen sind {ratio:.1%} davon",
        "Radon-222 alone: 91.76 h; measured {ratio:.1%} of it",
    ),
    "window_line": (
        "Fenster: {start:.0f} h bis {end:.0f} h nach Messbeginn ({n} Werte, {mode})",
        "Window: {start:.0f} h to {end:.0f} h after start ({n} values, {mode})",
    ),
    "window_auto": ("automatisch", "automatic"),
    "window_manual": ("von Hand", "manual"),
    "offset_free_line": ("Offset: {b:.1f} ± {sb:.1f} {unit} (gefittet)",
                         "Offset: {b:.1f} ± {sb:.1f} {unit} (fitted)"),
    "offset_fixed_line": ("Offset: {b:.1f} {unit} (fest)", "Offset: {b:.1f} {unit} (fixed)"),
    "fit_quality_line": ("Fitgüte: χ²_red = {chi:.2f}", "Fit quality: χ²_red = {chi:.2f}"),
    "thoron_line": ("Pb-212-Anteil zu Fensterbeginn: {a:.1f} {unit}",
                    "Pb-212 share at window start: {a:.1f} {unit}"),
    "leak_title": ("Dichtigkeit", "Leak tightness"),
    "leak_rate_line": (
        "Leckrate λ_L = {l:.5f} ± {s:.5f} 1/h, also {share:.0%} des Verlusts; "
        "Halbwertszeit des Lecks {tl:.0f} h",
        "Leak rate λ_L = {l:.5f} ± {s:.5f} 1/h, i.e. {share:.0%} of the loss; "
        "leak half-time {tl:.0f} h",
    ),
    "leak_none_line": (
        "Kein Leck nachweisbar; Leckrate unter {u:.5f} 1/h (95 %)",
        "No leak detectable; leak rate below {u:.5f} 1/h (95 %)",
    ),
    "leak_flow_line": (
        "Leckfluss {q:.4f} L/h; A/L_eff = {k:.3f} mm (Diffusion)",
        "Leak flow {q:.4f} L/h; A/L_eff = {k:.3f} mm (diffusion)",
    ),
    "leak_hole_line": (
        "Entspricht einem runden Loch von {d:.2f} mm Durchmesser in {w:g} mm Wand",
        "Equivalent to a round hole of {d:.2f} mm diameter in a {w:g} mm wall",
    ),
    "leak_offset_line": (
        "Vom Offset stammen {bl:.1f} {unit} aus dem Leck, {br:.1f} {unit} vom Gerät oder aus "
        "einer Quelle im Gefäß (E/V = {e:.2f} Bq/(m³·h))",
        "Of the offset, {bl:.1f} {unit} come through the leak, {br:.1f} {unit} from the device "
        "or a source inside (E/V = {e:.2f} Bq/(m³·h))",
    ),
    "leak_needs_volume": (
        "Für Leckfluss und Lochgröße fehlt das Gasvolumen.",
        "Gas volume needed for leak flow and hole size.",
    ),
    "checks_title": ("Prüfungen", "Checks"),
    "verdict_ok": ("in Ordnung", "ok"),
    "verdict_warning": ("Achtung", "warning"),
    "verdict_untestable": ("nicht prüfbar", "untestable"),
    # Bericht
    "report_title": ("Radon-Auswertung", "Radon analysis"),
    "report_created": ("Erstellt am {date} mit radonlab {version}",
                       "Created on {date} with radonlab {version}"),
    "sec_overview": ("Übersicht", "Overview"),
    "sec_notes": ("Notizen", "Notes"),
    "sec_metrics": ("Kennzahlen", "Metrics"),
    "sec_series": ("Verlauf", "Time series"),
    "sec_weekly": ("Wochenverlauf", "Weekly profile"),
    "sec_daily": ("Tagesverlauf", "Daily profile"),
    "sec_months": ("Monatsmittel", "Monthly means"),
    "sec_diary": ("Ereignis-Tagebuch", "Event diary"),
    "col_series": ("Messreihe", "Series"),
    "col_source": ("Datei", "File"),
    "col_device": ("Gerät", "Device"),
    "col_period": ("Zeitraum", "Period"),
    "col_comment": ("Kommentar", "Comment"),
    "col_start": ("Beginn", "Start"),
    "col_end": ("Ende", "End"),
    "col_category": ("Kategorie", "Category"),
    "col_text": ("Text", "Text"),
    "no_clock": ("ohne Uhrzeit", "no clock time"),
    # Korrelation
    "title_correlation": ("Zusammenhang", "Relationship"),
    "title_matrix": ("Korrelationsmatrix", "Correlation matrix"),
    "lag_axis_h": ("Versatz von B gegenüber A [h]", "Lag of B behind A [h]"),
    "lag_axis_d": ("Versatz von B gegenüber A [d]", "Lag of B behind A [d]"),
    "lag_title": ("Korrelation je Versatz", "Correlation by lag"),
    "level_raw": ("Rohdaten", "raw data"),
    "level_deseasoned": ("ohne Tagesgang", "without daily cycle"),
    "level_daily": ("Tagesmittel", "daily means"),
    "strength_none": ("kein Zusammenhang", "no relationship"),
    "strength_weak": ("schwacher Zusammenhang", "weak relationship"),
    "strength_medium": ("mittlerer Zusammenhang", "medium relationship"),
    "strength_strong": ("starker Zusammenhang", "strong relationship"),
    "correlation_line": (
        "{a} ↔ {b} ({level}): r = {r:+.2f}, ρ = {rho:+.2f}, p = {p:.2g} "
        "(n = {n}, effektiv {neff:.0f}), {strength}",
        "{a} ↔ {b} ({level}): r = {r:+.2f}, ρ = {rho:+.2f}, p = {p:.2g} "
        "(n = {n}, effective {neff:.0f}), {strength}",
    ),
    "lag_line": ("Stärkste Korrelation bei {lag:+g} h Versatz: r = {r:+.2f}, {meaning}",
                 "Strongest correlation at {lag:+g} h lag: r = {r:+.2f}, {meaning}"),
    "lag_follows": ("{late} folgt {early} mit {hours:g} h Verzögerung",
                    "{late} follows {early} with {hours:g} h delay"),
    "lag_none": ("ohne Verzögerung", "without delay"),
    "lag_edge": ("(am Rand des Suchbereichs; größeren Versatz prüfen)",
                 "(at the edge of the search range; try a larger lag)"),
    "regression_line": ("Gerade: {b} ≈ {slope:.3g} · {a} + {intercept:.3g}",
                        "Line: {b} ≈ {slope:.3g} · {a} + {intercept:.3g}"),
    # Gruppen
    "per_group": ("pro {group}", "by {group}"),
    "group_weekday": ("Wochentag", "weekday"),
    "group_workday": ("Werktag/Wochenende", "workday/weekend"),
    "group_month_of_year": ("Monat", "month"),
    "group_day": ("Tag", "day"),
    "group_week": ("Woche", "week"),
    "group_month": ("Monat", "month"),
    "group_year": ("Jahr", "year"),
    "group_cycle": ("Zyklus", "cycle"),
    "group_cycle_day": ("Tag im Zyklus", "day in cycle"),
    "group_event": ("Ereignis", "event"),
    "group_event_day": ("Tag mit Ereignis", "day with event"),
    "no_event": ("ohne Ereignis", "no event"),
    "workday": ("Werktag", "Workday"),
    "weekend_day": ("Wochenende", "Weekend"),
    "cycle": ("Zyklus", "Cycle"),
    "day": ("Tag", "Day"),
    "week_label": ("KW {week:02d}/{year}", "Week {week:02d}/{year}"),
    "am": ("0–12 Uhr", "0–12 h"),
    "pm": ("12–24 Uhr", "12–24 h"),
    # Plot-Elemente
    "saturation": ("Sättigung", "Saturation"),
    "mean_of": ("Mittel", "Mean"),
    "band_iqr": ("Fläche: mittlere 50 % der Werte", "Band: middle 50 % of values"),
    "band_std": ("Fläche: ± eine Standardabweichung", "Band: ± one standard deviation"),
    "band_ci": (
        "Fläche: 95-%-Vertrauensbereich über die Zyklen",
        "Band: 95 % confidence interval over cycles",
    ),
    "low_coverage": ("Abdeckung unter 50 %", "Coverage below 50 %"),
    "reference_periods": ("Bezugsperioden", "Reference periods"),
}

_WEEKDAYS = {
    "de": ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"),
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
}
_MONTHS = {
    "de": ("Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"),
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
}


def register(texts: dict[str, tuple[str, str]]) -> None:
    """Fügt weitere Texte hinzu, etwa die der Oberfläche."""
    _TEXTS.update(texts)


def tr(key: str, lang: str = "de", **values) -> str:
    """Liefert den Text zu ``key`` in der Sprache ``lang`` (``de`` oder ``en``).

    Platzhalter wie ``{months}`` werden mit ``values`` gefüllt.
    """
    text = _TEXTS[key][0 if lang == "de" else 1]
    return text.format(**values) if values else text


def weekday_names(lang: str = "de") -> tuple[str, ...]:
    """Kurznamen der Wochentage, beginnend mit Montag."""
    return _WEEKDAYS["de" if lang == "de" else "en"]


def month_names(lang: str = "de") -> tuple[str, ...]:
    """Kurznamen der Monate, beginnend mit Januar."""
    return _MONTHS["de" if lang == "de" else "en"]


def judge_p(p: float | None, lang: str = "de") -> str:
    """Bewertet einen p-Wert in Worten: unter 0,01 deutlich, unter 0,05 wahrscheinlich."""
    if p is None:
        return "–"
    key = "p_strong" if p < 0.01 else "p_likely" if p < 0.05 else "p_none"
    return tr(key, lang)
