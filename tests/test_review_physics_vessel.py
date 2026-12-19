"""Regressionstests zur Prüfung der Gefäß- und Zerfallsphysik (Dezember 2026)."""

import math

import numpy as np
import pytest
from tests.test_decay import counted, synthetic

from radonlab.analysis.saturation import RD200_LIMIT_BQ_M3, mark_saturation
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Series, TimeAnchor, localize
from radonlab.io.loader import load
from radonlab.physics.buildup import BuildupOptions, fit_buildup, source_from_buildup
from radonlab.physics.calibration import CalibrationPoint, fit_calibration
from radonlab.physics.constants import PB212_LAMBDA, RN222_LAMBDA
from radonlab.physics.decay import (
    DecayOptions,
    autocorrelation_factor,
    fit_decay,
    window_excess,
)
from radonlab.physics.pumping import pumping_rate


def test_known_thoron_keeps_its_amplitude_in_later_windows():
    # Früher bekam jedes spätere Fenster wieder den vollen Anteil: Fensterunsicherheit ~9 h.
    series = synthetic(start=2000.0, thoron=500.0, saturate=False, hours=500, seed=0)
    first = 500 * math.exp(-PB212_LAMBDA)
    fraction = first / (2000 * math.exp(-math.log(2) / 60) + 30 + first)
    result = fit_decay(series, DecayOptions(start_h=1, end_h=400, thoron="known",
                                            thoron_fraction=fraction))
    assert result.half_life_h == pytest.approx(60, rel=0.03)
    assert result.half_life_window_sigma < 3 * result.half_life_sigma


def test_window_sigma_is_small_without_window_dependence():
    window, stat = [], []
    for seed in range(5):
        result = fit_decay(synthetic(half_life=79.0, start=16900.0, offset=26.0, hours=1170,
                                     seed=seed))
        window.append(result.half_life_window_sigma)
        stat.append(result.half_life_sigma)
    assert np.mean(window) < np.mean(stat)


def test_window_excess_counts_only_the_excess():
    assert window_excess(10.0, 1.0, [(11.0, 2.0)]) == 0.0  # 1 < sqrt(4 - 1)
    assert window_excess(10.0, 1.0, [(14.0, 2.0)]) == pytest.approx(math.sqrt(16 - 3))
    assert window_excess(10.0, 1.0, []) == 0.0


def test_autocorrelation_factor():
    rng = np.random.default_rng(1)
    white = rng.normal(size=4000)
    assert autocorrelation_factor(white) < 1.1
    ar = np.zeros(4000)
    for i in range(1, ar.size):
        ar[i] = 0.5 * ar[i - 1] + white[i]
    assert autocorrelation_factor(ar) == pytest.approx(math.sqrt(3), rel=0.15)
    assert autocorrelation_factor(white[:5]) == 1.0


def test_real_vessel_uncertainties(data_dir):
    result = fit_decay(mark_saturation(load(data_dir / "HWZ-hermetisch-Fass.txt"))[0])
    assert result.half_life_h == pytest.approx(78.94, abs=0.05)
    assert result.sigma_factor == pytest.approx(1.24, abs=0.03)
    assert result.half_life_sigma == pytest.approx(0.32, abs=0.03)
    assert result.half_life_window_sigma == pytest.approx(0.62, abs=0.1)
    residuals = next(check for check in result.checks if check.name == "residuals")
    assert "korreliert" in residuals.message


def _vessel_buildup(seed):
    rate = RN222_LAMBDA + 0.00123
    t = np.arange(1, 1201, dtype=float)
    return Series("v", counted(3000 + (30 - 3000) * np.exp(-rate * t), seed), 3600.0)


def test_buildup_window_sigma_is_not_noise_of_late_windows():
    # Seed 3 ergab früher 0,0071 1/h Fensterunsicherheit bei 0,00005 statistisch.
    result = fit_buildup(_vessel_buildup(3))
    assert result.rate_window_sigma < 5 * result.rate_sigma
    source = source_from_buildup(result, ambient=100.0)
    assert source.exchange_sigma < source.exchange
    assert source.source_sigma < 1.0


def test_buildup_skips_invalid_later_windows(data_dir):
    # Büro 1350–1380 h: ein späteres Fenster zeigt keinen Sättigungsverlauf (Rate ~ 0) und
    # bestimmte früher die Fensterunsicherheit (0,1006 = die Rate selbst).
    series = mark_saturation(load(data_dir / "messwerte_buero.txt"))[0]
    result = fit_buildup(series, BuildupOptions(start_h=1350, end_h=1380))
    assert result.rate_window_sigma != pytest.approx(result.rate, rel=1e-3)
    assert result.rate_total_sigma < 0.09


@pytest.mark.parametrize("fit", [fit_decay, fit_buildup])
def test_short_series_is_a_user_error(fit):
    with pytest.raises(RadonlabError):
        fit(Series("kurz", np.array([300.0, 250, 220, 200, 180]), 3600.0))


def test_saturation_at_the_end_does_not_hide_the_decay():
    t = np.arange(1, 601, dtype=float)
    truth = 3000 * np.exp(-math.log(2) / 79 * t) + 26
    truth[500:] = 5000
    values = np.minimum(counted(truth, 1), RD200_LIMIT_BQ_M3)
    series = mark_saturation(Series("spät", values, 3600.0, metadata={"model": "RD200"}))[0]
    result = fit_decay(series)
    assert result.start_h < 10
    assert result.end_h <= 501 - 6
    assert result.half_life_h == pytest.approx(79, rel=0.03)


@pytest.mark.parametrize("fraction", [-0.5, 1.0, 1.5])
def test_decay_rejects_invalid_thoron_fraction(fraction):
    with pytest.raises(RadonlabError):
        fit_decay(synthetic(), DecayOptions(thoron="known", thoron_fraction=fraction))


def _hourly(values, quantity, unit):
    return Series(quantity, np.asarray(values, dtype=float), 3600.0, quantity=quantity,
                  unit=unit, anchor=TimeAnchor("start", localize("2025-01-06 00:00")))


def test_pumping_counts_a_gap_with_its_real_duration():
    pressure = np.full(48, 1000.0)
    pressure[20:26] = np.nan
    pressure[26:] = 994.0  # 6 hPa Abfall in der Lücke
    expected = math.log(1000 / 994) / 47
    only = pumping_rate(_hourly(pressure, "pressure", "hPa"))
    assert only.rate == pytest.approx(expected)
    assert only.hours == pytest.approx(47)
    both = pumping_rate(_hourly(pressure, "pressure", "hPa"),
                        _hourly(np.full(48, 20.0), "temperature", "°C"))
    assert both.rate == pytest.approx(expected)


def test_calibration_through_origin_needs_a_hole():
    points = [CalibrationPoint("a", 0.0, 0.001, 0.0001), CalibrationPoint("b", 0.0, 0.0012, 0.0001)]
    with pytest.raises(RadonlabError):
        fit_calibration(points, through_origin=True)
