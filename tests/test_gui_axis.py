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


def test_axis_caption_names_date_and_clock_format():
    from radonlab.gui.time_axis import axis_caption

    berlin = ZoneInfo("Europe/Berlin")
    day = datetime(2026, 12, 20, 12, 5, tzinfo=berlin)
    later = datetime(2026, 12, 20, 12, 50, tzinfo=berlin)
    assert axis_caption(day, later, ["%a %d", "%H:%M"]) == "So 20.12.2026 · Uhrzeit hh:mm"
    assert axis_caption(day, later, ["%H:%M:%S"], "en") == "Sun 20 Dec 2026 · time hh:mm:ss"
    assert axis_caption(day, datetime(2026, 12, 23, tzinfo=berlin),
                        ["%a %d", "%H:%M"]) == "20.–23.12.2026 · Uhrzeit hh:mm"
    assert axis_caption(datetime(2026, 11, 28, tzinfo=berlin), day,
                        ["%b", "%d"]) == "28.11.–20.12.2026"
    assert axis_caption(datetime(2025, 12, 28, tzinfo=berlin), day,
                        ["%b", "%d"], "en") == "28 Dec 2025 – 20 Dec 2026"


def test_zoomed_axis_shows_the_date_below(qapp):
    from PySide6.QtGui import QFont, QFontMetrics

    from radonlab.gui.time_axis import TimeAxis

    axis = TimeAxis("Europe/Berlin", caption=True)
    axis.fontMetrics = QFontMetrics(QFont())
    start = datetime(2026, 12, 20, 12, 0, tzinfo=ZoneInfo("Europe/Berlin")).timestamp()
    axis.tickValues(start, start + 40 * 60, 800)
    assert axis.caption_text == "So 20.12.2026 · Uhrzeit hh:mm"
    assert TimeAxis("Europe/Berlin").caption_text == ""
