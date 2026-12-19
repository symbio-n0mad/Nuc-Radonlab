import numpy as np
import pandas as pd
import pytest

from radonlab.core.errors import RadonlabError
from radonlab.core.series import Flag, Series, TimeAnchor, localize
from radonlab.core.units import BQ_M3, PCI_L, convert, normalize_unit


def make(n=5, kind="start", when="2025-01-01 00:00", **kwargs):
    return Series("t", np.arange(n, dtype=float), 3600.0,
                  anchor=TimeAnchor(kind, localize(when)), **kwargs)


def test_unit_roundtrip():
    assert convert(37.0, BQ_M3, PCI_L) == pytest.approx(1.0)
    assert convert(np.array([1.0]), "pci/l", "Bq/m3")[0] == pytest.approx(37.0)
    assert normalize_unit("Bq/m^3") == BQ_M3


def test_start_anchor_stamps_interval_end():
    series = make()
    assert series.times[0] == localize("2025-01-01 01:00")
    assert series.end_time == localize("2025-01-01 05:00")
    assert series.times[-1] == series.end_time


def test_end_anchor_puts_last_value_at_end():
    series = make(kind="end", when="2025-01-01 12:00")
    assert series.times[-1] == localize("2025-01-01 12:00")
    assert series.start_time == localize("2025-01-01 07:00")


def test_interval_start_convention():
    series = make(stamp_at="interval_start")
    assert series.times[0] == localize("2025-01-01 00:00")
    assert series.elapsed_h[0] == 0


def test_steps_stay_physical_across_dst():
    series = make(n=6, when="2025-03-30 00:00")
    assert np.all(np.diff(series.times.asi8) == np.diff(series.times.asi8)[0])
    local = series.local_times()
    assert list(local.hour) == [1, 3, 4, 5, 6, 7]


def test_valid_mask_ignores_flagged_and_nan():
    flags = np.array([0, Flag.SATURATED, 0, Flag.EXCLUDED, 0], dtype=np.uint8)
    series = make(flags=flags)
    series.values[4] = np.nan
    assert series.valid_mask().tolist() == [True, False, True, False, False]


def test_crop_keeps_time_of_values():
    series = make(n=10)
    cropped = series.crop(localize("2025-01-01 03:00"), localize("2025-01-01 05:00"))
    # Es zählt die Intervallmitte: Der Wert mit Stempel 03:00 gehört zu 02:00–03:00.
    assert cropped.values.tolist() == [3.0, 4.0]
    assert cropped.times[0] == localize("2025-01-01 04:00")


def test_crop_needs_anchor_and_values():
    with pytest.raises(RadonlabError):
        Series("t", [1.0], 3600.0).crop(localize("2025-01-01"))
    with pytest.raises(RadonlabError):
        make().crop(localize("2030-01-01"))


def test_anchor_requires_timezone():
    with pytest.raises(ValueError):
        TimeAnchor("start", pd.Timestamp("2025-01-01"))


def test_epoch_seconds_independent_of_resolution():
    from radonlab.core.series import epoch_seconds

    times = pd.DatetimeIndex(["2025-01-01 00:00"], tz="UTC")
    for unit in ("s", "ms", "us", "ns"):
        assert epoch_seconds(times.as_unit(unit))[0] == 1735689600.0
