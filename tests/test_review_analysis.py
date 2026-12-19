"""Regressionstests zur Prüfung der Statistik- und Zeitreihen-Auswertung (Dezember 2026)."""

import argparse

import numpy as np
import pandas as pd
import pytest
from synthetic import hourly

from radonlab.analysis.correlate import align, at_level, correlate, difference
from radonlab.analysis.fold import FoldSpec, fold
from radonlab.analysis.periods import period_means
from radonlab.analysis.saturation import mark_saturation
from radonlab.analysis.spectrum import amplitude_spectrum
from radonlab.analysis.stats import summarize
from radonlab.cli.patterns import describe_spectrum, run_profile
from radonlab.cli.report import summary_rows
from radonlab.core.i18n import tr
from radonlab.core.series import Series, TimeAnchor, localize
from radonlab.io.loader import load

T0 = pd.Timestamp("2025-01-06 00:00", tz="UTC")


def sensor(values, name="T", step_s=3600.0):
    return Series(name, np.asarray(values, dtype=float), step_s, quantity="temperature",
                  unit="°C", anchor=TimeAnchor("start", T0), stamp_at="interval_start")


def red_noise(n, tau_h, sd, white=0.0, seed=0):
    rng = np.random.default_rng(seed)
    phi = np.exp(-1 / tau_h)
    shocks = rng.normal(size=n + 2000) * np.sqrt(1 - phi**2) * sd
    values = np.zeros(n + 2000)
    for index in range(1, values.size):
        values[index] = phi * values[index - 1] + shocks[index]
    return values[2000:] + rng.normal(size=n) * white


def test_align_keeps_a_continuous_grid_across_common_gaps():
    a, b = np.arange(30.0), np.zeros(30)
    a[10:20] = b[10:20] = np.nan
    aligned = align([sensor(a, "A"), sensor(b, "B")])
    assert len(aligned.values) == 30
    assert np.all(np.diff(aligned.times.asi8) == np.diff(aligned.times.asi8)[0])
    result = difference(sensor(a, "A"), sensor(b, "B"))
    assert len(result) == 30 and result.end_time == T0 + pd.Timedelta(hours=30)
    assert np.isnan(result.values[12]) and result.values[22] == 22
    daily, step = at_level(aligned, "daily")
    assert step == 24 and len(daily) == 2


def test_lag_survives_common_gaps():
    rng = np.random.default_rng(1)
    base = red_noise(3010, 10, 1.0, seed=1)
    a, b = base[10:].copy(), base[5:-5].copy()  # B folgt A mit 5 h
    gap = rng.random(a.size) < 0.3
    a[gap] = b[gap] = np.nan
    result = correlate(sensor(a, "A"), sensor(b, "B"), "raw", 24)
    assert result.best_lag_h == 5 and result.best_r > 0.99


def test_effective_n_uses_the_whole_memory():
    n = 3000
    a = 150 + red_noise(n, 78, 55, white=15, seed=2)
    b = 10 + red_noise(n, 100, 5, seed=3)
    result = correlate(sensor(a, "A"), sensor(b, "B"), "raw", 0)
    lag1 = pd.Series(a).autocorr(1) * pd.Series(b).autocorr(1)
    one_lag = n * (1 - lag1) / (1 + lag1)
    assert result.n_eff < one_lag / 2
    phi_a, phi_b = np.exp(-1 / 78), np.exp(-1 / 100)
    theory = n * (1 - phi_a * phi_b) / (1 + phi_a * phi_b)  # ohne Zählrauschen
    assert result.n_eff < 3 * theory


def test_saturated_values_count_as_lower_bounds(data_dir):
    series = mark_saturation(load(data_dir / "HWZ-hermetisch-Fass.txt"))[0]
    summary = summarize(series, thresholds=(100.0, 300.0))
    assert summary.median == pytest.approx(123.5)
    assert summary.above[300.0] == pytest.approx(466 / 1170)
    assert summary.mean == pytest.approx(930.574, abs=1e-3) and summary.mean_is_lower_bound
    assert "median" not in summary.lower_bounds
    assert {"p95", "above", "exposure", "geo_mean"} <= set(summary.lower_bounds)
    rows = dict(summary_rows(summary, "Bq/m³", "Europe/Berlin", "de"))
    assert rows[tr("p95")].startswith("≥ ") and not rows[tr("median")].startswith("≥")
    assert any(text.startswith("≥ ") for label, text in rows.items() if "300" in label)


@pytest.mark.parametrize("stamp_at", ["interval_end", "interval_start"])
def test_slope_time_is_the_interval_boundary(stamp_at):
    values = np.r_[np.zeros(10), np.full(10, 100.0)]
    series = Series("t", values, 3600.0, anchor=TimeAnchor("start", T0), stamp_at=stamp_at)
    for window in (1, 3):
        summary = summarize(series, slope_window_h=window)
        assert summary.max_rise_at == T0 + pd.Timedelta(hours=10)
        assert summary.max_rise_at_h == 10


