"""Echte Geräte über das Modul ``radoneye`` (Bluetooth Low Energy über ``bleak``).

Das Modul ist optional: ``pip install radonlab[device]`` installiert ``radoneye==3.0.0`` und
damit ``bleak~=2.0``. Ohne es meldet radonlab beim ersten Zugriff, was fehlt.

Alle Zugriffe laufen nacheinander (eine Sperre je Anbindung): Viele Bluetooth-Adapter kommen
mit gleichzeitigen Verbindungen schlecht zurecht. Ist die Handy-App mit dem Gerät verbunden,
kommt radonlab in der Regel nicht heran; die Fehlermeldung weist darauf hin.

Wie lange was dauert (gemessen am RD200, Firmware V1.2.4, unter Linux mit BlueZ):

* Verbinden: 6 bis 16 s.
* Jeder Befehl: etwa 1 s. Das Gerät bestätigt Schreibzugriffe erst im nächsten
  Verbindungsereignis. Schreiben ohne Bestätigung bietet es nicht an; schickt man mehrere Befehle
  schnell hintereinander, beantwortet es nur einen.
* Status: ``radoneye`` braucht drei Befehle und schaltet die Benachrichtigung jedes Mal ein und
  aus (zusammen 4 bis 7 s). :func:`status_v1` schickt nur den Befehl 0x10 und merkt sich Firmware
  und Baureihe, die sich nicht ändern: etwa 2 s, bei offener Verbindung. Die Werte in Bq/m³ rechnet
  es wie die Historie (:func:`bq_like_history`), damit Live-Werte und Stundenwerte zusammenpassen.

Mit ``keep_open`` bleibt die Verbindung nach einem Zugriff offen, und der nächste spart das
Verbinden. Solange sie offen ist, kommt die Handy-App nicht an das Gerät;
:meth:`BluetoothBackend.close` trennt.
"""

from __future__ import annotations

import asyncio
import struct
from collections.abc import Awaitable, Callable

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


