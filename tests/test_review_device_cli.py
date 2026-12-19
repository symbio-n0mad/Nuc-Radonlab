"""Regressionstests zur Prüfung von Geräteschicht und Kommandozeile (Dezember 2026)."""

import asyncio
import struct

import numpy as np
import pandas as pd
import pytest

from radonlab.cli.main import main
from radonlab.device import bluetooth
from radonlab.device.base import DeviceStatus
from radonlab.device.logger import LiveLogger, read_live_log
from radonlab.device.service import format_status, hour_change_note, read_history
from radonlab.device.simulator import SimClock, SimulatedDevice, SimulatorBackend
from radonlab.shortcut import _quote_exec

T0 = pd.Timestamp("2026-12-19 10:00", tz="UTC")


def run(coroutine):
    return asyncio.run(coroutine)


def single(started, clock_start=T0, **options):
    clock = SimClock(clock_start, speed=0)
    device = SimulatedDevice("SN0489", started=started, level=150, amplitude=0, **options)
    return SimulatorBackend([device], clock), device


# Logger: keine Zeile vor dem ersten abgeschlossenen Intervall

def test_logger_writes_no_row_before_first_interval(tmp_path):
    sim, device = single(T0)
    path = tmp_path / "live.csv"
    logger = LiveLogger(sim, device.info.address, path)
    sim.clock.advance(3)
    assert run(logger.poll_once()) is None  # Laufzeit 3 min: noch kein Intervall fertig
    for _ in range(3):
        sim.clock.advance(10)
        assert run(logger.poll_once()) is not None
    live, counts = read_live_log(path.read_text(), "live")
    assert len(live) == 3 and live.values.min() > 0 and counts.values.min() > 0
    assert live.times[0] == T0 + pd.Timedelta(minutes=10)


def test_logger_skips_first_minutes_after_restart(tmp_path):
    sim, device = single(T0 - pd.Timedelta(hours=2))
    path = tmp_path / "live.csv"
    logger = LiveLogger(sim, device.info.address, path)
    run(logger.poll_once())
    sim.clock.advance(10)
    run(logger.poll_once())
    device.started = T0 + pd.Timedelta(minutes=15)  # Neustart um 10:15
    for minutes in (5, 10, 10, 10):  # 10:15, 10:25, 10:35, 10:45
        sim.clock.advance(minutes)
        run(logger.poll_once())
    text = path.read_text()
    assert "Neustart" in text
    rows = [line for line in text.splitlines() if line[:1].isdigit()]
    assert len(rows) == 5 and not any(",0,0,0," in row for row in rows)
    live, _ = read_live_log(text, "live")
    # Jede Zeile hat ihr Intervall; die 15 min zwischen 10:10 und 10:25 sind eine Lücke.
    assert np.isfinite(live.values).sum() == 5


# read_live_log: nie zwei Zeilen in einem Intervall

def _log(times_min, values):
    lines = ["# radonlab live", "time_utc,uptime_min,bq_m3,counts_previous,counts_current"]
    for minute, value in zip(times_min, values, strict=True):
        time = (T0 + pd.Timedelta(minutes=minute)).isoformat()
        lines.append(f"{time},{minute},{value},20,0")
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("times", [
    [0, 10, 15, 25, 35, 45],  # Neustart mit 5 min Versatz: früher 15/25 und 35/45 auf einem Platz
    [0, 10, 14, 19, 29],  # noch enger: wird nach hinten geschoben
])
def test_live_log_keeps_every_row(times):
    values = list(range(100, 100 + len(times)))
    live, _ = read_live_log(_log(times, values), "live")
    assert list(live.values[np.isfinite(live.values)]) == values
    offsets = (live.times[np.isfinite(live.values)] - T0) / pd.Timedelta(minutes=1)
    assert np.all(np.diff(offsets) >= 10)


def test_live_log_without_restart_unchanged():
    live, _ = read_live_log(_log([0, 10, 20, 50], [1, 2, 3, 4]), "live")
    assert len(live) == 6 and np.isnan(live.values).sum() == 2


# Kommandozeile: device history -o

@pytest.mark.parametrize("target", ["messungen/", "messungen"])
def test_history_output_folder_one_device(tmp_path, target):
    output = str(tmp_path / target)
    assert main(["device", "--simulate", "--devices", "1", "history", "-o", output]) == 0
    folder = tmp_path / "messungen"
    assert folder.is_dir() and len(list(folder.glob("SN0489_*.txt"))) == 1


