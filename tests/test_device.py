"""Geräteschicht mit Simulator: Status, Historie, Einstellungen, Aufzeichnung und CLI."""

import asyncio
from types import SimpleNamespace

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
    assert "nur etwa 10 stammen aus der laufenden Messung" in note
    assert "Zeitanker prüfen" in note
    _, note = history_anchor(3, status)
    assert "ließe 10 erwarten" in note
    assert "Löschen der Daten" in note  # Löschen setzt die Laufzeit nicht zurück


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


def test_logger_takes_time_after_slow_read(tmp_path):
    sim = backend(1)
    device = sim.devices[0]
    original = sim.client

    def slow_client(address):
        client = original(address)
        read = client.status

        async def status():
            sim.clock.advance(90)  # langsame Bluetooth-Verbindung
            return await read()

        client.status = status
        return client

    sim.client = slow_client
    logger = LiveLogger(sim, device.info.address, tmp_path / "live.csv")
    record = run(logger.poll_once())
    now = sim.now()
    assert record.time == (now - pd.Timedelta(minutes=record.uptime_min % 10)).floor("min")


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


def test_bluetooth_passes_adapter_and_names_timeout(monkeypatch):
    from types import SimpleNamespace

    from radonlab.device import bluetooth

    seen = {}

    class FakeClient:
        def __init__(self, address, **options):
            seen.update(options)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def status(self):
            return {"uptime_minutes": 60, "latest_bq_m3": 1}

        async def history(self):
            raise TimeoutError

        @property
        def client(self):  # BleakClient ohne Dienst des Protokolls V1
            from types import SimpleNamespace

            return SimpleNamespace(services=SimpleNamespace(get_service=lambda uuid: None))

    monkeypatch.setattr(bluetooth, "_module", lambda: SimpleNamespace(RadonEyeClient=FakeClient))
    with pytest.raises(RadonlabError, match="Zeitüberschreitung"):
        run(read_history(bluetooth.BluetoothBackend("hci1"), "AA"))
    assert seen["adapter"] == "hci1"
    # Ein Jahr Stundenwerte bei gemessenen 0,105 s je Wert muss hineinpassen.
    assert seen["history_read_timeout"] > 8760 * 0.105


def test_v1_history_rounds_like_the_app():
    import struct

    from radonlab.device.bluetooth import parse_history_v1

    # Rohwerte in pCi/L × 100 und die Werte im Export der Handy-App vom 18.12.2026
    raw = [175, 175, 137, 220, 163, 9989]
    data = struct.pack(f"<{len(raw)}H", *raw) + b"\x8f\x02"  # Rest der letzten Nachricht
    history = parse_history_v1(data, len(raw))
    assert history["values_bq_m3"] == [64, 64, 50, 81, 60, 3695]
    assert history["values_pci_l"][0] == 1.75


