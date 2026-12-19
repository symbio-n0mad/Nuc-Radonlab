r"""Dauer-Aufzeichnung: jeder neue 10-Minuten-Wert in eine CSV-Datei.

Das Gerät erneuert seinen aktuellen Wert alle 10 Minuten Laufzeit und zählt dabei die Impulse
des Intervalls. Die Historie enthält nur Stundenwerte. Für feinere Auflösung, etwa um
Stoßlüftungen zu sehen, fragt der Logger regelmäßig den Status ab.

Ablauf
------

1. Alle ``poll_s`` Sekunden (Standard 120 s) kurz verbinden, Status lesen, trennen. Die kurze
   Verbindung lässt Platz für weitere Geräte und für die Handy-App. Hält die Anbindung
   Verbindungen offen (``keep_open``, in der Oberfläche die Voreinstellung), bleibt sie bestehen.
2. Die Laufzeit :math:`u` bestimmt das Intervall :math:`\lfloor u/10 \rfloor`. Ist es neu, wird
   eine Zeile geschrieben. Ihr Zeitpunkt ist das Ende des letzten abgeschlossenen Intervalls,
   :math:`t_\text{lesen} - (u \bmod 10)` min. In den ersten 10 Minuten nach dem Einschalten ist
   noch kein Intervall abgeschlossen; dann entsteht keine Zeile.
3. Fehler (Gerät außer Reichweite, App verbunden) werden gemeldet; der Logger versucht es beim
   nächsten Mal wieder. Geht ein Intervall verloren, bleibt es in der Reihe eine Lücke.
4. Wird die Laufzeit kleiner, wurde das Gerät neu gestartet. Das steht als Kommentar in der
   Datei.

Dateiformat
-----------

::

   # radonlab live
   # serial: RE22002040489
   time_utc,uptime_min,bq_m3,counts_previous,counts_current
   2025-03-04T10:20:00+00:00,4330,152,14,3

Eine bestehende Datei wird fortgesetzt; schon vorhandene Intervalle werden nicht doppelt
geschrieben. :func:`read_live_log` liest die Datei als zwei Messreihen mit 10-Minuten-Abstand:

* den **Gerätewert** (``bq_m3``), wie ihn das Display zeigt, und
* die **Konzentration aus den Impulsen** des Intervalls,
  :math:`C = N \cdot 37 / (K \cdot 10\ \text{min})` mit dem Umrechnungsfaktor
  :math:`K = 0{,}58` Impulsen/min je pCi/L (:data:`~radonlab.analysis.stats.COUNTS_CPM_PER_PCI_L`,
  gemessen an einem RD200). Ein Impuls entspricht also etwa 6,4 Bq/m³. Diese Werte sind
  voneinander unabhängig, aber stark verrauscht (bei 150 Bq/m³ etwa 23 Impulse, also ±21 %).

Der Gerätewert ist dagegen das gleitende Mittel der Impulse der letzten Stunde; aufeinander
folgende Gerätewerte teilen sich fünf Sechstel ihrer Impulse.
"""

from __future__ import annotations

import asyncio
import io
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from radonlab.analysis.stats import COUNTS_CPM_PER_PCI_L
from radonlab.core.errors import FormatError, RadonlabError
from radonlab.core.series import Series, TimeAnchor
from radonlab.device.base import Backend, DeviceStatus

HEADER = "# radonlab live"
COLUMNS = "time_utc,uptime_min,bq_m3,counts_previous,counts_current"
SLOT_S = 600.0
DEFAULT_POLL_S = 120.0


@dataclass
class LogRecord:
    """Eine Zeile der Aufzeichnung."""

    time: pd.Timestamp
    uptime_min: int
    bq_m3: float
    counts_previous: int
    counts_current: int

    def csv(self) -> str:
        return (f"{self.time.isoformat()},{self.uptime_min},{self.bq_m3:g},"
                f"{self.counts_previous},{self.counts_current}")


def record_from(status: DeviceStatus) -> LogRecord:
    """Zeile aus einem Status: Zeitpunkt ist das Ende des letzten 10-Minuten-Intervalls."""
    uptime = status.uptime_minutes
    end = (status.read_at - pd.Timedelta(minutes=uptime % 10)).floor("min")
    return LogRecord(end, uptime, status.latest, status.counts_previous,
                     int(status.raw.get("counts_current", 0)))


