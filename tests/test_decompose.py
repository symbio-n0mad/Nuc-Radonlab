import numpy as np
import pytest
from synthetic import hourly

from radonlab.analysis.decompose import decompose, moving_average
from radonlab.core.errors import RadonlabError


def test_moving_average_reproduces_a_line():
    line = np.arange(100.0)
    for window in (4, 5, 24):
        result = moving_average(line, window)
        middle = np.isfinite(result)
        assert result[middle] == pytest.approx(line[middle])
        assert not middle[0] and not middle[-1]


def test_trend_plus_daily_cycle_is_separated():
    hours = np.arange(20 * 24)
    cycle = 10 * np.sin(2 * np.pi * (hours + 0.5) / 24)
    series = hourly(100 + 0.05 * hours + cycle, start="2025-01-06 00:00")
    result = decompose(series, 24)
    usable = np.isfinite(result.trend)
    assert result.seasonal[usable] == pytest.approx(cycle[usable], abs=0.3)
    assert np.nanmax(np.abs(result.remainder)) < 0.5
    shares = result.variance_shares()
    assert shares["seasonal"] > shares["rest"]


def test_period_must_fit():
    series = hourly(np.ones(100))
    with pytest.raises(RadonlabError):
        decompose(series, 1.5)
    with pytest.raises(RadonlabError):
        decompose(series, 168)
