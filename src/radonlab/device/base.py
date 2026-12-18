"""Gemeinsame Schnittstelle für echte und simulierte Geräte.

Jede Anbindung (:class:`Backend`) kann Geräte suchen und liefert je Adresse einen
:class:`DeviceClient`. Der Client wird mit ``async with`` verbunden und wieder getrennt. Seine
Methoden entsprechen denen von ``radoneye.RadonEyeClient``; Status und Historie kommen als
Wörterbücher mit denselben Schlüsseln (siehe :class:`DeviceStatus`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

import pandas as pd

RadonUnit = Literal["bq/m3", "pci/l"]
#: Alarm-Intervalle, die die Handy-App anbietet (Minuten).
ALARM_INTERVALS = (10, 60, 360)


@dataclass(frozen=True)
class DeviceInfo:
    """Ein gefundenes Gerät. ``name`` ist der Bluetooth-Name, etwa ``FR:R20:SN0489``."""

    address: str
    name: str

    @property
    def serial(self) -> str:
        """Seriennummer aus dem Namen, etwa ``SN0489``; sonst der Name."""
        return self.name.strip().split(":")[-1].strip() or self.name


@dataclass
class DeviceStatus:
    """Status mit dem Zeitpunkt des Auslesens (UTC). ``raw`` hat die Schlüssel von radoneye."""

    read_at: pd.Timestamp
    raw: dict

    @property
    def serial(self) -> str:
        return str(self.raw.get("serial", ""))

    @property
    def model(self) -> str:
        return str(self.raw.get("model", ""))

    @property
    def latest(self) -> float:
        """Aktueller Wert in Bq/m³ (das Gerät erneuert ihn alle 10 Minuten)."""
        return float(self.raw["latest_bq_m3"])

    @property
    def uptime_minutes(self) -> int:
        return int(self.raw["uptime_minutes"])

    @property
    def started_at(self) -> pd.Timestamp:
        """Messbeginn laut Laufzeit: Auslesezeit minus Laufzeit."""
        return self.read_at - pd.Timedelta(minutes=self.uptime_minutes)

    @property
    def counts_previous(self) -> int:
        """Impulse im letzten abgeschlossenen 10-Minuten-Intervall."""
        return int(self.raw.get("counts_previous", 0))


class DeviceClient(Protocol):
    """Verbindung zu einem Gerät, Methoden wie bei ``radoneye.RadonEyeClient``."""

    async def __aenter__(self) -> DeviceClient: ...

    async def __aexit__(self, *args) -> None: ...

    async def status(self) -> dict: ...

    async def history(self) -> dict: ...

    async def beep(self) -> None: ...

    async def set_alarm(self, enabled: bool, level: float, unit: RadonUnit,
                        interval: int) -> None: ...

    async def set_unit(self, unit: RadonUnit) -> None: ...


class Backend(Protocol):
    """Anbindung: Bluetooth oder Simulator."""

    #: Kurzname für Anzeigen, etwa ``"Bluetooth"``.
    label: str
    #: Verbindungen nach einem Zugriff offen halten
    keep_open: bool

    async def discover(self, timeout: float = 10.0) -> list[DeviceInfo]: ...

    def client(self, address: str) -> DeviceClient: ...

    def is_open(self, address: str) -> bool:
        """Ist das Gerät schon verbunden (der nächste Zugriff spart das Verbinden)?"""
        ...

    async def close(self, address: str | None = None) -> None:
        """Trennt offene Verbindungen, eine oder alle."""
        ...

    def now(self) -> pd.Timestamp:
        """Aktuelle Zeit in UTC (beim Simulator die simulierte)."""
        ...
