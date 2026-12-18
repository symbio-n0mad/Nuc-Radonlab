"""Oberfläche: Geräte-Fenster mit dem Simulator."""

import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QSettings  # noqa: E402

from radonlab.device.simulator import SimClock, SimulatorBackend, demo_devices  # noqa: E402
from radonlab.gui.devices import SettingsDialog  # noqa: E402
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


def test_settings_start_from_device_values(qtbot, window, monkeypatch):
    """Ohne vorherigen Status darf der Dialog den Alarm nicht mit Standardwerten überschreiben."""
    panel = window.device_panel
    panel.scan()
    qtbot.waitUntil(lambda: panel.list.count() == 2, timeout=TIMEOUT)
    address = panel.selected()
    client = panel._backend().client(address)

    async def prepare():
        async with client:
            await client.set_alarm(True, 870, "bq/m3", 360)

    ready = []
    panel.runner.submit(prepare(), ready.append)
    qtbot.waitUntil(lambda: bool(ready), timeout=TIMEOUT)

    def accept(dialog):
        assert dialog.enabled.isChecked() and dialog.interval.currentData() == 360
        dialog.unit.setCurrentIndex(dialog.unit.findData("pci/l"))
        return SettingsDialog.DialogCode.Accepted

    monkeypatch.setattr(SettingsDialog, "exec", accept)
    panel.edit_settings()
    qtbot.waitUntil(lambda: "Einstellungen übertragen" in panel.output.toPlainText(),
                    timeout=TIMEOUT)
    status = panel.statuses[address].raw
    assert status["display_unit"] == "pci/l" and status["alarm_enabled"]
    assert status["alarm_level_bq_m3"] == pytest.approx(870, abs=1)
    assert status["alarm_interval_minutes"] == 360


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


def test_background_status_cache_and_menu(qtbot, window):
    panel = window.device_panel
    assert {panel.act_keep_open, panel.act_background} <= set(window.menu_tools.actions())
    assert panel.act_keep_open.isChecked() and panel.act_background.isChecked()
    panel.scan()
    qtbot.waitUntil(lambda: panel.list.count() == 2, timeout=TIMEOUT)
    # Gleich nach der Suche im Hintergrund gelesen, ohne Ausgabe
    qtbot.waitUntil(lambda: len(panel.statuses) == 2, timeout=TIMEOUT)
    assert panel.background_timer.isActive()
    assert "Laufzeit" not in panel.output.toPlainText()
    panel.show_status()
    assert "Stand " in panel.output.toPlainText()  # sofort, aus dem gemerkten Stand
    # Im Zeitraffer ist er schnell älter als eine Minute: Es wird nachgelesen.
    qtbot.waitUntil(lambda: "Ausgelesen" in panel.output.toPlainText(), timeout=TIMEOUT)

    panel.act_background.setChecked(False)
    assert not panel.background_timer.isActive()
    assert window.settings.get("device_background") == "0"
    panel.act_keep_open.setChecked(False)
    assert not panel.backend.keep_open and window.settings.get("device_keep_open") == "0"
    assert "Verbindung getrennt" in panel.output.toPlainText()
