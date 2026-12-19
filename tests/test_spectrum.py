import numpy as np
import pytest
from synthetic import hourly

from radonlab.analysis.spectrum import amplitude_spectrum
from radonlab.core.errors import RadonlabError


def test_sine_gives_its_amplitude_and_period():
    hours = np.arange(60 * 24)
    rng = np.random.default_rng(0)
    values = 100 + 10 * np.sin(2 * np.pi * hours / 24) + rng.normal(0, 3, hours.size)
    spectrum = amplitude_spectrum(hourly(values))
    peak = spectrum.peaks[0]
    assert peak.period_h == pytest.approx(24, abs=0.3)
    assert peak.amplitude == pytest.approx(10, abs=0.8)


def test_gaps_are_bridged_and_reported():
    hours = np.arange(30 * 24)
    values = 50 + 5 * np.sin(2 * np.pi * hours / 12)
    values[100:130] = np.nan
    spectrum = amplitude_spectrum(hourly(values))
    assert spectrum.filled_fraction == pytest.approx(30 / hours.size)
    assert spectrum.peaks[0].period_h == pytest.approx(12, abs=0.2)


def test_pure_decay_has_no_peaks(data_dir):
    from radonlab.analysis.saturation import mark_saturation
    from radonlab.io.loader import load

    # Wie in CLI und Oberfläche mit markierter Sättigung; das Plateau ist kein Rauschen.
    series = mark_saturation(load(data_dir / "HWZ-hermetisch-Fass.txt"))[0]
    assert amplitude_spectrum(series).peaks == []


def test_too_short():
    with pytest.raises(RadonlabError):
        amplitude_spectrum(hourly(np.ones(10)))