@pytest.mark.parametrize("stale", [0, 2])
def test_history_v1_keeps_status_notification_and_rounds_like_the_app(stale):
    """Alte Nachrichten eines abgebrochenen Downloads (``stale``) kommen vorn und fallen weg."""
    import struct

    from radonlab.device import bluetooth

    raw = list(range(100, 125))  # 25 Werte: drei Nachrichten, die letzte nur halb gefüllt

    class FakeBleak:
        def __init__(self):
            self.handlers, self.log = {}, []

        async def start_notify(self, uuid, handler):
            self.handlers[uuid] = handler
            self.log.append(("an", uuid))

        async def stop_notify(self, uuid):
            self.handlers.pop(uuid)
            self.log.append(("aus", uuid))

        async def write_gatt_char(self, uuid, command):
            if command[0] == bluetooth.V1_HISTORY_SIZE:
                self.handlers[bluetooth.V1_STATUS](None, bytearray([0xE8, 0x0B, 25, 0]))
            elif command[0] == bluetooth.V1_HISTORY_DATA:
                assert bluetooth.V1_STATUS in self.handlers  # bleibt an: doppelt so schnell
                payload = struct.pack("<30H", *raw, *[999] * 5)
                for _ in range(stale):
                    self.handlers[bluetooth.V1_HISTORY](None, bytearray(struct.pack("<10H",
                                                                                   *[7] * 10)))
                for start in range(0, 60, 20):
                    self.handlers[bluetooth.V1_HISTORY](None, bytearray(payload[start:start + 20]))

    fake = FakeBleak()
    history = run(bluetooth.history_v1(fake, timeout=1, idle_s=0.05))
    assert history["values_bq_m3"] == [value * 37 // 100 for value in raw]
    assert len(history["values_pci_l"]) == 25
    assert ("aus", bluetooth.V1_STATUS) == fake.log[-1]


#: Antworten eines RD200 (SN0489, Firmware V1.2.4) vom 18.12.2026, je Kennung
RD200_STATUS = {code: bytes.fromhex(text) for code, text in {
    0x50: "5010295c7f4000000000000000000b001a000000",
    0x51: "510e0200ff0200008a790800b5b582401a000000",
    0xA4: "a40e3230323030323034534e303438391a000000",
    0xA6: "a603524532cdcc4c3f6666863fb582401a000000",
    0xA8: "a8060552443230303034534e303438391a000000",
    0xAC: "ac070101c3f5bc410634534e303438391a000000",
    0xAF: "af0756312e322e340a00000000000b001a000000",
    0xE8: "e80bbd0e33cdcc4c3f6666863fb582401a000000",
}.items()}


class FakeRD200:
    """BleakClient-Ersatz: beantwortet jeden Befehl mit den Nachrichten wie das Gerät."""

    replies = {0x10: (0xA4, 0xA8, 0xAC, 0x50, 0x51, 0xE8), 0xAF: (0xAF,), 0xA6: (0xA6,)}

    def __init__(self):
        from radonlab.device import bluetooth

        self.handlers, self.writes, self.notify_on = {}, [], 0
        self.services = SimpleNamespace(
            get_service=lambda uuid: object() if uuid == bluetooth.V1_SERVICE else None)

    async def start_notify(self, uuid, handler):
        self.handlers[uuid] = handler
        self.notify_on += 1

    async def stop_notify(self, uuid):
        self.handlers.pop(uuid)

    async def write_gatt_char(self, uuid, command):
        from radonlab.device import bluetooth

        self.writes.append(command[0])
        for code in self.replies.get(command[0], ()):
            self.handlers[bluetooth.V1_STATUS](None, bytearray(RD200_STATUS[code]))


def test_status_v1_asks_static_parts_once():
    from radonlab.device import bluetooth

    fake, static = FakeRD200(), {}
    first = run(bluetooth.status_v1(fake, static))
    assert fake.writes == [0x10, 0xAF, 0xA6]
    assert first["serial"] == "RE22002040489" and first["firmware_version"] == "V1.2.4"
    # 3,99 pCi/L: wie die Historie ⌊0,37 · 399⌋ = 147 (radoneye rundet 147,63 auf 148)
    assert first["latest_bq_m3"] == 147 and first["uptime_minutes"] == 767
    assert first["display_unit"] == "bq/m3" and first["alarm_enabled"]
    assert first["alarm_interval_minutes"] == 60
    fake.writes.clear()
    second = run(bluetooth.status_v1(fake, static))
    assert fake.writes == [0x10]  # Firmware und Baureihe sind gemerkt
    assert second == first


def test_bluetooth_keeps_connection_open(monkeypatch):
    from radonlab.device import bluetooth

    connects, closes = [], []

    class FakeClient:
        def __init__(self, address, **options):
            self.client, self.is_connected = FakeRD200(), False

        async def __aenter__(self):
            connects.append(1)
            self.is_connected = True
            return self

        async def __aexit__(self, *args):
            closes.append(1)
            self.is_connected = False

        async def beep(self):
            self.client.writes.append(0xA1)

    async def no_bluez(address, adapter):
        return None

    monkeypatch.setattr(bluetooth, "_module", lambda: SimpleNamespace(RadonEyeClient=FakeClient))
    monkeypatch.setattr(bluetooth, "_connected_device", no_bluez)
    backend = bluetooth.BluetoothBackend(keep_open=True)
    for _ in range(3):
        assert run(read_status(backend, "AA")).serial == "RE22002040489"
    run(beep(backend, "AA"))
    assert len(connects) == 1 and not closes and backend.is_open("AA")
    link = backend._links["AA"]
    assert link.bleak.notify_on == 1  # Benachrichtigung bleibt an
    assert link.bleak.writes == [0x10, 0xAF, 0xA6, 0x10, 0x10, 0xA1]

    link.client.is_connected = False  # vom Gerät getrennt
    run(read_status(backend, "AA"))
    assert len(connects) == 2
    run(backend.close())
    assert len(closes) == 1 and not backend.is_open("AA")

    backend.keep_open = False
    run(read_status(backend, "AA"))
    assert len(connects) == 3 and len(closes) == 2 and not backend.is_open("AA")


def test_takes_over_connection_left_by_a_crash(monkeypatch):
    """BlueZ hält die Verbindung eines abgestürzten radonlab; das Gerät wirbt dann nicht mehr."""
    pytest.importorskip("bleak")
    from bleak.backends.bluezdbus import manager

    from radonlab.device import bluetooth

    device = {"Address": "F4:4D:33:33:75:B9", "Name": "FR:R20:SN0489", "Connected": True}
    fake = SimpleNamespace(_properties={
        "/org/bluez/hci0": {"org.bluez.Adapter1": {}},
        "/org/bluez/hci0/dev_F4_4D_33_33_75_B9": {"org.bluez.Device1": device},
    })

    async def get_manager():
        return fake

    monkeypatch.setattr(manager, "get_global_bluez_manager", get_manager)
    found = run(bluetooth._connected_device("f4:4d:33:33:75:b9", "hci0"))
    assert found.details["path"] == "/org/bluez/hci0/dev_F4_4D_33_33_75_B9"
    assert run(bluetooth._connected_device("F4:4D:33:33:75:B9", "hci1")) is None
    device["Connected"] = False
    assert run(bluetooth._connected_device("F4:4D:33:33:75:B9", None)) is None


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
