"""Oberfläche: Reiter „Anstieg“ und „Lüften“, Luftdruck im Reiter Halbwertszeit, Werkzeuge."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402

from radonlab.core.series import Series, TimeAnchor  # noqa: E402
from radonlab.gui.analysis_tabs import DecayTab  # noqa: E402
from radonlab.gui.main_window import MainWindow  # noqa: E402
from radonlab.gui.room_tabs import BuildupTab, VentilationTab  # noqa: E402
from radonlab.gui.tools import BuildingDialog, CalibrationDialog, WhatIfDialog  # noqa: E402

TIMEOUT = 30_000


def make_window(settings, tmp_path):
    return MainWindow(settings, autosave_path=tmp_path / "autosave.rdeproj", ask_user=False,
                      profiles_folder=tmp_path / "profiles")


@pytest.fixture
def window(qtbot, settings, data_dir, tmp_path):
    window = make_window(settings, tmp_path)
    qtbot.addWidget(window)
    window.resize(1400, 850)
    window.show()
    window.load_paths([data_dir / "messwerte_buero.txt", data_dir / "HWZ-hermetisch-Fass.txt"])
    return window


@pytest.fixture
def settings(tmp_path):
    from PySide6.QtCore import QSettings

    from radonlab.gui.settings import Settings

    return Settings(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))


def _tab(window, cls):
    return next(tab for tab in window.analysis_tabs if isinstance(tab, cls))


def test_tabs_are_named(window):
    texts = [window.tabs.tabText(index) for index in range(window.tabs.count())]
    assert "Anstieg" in texts and "Lüften" in texts
    assert window.menu_tools.title() == "&Werkzeuge"


def test_buildup_tab_fits_room_and_feeds_ventilation(qtbot, window):
    office = window.workspace.entries()[0]
    window.workspace.set_current(office.key)
    tab = _tab(window, BuildupTab)
    tab.kind.setCurrentIndex(tab.kind.findData("room"))
    tab.volume.setText("40")
    tab.ambient.setText("10")
    tab.start.setText("1350")
    tab.end.setText("1380")
    window.tabs.setCurrentWidget(tab)
    qtbot.waitUntil(lambda: "Luftwechsel k" in tab.summary.text(), timeout=TIMEOUT)
    assert tab.selector is not None
    assert tab.last is not None and tab.last[1] == "room"
    assert "Quelle insgesamt" in tab.summary.text()

    vent = _tab(window, VentilationTab)
    vent.mode.setCurrentIndex(vent.mode.findData("exchange"))
    window.tabs.setCurrentWidget(vent)
    qtbot.waitUntil(lambda: "Luftwechsel (BfS-Formel 3)" in vent.summary.text(), timeout=TIMEOUT)
    assert vent.value.text()  # aus dem Anstieg übernommen
    count = len(window.workspace.entries())
    vent.add_as_series()
    assert len(window.workspace.entries()) == count + 1
    assert window.workspace.entries()[-1].series.quantity == "air_exchange"


def test_ventilation_tab_finds_events_and_fills_diary(qtbot, window):
    window.workspace.set_current(window.workspace.entries()[0].key)
    tab = _tab(window, VentilationTab)
    window.tabs.setCurrentWidget(tab)
    qtbot.waitUntil(lambda: "Lüftungen in" in tab.summary.text(), timeout=TIMEOUT)
    assert tab.last_summary is not None and tab.last_summary.count > 10
    assert tab.diary_button.isEnabled()
    tab.add_to_diary()
    added = len(window.workspace.events)
    assert added == sum(event.time is not None for event in tab.last_summary.events)
    tab.add_to_diary()  # keine Doppelten
    assert len(window.workspace.events) == added


def test_decay_tab_shows_breathing_with_pressure(qtbot, window):
    import pandas as pd

    barrel = window.workspace.entries()[1]
    start = pd.Timestamp("2025-01-10 12:00", tz="UTC")
    window.workspace.set_anchor(barrel.key, TimeAnchor("start", start), "interval_end")
    barrel = window.workspace.get(barrel.key)
    hours = int(barrel.series.duration_h) + 2
    t = np.arange(hours)
    pressure = Series("Druck", 1000 + 5 * np.sin(2 * np.pi * t / 72), 3600.0,
                      quantity="pressure", unit="hPa", anchor=TimeAnchor("start", start),
                      stamp_at="interval_start")
    window.workspace.add_series(pressure)
    window.workspace.set_current(barrel.key)
    tab = _tab(window, DecayTab)
    tab.pressure.setCurrentIndex(tab.pressure.findText("Druck"))
    tab.volume.setText("4.5")
    window.tabs.setCurrentWidget(tab)
    qtbot.waitUntil(lambda: "Atmen durch Druck" in tab.summary.text(), timeout=TIMEOUT)
    assert "Offset" in tab.summary.text()


def test_whatif_dialog_uses_buildup_suggestion(qtbot, window):
    from radonlab.physics.buildup import SourceResult

    suggestion = (SourceResult(0.5, 0.05, 60.0, 5.0, False, None, 0.0), "room")
    dialog = WhatIfDialog("Bq/m³", "de", window.theme, lambda: suggestion, window)
    qtbot.addWidget(dialog)
    assert dialog.source.text() == "60" and dialog.exchange.text() == "0.5"
    dialog.target.setText("80")
    dialog.compute()
    assert "Ohne Lüften" in dialog.result.text() and "am Tag lüften" in dialog.result.text()
    assert dialog.figure.axes
    dialog.c0.setText("50")
    dialog.c1.setText("120")
    dialog.span.setText("3")
    dialog.k10.setText("0.3")
    dialog.compute_source()
    assert "Formel 10" in dialog.source_result.text()


def test_building_dialog_adds_mean(qtbot, window):
    office = window.workspace.entries()[0].series
    copy = Series("Keller", office.values * 2, office.step_s, anchor=office.anchor,
                  stamp_at=office.stamp_at)
    window.workspace.add_series(copy)
    dialog = BuildingDialog(window.workspace, "de", window)
    qtbot.addWidget(dialog)
    rows = {dialog.table.item(row, 0).text(): row for row in range(dialog.table.rowCount())}
    # Das Fass hat keinen Zeitbezug zum Büro: abwählen.
    for name, row in rows.items():
        if name not in ("Keller", office.name):
            dialog.table.item(row, 0).setCheckState(Qt.CheckState.Unchecked)
    dialog.table.item(rows["Keller"], 1).setText("20")
    dialog.table.item(rows[office.name], 1).setText("60")
    dialog.table.item(rows["Keller"], 2).setText("80")
    dialog.table.item(rows[office.name], 2).setText("20")
    message = dialog.run()
    assert "35.00" in message
    mean = window.workspace.entries()[-1].series
    assert np.nanmean(mean.values) == pytest.approx(np.nanmean(office.values) * 1.25, rel=0.01)


def test_calibration_dialog(qtbot, window):
    dialog = CalibrationDialog(window.workspace, "de", window.theme, window)
    qtbot.addWidget(dialog)
    rows = [("0", "0.0004", "0.00008", "0"), ("0.5", "0.0009", "0.0001", "0.5"),
            ("1", "0.0021", "0.0001", "1")]
    for row, (label, lam, sigma, diameter) in enumerate(rows):
        for column, text in ((0, label), (2, lam), (3, sigma), (4, diameter), (5, "3")):
            dialog.table.item(row, column).setText(text)
    dialog.volume.setText("4.5")
    dialog.wall.setText("3")
    dialog.predict.setCurrentIndex(dialog.predict.findText("HWZ-hermetisch-Fass"))
    dialog.compute()
    text = dialog.result.text()
    assert "Steigung" in text and "Diffusionskoeffizient" in text
    assert "gleichwertiges Loch" in text
    dialog.table.item(0, 4).setText("")
    dialog.compute()
    assert "Zeile 1" in dialog.result.text()
