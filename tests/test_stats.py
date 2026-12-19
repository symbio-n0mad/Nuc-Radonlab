import json
import math

import numpy as np
import pytest

from radonlab.analysis.saturation import mark_saturation
from radonlab.analysis.stats import (
    counting_sigma,
    decorrelation_time_h,
    steepest_slopes,
    summarize,
)
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Flag, Series, TimeAnchor, localize
from radonlab.io.loader import load


def test_office_summary_matches_independent_calculation(data_dir):
    series = load(data_dir / "messwerte_buero.txt")
    summary = summarize(series)
    assert summary.n_total == 5944
    assert summary.mean == pytest.approx(148.9253, abs=1e-3)
    assert summary.median == 154
    assert (summary.min, summary.max) == (37, 539)
    assert summary.max_at == localize("2025-05-03 16:03")
    assert summary.exposure_bq_h_m3 == series.values.sum()
    assert summary.coverage == 1


def test_counting_sigma_matches_hand_calculation():
    assert counting_sigma(100.0, 1.0, 0.5) == pytest.approx(math.sqrt(3700 / 30))


def test_slope_of_ramp_is_exact_for_every_window():
    series = Series("t", 2.0 * np.arange(50.0), 3600.0)
    for window in (1, 3, 6):
        (rise, _), (fall, _) = steepest_slopes(series, window)
        assert rise == pytest.approx(2.0) and fall == pytest.approx(2.0)


def test_window_tames_single_spike():
    values = np.full(50, 100.0)
    values[25] = 500.0
    series = Series("t", values, 3600.0)
    assert steepest_slopes(series, 1)[0][0] == pytest.approx(400)
    assert steepest_slopes(series, 4)[0][0] == pytest.approx(25)


def test_slope_position():
    # Der Sprung liegt an der Grenze nach dem 10. Intervall, also 10 h nach Messbeginn.
    values = np.array([0.0] * 10 + [100.0] * 10)
    summary = summarize(Series("t", values, 3600.0), slope_window_h=1)
    assert summary.max_rise_at_h == pytest.approx(10.0)


def test_slope_too_short():
    assert steepest_slopes(Series("t", [1.0, 2.0], 3600.0), 3) == (None, None)


def test_saturated_values_are_lower_bounds():
    series = Series("t", [9999.0] * 8 + [100.0, 200.0], 3600.0)
    marked, _ = mark_saturation(series)
    summary = summarize(marked)
    assert summary.n_saturated == 8
    assert summary.mean == pytest.approx((8 * 9999 + 300) / 10)  # gesättigt zählt als Plateau
    assert summary.mean_is_lower_bound and summary.max_is_lower_bound
    assert summary.max == 9999


def test_excluded_values_do_not_count():
    flags = np.array([Flag.EXCLUDED, 0, 0], dtype=np.uint8)
    summary = summarize(Series("t", [1000.0, 10.0, 20.0], 3600.0, flags=flags))
    assert summary.max == 20 and summary.n_excluded == 1
    assert summary.coverage == pytest.approx(2 / 3)


def test_gaps_are_counted():
    summary = summarize(Series("t", [1.0, np.nan, np.nan, 2.0, np.nan, 3.0], 3600.0))
    assert summary.n_gaps == 2 and summary.n_valid == 3


def test_no_valid_values():
    with pytest.raises(RadonlabError):
        summarize(Series("t", [np.nan], 3600.0))


def test_geometric_mean():
    summary = summarize(Series("t", [10.0, 100.0, 1000.0], 3600.0))
    assert summary.geo_mean == pytest.approx(100)
    assert summary.geo_std == pytest.approx(10)


def test_threshold_shares():
    summary = summarize(Series("t", [50.0, 150.0, 350.0, 350.0], 3600.0))
    assert summary.above == {100.0: 0.75, 300.0: 0.5}


def test_weekend_ratio():
    anchor = TimeAnchor("start", localize("2025-01-06 00:00"))  # Montag
    hours = 24 * 7
    values = np.where(np.arange(hours) >= 5 * 24, 200.0, 100.0)
    series = Series("t", values, 3600.0, anchor=anchor, stamp_at="interval_start")
    assert summarize(series).weekend_weekday_ratio == pytest.approx(2)


def test_time_ratios_need_anchor():
    summary = summarize(Series("t", [1.0, 2.0, 3.0], 3600.0))
    assert summary.night_day_ratio is None


def test_decorrelation_of_noise_is_short():
    noise = np.random.default_rng(0).normal(size=2000)
    assert decorrelation_time_h(noise, 1.0) == 1


def test_json_is_serializable(data_dir):
    payload = json.dumps(summarize(load(data_dir / "messwerte_buero.txt")).to_dict())
    assert '"name": "messwerte_buero"' in payload