def test_time_ratios_use_interval_midpoints():
    start = localize("2025-01-06 00:00")  # Montag
    days = pd.date_range(start, periods=70, freq="D")
    values = np.where(days.day_of_week >= 5, 200.0, 100.0)
    series = Series("t", values, 86400.0, anchor=TimeAnchor("start", start))
    assert summarize(series).weekend_weekday_ratio == pytest.approx(2.0)


def test_spectrum_amplitude_is_corrected_for_gaps():
    hours = np.arange(5000)
    values = 150 + 10 * np.sin(2 * np.pi * hours / 24)
    values += np.random.default_rng(4).normal(0, 5, hours.size)
    values[1000:2500] = np.nan
    spectrum = amplitude_spectrum(hourly(values))
    assert spectrum.filled_fraction == pytest.approx(0.3)
    assert spectrum.peaks[0].period_h == pytest.approx(24, abs=0.1)
    assert spectrum.peaks[0].amplitude == pytest.approx(10, abs=0.5)
    lines = describe_spectrum(spectrum, "Bq/m³", "de")
    assert "30%" in lines[1] and "95%" in lines[0]


def test_red_noise_rarely_has_peaks():
    # Bei 95 % Niveau darf reines Rauschen nur selten einen Gipfel zeigen (vorher fast immer).
    with_peaks = 0
    for seed in range(6):
        values = 150 + red_noise(5944, 78, 60, white=15, seed=seed)
        spectrum = amplitude_spectrum(hourly(values))
        with_peaks += bool(spectrum.peaks)
        assert np.all(spectrum.threshold > spectrum.background)
    assert with_peaks <= 1


def test_daily_line_off_24_hours_is_flagged():
    hours = np.arange(24 * 240) + 0.5
    noise = np.random.default_rng(6).normal(0, 5, hours.size)
    drifting = hourly(150 + 10 * np.sin(2 * np.pi * hours / 23.9) + noise)
    line = amplitude_spectrum(drifting).daily_line
    assert line.shifted and line.period_h == pytest.approx(23.9, abs=0.03)
    steady = hourly(150 + 10 * np.sin(2 * np.pi * hours / 24) + noise)
    assert not amplitude_spectrum(steady).daily_line.shifted


def test_office_daily_line_is_shifted(data_dir):
    line = amplitude_spectrum(load(data_dir / "messwerte_buero.txt")).daily_line
    assert line.shifted and line.period_h == pytest.approx(23.91, abs=0.02)
    assert line.amplitude_24 < line.amplitude / 5


def test_confidence_band_accounts_for_correlated_cycles(data_dir):
    series = load(data_dir / "messwerte_buero.txt")
    curve = fold(series, FoldSpec("hour_of_day"), permutations=0).curves[0]
    assert 0.5 < curve.cycle_correlation < 0.8
    mids = series.local_mid_times().tz_localize(None)
    first = series.values[np.asarray(mids.hour) == 0]
    naive = 1.97 * first.std(ddof=1) / np.sqrt(first.size)
    assert (curve.ci_high[0] - curve.ci_low[0]) / 2 > 1.8 * naive


def test_coverage_counts_real_hours_on_clock_change_days():
    spring = period_means(hourly(np.ones(24 * 3), start="2025-03-29 00:00"), "day")
    autumn = period_means(hourly(np.ones(24 * 3), start="2025-10-25 00:00"), "day")
    assert spring.coverage[spring.labels.index("30.03.2025")] == pytest.approx(1.0)
    index = autumn.labels.index("26.10.2025")
    assert autumn.n[index] == 25 and autumn.coverage[index] == pytest.approx(1.0)


def test_profile_of_temperature_keeps_its_unit(tmp_path, capsys):
    hours = np.arange(24 * 14)
    temperature = Series("Temperatur", 20 + 2 * np.sin(2 * np.pi * (hours + 0.5) / 24), 3600.0,
                         quantity="temperature", unit="°C",
                         anchor=TimeAnchor("start", localize("2025-01-06 00:00")),
                         stamp_at="interval_start")
    args = argparse.Namespace(
        position="hour_of_day", group="all", bin=None, period=None, origin=None, tz="Europe/Berlin",
        lang="de", permutations=0, unit="pCi/L", csv=None, stat="mean", band="auto", polar=False,
        clock=24, thresholds=(100.0, 300.0), zero=None, facet=False, output=tmp_path / "p.png",
    )
    run_profile(args, [temperature])
    text = capsys.readouterr().out
    assert "°C" in text and "pCi/L" not in text and "22.0 °C" in text
