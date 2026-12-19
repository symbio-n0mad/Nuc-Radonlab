"""Regressionstests zur Prüfung der Raum-Physik (Glättung, Formel 10, Gebäudemittel, Lüften,
Was-wäre-wenn) und der zugehörigen Oberfläche."""

import math

import numpy as np
import pandas as pd
import pytest

from radonlab.cli.room import describe_whatif, whatif_scenarios
from radonlab.core.series import Series, TimeAnchor
from radonlab.physics.constants import RN222_LAMBDA
from radonlab.physics.room import (
    air_exchange_series,
    building_mean,
    smooth,
    source_two_point,
)
from radonlab.physics.whatif import Scenario, _exchange_profile, simulate

START = pd.Timestamp("2026-03-01 00:00", tz="UTC")
TIMEOUT = 30_000


# Glättung


def test_smoothing_is_centred_for_even_widths():
    values = np.full(41, 100.0)
    values[20] = 101.0
    for width in (4.0, 5.0, 6.0, 7.0):
        bump = smooth(Series("puls", values, 3600.0), width) - 100.0
        centre = np.nansum(np.arange(41) * bump) / np.nansum(bump)
        assert centre == pytest.approx(20.0, abs=1e-9)
    ramp = 100 + 10 * np.arange(48.0)
    smoothed = smooth(Series("rampe", ramp, 3600.0), 6.0)
    assert smoothed[24] == pytest.approx(ramp[24])


def test_smoothing_short_series_does_not_crash():
    series = Series("kurz", np.linspace(100, 130, 5), 3600.0)
    assert smooth(series, 24.0).size == 5
    assert len(air_exchange_series(series, 20.0, 0.0, 6.0)) == 5


# Formel 10


def test_two_point_formula_does_not_overflow():
    exchange, hours, ambient = 10.0, 72.0, 10.0
    rate = exchange + RN222_LAMBDA
    source = 50.0
    c1 = (source + exchange * ambient) / rate  # längst eingeschwungen
    assert source_two_point(40.0, c1, hours, exchange, ambient) == pytest.approx(source)
    assert math.isfinite(source_two_point(50.0, 120.0, 30 * 24, 1.0))


# Gebäudemittel


def test_building_mean_keeps_time_axis_over_shared_gap():
    values = np.arange(48, dtype=float) + 100  # Wert verrät die Stunde
    values[10:20] = np.nan
    rooms = [Series(name, values.copy(), 3600.0, anchor=TimeAnchor("start", START),
                    stamp_at="interval_start") for name in ("A", "B")]
    mean = building_mean(rooms, [40.0, 60.0])
    assert len(mean) == 48
    assert mean.end_time == rooms[0].end_time
    assert np.isnan(mean.values[10:20]).all()
    hour = list(mean.values).index(120.0)
    assert mean.times[hour] == START + pd.Timedelta(hours=20)


# Was wäre, wenn


def test_overnight_airing_window():
    scenario = Scenario(source=40.0, base_exchange=0.3, per_day=3, first_hour=22, last_hour=6)
    assert scenario.vent_times() == pytest.approx([2.0, 6.0, 22.0])


def test_overlapping_airings_count_once():
    base = {"source": 40.0, "base_exchange": 0.3, "vent_exchange": 10.0, "vent_minutes": 60}
    once = simulate(Scenario(**base, hours=(12.0,)))
    twice = simulate(Scenario(**base, hours=(12.0, 12.0)))
    assert twice.mean == pytest.approx(once.mean)
    crowded = _exchange_profile(Scenario(**base, per_day=48))
    assert crowded.max() == pytest.approx(10.3)


def test_whatif_labels_name_the_permanent_extra_exchange():
    base = Scenario(source=40.0, base_exchange=0.3, extra_exchange=1.0)
    results = whatif_scenarios(base, [0], "de")
    assert "dauerhaft 1 1/h" in results[0][0]
    lines = describe_whatif(results, "Bq/m³", "de")
    assert lines[0].startswith("Ohne Lüften (Fenster zu")
    plain = describe_whatif(whatif_scenarios(Scenario(source=40.0, base_exchange=0.3), [0], "de"),
                            "Bq/m³", "de")
    assert plain[0] == "Ohne Lüften: 130 Bq/m³" and plain[1].startswith("0× lüften")


# Oberfläche


