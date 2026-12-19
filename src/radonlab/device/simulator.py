r"""Simulierte RadonEYE-Geräte für Tests, Vorführungen und die Entwicklung ohne Bluetooth.

Ein simuliertes Gerät verhält sich nach außen wie ein RD200 an ``radoneye``:

* **Laufzeit** in Minuten seit dem simulierten Einschalten.
* **Impulse:** Je 10-Minuten-Intervall zählt das Gerät Poisson-verteilt
  :math:`N \sim \text{Poisson}(K \cdot 10\,\text{min} \cdot C/37)` Impulse, mit dem
  Umrechnungsfaktor :math:`K = 0{,}58` Impulsen/min je pCi/L des echten Geräts. Die Werte
  streuen darum etwas weniger als echte, die zusätzlich echte Schwankungen enthalten.
  ``counts_previous`` sind die Impulse des letzten abgeschlossenen Intervalls,
  ``counts_current`` die des laufenden.
* **Aktueller Wert** (``latest_bq_m3``): Mittel der aus den Impulsen der letzten sechs
  Intervalle berechneten Konzentration, also über eine Stunde, in der ersten Stunde seit dem Start.
  So mittelt auch das echte Gerät (geprüft am RD200, Firmware V1.2.4).
* **Historie:** ein Wert je volle Stunde Laufzeit, Mittel der sechs Intervalle dieser Stunde, also
  der aktuelle Wert bei voller Stunde.
* **Sättigung** bei 3696 Bq/m³ wie beim RD200.
* Einheit und Alarm lassen sich setzen und werden im Status zurückgegeben.

Der wahre Verlauf ist ein Raum mit Tagesgang:
:math:`C(t) = C_0\,(1 + a \sin(2\pi(t - 4\,\text{h})/24\,\text{h}))`, auf Wunsch mit täglichem
Stoßlüften. Die Impulse eines Intervalls hängen nur vom Startwert des Zufallsgenerators und der
Nummer des Intervalls ab; ein Gerät liefert also bei jeder Abfrage dieselben Werte.

Zeit
----

:class:`SimClock` liefert die simulierte Zeit. Mit ``speed`` läuft sie schneller als die echte,
etwa 600-fach: Dann vergeht in einer Sekunde ein 10-Minuten-Intervall. Für Tests lässt sie sich
mit :meth:`SimClock.advance` von Hand weiterstellen.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from radonlab.analysis.saturation import RD200_LIMIT_BQ_M3
from radonlab.analysis.stats import COUNTS_CPM_PER_PCI_L
from radonlab.core.errors import RadonlabError
from radonlab.core.units import BQ_M3_PER_PCI_L
from radonlab.device.base import DeviceInfo, RadonUnit

SENSITIVITY = COUNTS_CPM_PER_PCI_L
SLOT_MIN = 10


class SimClock:
    """Simulierte Zeit in UTC.

    Args:
        start: Simulierte Zeit beim Anlegen; Standard ist jetzt.
        speed: Wie viel schneller als die echte Zeit sie läuft; 0 hält sie an (nur
            :meth:`advance`).
    """

    def __init__(self, start: pd.Timestamp | None = None, speed: float = 1.0) -> None:
        self.start = (start or pd.Timestamp.now(tz="UTC")).tz_convert("UTC")
        self.speed = speed
        self._real = time.monotonic()
        self._offset = pd.Timedelta(0)

    def now(self) -> pd.Timestamp:
        elapsed = (time.monotonic() - self._real) * self.speed
        return self.start + self._offset + pd.Timedelta(seconds=elapsed)

    def advance(self, minutes: float) -> None:
        """Stellt die Zeit von Hand weiter."""
        self._offset += pd.Timedelta(minutes=minutes)


@dataclass
class SimulatedDevice:
    """Ein simuliertes Gerät.

    Attributes:
        serial: Seriennummer wie ``SN0489``.
        started: Zeitpunkt des Einschaltens (UTC).
        level: Mittlere Konzentration :math:`C_0` in Bq/m³.
        amplitude: Relativer Tagesgang :math:`a`.
        airing_hours: Uhrzeiten (UTC) mit 15 Minuten Stoßlüften auf ein Viertel.
        seed: Startwert des Zufallsgenerators.
    """

    serial: str
    started: pd.Timestamp
    level: float = 150.0
    amplitude: float = 0.3
    airing_hours: tuple[int, ...] = ()
    seed: int = 1
    unit: RadonUnit = "bq/m3"
    alarm: dict = field(default_factory=lambda: {"enabled": False, "level_pci_l": 4.0,
                                                 "interval": 60})
    beeps: int = 0
    available: bool = True
    #: Schon berechnete Stundenwerte; gilt nur, solange sich die Parameter nicht ändern
    _hours: dict = field(default_factory=dict, init=False, repr=False, compare=False)

    @property
    def info(self) -> DeviceInfo:
        address = "SIM:" + ":".join(f"{ord(char) % 256:02X}" for char in self.serial[-5:])
        return DeviceInfo(address, f"FR:R20:{self.serial}")

    def truth(self, minutes: np.ndarray) -> np.ndarray:
        """Wahre Konzentration zu Minuten seit dem Einschalten."""
        hours = minutes / 60 + self.started.hour + self.started.minute / 60
        value = self.level * (1 + self.amplitude * np.sin(2 * np.pi * (hours - 4) / 24))
        for hour in self.airing_hours:
            since = (hours - hour) % 24
            value = np.where(since < 0.25, value * 0.25,
                             np.where(since < 6, value * (1 - 0.75 * np.exp(-(since - 0.25)
                                                                              / 1.5)), value))
        return value

    def counts(self, slot: int) -> int:
        """Impulse im 10-Minuten-Intervall Nummer ``slot`` (ab 0)."""
        mean = SENSITIVITY * SLOT_MIN * float(self.truth(np.array([slot * SLOT_MIN + 5]))[0]) / 37
        return int(np.random.default_rng([self.seed, slot]).poisson(mean))

    def slot_value(self, slot: int) -> float:
        """Konzentration aus den Impulsen eines Intervalls in Bq/m³."""
        return self.counts(slot) * 37 / (SENSITIVITY * SLOT_MIN)

    def uptime(self, now: pd.Timestamp) -> int:
        return max(int((now - self.started).total_seconds() // 60), 0)

    def status(self, now: pd.Timestamp) -> dict:
        uptime = self.uptime(now)
        done = uptime // SLOT_MIN  # abgeschlossene Intervalle
        recent = [self.slot_value(slot) for slot in range(max(done - 6, 0), done)]
        latest = min(float(np.mean(recent)) if recent else 0.0, RD200_LIMIT_BQ_M3)
        hours = self.history_values(now)
        day = float(np.mean(hours[-24:])) if len(hours) >= 24 else 0.0
        month = float(np.mean(hours[-720:])) if len(hours) >= 720 else 0.0
        peak = max(hours, default=0.0)
        current = int(self.counts(done) * (uptime % SLOT_MIN) / SLOT_MIN)
        level_bq = self.alarm["level_pci_l"] * BQ_M3_PER_PCI_L
        return {
            "serial": f"RE2200204{self.serial[-4:]}", "model": "RD200",
            "firmware_version": "SIM",
            "latest_bq_m3": round(latest), "latest_pci_l": round(latest / BQ_M3_PER_PCI_L, 2),
            "day_avg_bq_m3": round(day), "day_avg_pci_l": round(day / BQ_M3_PER_PCI_L, 2),
            "month_avg_bq_m3": round(month), "month_avg_pci_l": round(month / BQ_M3_PER_PCI_L, 2),
            "peak_bq_m3": round(peak), "peak_pci_l": round(peak / BQ_M3_PER_PCI_L, 2),
            "counts_current": current, "counts_previous": self.counts(done - 1) if done else 0,
            "counts_str": f"{current}/{self.counts(done - 1) if done else 0}",
            "uptime_minutes": uptime,
            "uptime_str": f"{uptime // 1440}d{uptime // 60 % 24:02d}h{uptime % 60:02d}m",
            "display_unit": self.unit, "alarm_enabled": self.alarm["enabled"],
            "alarm_level_bq_m3": round(level_bq), "alarm_level_pci_l": self.alarm["level_pci_l"],
            "alarm_interval_minutes": self.alarm["interval"],
        }

    def history_values(self, now: pd.Timestamp) -> list[float]:
        """Stundenwerte bis ``now``; einmal berechnete werden wiederverwendet."""
        hours = self.uptime(now) // 60
        key = (self.started, self.level, self.amplitude, self.airing_hours, self.seed)
        if self._hours.get("key") != key:
            self._hours.clear()
            self._hours.update(key=key, values=[])
        values = self._hours["values"]
        for hour in range(len(values), hours):
            slots = range(hour * 6, hour * 6 + 6)
            values.append(min(round(float(np.mean([self.slot_value(s) for s in slots]))),
                              RD200_LIMIT_BQ_M3))
        return values[:hours]

    def history(self, now: pd.Timestamp) -> dict:
        values = self.history_values(now)
        return {"values_bq_m3": values,
                "values_pci_l": [round(value / BQ_M3_PER_PCI_L, 2) for value in values]}


class _SimClient:
    def __init__(self, backend: SimulatorBackend, address: str) -> None:
        self.backend = backend
        self.device = backend.find(address)

    async def __aenter__(self) -> _SimClient:
        await asyncio.sleep(self.backend.delay)
        if not self.device.available:
            raise RadonlabError(f"{self.device.info.address}: Verbindung fehlgeschlagen "
                                "(simuliert).")
        return self

    async def __aexit__(self, *args) -> None:
        return None

    async def status(self) -> dict:
        # Erst die Stundenwerte berechnen: Im Zeitraffer verginge sonst während der Rechnung
        # simulierte Zeit, und der Logger, der die Uhrzeit nach dem Lesen nimmt, läge daneben.
        self.device.history_values(self.backend.now())
        return self.device.status(self.backend.now())

    async def history(self) -> dict:
        await asyncio.sleep(self.backend.delay)
        return self.device.history(self.backend.now())

    async def beep(self) -> None:
        self.device.beeps += 1

    async def set_alarm(self, enabled: bool, level: float, unit: RadonUnit,
                        interval: int) -> None:
        level_pci = level if unit == "pci/l" else level / BQ_M3_PER_PCI_L
        self.device.alarm = {"enabled": bool(enabled), "level_pci_l": round(level_pci, 2),
                             "interval": int(interval)}

    async def set_unit(self, unit: RadonUnit) -> None:
        if unit not in ("bq/m3", "pci/l"):
            raise RadonlabError(f"Unbekannte Einheit: {unit}")
        self.device.unit = unit


class SimulatorBackend:
    """Anbindung an simulierte Geräte.

    Args:
        devices: Die Geräte; Standard sind :func:`demo_devices`.
        clock: Simulierte Zeit.
        delay: Künstliche Wartezeit je Verbindung in Sekunden (Bluetooth ist langsam).
    """

    label = "Simulator"

    def __init__(self, devices: list[SimulatedDevice] | None = None,
                 clock: SimClock | None = None, delay: float = 0.0) -> None:
        self.clock = clock or SimClock()
        self.devices = devices if devices is not None else demo_devices(self.clock.now())
        self.delay = delay
        self.keep_open = False

    def find(self, address: str) -> SimulatedDevice:
        for device in self.devices:
            if address in (device.info.address, device.serial, device.info.name):
                return device
        raise RadonlabError(f"Kein Gerät mit der Adresse {address}.")

    async def discover(self, timeout: float = 10.0) -> list[DeviceInfo]:
        await asyncio.sleep(self.delay)
        return [device.info for device in self.devices if device.available]

    def client(self, address: str) -> _SimClient:
        return _SimClient(self, address)

    def is_open(self, address: str) -> bool:
        return False

    async def close(self, address: str | None = None) -> None:
        return None

    def now(self) -> pd.Timestamp:
        return self.clock.now()


def demo_devices(now: pd.Timestamp, count: int = 2) -> list[SimulatedDevice]:
    """Beispielgeräte: ein Wohnraum mit Stoßlüften und ein Keller, seit Tagen in Betrieb."""
    templates = [
        dict(serial="SN0489", level=150.0, amplitude=0.25, airing_hours=(6, 17), seed=1),
        dict(serial="SN0512", level=420.0, amplitude=0.1, seed=2),
        dict(serial="SN0601", level=60.0, amplitude=0.4, airing_hours=(8,), seed=3),
    ]
    devices = []
    for number in range(count):
        template = templates[number % len(templates)]
        started = (now - pd.Timedelta(days=3 + number, minutes=17 * number)).floor("min")
        devices.append(SimulatedDevice(started=started, **template))
    return devices


def expected_mean(device: SimulatedDevice) -> float:
    """Mittel des wahren Verlaufs über einen Tag (für Tests)."""
    minutes = np.arange(0, 24 * 60, 5, dtype=float)
    return float(np.mean(device.truth(minutes)))
