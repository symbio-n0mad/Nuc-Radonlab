import numpy as np
import pytest
from synthetic import hourly, weekend_pattern

from radonlab.analysis.fold import FoldSpec, fold, position_bins, rotation_test
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Series, localize


def test_weekend_pattern_is_found_and_clear():
    result = fold(weekend_pattern(), FoldSpec("day_of_week"))
    curve = result.curves[0]
    assert curve.mean[:5] == pytest.approx(100, abs=1.5)
    assert curve.mean[5:] == pytest.approx(120, abs=1.5)
    assert curve.span == pytest.approx(20, abs=2)
    assert curve.p_value < 0.01
    assert result.bin_label(curve.peak_bin()) in ("Sa", "So")


def test_noise_has_no_pattern():
    curve = fold(weekend_pattern(lift=0.0), FoldSpec("day_of_week")).curves[0]
    assert curve.p_value > 0.05


def test_interval_midpoint_decides_the_hour():
    # Stempel 01:00 beschreibt 00:00–01:00 und gehört zur Stunde 0.
    series = hourly(np.arange(48.0), start="2025-01-06 00:00")
    bins, _, _ = position_bins(series, FoldSpec("hour_of_day"))
    assert bins[:3].tolist() == [0, 1, 2]
    start_stamped = hourly(np.arange(48.0), start="2025-01-06 00:00", stamp_at="interval_start")
    assert position_bins(start_stamped, FoldSpec("hour_of_day"))[0][:3].tolist() == [0, 1, 2]


def test_daylight_saving_follows_the_clock():
    series = hourly(np.zeros(48), start="2025-03-30 00:00")
    bins, cycles, _ = position_bins(series, FoldSpec("hour_of_day"))
    assert 2 not in bins[:24].tolist()  # 2 Uhr gibt es am 30.3.2025 nicht
    assert np.unique(cycles).size == 3


def test_bin_width_must_divide_cycle():
    with pytest.raises(RadonlabError):
        fold(weekend_pattern(weeks=1), FoldSpec("hour_of_day", bin_h=5))
    result = fold(weekend_pattern(weeks=1), FoldSpec("hour_of_day", bin_h=3), permutations=0)
    assert result.axis.centers.tolist() == [1.5, 4.5, 7.5, 10.5, 13.5, 16.5, 19.5, 22.5]


def test_custom_period_in_days():
    hours = np.arange(40 * 24)
    series = hourly((hours // 24) % 10 * 10.0)  # Tag n im 10-Tage-Zyklus hat Wert 10 n
    result = fold(series, FoldSpec("custom", period_h=240), permutations=0)
    assert result.axis.centers.size == 10
    assert result.axis.unit == "d"
    assert result.curves[0].mean == pytest.approx(np.arange(10) * 10.0)


def test_cycle_day_groups_and_origin():
    hours = np.arange(20 * 24)
    series = hourly((hours // 24) % 10 * 1.0)
    origin = localize("2025-01-08 00:00")
    spec = FoldSpec("hour_of_day", group="cycle_day", period_h=240, origin=origin)
    result = fold(series, spec, permutations=0)
    assert [curve.label for curve in result.curves][:2] == ["Tag 1", "Tag 2"]
    # Zyklustag 1 beginnt am 8.1., das ist Tag 3 seit Messbeginn mit Wert 2.
    assert np.nanmean(result.curves[0].mean) == pytest.approx(2.0)


def test_groups_by_month_and_workday():
    series = weekend_pattern(weeks=9)
    by_month = fold(series, FoldSpec("hour_of_day", group="month"), permutations=0)
    assert [curve.label for curve in by_month.curves] == ["Jan 2025", "Feb 2025", "Mär 2025"]
    by_kind = fold(series, FoldSpec("hour_of_day", group="workday"), permutations=0)
    assert [curve.label for curve in by_kind.curves] == ["Werktag", "Wochenende"]
    assert np.nanmean(by_kind.curves[1].mean) == pytest.approx(120, abs=1)


def test_english_labels():
    result = fold(weekend_pattern(weeks=2), FoldSpec("day_of_week"), lang="en", permutations=0)
    assert result.axis.ticks[0][1] == "Mon"


def test_confidence_interval_needs_two_cycles():
    result = fold(hourly(np.arange(24.0)), FoldSpec("hour_of_day"), permutations=0)
    curve = result.curves[0]
    assert np.isnan(curve.ci_low).all() and curve.n_cycles.max() == 1


def test_untestable_when_too_few_cycles():
    curve = fold(hourly(np.arange(48.0)), FoldSpec("hour_of_day")).curves[0]
    assert curve.p_value is None


def test_rotation_test_is_reproducible():
    series = weekend_pattern()
    first = fold(series, FoldSpec("hour_of_day"), permutations=99).curves[0].p_value
    second = fold(series, FoldSpec("hour_of_day"), permutations=99).curves[0].p_value
    assert first == second


def test_rotation_strength_by_hand():
    # Zwei Bins, Zyklus-Mittel 0 → Bin-Mittel -1 und +1, Standardabweichung 1.
    groups = np.zeros(4, dtype=int)
    bins = np.array([0, 1, 0, 1])
    cycles = np.array([0, 0, 1, 1])
    strength, p = rotation_test(groups, bins, cycles, np.array([4.0, 6.0, 9.0, 11.0]), 2, 0)
    assert strength[0] == pytest.approx(1.0)
    assert np.isnan(p[0])  # nur 2 Zyklen: nicht prüfbar


def test_needs_anchor_and_valid_settings():
    with pytest.raises(RadonlabError):
        fold(Series("t", np.ones(48), 3600.0), FoldSpec("hour_of_day"))
    with pytest.raises(RadonlabError):
        FoldSpec("custom")
    with pytest.raises(RadonlabError):
        FoldSpec("day_of_week", bin_h=2)
    with pytest.raises(RadonlabError):
        FoldSpec("hour_of_day", group="cycle_day", period_h=24)


def test_office_weekly_pattern(data_dir):
    from radonlab.io.loader import load

    curve = fold(load(data_dir / "messwerte_buero.txt"), FoldSpec("day_of_week")).curves[0]
    assert curve.mean.round(1).tolist() == [150.2, 136.5, 135.6, 142.9, 146.0, 161.7, 168.6]
    assert curve.p_value == pytest.approx(0.001)
