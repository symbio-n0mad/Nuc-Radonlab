"""Geräteschicht mit Simulator: Status, Historie, Einstellungen, Aufzeichnung und CLI."""

import asyncio

import numpy as np
import pandas as pd
import pytest

from radonlab.cli.main import main
from radonlab.core.errors import RadonlabError
from radonlab.device.base import DeviceStatus
from radonlab.device.logger import LiveLogger, read_live_log, record_from
from radonlab.device.service import (
    beep,
    history_anchor,
    read_history,
    read_status,
    set_alarm,
    set_unit,
    write_ftlab,
)
from radonlab.device.simulator import (
    SimClock,
    SimulatedDevice,
    SimulatorBackend,
    demo_devices,
    expected_mean,
)
from radonlab.io.loader import load, load_many

NOW = pd.Timestamp("2025-03-04 10:23:30", tz="UTC")


def backend(count=2):
    clock = SimClock(NOW, speed=0)
    return SimulatorBackend(demo_devices(clock.now(), count), clock)


def run(coroutine):
    return asyncio.run(coroutine)


def test_discover_and_status():
    sim = backend(3)
    devices = run(sim.discover())
    assert [device.serial for device in devices] == ["SN0489", "SN0512", "SN0601"]
    status = run(read_status(sim, devices[0].address))
    assert status.uptime_minutes == 3 * 24 * 60
    assert abs(status.started_at - sim.devices[0].started) < pd.Timedelta(minutes=1)
    assert set(status.raw) >= {"latest_bq_m3", "counts_previous", "uptime_minutes", "serial",
                               "display_unit", "alarm_enabled"}


def test_history_has_end_anchor_and_matches_truth():
    sim = backend()
    address = sim.devices[0].info.address
    series, status = run(read_history(sim, address))
    assert len(series) == 72
    assert series.anchor.kind == "end"
    assert series.end_time == (NOW - pd.Timedelta(minutes=status.uptime_minutes % 60)).floor("min")
    assert np.mean(series.values) == pytest.approx(expected_mean(sim.devices[0]), rel=0.08)
    assert not series.notes


def test_history_anchor_notes_mismatch():
    status = DeviceStatus(NOW, {"uptime_minutes": 600, "latest_bq_m3": 1})
    anchor, note = history_anchor(10, status)
    assert anchor.kind == "end" and note is None
    _, note = history_anchor(50, status)
    assert "Zeitanker prüfen" in note


def test_ftlab_round_trip(tmp_path):
    sim = backend()
    series, _ = run(read_history(sim, sim.devices[1].info.address))
    path = write_ftlab(series, tmp_path / "hist.txt")
    loaded = load(path)
    assert np.allclose(loaded.values, series.values)
    assert loaded.end_time == series.end_time
    assert loaded.metadata.get("serial", "").endswith("0512")


def test_settings_beep_and_unavailable_device():
    sim = backend()
    device = sim.devices[0]
    address = device.info.address
    run(beep(sim, address))
    run(set_unit(sim, address, "pci/l"))
    run(set_alarm(sim, address, True, 200.0, "bq/m3", 10))
    status = run(read_status(sim, address))
    assert device.beeps == 1
    assert status.raw["display_unit"] == "pci/l"
    assert status.raw["alarm_enabled"] and status.raw["alarm_interval_minutes"] == 10
    assert status.raw["alarm_level_bq_m3"] == pytest.approx(200, abs=1)
    device.available = False
    with pytest.raises(RadonlabError):
        run(read_status(sim, address))
    with pytest.raises(RadonlabError):
        run(read_status(sim, "unbekannt"))


def test_record_time_is_end_of_last_slot():
    status = DeviceStatus(NOW, {"uptime_minutes": 4327, "latest_bq_m3": 150,
                                "counts_previous": 14, "counts_current": 5})
    record = record_from(status)
    assert record.time == pd.Timestamp("2025-03-04 10:16", tz="UTC")
    assert record.uptime_min // 10 == 432


