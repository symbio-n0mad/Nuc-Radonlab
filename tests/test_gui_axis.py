from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pytest

pytest.importorskip("PySide6")

from radonlab.plotting.gaps import AxisGaps  # noqa: E402


def test_compress_and_expand_are_inverse():
    gaps = AxisGaps([(100, 200), (300, 350)])
    real = np.array([0.0, 99.0, 250.0, 299.0, 400.0])
    compressed = gaps.compress(real)
    assert compressed.tolist() == [0.0, 99.0, 150.0, 199.0, 250.0]
    assert gaps.expand(compressed) == pytest.approx(real)


def test_points_inside_a_gap_are_hidden_and_land_on_the_cut():
    gaps = AxisGaps([(100, 200)])
    assert gaps.hidden([150, 250]).tolist() == [True, False]
    assert gaps.compress([150.0])[0] == 100.0
    assert gaps.cuts().tolist() == [100.0]


def test_overlapping_gaps_merge():
    assert AxisGaps([(0, 10), (5, 20), (30, 25)]).ranges == [(0.0, 20.0), (25.0, 30.0)]


def test_no_gaps_change_nothing():
    assert AxisGaps().compress([1.0, 2.0]).tolist() == [1.0, 2.0]


def test_month_ticks_respect_daylight_saving(qapp):
    from PySide6.QtGui import QFont, QFontMetrics

    from radonlab.gui.time_axis import TimeAxis

    axis = TimeAxis("Europe/Berlin")
    axis.fontMetrics = QFontMetrics(QFont())
    start = datetime(2024, 11, 15, tzinfo=ZoneInfo("UTC")).timestamp()
    end = datetime(2025, 8, 30, tzinfo=ZoneInfo("UTC")).timestamp()  # Mitte im Sommer
    levels = axis.tickValues(start, end, 1200)
    berlin = ZoneInfo("Europe/Berlin")
    for spacing, ticks in levels:
        for tick in ticks:
            moment = datetime.fromtimestamp(tick, berlin)
            assert (moment.hour, moment.minute, moment.day) == (0, 0, 1), (spacing, moment)
    month_level = [ticks for spacing, ticks in levels if spacing < 3e7][0]
    assert "Dez" in axis.tickStrings(month_level, 1, [s for s, _ in levels if s < 3e7][0])
