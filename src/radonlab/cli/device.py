"""Befehl ``device``: Geräte suchen, Status und Historie lesen, einstellen, aufzeichnen.

Ohne Adresse gelten die Aktionen für alle gefundenen Geräte. ``--simulate`` nimmt simulierte
Geräte statt Bluetooth (Anzahl mit ``--devices``, siehe :mod:`radonlab.device.simulator`). Mit
``--speed`` läuft deren Zeit schneller, etwa ``--speed 600`` (ein 10-Minuten-Wert je Sekunde).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

import pandas as pd

from radonlab.cli.patterns import unique_path
from radonlab.core.durations import parse_duration_h
from radonlab.core.errors import RadonlabError
from radonlab.core.series import DEFAULT_TZ
from radonlab.device.base import ALARM_INTERVALS, Backend
from radonlab.device.logger import DEFAULT_POLL_S, LiveLogger, LogRecord
from radonlab.device.reads import find_reads
from radonlab.device.service import (
    beep,
    format_status,
    read_history,
    read_status,
    set_alarm,
    set_unit,
    split_history,
    write_ftlab,
)


def make_backend(simulate: int = 0, speed: float = 1.0, adapter: str | None = None) -> Backend:
    """Simulator mit ``simulate`` Geräten oder, bei 0, Bluetooth."""
    if simulate:
        from radonlab.device.simulator import SimClock, SimulatorBackend, demo_devices

        clock = SimClock(speed=speed)
        return SimulatorBackend(demo_devices(clock.now(), simulate), clock)
    from radonlab.device.bluetooth import BluetoothBackend

    return BluetoothBackend(adapter)


async def _devices(backend: Backend, wanted: list[str], timeout: float) -> dict[str, str]:
    """Adresse → Seriennummer (oder Adresse) der gewünschten bzw. aller gefundenen Geräte."""
    found = {} if wanted else {device.address: device.serial
                               for device in await backend.discover(timeout)}
    if wanted:
        return {address: address for address in wanted}
    if not found:
        raise RadonlabError("Kein RadonEYE gefunden. Ist Bluetooth an und das Gerät in der Nähe?")
    return found


def _is_folder(output: str | None) -> bool:
    """Ist ``-o`` der Historie ein Ordner? Ja: vorhanden, mit / am Ende oder ohne Endung."""
    if output is None:
        return True
    path = Path(output)
    return path.is_dir() or output.endswith(("/", "\\")) or not path.suffix


def log_name(label: str, when: pd.Timestamp, tz: str = DEFAULT_TZ) -> str:
    """Dateiname einer Aufzeichnung, etwa ``live_SN0489_2025-03-04.csv``.

    ``label`` ist die Seriennummer oder, wenn unbekannt, die Adresse (ohne Doppelpunkte).
    """
    return f"live_{label.replace(':', '')}_{when.tz_convert(tz):%Y-%m-%d}.csv"


async def _run(args: argparse.Namespace) -> None:
    backend = make_backend(args.devices if args.simulate else 0, args.speed, args.adapter)
    action = args.action
    if action == "scan":
        for device in await backend.discover(args.timeout):
            print(f"{device.address}\t{device.name}")
        return
    devices = await _devices(backend, args.addresses, args.timeout)
    addresses = list(devices)
    if action == "history" and len(addresses) > 1 and not _is_folder(args.output):
        raise RadonlabError(f"-o {args.output}: Bei mehreren Geräten muss das Ziel ein Ordner "
                            "sein.")
    if action == "log":
        await _log(args, backend, devices)
        return
    for address in addresses:
        if action == "status":
            status = await read_status(backend, address)
            print(f"{address}:")
            print("\n".join("  " + line for line in format_status(status, args.tz)))
        elif action == "history":
            series, status = await read_history(backend, address)
            target = Path(args.output or ".")
            if _is_folder(args.output):
                target.mkdir(parents=True, exist_ok=True)
                serial = str(series.metadata.get("serial", ""))[-4:]
                target = target / f"SN{serial}_{series.end_time.tz_convert(args.tz):%Y-%m-%d}.txt"
            path = write_ftlab(series, unique_path(target), args.tz)
            end = series.end_time.tz_convert(args.tz)
            print(f"{address}: {len(series)} Stundenwerte bis {end:%d.%m.%Y %H:%M} → {path}")
            parts = split_history(series, status,
                                  find_reads(path.parent, status.serial, exclude=path), args.tz)
            if len(parts) > 1:
                print(f"{address}: Neustart erkannt, Uhrzeiten aus früheren Auslesungen im "
                      f"Ordner {path.parent}:")
                for part in parts:
                    first = part.start_time.tz_convert(args.tz)
                    last = part.end_time.tz_convert(args.tz)
                    print(f"  {len(part)} Werte, {first:%d.%m.%Y %H:%M} bis {last:%d.%m.%Y %H:%M}")
            for part in parts:
                for note in part.notes:
                    print(f"Hinweis: {note}", file=sys.stderr)
        elif action == "beep":
            await beep(backend, address)
            print(f"{address}: gepiept")
        elif action == "unit":
            await set_unit(backend, address, args.unit_value)
            print(f"{address}: Anzeige in {args.unit_value}")
        elif action == "alarm":
            enabled = not args.off
            if enabled and args.level is None:
                raise RadonlabError("Für den Alarm wird --level gebraucht (oder --off).")
            await set_alarm(backend, address, enabled, args.level or 0.0, args.alarm_unit,
                            args.interval)
            print(f"{address}: Alarm {'an' if enabled else 'aus'}")


async def _log(args: argparse.Namespace, backend: Backend, devices: dict[str, str]) -> None:
    folder = args.output or Path(".")
    folder.mkdir(parents=True, exist_ok=True)
    stop = asyncio.Event()
    duration = None if args.duration is None else args.duration * 3600

    def printer(address: str):
        def show(record: LogRecord) -> None:
            local = record.time.tz_convert(args.tz)
            print(f"{local:%d.%m. %H:%M}  {address}  {record.bq_m3:6.0f} Bq/m³  "
                  f"{record.counts_previous:3d} Impulse", flush=True)
        return show

    loggers = []
    for address, label in devices.items():
        path = folder / log_name(label, backend.now(), args.tz)
        print(f"{address} → {path}", file=sys.stderr)
        loggers.append(LiveLogger(backend, address, path, args.poll, on_record=printer(address),
                                  on_error=lambda message: print(f"Fehler: {message}",
                                                                 file=sys.stderr)))
    await asyncio.gather(*(logger.run(stop, duration) for logger in loggers))


def _duration(text: str) -> float:
    try:
        return parse_duration_h(text)
    except RadonlabError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def add_command(commands) -> None:
    """Hängt den Befehl ``device`` an den Parser."""
    device = commands.add_parser(
        "device", help="Geräte: suchen, Status, Historie, Einstellungen, Aufzeichnung",
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    device.add_argument("--simulate", action="store_true",
                        help="Simulierte Geräte statt Bluetooth")
    device.add_argument("--devices", type=int, default=2, metavar="N",
                        help="Anzahl simulierter Geräte (Standard 2)")
    device.add_argument("--speed", type=float, default=1.0,
                        help="Zeitraffer des Simulators, z. B. 600")
    device.add_argument("--adapter", help="Bluetooth-Adapter, etwa hci0 (Linux)")
    device.add_argument("--timeout", type=float, default=10.0, help="Suchdauer in Sekunden")
    device.add_argument("--tz", default=DEFAULT_TZ)
    actions = device.add_subparsers(dest="action", required=True)
    actions.add_parser("scan", help="Geräte in der Nähe suchen")
    for name, text in (("status", "Status lesen"), ("beep", "Piepen lassen")):
        actions.add_parser(name, help=text).add_argument("addresses", nargs="*",
                                                         metavar="ADRESSE")
    history = actions.add_parser("history", help="Historie lesen und als FTLAB-Datei speichern")
    history.add_argument("addresses", nargs="*", metavar="ADRESSE")
    history.add_argument("-o", "--output",
                         help="Datei (mit Endung, etwa .txt) oder Ordner (vorhanden, mit / am "
                              "Ende oder ohne Endung; Standard: aktueller Ordner)")
    unit = actions.add_parser("unit", help="Anzeigeeinheit setzen")
    unit.add_argument("unit_value", choices=["bq/m3", "pci/l"])
    unit.add_argument("addresses", nargs="*", metavar="ADRESSE")
    alarm = actions.add_parser("alarm", help="Alarm einstellen")
    alarm.add_argument("addresses", nargs="*", metavar="ADRESSE")
    alarm.add_argument("--level", type=float, help="Alarmschwelle")
    alarm.add_argument("--unit", dest="alarm_unit", choices=["bq/m3", "pci/l"], default="bq/m3")
    alarm.add_argument("--interval", type=int, choices=ALARM_INTERVALS, default=60,
                       help="Wiederholung in Minuten")
    alarm.add_argument("--off", action="store_true", help="Alarm ausschalten")
    log = actions.add_parser("log", help="10-Minuten-Werte fortlaufend aufzeichnen (Strg+C "
                                         "beendet)")
    log.add_argument("addresses", nargs="*", metavar="ADRESSE")
    log.add_argument("-o", "--output", type=Path, help="Ordner für die CSV-Dateien")
    log.add_argument("--poll", type=float, default=DEFAULT_POLL_S,
                     help=f"Abstand der Abfragen in Sekunden (Standard {DEFAULT_POLL_S:g})")
    log.add_argument("--duration", type=_duration, metavar="DAUER",
                     help="Nach dieser Zeit beenden, z. B. 2h (beim Simulator simulierte Zeit)")


def run(args: argparse.Namespace) -> None:
    """Führt den Befehl aus; Strg+C beendet eine Aufzeichnung sauber."""
    try:
        asyncio.run(_run(args))
    except KeyboardInterrupt:
        print("Beendet.", file=sys.stderr)