def bq_like_history(value_pci_l: float) -> float:
    r"""Bq/m³ aus pCi/L wie bei der Historie: :math:`\lfloor 0{,}37\,r \rfloor` mit
    :math:`r = \operatorname{round}(100\,x)`.

    ``radoneye`` rechnet im Status :math:`\operatorname{round}(37\,x)` und läge damit bei etwa der
    Hälfte der Werte 1 Bq/m³ über dem gleichen Wert in der Historie.
    """
    return float(round(value_pci_l * 100) * 37 // 100)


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
V1_STATUS_ALL = 0x10  # Antwort: Nachrichten A4, A8, AC, 50, 51 (und E8)
V1_FIRMWARE, V1_SERIES = 0xAF, 0xA6
#: Antworten auf 0x10, die ``radoneye.interface_v1.parse_status`` braucht
V1_FRESH = (0x50, 0x51, 0xA4, 0xA8, 0xAC)
SIZE_TIMEOUT_S = 10.0
STATUS_TIMEOUT_S = 10.0
#: So lange Ruhe gilt als Ende einer Übertragung (das Gerät sendet alle 0,5 bis 1 s).
IDLE_S = 2.5
#: Ruhe als Ende, wenn alte Nachrichten eines abgebrochenen Downloads vorn stehen könnten, als
#: Vielfaches von ``idle_s`` (siehe :func:`history_v1`).
SETTLE_FACTOR = 4.0

#: Meldet sich für die Nachrichten der Status-Benachrichtigung an; liefert die Abmeldung.
Subscribe = Callable[[Callable[[bytes], None]], Awaitable[Callable[[], None]]]


async def _listen(client, subscribe: Subscribe | None,
                  listener: Callable[[bytes], None]) -> Callable[[], Awaitable[None]]:
    """Status-Nachrichten an ``listener``: über ``subscribe`` oder mit eigener Benachrichtigung."""
    if subscribe is not None:
        unsubscribe = await subscribe(listener)

        async def stop() -> None:
            unsubscribe()
    else:
        await client.start_notify(V1_STATUS, lambda _char, message: listener(bytes(message)))

        async def stop() -> None:
            await client.stop_notify(V1_STATUS)
    return stop


async def status_v1(client, static: dict[int, bytes], subscribe: Subscribe | None = None,
                    timeout: float = STATUS_TIMEOUT_S) -> dict:
    """Status über Protokoll V1 mit einem Befehl statt drei.

    Befehl 0x10 liefert alles außer Firmware (0xAF) und Baureihe (0xA6). Die beiden ändern sich
    nicht; sie werden nur beim ersten Mal abgefragt und in ``static`` gemerkt. Das Ergebnis hat
    dieselben Schlüssel wie bei ``radoneye``.

    Args:
        client: Verbundener ``BleakClient``.
        static: Gemerkte Nachrichten je Kennung; wird ergänzt.
        subscribe: Anmeldung an eine schon laufende Benachrichtigung (offene Verbindung).
        timeout: Wartezeit auf alle Antworten in Sekunden.
    """
    _module()
    from radoneye.interface_v1 import parse_status

    loop = asyncio.get_running_loop()
    complete: asyncio.Future[None] = loop.create_future()
    missing = [code for code in (V1_FIRMWARE, V1_SERIES) if code not in static]
    wanted = set(V1_FRESH) | set(missing)
    got: dict[int, bytes] = {}

    def on_status(message: bytes) -> None:
        if message and message[0] in wanted:
            got.setdefault(message[0], message)
            if wanted <= got.keys() and not complete.done():
                complete.set_result(None)

    stop = await _listen(client, subscribe, on_status)
    try:
        for code in (V1_STATUS_ALL, *missing):  # nacheinander: sonst antwortet es nur einmal
            await client.write_gatt_char(V1_COMMAND, bytearray([code]))
        await asyncio.wait_for(complete, timeout)
    finally:
        await stop()
    static.update({code: got[code] for code in missing})
    messages = {**static, **got}
    status = dict(parse_status(*(bytearray(messages[code]) for code in
                                 (0x50, 0x51, 0xA4, V1_SERIES, 0xA8, 0xAC, V1_FIRMWARE))))
    for name in ("latest", "day_avg", "month_avg", "peak"):
        status[f"{name}_bq_m3"] = bq_like_history(status[f"{name}_pci_l"])
    return status


def _transfer_done(received: int, expected: int, stale: int | None, quiet: float,
                   idle_s: float, settle_s: float) -> bool:
    """Ist die Übertragung zu Ende? Siehe :func:`history_v1`."""
    if received < expected:
        return False
    if stale is not None and received >= stale + expected:
        return quiet >= idle_s
    return quiet >= settle_s


async def history_v1(client, timeout: float, idle_s: float = IDLE_S,
                     subscribe: Subscribe | None = None, stale: int | None = None,
                     settle_s: float | None = None,
                     on_abort: Callable[[int | None], None] | None = None) -> dict:
    r"""Lädt die Historie über Protokoll V1, doppelt so schnell und robuster als ``radoneye``.

    Ablauf wie in ``radoneye``: Befehl E8 liefert die Anzahl :math:`n` der Werte, Befehl E9 die
    Werte in :math:`\lceil n/10 \rceil` Nachrichten zu je 10 Werten. Gemessen am RD200 (Firmware
    V1.2.4):

    * Das Gerät schickt eine Nachricht je Sekunde, aber je halbe Sekunde, solange auch die
      Benachrichtigung für den Status eingeschaltet bleibt. ``radoneye`` schaltet sie vorher ab,
      radonlab lässt sie an.
    * Bricht ein Download ab, behält das Gerät die nicht gesendeten Nachrichten und schickt sie
      beim nächsten Mal **vor** der neuen Historie. Die Nachrichten tragen keine Nummer. radonlab
      wartet darum, bis lange genug nichts mehr kommt, und verwirft überzählige Nachrichten am
      Anfang.
    * Wie lange „lange genug“ ist, hängt davon ab, ob alte Nachrichten vorn stehen könnten. Ist
      ihre Anzahl ``stale`` bekannt (0 nach einem vollständigen Download, sonst die nicht
      gesendeten Nachrichten eines abgebrochenen) und sind alle da, reicht ``idle_s``. Sonst
      wartet radonlab ``settle_s`` (Standard: 4 · ``idle_s``, also 10 s): Eine kurze Pause
      mitten in der neuen Übertragung würde sonst alte und neue Nachrichten mischen.

    Args:
        client: Verbundener ``BleakClient``.
        timeout: Wartezeit auf alle Werte in Sekunden.
        idle_s: So lange Ruhe gilt als Ende der Übertragung.
        subscribe: Anmeldung an eine schon laufende Status-Benachrichtigung.
        stale: Anzahl alter Nachrichten vorn, falls bekannt; ``None`` für unbekannt.
        settle_s: Ruhe als Ende, solange alte Nachrichten nicht ausgeschlossen sind.
        on_abort: Wird bei einem Abbruch nach Befehl E9 mit der Anzahl der Nachrichten
            aufgerufen, die das Gerät noch schicken wird (``None``: unbekannt).

    Raises:
        TimeoutError: Nicht alle Werte kamen rechtzeitig an.
    """
    loop = asyncio.get_running_loop()
    size: asyncio.Future[int] = loop.create_future()
    messages: list[bytes] = []
    last = [loop.time()]

    def on_status(message: bytes) -> None:
        if message and message[0] == V1_HISTORY_SIZE and not size.done():
            size.set_result(message[2] | message[3] << 8)

    def on_history(_char, message: bytearray) -> None:
        messages.append(bytes(message))
        last[0] = loop.time()

    settle_s = SETTLE_FACTOR * idle_s if settle_s is None else settle_s
    sent, expected = False, 0
    stop = await _listen(client, subscribe, on_status)
    try:
        await client.write_gatt_char(V1_COMMAND, bytearray([V1_HISTORY_SIZE]))
        wanted = await asyncio.wait_for(size, SIZE_TIMEOUT_S)
        if wanted == 0:
            return parse_history_v1(b"", 0)
        expected = -(-wanted // 10)
        await client.start_notify(V1_HISTORY, on_history)
        try:
            await client.write_gatt_char(V1_COMMAND, bytearray([V1_HISTORY_DATA]))
            sent = True
            deadline = loop.time() + timeout
            while not _transfer_done(len(messages), expected, stale, loop.time() - last[0],
                                     idle_s, settle_s):
                if loop.time() > deadline:
                    raise TimeoutError
                await asyncio.sleep(min(idle_s / 4, 0.25))
        finally:
            await client.stop_notify(V1_HISTORY)
    except BaseException:
        if sent and on_abort is not None:
            on_abort(None if stale is None else max(stale + expected - len(messages), 0))
        raise
    finally:
        await stop()
    fresh = messages[len(messages) - expected:]  # alte Nachrichten stehen vorn
    return parse_history_v1(b"".join(fresh), wanted)


async def _connected_device(address: str, adapter: str | None):
    """Gerät, das BlueZ schon verbunden hat, etwa nachdem radonlab abgestürzt ist.

    BlueZ hält eine Verbindung auch dann, wenn das Programm, das sie geöffnet hat, ohne Trennen
    endet. Das Gerät wirbt dann nicht mehr und ist für eine Suche unsichtbar; verbinden nach
    Adresse scheitert mit „not found“. Über den Eintrag bei BlueZ lässt es sich trotzdem
    ansprechen. Liefert ``None``, wenn es keinen solchen Eintrag gibt oder kein BlueZ läuft.
    """
    try:
        from bleak.backends.bluezdbus.manager import get_global_bluez_manager
        from bleak.backends.device import BLEDevice

        manager = await get_global_bluez_manager()
        entries = list(manager._properties.items())  # bleak 2.0, nicht öffentlich
    except Exception:  # noqa: BLE001 - anderes System oder anderes bleak: normal verbinden
        return None
    prefix = f"/org/bluez/{adapter}/" if adapter else "/org/bluez/"
    for path, interfaces in entries:
        device = interfaces.get("org.bluez.Device1") or {}
        if (path.startswith(prefix) and device.get("Connected")
                and str(device.get("Address", "")).upper() == address.upper()):
            return BLEDevice(device["Address"], device.get("Name"), {"path": path,
                                                                     "props": device})
    return None


class _Link:
    """Eine Verbindung. Beim Protokoll V1 bleibt die Status-Benachrichtigung eingeschaltet.

    Das Einschalten kostet jedes Mal etwa 1 s; über :meth:`subscribe` teilen sich Status und
    Historie die eine Benachrichtigung.
    """

    def __init__(self, client) -> None:
        self.client = client  # RadonEyeClient
        self._listeners: list[Callable[[bytes], None]] = []
        self._notifying = False

    @property
    def bleak(self):
        return self.client.client

    @property
    def connected(self) -> bool:
        return bool(getattr(self.client, "is_connected", True))

    @property
    def v1(self) -> bool:
        return self.bleak.services.get_service(V1_SERVICE) is not None

    async def subscribe(self, listener: Callable[[bytes], None]) -> Callable[[], None]:
        if not self._notifying:
            await self.bleak.start_notify(V1_STATUS, self._dispatch)
            self._notifying = True
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _dispatch(self, _char, message: bytearray) -> None:
        for listener in list(self._listeners):
            listener(bytes(message))

    async def close(self) -> None:
        await self.client.__aexit__(None, None, None)


class _Client:
    """Zugriff auf ein Gerät: Sperre, offene Verbindung weiterverwenden, verständliche Fehler."""

    def __init__(self, backend: BluetoothBackend, address: str) -> None:
        self.backend, self.address = backend, address
        self._link: _Link | None = None

    async def __aenter__(self) -> _Client:
        await self.backend.lock.acquire()
        try:
            self._link = await self.backend._open_link(self.address)
        except BaseException:
            self.backend.lock.release()
            raise
        return self

    async def __aexit__(self, exc_type, *_args) -> None:
        try:
            await self.backend._release(self.address, self._link, failed=exc_type is not None)
        finally:
            self.backend.lock.release()

    async def _call(self, name: str, *args):
        try:
            return await getattr(self._link.client, name)(*args)
        except NotImplementedError:
            raise RadonlabError(f"{self.address}: Gerät wird von radoneye nicht unterstützt.") \
                from None
        except Exception as error:
            raise RadonlabError(f"{self.address}: {name} fehlgeschlagen ({_reason(error)}). "
                                f"{_HINT}") \
                from None

    async def status(self) -> dict:
        if not self._link.v1:
            return dict(await self._call("status"))
        try:
            return await status_v1(self._link.bleak,
                                   self.backend._static.setdefault(self.address, {}),
                                   self._link.subscribe)
        except Exception as error:
            raise RadonlabError(f"{self.address}: status fehlgeschlagen ({_reason(error)}). "
                                f"{_HINT}") from None

    async def history(self) -> dict:
        if not self._link.v1:
            return dict(await self._call("history"))
        pending = self.backend._stale

        def aborted(unsent: int | None) -> None:
            if unsent is None:
                pending.pop(self.address, None)
            else:
                pending[self.address] = unsent

        try:
            history = await history_v1(self._link.bleak, self.backend.history_timeout,
                                       subscribe=self._link.subscribe,
                                       stale=pending.get(self.address), on_abort=aborted)
        except Exception as error:
            raise RadonlabError(f"{self.address}: history fehlgeschlagen ({_reason(error)}). "
                                f"{_HINT}") from None
        pending[self.address] = 0  # vollständig: keine alten Nachrichten mehr im Gerät
        return history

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
        keep_open: Verbindungen nach einem Zugriff offen halten (siehe Modulbeschreibung).
    """

    label = "Bluetooth"

    def __init__(self, adapter: str | None = None,
                 history_timeout: float = HISTORY_TIMEOUT_S, keep_open: bool = False) -> None:
        self.adapter = adapter
        self.history_timeout = history_timeout
        self.keep_open = keep_open
        self.lock = asyncio.Lock()
        self._links: dict[str, _Link] = {}
        #: Je Adresse die Nachrichten, die sich nicht ändern (Firmware, Baureihe)
        self._static: dict[str, dict[int, bytes]] = {}
        #: Je Adresse: so viele alte Historien-Nachrichten schickt das Gerät noch (fehlt: unbekannt)
        self._stale: dict[str, int] = {}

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

    def is_open(self, address: str) -> bool:
        """Besteht eine offene Verbindung? Dann entfällt beim nächsten Zugriff das Verbinden."""
        link = self._links.get(address)
        return link is not None and link.connected

    async def close(self, address: str | None = None) -> None:
        """Trennt offene Verbindungen (eine oder alle), etwa damit die Handy-App herankommt."""
        async with self.lock:
            for key in [address] if address is not None else list(self._links):
                link = self._links.pop(key, None)
                if link is not None:
                    await link.close()

    async def _open_link(self, address: str) -> _Link:
        link = self._links.get(address)
        if link is not None and link.connected:
            return link
        self._links.pop(address, None)  # vom Gerät getrennt, etwa außer Reichweite
        module = _module()
        target = await _connected_device(address, self.adapter) or address
        client = module.RadonEyeClient(
            target, connect_timeout=CONNECT_TIMEOUT_S,
            history_read_timeout=self.history_timeout, adapter=self.adapter,
        )
        try:
            await client.__aenter__()
        except Exception as error:  # bleak meldet viele verschiedene Fehler
            raise RadonlabError(f"{address}: Verbindung fehlgeschlagen ({_reason(error)}). "
                                f"{_HINT}") from None
        return _Link(client)

    async def _release(self, address: str, link: _Link, failed: bool) -> None:
        # Nach einem Fehler neu verbinden: Die Verbindung kann in einem schlechten Zustand sein.
        if self.keep_open and not failed and link.connected:
            self._links[address] = link
            return
        self._links.pop(address, None)
        await link.close()

    def now(self) -> pd.Timestamp:
        return pd.Timestamp.now(tz="UTC")