def test_history_output_file_and_several_devices(tmp_path, capsys):
    target = tmp_path / "buero.txt"
    assert main(["device", "--simulate", "--devices", "1", "history", "-o", str(target)]) == 0
    assert target.is_file() and target.read_text().startswith("FTLAB RADON DATA FILE")
    other = tmp_path / "zwei.txt"
    assert main(["device", "--simulate", "history", "-o", str(other)]) == 1
    assert "Ordner" in capsys.readouterr().err and not other.exists()


# history_v1: alte Nachrichten und eine Pause

class TimedFake:
    """BleakClient-Ersatz, der die Historie mit Pausen schickt (Zeiten verkleinert)."""

    def __init__(self, values, stale=(), pause_after=None, pause_s=0.0, rate=0.005):
        self.values, self.stale = values, list(stale)
        self.pause_after, self.pause_s, self.rate = pause_after, pause_s, rate
        self.handlers = {}

    async def start_notify(self, uuid, handler):
        self.handlers[uuid] = handler

    async def stop_notify(self, uuid):
        self.handlers.pop(uuid, None)

    def blocks(self):
        padded = self.values + [0] * (-len(self.values) % 10)
        return [struct.pack("<10H", *padded[i:i + 10]) for i in range(0, len(padded), 10)]

    async def write_gatt_char(self, uuid, command):
        if command[0] == bluetooth.V1_HISTORY_SIZE:
            n = len(self.values)
            self.handlers[bluetooth.V1_STATUS](None, bytearray([0xE8, 2, n & 255, n >> 8]))
        elif command[0] == bluetooth.V1_HISTORY_DATA:
            self.task = asyncio.ensure_future(self._send())

    async def _send(self):
        for message in self.stale:
            await asyncio.sleep(self.rate)
            self.handlers[bluetooth.V1_HISTORY](None, bytearray(message))
        for index, message in enumerate(self.blocks()):
            await asyncio.sleep(self.rate)
            if bluetooth.V1_HISTORY not in self.handlers:
                return
            self.handlers[bluetooth.V1_HISTORY](None, bytearray(message))
            if index == self.pause_after:
                await asyncio.sleep(self.pause_s)


RAW = list(range(100, 145))  # 45 Werte, 5 Nachrichten
OLD = [struct.pack("<10H", *[9000] * 10)] * 3  # Rest eines abgebrochenen Downloads


