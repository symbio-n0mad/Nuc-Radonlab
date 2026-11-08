"""Anstieg, Raum-Formeln, Lüftungen, Was-wäre-wenn, Kalibrierung und Atmen des Gefäßes."""

import math

import numpy as np
import pandas as pd
import pytest

from radonlab.analysis.saturation import RD200_LIMIT_BQ_M3, mark_saturation
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Series, TimeAnchor
from radonlab.physics.buildup import BuildupOptions, fit_buildup, source_from_buildup
from radonlab.physics.calibration import (
    CalibrationPoint,
    area_over_length_mm,
    fit_calibration,
    slope_for,
)
from radonlab.physics.constants import PB212_LAMBDA, RN222_LAMBDA
from radonlab.physics.decay import DecayOptions, fit_decay
from radonlab.physics.leak import leak_from_decay, offset_check
from radonlab.physics.pumping import decay_window, pumping_rate
from radonlab.physics.room import (
    air_exchange_series,
    building_mean,
    building_source,
    source_from_flow,
    source_series,
    source_two_point,
)
from radonlab.physics.ventilation import detect_ventilation
from radonlab.physics.whatif import Scenario, required_per_day, simulate, steady_state

SCALE = 0.35 * 60 / 37
START = pd.Timestamp("2025-03-03 00:00", tz="Europe/Berlin")


def counted(values, seed):
    counts = np.random.default_rng(seed).poisson(np.maximum(values, 0) * SCALE)
    return counts / SCALE


def rising(source, exchange, ambient, c0, hours, thoron=0.0, seed=1):
    t = np.arange(1, hours + 1, dtype=float)
    rate = exchange + RN222_LAMBDA
    c_inf = (source + exchange * ambient) / rate
    truth = c_inf + (c0 - c_inf) * np.exp(-rate * t) + thoron * (1 - np.exp(-PB212_LAMBDA * t))
    return Series("Anstieg", counted(truth, seed), 3600.0, metadata={"model": "RD200"})


# Anstieg


@pytest.mark.parametrize(("source", "exchange", "ambient", "hours"), [
    (30.0, 0.0015, 100.0, 400),  # Gefäß mit Quelle
    (50.0, 0.4, 10.0, 48),  # Raum nach dem Lüften
])
def test_buildup_recovers_exchange_and_source(source, exchange, ambient, hours):
    result = fit_buildup(rising(source, exchange, ambient, 20.0, hours))
    found = source_from_buildup(result, ambient, volume_m3=2.0)
    assert found.exchange == pytest.approx(exchange, abs=3 * found.exchange_sigma)
    assert found.source_per_volume == pytest.approx(source, abs=3 * found.source_sigma)
    assert found.source_bq_per_h == pytest.approx(2.0 * found.source_per_volume)
    assert not found.upper_bound
    assert 0.5 < result.chi2_red < 1.6


def test_buildup_without_ambient_is_upper_bound():
    result = fit_buildup(rising(30.0, 0.0015, 100.0, 20.0, 400))
    bound = source_from_buildup(result)
    assert bound.upper_bound
    assert bound.source_per_volume > source_from_buildup(result, 100.0).source_per_volume


def test_buildup_detects_built_in_thoron():
    series = rising(30.0, 0.0015, 100.0, 20.0, 400, thoron=300.0)
    plain = fit_buildup(series)
    verdicts = {check.name: check.verdict for check in plain.checks}
    assert verdicts["thoron"] == "warning"
    with_thoron = fit_buildup(series, BuildupOptions(thoron="unknown"))
    assert with_thoron.thoron_amplitude == pytest.approx(300.0, rel=0.3)
    found = source_from_buildup(with_thoron, 100.0)
    assert found.exchange == pytest.approx(0.0015, abs=3 * found.exchange_sigma)


def test_buildup_known_thoron_fraction():
    series = rising(30.0, 0.0015, 100.0, 20.0, 400, thoron=300.0)
    result = fit_buildup(series, BuildupOptions(thoron="known", thoron_fraction=0.08))
    share = result.thoron_amplitude / (result.c_inf + result.thoron_amplitude)
    assert share == pytest.approx(0.08)
    with pytest.raises(RadonlabError):
        fit_buildup(series, BuildupOptions(thoron="known", thoron_fraction=1.0))


def test_buildup_window_ends_before_saturation():
    values = rising(80.0, 0.0015, 100.0, 20.0, 600).values
    series = mark_saturation(Series("voll", np.minimum(values, RD200_LIMIT_BQ_M3), 3600.0,
                                    metadata={"model": "RD200"}))[0]
    result = fit_buildup(series)
    first_saturated = series.elapsed_h[(series.flags != 0).argmax()]
    assert result.end_h <= first_saturated - 6
    assert any(check.name == "limit" for check in result.checks)


def test_buildup_short_window_warns_and_thoron_untestable():
    vessel = rising(30.0, 0.0015, 100.0, 20.0, 400)
    result = fit_buildup(vessel, BuildupOptions(end_h=60))
    assert {check.name: check.verdict for check in result.checks}["reached"] == "warning"
    room = fit_buildup(rising(50.0, 0.4, 10.0, 20.0, 48), BuildupOptions(end_h=18))
    assert {check.name: check.verdict for check in room.checks}["thoron"] == "untestable"


