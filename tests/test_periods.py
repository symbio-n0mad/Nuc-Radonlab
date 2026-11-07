import numpy as np
import pytest
from synthetic import hourly, weekend_pattern

from radonlab.analysis.periods import annual_mean_estimate, period_means


def test_monthly_means_and_coverage():
    hours = np.arange(31 * 24 + 14 * 24)  # Januar komplett, Februar halb
    values = np.where(hours < 31 * 24, 100.0, 200.0)
    table = period_means(hourly(values, start="2025-01-01 00:00"), "month")
    assert table.labels == ["Jan 2025", "Feb 2025"]
    assert table.mean.tolist() == [100.0, 200.0]
    assert table.coverage[0] == pytest.approx(1.0)
    assert table.coverage[1] == pytest.approx(14 / 28)


def test_weeks_run_monday_to_sunday():
    table = period_means(weekend_pattern(weeks=2, noise=0.0), "week")
    assert table.labels == ["KW 02/2025", "KW 03/2025"]
    assert table.mean == pytest.approx([100 + 20 * 2 / 7] * 2)
    assert table.start[0].day_name() == "Monday"


def test_annual_mean_needs_all_months():
    half_year = hourly(np.full(24 * 180, 50.0), start="2025-01-01 00:00")
    estimate = annual_mean_estimate(half_year)
    assert estimate.value is None and estimate.months == 6  # bis 29. Juni


def test_annual_mean_weights_month_lengths():
    times = np.arange(24 * 365)
    start = np.datetime64("2025-01-01T00:00")
    months = (start + times.astype("timedelta64[h]")).astype("datetime64[M]").astype(int) % 12
    series = hourly(np.where(months == 1, 0.0, 100.0), start="2025-01-01 00:00")
    estimate = annual_mean_estimate(series)
    assert estimate.months == 12
    days = np.array([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
    assert estimate.value == pytest.approx(100 * (days.sum() - 28.25) / days.sum(), rel=1e-3)
