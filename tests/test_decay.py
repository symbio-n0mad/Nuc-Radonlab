import math

import numpy as np
import pytest

from radonlab.analysis.saturation import RD200_LIMIT_BQ_M3, mark_saturation
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Series
from radonlab.io.loader import load
from radonlab.physics.constants import PB212_LAMBDA, RN222_LAMBDA
from radonlab.physics.decay import DecayOptions, fit_decay
from radonlab.physics.leak import hole_radius_m, leak_from_decay

SENSITIVITY = 0.35


def counted(values, seed):
    """Messwerte mit Zählstatistik wie beim RD200 (0,35 Impulse/min je pCi/L, 1 h)."""
    scale = SENSITIVITY * 60 / 37  # Impulse je Stunde und Bq/m³
    counts = np.random.default_rng(seed).poisson(np.maximum(values, 0) * scale)
    return counts / scale


def synthetic(half_life=60.0, start=20000.0, offset=30.0, hours=900, seed=3,
              thoron=0.0, saturate=True):
    t = np.arange(1, hours + 1, dtype=float)
    rate = math.log(2) / half_life
    truth = start * np.exp(-rate * t) + offset + thoron * np.exp(-PB212_LAMBDA * t)
    values = counted(truth, seed)
    if saturate:
        values = np.minimum(values, RD200_LIMIT_BQ_M3)
    series = Series("synth", values, 3600.0, metadata={"model": "RD200"})
    return mark_saturation(series)[0]


def test_recovers_half_life_and_offset():
    series = synthetic()
    result = fit_decay(series)
    assert result.half_life_h == pytest.approx(60.0, abs=3 * result.half_life_total_sigma)
    assert result.half_life_h == pytest.approx(60.0, rel=0.02)
    assert result.offset == pytest.approx(30.0, abs=4 * result.offset_sigma + 1)
    assert 0.7 < result.chi2_red < 1.4


def test_window_starts_after_saturation_and_ends_in_background():
    series = synthetic()
    saturated_until = series.elapsed_h[series.flags != 0].max()
    result = fit_decay(series)
    assert result.start_h == pytest.approx(saturated_until + 6, abs=1)
    assert result.end_h < series.elapsed_h[-1]
    assert not np.any(result.used & (series.flags != 0))


def test_manual_window_is_respected():
    result = fit_decay(synthetic(), DecayOptions(start_h=200, end_h=400))
    assert (result.start_h, result.end_h) == (200, 400)
    assert result.n_points == 201
    assert not (result.auto_start or result.auto_end)


def test_offset_modes():
    series = synthetic()
    assert fit_decay(series, DecayOptions(offset=30.0)).offset == 30.0
    assert fit_decay(series, DecayOptions(offset="zero")).offset == 0.0


def test_thoron_component_is_detected_when_visible():
    series = synthetic(start=2000.0, thoron=1500.0, saturate=False, hours=500)
    result = fit_decay(series, DecayOptions(start_h=1))
    thoron = next(check for check in result.checks if check.name == "thoron")
    assert thoron.verdict == "warning"
    fitted = fit_decay(series, DecayOptions(start_h=1, thoron="unknown"))
    assert fitted.thoron_amplitude * math.exp(PB212_LAMBDA * 1) == pytest.approx(1500, rel=0.2)
    assert fitted.half_life_h == pytest.approx(60, rel=0.03)


def test_thoron_is_untestable_late():
    result = fit_decay(synthetic())
    thoron = next(check for check in result.checks if check.name == "thoron")
    assert thoron.verdict == "untestable"


def test_longer_than_radon_is_flagged():
    series = synthetic(half_life=150.0, start=3000.0, saturate=False, hours=1500)
    result = fit_decay(series)
    assert any(check.name == "half_life" for check in result.checks)


def test_unstable_window_is_named_not_given_as_a_number(data_dir):
    from radonlab.cli.physics import describe_decay
    from radonlab.plotting.spec import decay_spec

    # Ein Jahr Büro ist kein Abklingversuch: später begonnen, fällt die Kurve kaum noch ab.
    series = mark_saturation(load(data_dir / "messwerte_buero.txt"))[0]
    result = fit_decay(series)
    assert result.window_unstable
    assert any(check.name == "window" for check in result.checks)
    text = describe_decay(result, None, "bq/m3", "de")[0]
    assert "Fenster instabil" in text and "(Fenster)" not in text
    title = decay_spec(series, result).title
    assert "Fenster instabil" in title
    assert f"{result.half_life_window_sigma:.1f}" not in title


def test_stable_window():
    result = fit_decay(synthetic())
    assert not result.window_unstable
    assert not any(check.name == "window" for check in result.checks)


def test_too_few_points():
    with pytest.raises(RadonlabError):
        fit_decay(synthetic(), DecayOptions(start_h=100, end_h=103))


def test_real_vessel(data_dir):
    series = mark_saturation(load(data_dir / "HWZ-hermetisch-Fass.txt"))[0]
    result = fit_decay(series)
    assert result.half_life_h == pytest.approx(78.9, abs=0.5)
    assert result.start_h == pytest.approx(181, abs=1)
    assert result.chi2_red == pytest.approx(1.07, abs=0.05)


def test_leak_numbers_by_hand():
    result = fit_decay(synthetic())
    leak = leak_from_decay(result, volume_l=5.0, wall_mm=3.0, ambient=100.0)
    expected = result.lambda_eff - RN222_LAMBDA
    assert leak.detected
    assert leak.lambda_leak == pytest.approx(expected)
    assert leak.flow_l_per_h == pytest.approx(expected * 5.0)
    assert leak.area_over_length_mm == pytest.approx(expected / 3600 * 0.005 / 1.1e-5 * 1000)
    assert leak.offset_from_leak + leak.offset_rest == pytest.approx(result.offset)
    assert leak.leak_share == pytest.approx(expected / result.lambda_eff)


def test_tight_vessel_gives_upper_limit():
    result = fit_decay(synthetic(half_life=math.log(2) / RN222_LAMBDA, hours=1500))
    leak = leak_from_decay(result, volume_l=5.0)
    assert not leak.detected
    assert leak.upper_limit > 0


def test_hole_radius_satisfies_its_equation():
    k, wall = 1.4e-4, 3e-3
    radius = hole_radius_m(k, wall)
    assert math.pi * radius ** 2 / (wall + math.pi * radius / 2) == pytest.approx(k)