def test_buildup_rejects_linear_or_falling_window():
    with pytest.raises(RadonlabError, match="linear"):
        fit_buildup(rising(30.0, 0.0015, 100.0, 20.0, 400), BuildupOptions(end_h=15))
    falling = Series("Abfall", counted(1000 * np.exp(-0.05 * np.arange(1, 100)) + 50, 2),
                     3600.0)
    with pytest.raises(RadonlabError, match="steigt"):
        fit_buildup(falling, BuildupOptions(start_h=1))


# Prüfungen beim Zerfall


def test_progeny_check_sees_lag_at_window_start():
    t = np.arange(1, 400, dtype=float)
    truth = 3000 * np.exp(-0.009 * t) + 50
    truth[:3] *= np.array([0.6, 0.8, 0.9])  # Folgeprodukte noch nicht eingeschwungen
    series = Series("lag", counted(truth, 4), 3600.0)
    result = fit_decay(series, DecayOptions(start_h=1.0))
    verdicts = {check.name: check.verdict for check in result.checks}
    assert verdicts["progeny"] == "warning"


def test_offset_check_against_ambient():
    t = np.arange(1, 900, dtype=float)
    rate = RN222_LAMBDA + 0.002
    ambient = 150.0
    offset = 0.002 * ambient / rate
    series = Series("leck", counted(4000 * np.exp(-rate * t) + offset, 6), 3600.0)
    decay = fit_decay(series)
    fitting = offset_check(decay, leak_from_decay(decay, 4.5, ambient=ambient))
    assert fitting.verdict == "ok"
    too_high = offset_check(decay, leak_from_decay(decay, 4.5, ambient=1500.0))
    assert too_high.verdict == "warning"
    assert offset_check(decay, leak_from_decay(decay)).verdict == "untestable"


# Raum-Formeln


def test_source_two_point_matches_model():
    exchange, ambient, source = 0.3, 10.0, 40.0
    rate = exchange + RN222_LAMBDA
    c_inf = (source + exchange * ambient) / rate
    c0, hours = 20.0, 4.0
    c1 = c_inf + (c0 - c_inf) * math.exp(-rate * hours)
    assert source_two_point(c0, c1, hours, exchange, ambient) == pytest.approx(source)
    with pytest.raises(RadonlabError):
        source_two_point(c0, c1, 0.0, exchange)


def test_source_from_flow():
    k, q = source_from_flow(60.0, 30.0, 100.0)
    assert k == pytest.approx(2.0)
    assert q == pytest.approx((2.0 + RN222_LAMBDA) * 100.0)


def test_air_exchange_and_source_series_on_steady_room():
    exchange, source = 0.5, 60.0
    level = steady_state(source, exchange)
    series = Series("ruhig", np.full(100, level), 3600.0)
    k = air_exchange_series(series, source)
    assert np.nanmedian(k.values) == pytest.approx(exchange)
    assert k.quantity == "air_exchange" and k.unit == "1/h"
    q = source_series(series, exchange)
    assert np.nanmedian(q.values) == pytest.approx(source)


def test_air_exchange_follows_change():
    """Luftwechsel steigt nach 50 h von 0,2 auf 1,0 1/h; Formel 3 findet beide Stufen."""
    source = 50.0
    minutes = np.arange(100 * 60)
    k = np.where(minutes < 50 * 60, 0.2, 1.0)
    c = np.empty(minutes.size)
    c[0] = steady_state(source, 0.2)
    for i in range(1, minutes.size):
        rate = k[i] + RN222_LAMBDA
        c[i] = source / rate + (c[i - 1] - source / rate) * math.exp(-rate / 60)
    series = Series("stufe", c.reshape(100, 60).mean(axis=1), 3600.0)
    found = air_exchange_series(series, source).values
    assert np.nanmedian(found[10:40]) == pytest.approx(0.2, rel=0.02)
    assert np.nanmedian(found[65:95]) == pytest.approx(1.0, rel=0.02)


def test_building_mean_is_volume_weighted():
    anchor = TimeAnchor("start", START)
    first = Series("Keller", np.full(48, 300.0), 3600.0, anchor=anchor)
    second = Series("Wohnen", np.full(48, 100.0), 3600.0, anchor=anchor)
    mean = building_mean([first, second], [20.0, 60.0])
    assert np.nanmean(mean.values) == pytest.approx((300 * 20 + 100 * 60) / 80)
    assert building_source([80.0, 20.0], [20.0, 60.0]) == pytest.approx(35.0)
    with pytest.raises(RadonlabError):
        building_mean([first, second], [20.0])
    with pytest.raises(RadonlabError):
        building_source([1.0, 2.0], [1.0, 0.0])


# Lüftungen und Was-wäre-wenn


def room_with_airing(days=14, seed=3):
    scenario = Scenario(source=40.0, base_exchange=0.3, vent_exchange=8.0, vent_minutes=15,
                        hours=(7, 12, 19))
    hourly = np.tile(simulate(scenario).hourly, days)
    return Series("Raum", counted(hourly, seed), 3600.0, anchor=TimeAnchor("start", START))