@pytest.mark.parametrize("stale", [None, 3])
def test_history_v1_pause_after_stale_messages(stale):
    """3 alte Nachrichten, dann 2 neue und eine Pause länger als idle_s: früher kamen alte Werte."""
    fake = TimedFake(RAW, stale=OLD, pause_after=1, pause_s=0.3)
    history = run(bluetooth.history_v1(fake, timeout=5, idle_s=0.1, stale=stale))
    assert history["values_bq_m3"] == [value * 37 // 100 for value in RAW]


def test_history_v1_known_clean_device_ends_after_idle():
    fake = TimedFake(RAW)

    async def timed():
        loop = asyncio.get_running_loop()
        begin = loop.time()
        history = await bluetooth.history_v1(fake, timeout=5, idle_s=0.1, stale=0,
                                             settle_s=3.0)
        return history, loop.time() - begin

    history, seconds = run(timed())
    assert history["values_bq_m3"] == [value * 37 // 100 for value in RAW]
    assert seconds < 1.5  # nicht die 3 s für unbekannte alte Nachrichten


def test_history_v1_reports_unsent_messages_on_timeout():
    fake = TimedFake(RAW, pause_after=1, pause_s=5)
    unsent = []
    with pytest.raises(TimeoutError):
        run(bluetooth.history_v1(fake, timeout=0.3, idle_s=0.05, stale=0,
                                 on_abort=unsent.append))
    assert unsent == [3]  # 2 von 5 Nachrichten kamen an
    unknown = []
    with pytest.raises(TimeoutError):
        run(bluetooth.history_v1(TimedFake(RAW, pause_after=1, pause_s=5), timeout=0.3,
                                 idle_s=0.05, on_abort=unknown.append))
    assert unknown == [None]


# Status: Bq/m³ wie die Historie

def test_status_bq_like_history():
    raw = np.arange(10000)
    assert [bluetooth.bq_like_history(r / 100) for r in raw] == list(raw * 37 // 100)
    assert bluetooth.bq_like_history(4.07) == 150  # radoneye: round(150,59) = 151


def test_status_v1_values_match_history():
    from tests.test_device import FakeRD200

    status = run(bluetooth.status_v1(FakeRD200(), {}))
    for name in ("latest", "day_avg", "month_avg", "peak"):
        assert status[f"{name}_bq_m3"] == round(status[f"{name}_pci_l"] * 100) * 37 // 100


# Status-Text: kein „0 Bq/m³“ für fehlende Mittel

def test_format_status_shows_missing_means_as_dash():
    raw = {"uptime_minutes": 770, "latest_bq_m3": 71, "day_avg_bq_m3": 0.0,
           "month_avg_bq_m3": 0.0, "peak_bq_m3": 118}
    line = format_status(DeviceStatus(T0, raw))[2]
    assert line == "Mittel 24 h: –, 30 Tage: –, Spitze: 118 Bq/m³"
    raw.update(uptime_minutes=3 * 1440, day_avg_bq_m3=140.0)
    assert format_status(DeviceStatus(T0, raw))[2] == \
        "Mittel 24 h: 140 Bq/m³, 30 Tage: –, Spitze: 118 Bq/m³"
    raw.update(uptime_minutes=40 * 1440, month_avg_bq_m3=0.0)
    assert "30 Tage: 0 Bq/m³" in format_status(DeviceStatus(T0, raw))[2]


# Historie: Stundenwechsel während des Ladens

@pytest.mark.parametrize(("uptime_end", "noted"), [(57, True), (30, False)])
def test_read_history_notes_hour_change(uptime_end, noted):
    started = T0 - pd.Timedelta(hours=5, minutes=uptime_end)
    sim, device = single(started)
    original = sim.client

    def slow_client(address):
        client = original(address)
        read = client.history

        async def history():
            sim.clock.advance(6)  # Download dauert 6 min
            return await read()

        client.history = history
        return client

    sim.client = slow_client
    series, status = run(read_history(sim, device.info.address))
    assert status.uptime_minutes == 5 * 60 + uptime_end
    # Der Simulator hängt den neuen Stundenwert während des Ladens an, wie es das Gerät könnte.
    assert len(series) == (6 if noted else 5)
    assert any("volle Stunde" in note for note in series.notes) == noted


def test_hour_change_note():
    before = DeviceStatus(T0, {"uptime_minutes": 119})
    assert hour_change_note(before, DeviceStatus(T0, {"uptime_minutes": 125})) is not None
    assert hour_change_note(before, DeviceStatus(T0, {"uptime_minutes": 61})) is None
    assert hour_change_note(before, DeviceStatus(T0, {"uptime_minutes": 3})) is not None


# Simulator: Zeitstempel auch im Zeitraffer

def test_simulator_history_cache_matches_and_follows_changes():
    sim, device = single(T0 - pd.Timedelta(days=2))
    first = device.history_values(T0)
    fresh = SimulatedDevice("SN0489", started=device.started, level=150, amplitude=0)
    assert first == fresh.history_values(T0) and len(first) == 48
    assert device.history_values(T0 - pd.Timedelta(hours=10)) == first[:38]
    device.level = 300
    assert np.mean(device.history_values(T0)) > 1.5 * np.mean(first)


def test_simulator_log_times_at_high_speed(tmp_path):
    started = pd.Timestamp.now(tz="UTC").floor("min") - pd.Timedelta(days=30)
    clock = SimClock(speed=600)
    device = SimulatedDevice("SN0489", started=started)
    sim = SimulatorBackend([device], clock)
    logger = LiveLogger(sim, device.info.address, tmp_path / "live.csv")
    record = None
    while record is None:
        record = run(logger.poll_once())
    implied = record.time - pd.Timedelta(minutes=record.uptime_min - record.uptime_min % 10)
    assert abs(implied - started) <= pd.Timedelta(minutes=1)


# Startmenü: Prozentzeichen

def test_desktop_exec_escapes_percent():
    assert _quote_exec("/home/u/100%/bin/radonlab-gui") == '"/home/u/100%%/bin/radonlab-gui"'
