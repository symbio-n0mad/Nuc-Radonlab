"""Echte Geräte über das Modul ``radoneye`` (Bluetooth Low Energy über ``bleak``).

Das Modul ist optional: ``pip install radonlab[device]`` installiert ``radoneye==3.0.0`` und
damit ``bleak~=2.0``. Ohne es meldet radonlab beim ersten Zugriff, was fehlt.

Alle Zugriffe laufen nacheinander (eine Sperre je Anbindung): Viele Bluetooth-Adapter kommen
mit gleichzeitigen Verbindungen schlecht zurecht. Ist die Handy-App mit dem Gerät verbunden,
kommt radonlab in der Regel nicht heran; die Fehlermeldung weist darauf hin.
"""

from __future__ import annotations

import asyncio

import pandas as pd

from radonlab.core.errors import RadonlabError
from radonlab.device.base import DeviceInfo, RadonUnit

#: Wartezeit auf die Historie. Das Modul nimmt 60 s; lange Messungen brauchen mehr.
HISTORY_TIMEOUT_S = 300.0
CONNECT_TIMEOUT_S = 30.0
_HINT = ("Ist das Gerät in Reichweite und eingeschaltet? Die Handy-App darf nicht gleichzeitig "
         "verbunden sein.")


def _module():
    try:
        import radoneye
    except ImportError:
        raise RadonlabError("Für echte Geräte fehlt das Modul radoneye. Installieren mit: "
                            "pip install 'radonlab[device]'") from None
    return radoneye


class _Client:
    """Hülle um ``RadonEyeClient``: Sperre, verständliche Fehler."""

    def __init__(self, backend: BluetoothBackend, address: str) -> None:
        self.backend, self.address = backend, address
        self._client = None

    async def __aenter__(self) -> _Client:
        await self.backend.lock.acquire()
        try:
            module = _module()
            self._client = module.RadonEyeClient(
                self.address, connect_timeout=CONNECT_TIMEOUT_S,
                history_read_timeout=self.backend.history_timeout,
            )
            await self._client.__aenter__()
        except RadonlabError:
            self.backend.lock.release()
            raise
        except Exception as error:  # bleak meldet viele verschiedene Fehler
            self.backend.lock.release()
            raise RadonlabError(f"{self.address}: Verbindung fehlgeschlagen ({error}). "
                                f"{_HINT}") from None
        return self

    async def __aexit__(self, *args) -> None:
        try:
            if self._client is not None:
                await self._client.__aexit__(*args)
        finally:
            self.backend.lock.release()

    async def _call(self, name: str, *args):
        try:
            return await getattr(self._client, name)(*args)
        except NotImplementedError:
            raise RadonlabError(f"{self.address}: Gerät wird von radoneye nicht unterstützt.") \
                from None
        except Exception as error:
            raise RadonlabError(f"{self.address}: {name} fehlgeschlagen ({error}). {_HINT}") \
                from None

    async def status(self) -> dict:
        return dict(await self._call("status"))

    async def history(self) -> dict:
        return dict(await self._call("history"))

    async def beep(self) -> None:
        await self._call("beep")

    async def set_alarm(self, enabled: bool, level: float, unit: RadonUnit,
                        interval: int) -> None:
        await self._call("set_alarm", enabled, level, unit, interval)

    async def set_unit(self, unit: RadonUnit) -> None:
        await self._call("set_unit", unit)


class BluetoothBackend:
    """Anbindung echter Geräte.

    Args:
        adapter: Bluetooth-Adapter (Linux, etwa ``hci0``); ``None`` nimmt den Standard.
        history_timeout: Wartezeit auf die Historie in Sekunden.
    """

    label = "Bluetooth"

    def __init__(self, adapter: str | None = None,
                 history_timeout: float = HISTORY_TIMEOUT_S) -> None:
        self.adapter = adapter
        self.history_timeout = history_timeout
        self.lock = asyncio.Lock()

    async def discover(self, timeout: float = 10.0) -> list[DeviceInfo]:
        module = _module()
        async with self.lock:
            try:
                found = await module.RadonEyeScanner.discover(timeout=timeout,
                                                              adapter=self.adapter)
            except Exception as error:
                raise RadonlabError(f"Suche fehlgeschlagen ({error}). Ist Bluetooth "
                                    "eingeschaltet?") from None
        return [DeviceInfo(device.address, device.name or "") for device in found]

    def client(self, address: str) -> _Client:
        return _Client(self, address)

    def now(self) -> pd.Timestamp:
        return pd.Timestamp.now(tz="UTC")
