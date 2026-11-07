import numpy as np
import pytest
from synthetic import weekend_pattern

from radonlab.analysis.decompose import decompose
from radonlab.analysis.fold import FoldSpec, fold
from radonlab.analysis.periods import period_means
from radonlab.analysis.spectrum import amplitude_spectrum
from radonlab.core.errors import RadonlabError
from radonlab.core.units import PCI_L
from radonlab.plotting import mpl
from radonlab.plotting.spec import (
    PanelSpec,
    PlotSpec,
    decomposition_spec,
    heatmap_spec,
    means_spec,
    profile_spec,
    spectrum_spec,
)


@pytest.fixture(scope="module")
def series():
    return weekend_pattern(weeks=10)


def test_profile_with_band_and_unit(series):
    spec = profile_spec([fold(series, FoldSpec("day_of_week"), permutations=49)], unit=PCI_L)
    assert isinstance(spec, PlotSpec)
    line = spec.lines[0]
    assert line.band is not None
    assert line.y[0] == pytest.approx(100 / 37, abs=0.05)
    assert "p = " in spec.note


def test_many_groups_become_panels(series):
    result = fold(series, FoldSpec("hour_of_day", group="week"), permutations=0)
    spec = profile_spec([result])
    assert isinstance(spec, PanelSpec) and len(spec.panels) == 10


def test_twelve_hour_clock(series):
    result = fold(series, FoldSpec("hour_of_day"), permutations=0)
    with pytest.raises(RadonlabError):
        profile_spec([result], clock=12)
    spec = profile_spec([result], polar=True, clock=12)
    assert len(spec.lines) == 2 and spec.lines[1].dashed
    assert spec.polar_period == 12 and spec.y_from_zero


def test_mixed_positions_are_refused(series):
    with pytest.raises(RadonlabError):
        profile_spec([fold(series, FoldSpec("day_of_week"), permutations=0),
                      fold(series, FoldSpec("hour_of_day"), permutations=0)])


def test_means_fade_low_coverage():
    # 9 Wochen ab 6. Januar: Januar 84 %, Februar voll, März nur 10 von 31 Tagen.
    spec = means_spec([period_means(weekend_pattern(weeks=9), "month")])
    assert spec.bars[0].faded.tolist() == [False, False, True]


def test_heatmap_shape(series):
    spec = heatmap_spec(series)
    assert spec.values.shape == (70, 24)
    assert spec.days.size == 71


@pytest.mark.parametrize("kind", ["profile", "polar", "panels", "means", "heatmap", "spectrum",
                                  "decompose"])
def test_every_kind_renders(series, tmp_path, kind):
    builders = {
        "profile": lambda: profile_spec([fold(series, FoldSpec("hour_of_day"), permutations=0)],
                                        thresholds=(100.0,)),
        "polar": lambda: profile_spec([fold(series, FoldSpec("day_of_week"), permutations=0)],
                                      polar=True, thresholds=(100.0,)),
        "panels": lambda: profile_spec(
            [fold(series, FoldSpec("hour_of_day", group="week"), permutations=0)]),
        "means": lambda: means_spec([period_means(series, "week")]),
        "heatmap": lambda: heatmap_spec(series),
        "spectrum": lambda: spectrum_spec([amplitude_spectrum(series)]),
        "decompose": lambda: decomposition_spec(decompose(series, 24)),
    }
    path = tmp_path / f"{kind}.png"
    mpl.save(builders[kind](), path, dpi=50)
    assert path.stat().st_size > 1000
    assert np.isfinite(mpl.figure_size(builders[kind]())).all()


def test_means_lines_keep_low_coverage_points_in_gray():
    from radonlab.plotting.spec import LOW_COVERAGE_COLOR

    short = weekend_pattern(weeks=9)
    spec = means_spec([period_means(short, "month"), period_means(short, "month")])
    gray = [line for line in spec.lines if line.color == LOW_COVERAGE_COLOR]
    assert len(gray) == 2 and np.isfinite(gray[0].y).sum() == 1
    assert np.isfinite(spec.lines[0].y).all()
