"""Oberfläche: Geräte-Fenster mit dem Simulator."""

import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QSettings  # noqa: E402

from radonlab.device.simulator import SimClock, SimulatorBackend, demo_devices  # noqa: E402
from radonlab.gui.main_window import MainWindow  # noqa: E402
from radonlab.gui.settings import Settings  # noqa: E402

TIMEOUT = 20_000


@pytest.fixture
def window(qtbot, tmp_path):
    settings = Settings(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))
    settings.set("log_dir", str(tmp_path / "live"))
    clock = SimClock(pd.Timestamp("2025-03-04 10:23:30", tz="UTC"), speed=3000)
    backend = SimulatorBackend(demo_devices(clock.now(), 2), clock)
    window = MainWindow(settings, autosave_path=tmp_path / "autosave.rdeproj", ask_user=False,
                        profiles_folder=tmp_path / "profiles",
                        device_backend=lambda simulate: backend)
    qtbot.addWidget(window)
    window.show()
    yield window
    window.device_panel.shutdown()


def test_scan_status_history(qtbot, window):
    panel = window.device_panel
    assert window.devices_dock.windowTitle() == "Geräte"
    panel.scan()
    qtbot.waitUntil(lambda: panel.list.count() == 2, timeout=TIMEOUT)
    assert panel.buttons["dev_status"].isEnabled()
    panel.show_status()
    qtbot.waitUntil(lambda: "Laufzeit" in panel.output.toPlainText(), timeout=TIMEOUT)
    panel.load_history()
    qtbot.waitUntil(lambda: len(window.workspace.entries()) == 1, timeout=TIMEOUT)
    series = window.workspace.entries()[0].series
    assert len(series) >= 72 and series.anchor is not None
    assert series.source.exists() and series.source.suffix == ".txt"


def test_live_recording_updates_workspace(qtbot, window):
    panel = window.device_panel
    panel.scan()
    qtbot.waitUntil(lambda: panel.list.count() == 2, timeout=TIMEOUT)
    panel.toggle_log()
    assert panel.buttons["dev_log"].text() == "Aufzeichnung beenden"
    qtbot.waitUntil(lambda: len(window.workspace.entries()) == 2, timeout=TIMEOUT)
    first = window.workspace.entries()[0]
    qtbot.waitUntil(lambda: len(window.workspace.get(first.key).series) >= 3, timeout=TIMEOUT)
    assert {entry.name.split()[-1] for entry in window.workspace.entries()} == {"live",
                                                                                "Impulse"}
    panel.toggle_log()
    assert not panel.loggers
    assert panel.buttons["dev_log"].text() == "Aufzeichnung starten"
