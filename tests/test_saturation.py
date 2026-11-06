import numpy as np

from radonlab.analysis.saturation import detect_saturation, mark_saturation
from radonlab.core.series import Flag, Series
from radonlab.io.loader import load


def test_plateau_at_top_is_found():
    values = np.array([9999.0] * 10 + [9000.0, 8000.0, 7000.0])
    runs = detect_saturation(values)
    assert [(run.start, run.stop, run.level) for run in runs] == [(0, 10, 9999.0)]


def test_short_run_is_ignored():
    assert detect_saturation(np.array([5.0, 9.0, 9.0, 9.0, 4.0])) == []


def test_low_plateau_is_no_saturation():
    values = np.array([10.0] * 20 + [500.0, 300.0])
    assert detect_saturation(values) == []


def test_all_zero_is_no_saturation():
    assert detect_saturation(np.zeros(20)) == []


def test_known_level():
    runs = detect_saturation(np.array([1.0, 50.0, 60.0, 1.0, 70.0]), level=50.0)
    assert [(run.start, run.stop) for run in runs] == [(1, 3), (4, 5)]


def test_nan_breaks_run():
    values = np.array([9.0, 9.0, 9.0, np.nan, 9.0, 9.0, 9.0])
    assert detect_saturation(values, min_run=4) == []


def test_mark_keeps_raw_values():
    series = Series("t", [9.0] * 8 + [1.0], 3600.0)
    marked, runs = mark_saturation(series)
    assert len(runs) == 1 and len(runs[0]) == 8
    assert marked.flags[0] == Flag.SATURATED and marked.flags[8] == Flag.NONE
    assert series.flags[0] == Flag.NONE
    assert marked.values.tolist() == series.values.tolist()


def test_flicker_after_plateau_is_included():
    values = np.array([3696.0] * 10 + [3591.0, 3696.0, 3478.0, 3696.0, 3447.0, 3382.0])
    runs = detect_saturation(values)
    assert [(run.start, run.stop) for run in runs] == [(0, 10), (11, 12), (13, 14)]


def test_rd200_limit_applies_without_plateau():
    series = Series("t", [3000.0, 3696.0, 3000.0], 3600.0, metadata={"model": "RD200"})
    assert len(mark_saturation(series)[1]) == 1


def test_limit_is_not_used_for_other_devices():
    assert mark_saturation(Series("t", [3000.0, 3696.0, 3000.0], 3600.0))[1] == []


def test_real_decay_measurement(data_dir):
    series = load(data_dir / "HWZ-hermetisch-Fass.txt")
    marked, _ = mark_saturation(series)
    saturated = marked.flags != Flag.NONE
    assert saturated.sum() == np.count_nonzero(series.values == 3696)
    assert saturated.sum() == 173
    assert not saturated[175:].any()


def test_real_office_data_has_no_saturation(data_dir):
    assert detect_saturation(load(data_dir / "messwerte_buero.txt").values) == []