@pytest.fixture
def gui_window(tmp_path, data_dir):
    pytest.importorskip("PySide6")
    qtbot = pytest.importorskip("pytestqt")  # noqa: F841
    from PySide6.QtCore import QSettings

    from radonlab.gui.main_window import MainWindow
    from radonlab.gui.settings import Settings

    settings = Settings(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))
    window = MainWindow(settings, autosave_path=tmp_path / "autosave.rdeproj", ask_user=False,
                        profiles_folder=tmp_path / "profiles")
    window.resize(1400, 850)
    window.show()
    window.load_paths([data_dir / "messwerte_buero.txt", data_dir / "HWZ-hermetisch-Fass.txt"])
    yield window
    window.close()


def _tab(window, cls):
    return next(tab for tab in window.analysis_tabs if isinstance(tab, cls))


def _fit_office_buildup(qtbot, window):
    from radonlab.gui.room_tabs import BuildupTab

    window.workspace.set_current(window.workspace.entries()[0].key)
    tab = _tab(window, BuildupTab)
    tab.kind.setCurrentIndex(tab.kind.findData("room"))
    tab.volume.setText("40")
    tab.ambient.setText("10")
    tab.start.setText("1350")
    tab.end.setText("1380")
    window.tabs.setCurrentWidget(tab)
    qtbot.waitUntil(lambda: "Luftwechsel k" in tab.summary.text(), timeout=TIMEOUT)
    return tab


def test_ventilation_value_is_not_reused_across_views(qtbot, gui_window):
    from radonlab.gui.room_tabs import VentilationTab

    window = gui_window
    buildup = _fit_office_buildup(qtbot, window)
    source = buildup.last[0]
    vent = _tab(window, VentilationTab)
    vent.mode.setCurrentIndex(vent.mode.findData("exchange"))
    window.tabs.setCurrentWidget(vent)
    qtbot.waitUntil(lambda: "Formel 3" in vent.summary.text(), timeout=TIMEOUT)
    assert float(vent.value.text()) == pytest.approx(source.source_per_volume, rel=1e-3)
    assert float(vent.ambient.text()) == pytest.approx(10.0)
    assert vent.last_derived.metadata["ambient"] == pytest.approx(10.0)

    vent.mode.setCurrentIndex(vent.mode.findData("source"))
    assert vent.value.text() == ""
    window.tabs.setCurrentWidget(buildup)
    window.tabs.setCurrentWidget(vent)
    qtbot.waitUntil(lambda: vent.last_derived is not None
                    and vent.last_derived.quantity == "source_rate", timeout=TIMEOUT)
    assert vent.last_derived.metadata["exchange"] == pytest.approx(source.exchange, rel=1e-3)
    median = np.nanmedian(vent.last_derived.values)
    assert 0 < median < 100  # mit k = 16,5 1/h kämen über 2000 Bq/(m³·h) heraus


def test_whatif_dialog_takes_ambient_from_buildup(qtbot, gui_window):
    from radonlab.gui.tools import WhatIfDialog

    window = gui_window
    buildup = _fit_office_buildup(qtbot, window)
    dialog = WhatIfDialog("Bq/m³", "de", window.theme, lambda: buildup.last, window)
    qtbot.addWidget(dialog)
    assert float(dialog.ambient.text()) == pytest.approx(10.0)
    source = buildup.last[0]
    expected = (source.source_per_volume + source.exchange * 10.0) / (source.exchange
                                                                       + RN222_LAMBDA)
    first_line = dialog.result.text().splitlines()[0]
    assert first_line == f"Ohne Lüften: {expected:.0f} Bq/m³"


def test_calibration_dialog_follows_removed_series(qtbot, gui_window):
    from radonlab.gui.tools import CalibrationDialog

    window = gui_window
    dialog = CalibrationDialog(window.workspace, "de", window.theme, window)
    qtbot.addWidget(dialog)
    barrel = window.workspace.entries()[1]
    combo = dialog.table.cellWidget(0, 1)
    combo.setCurrentIndex(combo.findData(barrel.key))
    dialog.predict.setCurrentIndex(dialog.predict.findData(barrel.key))
    window.workspace.remove(barrel.key)
    assert combo.findData(barrel.key) == -1
    assert dialog.predict.findData(barrel.key) == -1
    assert combo.currentData() is None and dialog.predict.currentData() is None
    dialog.fill_from_series()  # früher KeyError
    dialog.add_row()
    assert dialog.table.cellWidget(dialog.table.rowCount() - 1, 1).findData(barrel.key) == -1
