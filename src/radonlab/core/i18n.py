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
    "spectrum_line": (
        "{name}: Gipfel über der Rauschgrenze ({level:.0%}, rotes Rauschen): {peaks}",
        "{name}: peaks above the noise limit ({level:.0%}, red noise): {peaks}",
    ),
    "noise_limit": ("Rauschgrenze {level:.0%}", "noise limit {level:.0%}"),
    "spectrum_gaps": (
        "  {share:.0%} der Werte fehlen; die Amplituden sind darauf korrigiert.",
        "  {share:.0%} of the values are missing; the amplitudes are corrected for it.",
    ),
    "daily_shifted": (
        "Hinweis: {name}: Die Tageslinie liegt bei {period:.2f} h statt 24 h (Amplitude {amp},"
        " bei genau 24 h nur {amp24}). Das Tagesmuster läuft gegen die Uhr der Zeitachse, ein"
        " Tagesprofil über die ganze Messung verwischt es. Tagesprofile je Monat prüfen"
        " (--group month); mögliche Ursache: ein Neustart oder eine Pause des Geräts.",
        "Note: {name}: the daily line is at {period:.2f} h instead of 24 h (amplitude {amp},"
        " only {amp24} at exactly 24 h). The daily pattern drifts against the clock of the time"
        " axis; a daily profile over the whole measurement smears it. Check daily profiles per"
        " month (--group month); possible cause: a restart or pause of the device.",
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
    "half_life_line_unstable": (
        "Scheinbare Halbwertszeit: {t:.2f} h ± {stat:.2f} (stat.), Fensterunsicherheit "
        "unbestimmt (Fenster instabil)",
        "Apparent half-life: {t:.2f} h ± {stat:.2f} (stat.), window uncertainty "
        "undetermined (window unstable)",
    ),
    "window_unstable": ("Fenster instabil", "window unstable"),
    "radon_ratio_line": (
        "Radon-222 allein: {t} h ({source}); gemessen sind {ratio:.1%} davon",
        "Radon-222 alone: {t} h ({source}); measured {ratio:.1%} of it",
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
    "leak_undetermined_line": (
        "Leckrate nicht bestimmbar: Das Fitfenster ist instabil.",
        "Leak rate cannot be determined: the fit window is unstable.",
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
    # Anstieg, Raum, Lüften, Kalibrierung
    "title_buildup": ("Anstieg", "Build-up"),
    "c_inf_ref": ("Endwert", "Final value"),
    "buildup_rate_line": (
        "Rate Λ = 1/τ = {r:.5f} ± {s:.5f} 1/h (Zeitkonstante τ = {tau:.1f} h)",
        "Rate Λ = 1/τ = {r:.5f} ± {s:.5f} 1/h (time constant τ = {tau:.1f} h)",
    ),
    "buildup_values_line": (
        "Anfangswert {c0:.0f} {unit}, Endwert {cinf:.0f} ± {sc:.0f} {unit}",
        "Initial value {c0:.0f} {unit}, final value {cinf:.0f} ± {sc:.0f} {unit}",
    ),
    "buildup_thoron_line": ("Pb-212-Anteil am Endwert: {a:.0f} {unit}",
                            "Pb-212 share of the final value: {a:.0f} {unit}"),
    "room_exchange_line": ("Luftwechsel k = {k:.3f} ± {s:.3f} 1/h",
                           "Air exchange rate k = {k:.3f} ± {s:.3f} 1/h"),
    "vessel_exchange_line": ("Leckrate λ_L = {k:.5f} ± {s:.5f} 1/h",
                             "Leak rate λ_L = {k:.5f} ± {s:.5f} 1/h"),
    "source_line": ("Quellstärke Q = E/V = {q:.2f} ± {s:.2f} Bq/(m³·h)",
                    "Source strength Q = E/V = {q:.2f} ± {s:.2f} Bq/(m³·h)"),
    "source_upper": (" (Obergrenze, Radon außen nicht angegeben)",
                     " (upper limit, outdoor radon not given)"),
    "source_total_line": ("Quelle insgesamt E = {e:.1f} Bq/h", "Total source E = {e:.1f} Bq/h"),
    "title_ventilation": ("Lüftungen", "Airing events"),
    "vent_marks": ("Lüftung (Tiefpunkt)", "Airing (trough)"),
    "vent_by_hour": ("Lüftungen nach Uhrzeit", "Airings by time of day"),
    "axis_count": ("Anzahl", "Count"),
    "vent_count_line": ("{n} Lüftungen in {days:.0f} Tagen, {week:.1f} je Woche",
                        "{n} airings in {days:.0f} days, {week:.1f} per week"),
    "vent_depth_line": ("Typische Tiefe {d:.0f} {unit} ({rel:.0%} des Niveaus davor)",
                        "Typical depth {d:.0f} {unit} ({rel:.0%} of the level before)"),
    "vent_recovery_line": ("Erholung (63 % wieder aufgeholt) nach typisch {h:.1f} h",
                           "Recovery (63 % regained) typically after {h:.1f} h"),
    "vent_exchange_line": (
        "Je Lüftung mindestens {n:.2f}-facher Luftaustausch, Luftwechsel dabei mindestens "
        "{k:.2f} 1/h",
        "Per airing at least {n:.2f} air changes, air exchange rate at least {k:.2f} 1/h",
    ),
    "vent_hour_line": ("Meist gelüftet gegen {h} Uhr", "Most airings around {h}:00"),
    "vent_none": ("Keine Lüftungen erkannt.", "No airing events found."),
    "vent_lower_note": (
        "Stundenwerte zeigen kurze Lüftungen nur flach: Luftaustausch und Luftwechsel sind "
        "Untergrenzen.",
        "Hourly values flatten short airings: air changes and exchange rate are lower limits.",
    ),
    "vent_event_line": (
        "{time}: {pre:.0f} → {trough:.0f} {unit} ({rel:.0%}), Erholung {rec}",
        "{time}: {pre:.0f} → {trough:.0f} {unit} ({rel:.0%}), recovery {rec}",
    ),
    "title_airchange": ("Luftwechsel (BfS-Formel 3)", "Air exchange rate (BfS formula 3)"),
    "title_source_series": ("Quellstärke als Zeitreihe", "Source strength over time"),
    "series_summary_line": (
        "{label} (Filter {f:g} h): Median {m:.3g} {unit}, 10–90 % {lo:.3g} bis {hi:.3g} {unit}",
        "{label} (filter {f:g} h): median {m:.3g} {unit}, 10–90 % {lo:.3g} to {hi:.3g} {unit}",
    ),
    "building_line": ("Gebäudemittel aus {n} Räumen ({v:g} m³): Mittel {c:.0f} {unit}",
                      "Building mean of {n} rooms ({v:g} m³): mean {c:.0f} {unit}"),
    "building_source_line": ("Mittlere Quellstärke des Gebäudes (Formel 12): {q:.2f} Bq/(m³·h)",
                             "Mean building source strength (formula 12): {q:.2f} Bq/(m³·h)"),
    "building_name": ("Gebäudemittel", "Building mean"),
    "title_whatif": ("Was wäre, wenn …", "What if …"),
    "whatif_hourly": ("Stundenmittel (wie das Gerät)", "Hourly means (as the device)"),
    "whatif_without": ("ohne Lüften", "without airing"),
    "whatif_label": ("{n}× lüften", "{n}× airing"),
    "whatif_line": (
        "{label}: Mittel {mean:.0f} {unit} ({red:.0%} weniger als ohne Lüften), "
        "zwischen {low:.0f} und {high:.0f} {unit}",
        "{label}: mean {mean:.0f} {unit} ({red:.0%} less than without airing), "
        "between {low:.0f} and {high:.0f} {unit}",
    ),
    "whatif_without_line": ("Ohne Lüften: {c:.0f} {unit}", "Without airing: {c:.0f} {unit}"),
    "whatif_without_closed_line": (
        "Ohne Lüften (Fenster zu, ohne dauerhaft zusätzlichen Luftwechsel): {c:.0f} {unit}",
        "Without airing (windows closed, no permanent extra exchange): {c:.0f} {unit}",
    ),
    "whatif_label_extra": ("{n}× lüften, dazu dauerhaft {k:g} 1/h",
                           "{n}× airing plus a permanent {k:g} 1/h"),
    "whatif_needed": ("Für höchstens {t:.0f} {unit} im Mittel: {n}-mal am Tag lüften",
                      "For a mean of at most {t:.0f} {unit}: air {n} times a day"),
    "whatif_impossible": ("Auch {n}-mal am Tag lüften reicht für {t:.0f} {unit} nicht.",
                          "Even {n} airings a day do not reach {t:.0f} {unit}."),
    "two_point_line": ("Quellstärke aus zwei Werten (BfS-Formel 10): Q = {q:.2f} Bq/(m³·h)",
                       "Source strength from two values (BfS formula 10): Q = {q:.2f} Bq/(m³·h)"),
    "flow_line": (
        "Volumenstrom (BfS-Formeln 7/8): k = {k:.3f} 1/h, Q = {q:.2f} Bq/(m³·h)",
        "Flow rate (BfS formulas 7/8): k = {k:.3f} 1/h, Q = {q:.2f} Bq/(m³·h)",
    ),
    "title_calibration": ("Kalibrierkurve", "Calibration curve"),
    "axis_a_over_l": ("A/L_eff [mm]", "A/L_eff [mm]"),
    "axis_leak_rate": ("Leckrate λ_L [1/h]", "Leak rate λ_L [1/h]"),
    "cal_points": ("Versuche", "Experiments"),
    "cal_fit": ("Gerade mit 95-%-Band", "Line with 95 % band"),
    "cal_theory": ("reine Diffusion", "pure diffusion"),
    "cal_unknown": ("eingeordnet", "classified"),
    "cal_slope_line": (
        "Steigung s = {s:.3e} ± {ss:.1e} 1/(h·mm), Grunddichtigkeit λ₀ = {b:.5f} ± {sb:.5f} 1/h",
        "Slope s = {s:.3e} ± {ss:.1e} 1/(h·mm), base leak λ₀ = {b:.5f} ± {sb:.5f} 1/h",
    ),
    "cal_chi_line": ("Fitgüte: χ²_red = {chi:.2f}", "Fit quality: χ²_red = {chi:.2f}"),
    "cal_diffusion_line": (
        "Effektiver Diffusionskoeffizient D = {d:.2e} ± {sd:.1e} m²/s (Literatur 1,1·10⁻⁵): "
        "{verdict}",
        "Effective diffusion coefficient D = {d:.2e} ± {sd:.1e} m²/s (literature 1.1e-5): "
        "{verdict}",
    ),
    "cal_diffusion_ok": ("passt zu reiner Diffusion", "consistent with pure diffusion"),
    "cal_diffusion_high": ("deutlich mehr, vermutlich zusätzlich Konvektion (Atmen)",
                           "clearly higher, probably additional convection (breathing)"),
    "cal_diffusion_low": ("deutlich weniger, Löcher teils verstopft oder Volumen falsch?",
                          "clearly lower, holes partly blocked or wrong volume?"),
    "cal_predict_line": (
        "{name}: λ_L = {l:.5f} 1/h → A/L_eff = {x:.3f} ± {sx:.3f} mm",
        "{name}: λ_L = {l:.5f} 1/h → A/L_eff = {x:.3f} ± {sx:.3f} mm",
    ),
    "cal_hole_line": ("  gleichwertiges Loch {d:.2f} mm bei {w:g} mm Wand",
                      "  equivalent hole {d:.2f} mm in a {w:g} mm wall"),
    "pumping_line": (
        "Atmen durch Druck{temp}: im Mittel {r:.5f} 1/h, das sind {share} der Leckrate",
        "Breathing from pressure{temp}: mean {r:.5f} 1/h, i.e. {share} of the leak rate",
    ),
    "pumping_temp": (" und Temperatur", " and temperature"),
    "pumping_parts": (
        "  (Druck allein {p:.5f} 1/h{t}; Druckspanne {range:.1f} hPa; Untergrenze, da "
        "Stundenwerte)",
        "  (pressure alone {p:.5f} 1/h{t}; pressure range {range:.1f} hPa; lower limit, hourly "
        "values)",
    ),
    "pumping_temp_part": (", Temperatur allein {t:.5f} 1/h", ", temperature alone {t:.5f} 1/h"),
    # Bericht
    "dwd_attribution": (
        "Wetterdaten: Deutscher Wetterdienst (DWD), Climate Data Center, Open Data; "
        "Station {stations}.",
        "Weather data: Deutscher Wetterdienst (DWD), Climate Data Center, open data; "
        "station {stations}.",
    ),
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
