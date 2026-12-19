"""Regressionstests zu Funden der Programmprüfung (Dez. 2026), die mehrere Bereiche berühren."""

import argparse

import numpy as np
import pandas as pd
from synthetic import hourly

from radonlab.analysis.saturation import mark_saturation
from radonlab.analysis.spectrum import amplitude_spectrum
from radonlab.cli.main import _crop
from radonlab.cli.physics import describe_decay
from radonlab.core.series import Flag, Series, TimeAnchor
from radonlab.device.logger import read_live_log
from radonlab.device.service import write_ftlab
from radonlab.io.loader import load
from radonlab.physics.decay import fit_decay
from radonlab.physics.leak import leak_from_decay
from radonlab.plotting.spec import spectrum_spec


def test_ftlab_round_trip_in_the_doubled_autumn_hour(tmp_path):
    # Ende 01:30 UTC am 26.10.2025 ist 02:30 MEZ; 00:30 UTC wäre ebenfalls 02:30 (MESZ).
    end = pd.Timestamp("2025-10-26 01:30", tz="UTC")
    series = Series("h", np.arange(5.0) + 100, 3600.0, anchor=TimeAnchor("end", end),
                    metadata={"model": "RD200"})
    loaded = load(write_ftlab(series, tmp_path / "hist.txt"))
    assert loaded.end_time == end


def test_live_value_is_centred_half_an_hour_before_its_stamp():
    text = "\n".join(["time_utc,uptime_min,bq_m3,counts_previous,counts_current"]
                     + [f"2026-12-19T12:{m:02d}:00+00:00,{60 + m},150,10,3" for m in (0, 10, 20)])
    live, counts = read_live_log(text, "x")
    assert live.averaging_s == 3600 and counts.averaging_s == 600
    assert (live.times - live.mid_times)[0] == pd.Timedelta(minutes=30)
    assert (counts.times - counts.mid_times)[0] == pd.Timedelta(minutes=5)


def test_to_date_includes_the_whole_day():
    series = hourly(np.ones(24 * 5), start="2025-06-01 00:00")
    args = argparse.Namespace(date_from="2025-06-02", date_to="2025-06-03", tz="Europe/Berlin")
    assert len(_crop(series, args)) == 48


def test_dwd_humidity_of_100_percent_is_a_real_value():
    values = np.array([90.0, 100.0, 100.0, 95.0])
    dwd = Series("Feuchte", values, 3600.0, quantity="humidity", unit="%",
                 metadata={"format": "dwd"})
    sensor = Series("Feuchte", values, 3600.0, quantity="humidity", unit="%")
    assert not (mark_saturation(dwd)[0].flags & Flag.SATURATED).any()
    assert (mark_saturation(sensor)[0].flags & Flag.SATURATED).sum() == 2


def test_unstable_window_gives_no_leak_limit():
    office = load("tests/data/messwerte_buero.txt")
    decay = fit_decay(office)
    assert decay.window_unstable
    text = "\n".join(describe_decay(decay, leak_from_decay(decay, 40.0), "Bq/m³", "de"))
    assert "nicht bestimmbar" in text and "inf" not in text


def test_spectrum_plot_shows_the_noise_limit():
    rng = np.random.default_rng(3)
    hours = np.arange(24 * 60)
    series = hourly(100 + 20 * np.sin(2 * np.pi * hours / 24) + rng.normal(0, 5, hours.size))
    spec = spectrum_spec([amplitude_spectrum(series)])
    assert [line.dashed for line in spec.lines] == [False, True]
