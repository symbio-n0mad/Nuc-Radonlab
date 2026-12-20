"""Frühere Auslesungen: Uhrzeiten nach einem Neustart und Ende im Takt des Geräts."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from radonlab.device.base import DeviceStatus
from radonlab.device.reads import (
    EarlierRead,
    find_reads,
    last_value_before,
    segments,
    split_after_restart,
)
from radonlab.device.service import history_series, split_history, write_ftlab

UTC = "UTC"


def stamp(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz=UTC)


def read(when: str, uptime: int, values, name: str = "r.txt") -> EarlierRead:
    return EarlierRead(Path(name), "SN0489", stamp(when), uptime, np.asarray(values, float))


def status(when: str, uptime: int) -> DeviceStatus:
    return DeviceStatus(stamp(when), {"uptime_minutes": uptime, "latest_bq_m3": 1,
                                      "serial": "RE22002040489", "model": "RD200"})


# Der Fall vom 19./20.12.2026: drei Werte, nachts ohne Strom, um 10:39 (Laufzeit 12) geladen.
NIGHT = read("2026-12-19 23:51:17", 2280, [94, 103, 111], "SN0489_2026-12-20_0051.txt")


def test_old_values_get_the_times_of_the_earlier_read():
    now = status("2026-12-20 09:39:08", 12)
    series = history_series({"values_bq_m3": [94, 103, 111]}, now)
    assert any("laufenden Messung" in note for note in series.notes)
    parts = split_history(series, now, [NIGHT])
    assert len(parts) == 1
    assert parts[0].end_time == stamp("2026-12-19 23:51")
    assert "SN0489_2026-12-20_0051.txt" in parts[0].notes[0]
    assert not any("laufenden Messung" in note for note in parts[0].notes)


def test_values_after_the_read_follow_in_the_old_rhythm_and_new_ones_get_uptime():
    earlier = read("2026-12-19 22:10", 130, [1, 2])  # letzter Wert 22:00
    parts = segments(np.array([1, 2, 3, 4, 5, 6.0]), stamp("2026-12-20 12:30"), 150,
                     [earlier])
    assert [(p.start, p.stop) for p in parts] == [(0, 4), (4, 6)]
    assert parts[0].end == stamp("2026-12-20 00:00")  # zwei Werte nach der Auslesung
    assert parts[1].end == stamp("2026-12-20 12:00")
    assert parts[0].source is earlier and parts[1].source is None


def test_unrelated_or_impossible_reads_change_nothing():
    now = stamp("2026-12-20 09:39")
    other = read("2026-12-19 23:51", 2280, [50, 60, 70])
    assert segments(np.array([94, 103, 111.0]), now, 12, [other])[0].source is None
    # Nach der Auslesung kämen so viele Werte, dass das Gerät über den Neustart hinaus liefe
    short = read("2026-12-20 07:00", 120, [94])
    assert segments(np.array([94, 103, 111, 120.0]), now, 12, [short])[0].source is None
    # Auslesung aus demselben Betrieb (nach dem Neustart) zählt nicht
    same = read("2026-12-20 09:35", 8, [94, 103, 111])
    assert segments(np.array([94, 103, 111.0]), now, 12, [same])[0].source is None


def test_unchanged_series_keeps_its_notes():
    now = status("2026-12-20 09:39:08", 12)
    series = history_series({"values_bq_m3": [94, 103, 111]}, now)
    assert split_history(series, now, []) == [series]


def test_two_restarts_are_resolved_through_older_reads():
    first = read("2026-12-10 12:00", 180, [1, 2, 3])  # endet 12:00
    # Neustart, danach 2 Werte; ausgelesen am 15.12., Laufzeit 125 min
    second = read("2026-12-15 10:05", 125, [1, 2, 3, 4, 5])
    values = np.array([1, 2, 3, 4, 5, 6, 7.0])  # 6 nach der zweiten Auslesung, 7 neu
    parts = segments(values, stamp("2026-12-20 09:30"), 70, [first, second])
    assert [(p.start, p.stop) for p in parts] == [(0, 3), (3, 6), (6, 7)]
    assert parts[0].end == stamp("2026-12-10 12:00")
    assert parts[1].end == stamp("2026-12-15 11:00")
    assert parts[2].end == stamp("2026-12-20 09:20")


def test_uncertain_values_before_any_read_are_counted():
    earlier = read("2026-12-15 10:05", 125, [9, 1, 2, 3, 4, 5])  # 4 Werte aus älterem Betrieb
    parts = segments(np.array([9, 1, 2, 3, 4, 5.0]), stamp("2026-12-20 09:30"), 10, [earlier])
    assert len(parts) == 1 and parts[0].uncertain == 4


def test_split_series_names_and_values(tmp_path):
    earlier = read("2026-12-19 22:10", 130, [1, 2])
    now = status("2026-12-20 12:30", 150)
    series = history_series({"values_bq_m3": [1, 2, 3, 4, 5, 6]}, now)
    old, new = split_after_restart(series, now.read_at, now.uptime_minutes, [earlier])
    assert old.values.tolist() == [1, 2, 3, 4] and new.values.tolist() == [5, 6]
    assert old.name.endswith("bis 20.12. 01:00") and new.name.endswith("seit Neustart")
    assert "Danach kamen bis zum Ausschalten noch 2 Werte dazu" in old.notes[0]


def test_find_reads_uses_saved_histories(tmp_path):
    then = status("2026-12-19 23:51:17", 2280)
    write_ftlab(history_series({"values_bq_m3": [94, 103, 111]}, then), tmp_path / "a.txt")
    (tmp_path / "b.txt").write_text("FTLAB RADON DATA FILE\nS/N:\tSN0489\n1)\t5\n")  # App-Export
    (tmp_path / "c.txt").write_text("irgendwas")
    reads = find_reads(tmp_path, "RE22002040489")
    assert [r.path.name for r in reads] == ["a.txt"]
    assert reads[0].uptime_minutes == 2280 and reads[0].values.tolist() == [94, 103, 111]
    assert reads[0].last_end == stamp("2026-12-19 23:51")
    assert find_reads(tmp_path, "SN1234") == []
    assert find_reads(tmp_path, "SN0489", exclude=tmp_path / "a.txt") == []
    assert find_reads(tmp_path / "fehlt", "SN0489") == []


@pytest.mark.parametrize(("stop", "expected"), [
    ("2026-12-20 14:35", "2026-12-20 14:00"),
    ("2026-12-20 14:00", "2026-12-20 14:00"),
    ("2026-12-20 12:59", None),
])
def test_last_value_before(stop, expected):
    result = last_value_before(stamp(stop), stamp("2026-12-20 12:00"))
    assert result == (stamp(expected) if expected else None)
