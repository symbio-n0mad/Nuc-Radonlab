"""Texte für Kennzahlen und Plots auf Deutsch und Englisch."""

from __future__ import annotations

_TEXTS = {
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
    "key": ("Kennzahl", "Metric"),
    "axis_radon": ("Radonkonzentration", "Radon concentration"),
    "axis_time": ("Zeit", "Time"),
    "axis_elapsed_h": ("Messdauer [h]", "Elapsed time [h]"),
    "axis_elapsed_d": ("Messdauer [d]", "Elapsed time [d]"),
    "saturation": ("Sättigung", "Saturation"),
    "mean_of": ("Mittel", "Mean"),
    "title": ("Radonverlauf", "Radon time series"),
}


def tr(key: str, lang: str = "de") -> str:
    """Liefert den Text zu ``key`` in der Sprache ``lang`` (``de`` oder ``en``)."""
    return _TEXTS[key][0 if lang == "de" else 1]
