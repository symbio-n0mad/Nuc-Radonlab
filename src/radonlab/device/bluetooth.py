"""Echte Geräte über das Modul ``radoneye`` (Bluetooth Low Energy über ``bleak``).

Das Modul ist optional: ``pip install radonlab[device]`` installiert ``radoneye==3.0.0`` und
damit ``bleak~=2.0``. Ohne es meldet radonlab beim ersten Zugriff, was fehlt.

Alle Zugriffe laufen nacheinander (eine Sperre je Anbindung): Viele Bluetooth-Adapter kommen
mit gleichzeitigen Verbindungen schlecht zurecht. Ist die Handy-App mit dem Gerät verbunden,
kommt radonlab in der Regel nicht heran; die Fehlermeldung weist darauf hin.
"""

from __future__ import annotations

import asyncio
import struct

import pandas as pd

from radonlab.core.errors import RadonlabError
from radonlab.device.base import DeviceInfo, RadonUnit

#: Wartezeit auf die Historie. Das Modul nimmt 60 s. Ein RD200 (Protokoll V1) schickt mit
#: :func:`history_v1` etwa 20 Werte je Sekunde, ein ganzes Jahr dauert also rund 8 min.
HISTORY_TIMEOUT_S = 1800.0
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


def parse_history_v1(data: bytes | bytearray, size: int) -> dict:
    r"""Historie eines Geräts mit Protokoll V1 (RD200, Firmware V1.x) wie die Handy-App.

    Das Gerät speichert jeden Stundenwert als ganze Zahl :math:`r` in pCi/L × 100. Die App
    exportiert :math:`\lfloor 0{,}37\,r \rfloor` Bq/m³; das stimmte bei allen 3762 Werten
    eines Exports vom 18.12.2026. ``radoneye`` 3.0.0 rechnet dagegen
    :math:`\operatorname{round}(r / 2{,}7)` und liegt bei etwa der Hälfte der Werte 1 Bq/m³ höher.
    """
    raw = struct.unpack_from(f"<{size}H", bytes(data), 0)
    return {"values_bq_m3": [value * 37 // 100 for value in raw],
            "values_pci_l": [value / 100 for value in raw]}


def _reason(error: Exception) -> str:
    """Fehlertext; ``TimeoutError`` und andere ohne Text bekommen einen lesbaren Namen."""
    if isinstance(error, TimeoutError):
        return "Zeitüberschreitung"
    return str(error) or type(error).__name__


# Protokoll V1 (RD200 mit Firmware V1.x), wie in radoneye.interface_v1
V1_SERVICE = "00001523-1212-efde-1523-785feabcd123"
V1_COMMAND = "00001524-1212-efde-1523-785feabcd123"
V1_STATUS = "00001525-1212-efde-1523-785feabcd123"
V1_HISTORY = "00001526-1212-efde-1523-785feabcd123"
V1_HISTORY_SIZE, V1_HISTORY_DATA = 0xE8, 0xE9
SIZE_TIMEOUT_S = 10.0
#: So lange Ruhe gilt als Ende einer Übertragung (das Gerät sendet alle 0,5 bis 1 s).
IDLE_S = 2.5


async def history_v1(client, timeout: float, idle_s: float = IDLE_S) -> dict:
    r"""Lädt die Historie über Protokoll V1, doppelt so schnell und robuster als ``radoneye``.

    Ablauf wie in ``radoneye``: Befehl E8 liefert die Anzahl :math:`n` der Werte, Befehl E9 die
    Werte in :math:`\lceil n/10 \rceil` Nachrichten zu je 10 Werten. Gemessen am RD200 (Firmware
    V1.2.4):

    * Das Gerät schickt eine Nachricht je Sekunde, aber je halbe Sekunde, solange auch die
      Benachrichtigung für den Status eingeschaltet bleibt. ``radoneye`` schaltet sie vorher ab,
      radonlab lässt sie an.
    * Bricht ein Download ab, behält das Gerät die nicht gesendeten Nachrichten und schickt sie
      beim nächsten Mal **vor** der neuen Historie. Die Nachrichten tragen keine Nummer. radonlab
      wartet darum, bis ``idle_s`` lang nichts mehr kommt, und verwirft überzählige Nachrichten
      am Anfang.

    Args:
        client: Verbundener ``BleakClient``.
        timeout: Wartezeit auf alle Werte in Sekunden.
        idle_s: So lange Ruhe gilt als Ende der Übertragung.

    Raises:
        TimeoutError: Nicht alle Werte kamen rechtzeitig an.
    """
    loop = asyncio.get_running_loop()
    size: asyncio.Future[int] = loop.create_future()
    messages: list[bytes] = []
    last = [loop.time()]

    def on_status(_char, message: bytearray) -> None:
        if message and message[0] == V1_HISTORY_SIZE and not size.done():
            size.set_result(message[2] | message[3] << 8)

    def on_history(_char, message: bytearray) -> None:
        messages.append(bytes(message))
        last[0] = loop.time()

    await client.start_notify(V1_STATUS, on_status)
    try:
        await client.write_gatt_char(V1_COMMAND, bytearray([V1_HISTORY_SIZE]))
        wanted = await asyncio.wait_for(size, SIZE_TIMEOUT_S)
        if wanted == 0:
            return parse_history_v1(b"", 0)
        expected = -(-wanted // 10)
        await client.start_notify(V1_HISTORY, on_history)
        try:
            await client.write_gatt_char(V1_COMMAND, bytearray([V1_HISTORY_DATA]))
            deadline = loop.time() + timeout
            while not (len(messages) >= expected and loop.time() - last[0] >= idle_s):
                if loop.time() > deadline:
                    raise TimeoutError
                await asyncio.sleep(min(idle_s / 4, 0.25))
        finally:
            await client.stop_notify(V1_HISTORY)
    finally:
        await client.stop_notify(V1_STATUS)
    fresh = messages[len(messages) - expected:]  # alte Nachrichten stehen vorn
    return parse_history_v1(b"".join(fresh), wanted)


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
                adapter=self.backend.adapter,
            )
            await self._client.__aenter__()
        except RadonlabError:
            self.backend.lock.release()
            raise
        except Exception as error:  # bleak meldet viele verschiedene Fehler
            self.backend.lock.release()
            raise RadonlabError(f"{self.address}: Verbindung fehlgeschlagen ({_reason(error)}). "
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
            raise RadonlabError(f"{self.address}: {name} fehlgeschlagen ({_reason(error)}). "
                                f"{_HINT}") \
                from None

    async def status(self) -> dict:
        return dict(await self._call("status"))

    async def history(self) -> dict:
        bleak_client = self._client.client
        if bleak_client.services.get_service(V1_SERVICE) is None:
            return dict(await self._call("history"))
        try:
            return await history_v1(bleak_client, self.backend.history_timeout)
        except Exception as error:
            raise RadonlabError(f"{self.address}: history fehlgeschlagen ({_reason(error)}). "
                                f"{_HINT}") from None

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