def test_logger_writes_each_slot_once_and_resumes(tmp_path):
    sim = backend()
    address = sim.devices[0].info.address
    path = tmp_path / "live.csv"
    logger = LiveLogger(sim, address, path)
    for number in range(30):  # 30 Abfragen im Abstand von 3 min = 9 Intervalle
        if number:
            sim.clock.advance(3)
        run(logger.poll_once())
    assert len(logger.records) == 9
    resumed = LiveLogger(sim, address, path)
    assert run(resumed.poll_once()) is None  # gleiches Intervall: nichts Doppeltes
    sim.clock.advance(10)
    assert run(resumed.poll_once()) is not None
    device, counts = read_live_log(path.read_text(), "live")
    assert device.step_s == 600 and len(device) == 10
    assert np.isnan(device.values).sum() == 0
    assert np.nanmean(counts.values) == pytest.approx(np.nanmean(device.values), rel=0.5)
    assert [series.name for series in load_many(path)] == ["live live", "live Impulse"]


def test_logger_reports_errors_and_gaps(tmp_path):
    sim = backend()
    device = sim.devices[0]
    errors = []
    logger = LiveLogger(sim, device.info.address, tmp_path / "live.csv", on_error=errors.append)
    run(logger.poll_once())
    device.available = False
    sim.clock.advance(30)
    run(logger.poll_once())
    device.available = True
    sim.clock.advance(10)
    run(logger.poll_once())
    assert len(errors) == 1 and logger.errors == 1
    live, _ = read_live_log((tmp_path / "live.csv").read_text(), "live")
    assert len(live) == 5 and np.isnan(live.values).sum() == 3


def test_logger_notes_device_restart(tmp_path):
    clock = SimClock(NOW, speed=0)
    device = SimulatedDevice("SN0001", started=NOW - pd.Timedelta(hours=5))
    sim = SimulatorBackend([device], clock)
    logger = LiveLogger(sim, device.info.address, tmp_path / "live.csv")
    run(logger.poll_once())
    device.started = clock.now() + pd.Timedelta(minutes=5)  # neu gestartet
    clock.advance(30)
    run(logger.poll_once())
    assert "Neustart" in (tmp_path / "live.csv").read_text()


def test_logger_run_stops_after_duration(tmp_path):
    sim = backend(1)
    address = sim.devices[0].info.address

    async def fake_sleep(seconds):
        sim.clock.advance(seconds / 60)

    logger = LiveLogger(sim, address, tmp_path / "live.csv", poll_s=120, sleep=fake_sleep)
    run(logger.run(asyncio.Event(), duration_s=3600))
    assert 5 <= len(logger.records) <= 7


def test_bluetooth_without_module_gives_hint(monkeypatch):
    import builtins

    from radonlab.device.bluetooth import BluetoothBackend

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "radoneye":
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(RadonlabError, match="radonlab\\[device\\]"):
        run(BluetoothBackend().discover(1))


def test_cli_device_commands(tmp_path, capsys):
    assert main(["device", "--simulate", "--devices", "3", "scan"]) == 0
    assert capsys.readouterr().out.count("FR:R20:") == 3
    assert main(["device", "--simulate", "status"]) == 0
    assert "Laufzeit" in capsys.readouterr().out
    assert main(["device", "--simulate", "history", "-o", str(tmp_path)]) == 0
    files = sorted(tmp_path.glob("SN*.txt"))
    assert len(files) == 2 and len(load(files[0])) == 72
    assert main(["device", "--simulate", "alarm", "--level", "200"]) == 0
    assert main(["device", "--simulate", "alarm"]) == 1
    assert main(["device", "--simulate", "--devices", "1", "--speed", "6000", "log", "-o",
                 str(tmp_path / "live"), "--poll", "0.05", "--duration", "30min"]) == 0
    logs = list((tmp_path / "live").glob("live_*.csv"))
    assert len(logs) == 1 and len(load_many(logs[0])[0]) >= 2