class LiveLogger:
    """Zeichnet ein Gerät auf (siehe Modulbeschreibung).

    Args:
        backend: Bluetooth oder Simulator.
        address: Adresse des Geräts.
        path: Zieldatei; wird angelegt oder fortgesetzt.
        poll_s: Abstand der Abfragen in Sekunden (der Simulator darf schneller laufen).
        on_record: Wird mit jeder neuen Zeile aufgerufen.
        on_error: Wird mit jeder Fehlermeldung aufgerufen.
        sleep: Wartefunktion für Tests; ohne sie wartet der Logger bis zur nächsten Abfrage
            oder bis zum Stopp.
    """

    def __init__(self, backend: Backend, address: str, path: str | Path,
                 poll_s: float = DEFAULT_POLL_S,
                 on_record: Callable[[LogRecord], None] | None = None,
                 on_error: Callable[[str], None] | None = None,
                 sleep: Callable[[float], Awaitable[None]] | None = None) -> None:
        self.backend, self.address, self.path = backend, address, Path(path)
        self.poll_s = poll_s
        self.on_record = on_record or (lambda record: None)
        self.on_error = on_error or (lambda message: None)
        self.sleep = sleep
        self.records: list[LogRecord] = []
        #: Der zuletzt gelesene Status, auch wenn er keine neue Zeile ergab
        self.last_status: DeviceStatus | None = None
        self.errors = 0
        self._last_slot: int | None = None
        self._last_time: pd.Timestamp | None = None
        self._last_uptime: int | None = None
        self._resume()

    def _resume(self) -> None:
        if not self.path.exists() or self.path.stat().st_size == 0:
            return
        frame = _read_frame(self.path.read_text(encoding="utf-8"), self.path.name)
        if len(frame):
            self._last_time = pd.Timestamp(frame["time_utc"].iloc[-1])
            self._last_uptime = int(frame["uptime_min"].iloc[-1])
            self._last_slot = self._last_uptime // 10

    def _write(self, text: str) -> None:
        new = not self.path.exists() or self.path.stat().st_size == 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            if new:
                handle.write(f"{HEADER}\n# address: {self.address}\n")
            handle.write(text)

    async def poll_once(self) -> LogRecord | None:
        """Eine Abfrage. Liefert die neue Zeile oder ``None`` (kein neues Intervall, Fehler)."""
        try:
            async with self.backend.client(self.address) as client:
                raw = await client.status()
                # Erst nach dem Lesen: Über Bluetooth dauert der Status einige Sekunden.
                status = DeviceStatus(self.backend.now(), raw)
        except RadonlabError as error:
            self.errors += 1
            self.on_error(str(error))
            return None
        self.last_status = status
        record = record_from(status)
        slot = record.uptime_min // 10
        lines = ""
        if self._last_uptime is None and (not self.path.exists()
                                          or self.path.stat().st_size == 0):
            lines += f"# serial: {status.serial}\n{COLUMNS}\n"
        elif self._last_uptime is not None and record.uptime_min < self._last_uptime:
            lines += f"# Neustart des Geräts erkannt vor {record.time.isoformat()}\n"
            self._last_slot = None
        if (record.uptime_min < SLOT_S / 60  # noch kein Intervall abgeschlossen
                or slot == self._last_slot
                or (self._last_time is not None and record.time <= self._last_time)):
            if lines:
                self._write(lines)
            self._last_uptime = record.uptime_min
            return None
        self._write(lines + record.csv() + "\n")
        self._last_slot, self._last_time = slot, record.time
        self._last_uptime = record.uptime_min
        self.records.append(record)
        self.on_record(record)
        return record

    async def run(self, stop: asyncio.Event, duration_s: float | None = None) -> None:
        """Fragt ab, bis ``stop`` gesetzt ist oder ``duration_s`` (Zeit der Anbindung) um ist."""
        begin = self.backend.now()
        while not stop.is_set():
            await self.poll_once()
            if duration_s is not None and \
                    (self.backend.now() - begin).total_seconds() >= duration_s:
                break
            if self.sleep is not None:
                await self.sleep(self.poll_s)
                continue
            try:
                await asyncio.wait_for(stop.wait(), timeout=self.poll_s)
            except TimeoutError:
                pass


def _read_frame(text: str, name: str) -> pd.DataFrame:
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    if not lines or not lines[0].startswith("time_utc"):
        raise FormatError(f"{name}: Keine radonlab-Live-Aufzeichnung.")
    frame = pd.read_csv(io.StringIO("\n".join(lines)))
    frame["time_utc"] = pd.to_datetime(frame["time_utc"], utc=True)
    return frame


def is_live_log(text: str) -> bool:
    return text.startswith(HEADER)


def read_live_log(text: str, name: str,
                  calibration: float = COUNTS_CPM_PER_PCI_L) -> list[Series]:
    """Liest eine Aufzeichnung als Gerätewert und Konzentration aus Impulsen (10 min).

    Jede Zeile kommt in das nächstgelegene 10-Minuten-Intervall seit der ersten Zeile, nie zwei
    Zeilen in dasselbe. Nach einem Neustart des Geräts liegen die Werte darum bis zu 5 min neben
    ihrer wahren Zeit, gehen aber nicht verloren.

    Raises:
        FormatError: Keine Aufzeichnung oder keine Zeilen.
    """
    frame = _read_frame(text, name).drop_duplicates("time_utc").sort_values("time_utc")
    if frame.empty:
        raise FormatError(f"{name}: Die Aufzeichnung enthält noch keine Werte.")
    first = frame["time_utc"].iloc[0]
    elapsed = (frame["time_utc"] - first).dt.total_seconds().to_numpy() / SLOT_S
    nearest = np.floor(elapsed + 0.5).astype(int)
    # Nach einem Neustart liegt das Raster der Laufzeit versetzt, bis zu 5 min neben dem alten.
    # Jede Zeile bekommt darum ein eigenes Intervall, mindestens eins nach dem der vorigen.
    order = np.arange(nearest.size)
    slots = np.maximum.accumulate(nearest - order) + order
    size = int(slots.max()) + 1
    device = np.full(size, np.nan)
    counts = np.full(size, np.nan)
    device[slots] = frame["bq_m3"].to_numpy(dtype=float)
    counts[slots] = frame["counts_previous"].to_numpy(dtype=float)
    anchor = TimeAnchor("start", first - pd.Timedelta(seconds=SLOT_S))
    serial = ""
    for line in text.splitlines():
        if line.startswith("# serial:"):
            serial = line.split(":", 1)[1].strip()
    metadata = {"format": "radonlab-live", "serial": serial, "model": "RD200"}
    name = name.removeprefix("live_") or name
    from_counts = counts * 37 / (calibration * SLOT_S / 60)
    return [
        # Der Gerätewert ist ein gleitendes Stundenmittel (alle 10 min neu), kein 10-min-Wert.
        Series(f"{name} live", device, SLOT_S, anchor=anchor,
               metadata={**metadata, "averaging_s": 3600}),
        Series(f"{name} Impulse", from_counts, SLOT_S, anchor=anchor,
               metadata={**metadata, "from_counts": True}),
    ]