def test_detects_airing_events_and_their_hours():
    summary = detect_ventilation(room_with_airing())
    assert 38 <= summary.count <= 42
    assert summary.per_week == pytest.approx(21, abs=2)
    assert set(np.flatnonzero(summary.hour_counts)) == {7, 12, 19}
    assert summary.typical_hour in (7, 12, 19)
    assert summary.median("relative_depth") > 0.4
    assert summary.median("recovery_h") == pytest.approx(1 / (0.3 + RN222_LAMBDA), abs=1.5)


def test_no_events_in_steady_room():
    series = Series("ruhig", counted(np.full(24 * 14, 150.0), 5), 3600.0)
    summary = detect_ventilation(series)
    assert summary.count == 0
    assert summary.hour_counts is None


def test_whatif_without_airing_is_steady_state():
    result = simulate(Scenario(source=40.0, base_exchange=0.3, ambient=10.0))
    assert result.mean == pytest.approx(steady_state(40.0, 0.3, 10.0), rel=1e-6)
    assert result.reduction == pytest.approx(0.0, abs=1e-9)


def test_whatif_airing_lowers_mean_and_is_periodic():
    result = simulate(Scenario(source=40.0, base_exchange=0.3, per_day=3, vent_exchange=10.0))
    assert result.concentration[0] == pytest.approx(result.concentration[-1], rel=1e-9)
    assert 0.2 < result.reduction < 0.6
    assert result.minimum < result.mean < result.maximum <= result.without
    assert result.hourly.shape == (24,)


def test_required_airings():
    scenario = Scenario(source=40.0, base_exchange=0.3)
    count = required_per_day(scenario, 100.0)
    assert count is not None and count > 0
    assert simulate(Scenario(**{**scenario.__dict__, "per_day": count})).mean <= 100.0
    assert simulate(Scenario(**{**scenario.__dict__, "per_day": count - 1})).mean > 100.0
    assert required_per_day(scenario, 0.1, limit=5) is None


# Kalibrierung


def test_area_over_length():
    assert area_over_length_mm(0.0, 3.0) == 0.0
    expected = math.pi * 0.25 / (3 + math.pi / 4)
    assert area_over_length_mm(1.0, 3.0) == pytest.approx(expected)


def test_calibration_recovers_diffusion_and_inverts():
    volume, base = 4.5, 0.0004
    slope = slope_for(volume)
    points = []
    for diameter in (0.5, 1.0, 2.0, 3.0):
        x = area_over_length_mm(diameter, 3.0)
        points.append(CalibrationPoint(f"{diameter} mm", x, slope * x + base, 0.00005))
    calibration = fit_calibration(points)
    assert calibration.slope == pytest.approx(slope)
    assert calibration.intercept == pytest.approx(base)
    diffusion, _ = calibration.diffusion(volume)
    assert diffusion == pytest.approx(1.1e-5)
    x, sigma = calibration.invert(slope * area_over_length_mm(1.5, 3.0) + base, 0.00005)
    assert calibration.hole_diameter_mm(x, 3.0) == pytest.approx(1.5, rel=1e-6)
    assert sigma > 0
    line, band = calibration.line([0.0, 1.0])
    assert line[0] == pytest.approx(base) and (band > 0).all()


def test_calibration_needs_points():
    with pytest.raises(RadonlabError):
        fit_calibration([CalibrationPoint("a", 0.1, 0.001, 0.0001)])
    origin = fit_calibration([CalibrationPoint("a", 0.1, 0.001, 0.0001)], through_origin=True)
    assert origin.slope == pytest.approx(0.01) and origin.intercept == 0.0


# Atmen des Gefäßes


def test_pumping_rate_from_pressure_and_temperature():
    hours = 24 * 9  # drei volle Druckperioden
    anchor = TimeAnchor("start", START)
    t = np.arange(hours)
    pressure = 1000 + 5 * np.sin(2 * np.pi * t / 72)
    temperature = 20 + 1.0 * np.sin(2 * np.pi * t / 24)
    p = Series("p", pressure, 3600.0, quantity="pressure", unit="hPa", anchor=anchor,
               stamp_at="interval_start")
    temp = Series("T", temperature, 3600.0, quantity="temperature", unit="°C", anchor=anchor,
                  stamp_at="interval_start")
    only_pressure = pumping_rate(p)
    # Mittel von max(0, -d ln p/dt) für eine Sinusschwingung: 2A/(p·P)
    assert only_pressure.rate == pytest.approx(2 * 5 / (1000 * 72), rel=0.05)
    both = pumping_rate(p, temp)
    assert both.rate_temperature == pytest.approx(2 * 1.0 / (293.15 * 24), rel=0.05)
    assert both.rate > only_pressure.rate
    assert both.share_of(0.0012) == pytest.approx(both.rate / 0.0012)
    window = decay_window(p, 24.0, 48.0)
    assert pumping_rate(p, window=window).hours == pytest.approx(23, abs=1)
