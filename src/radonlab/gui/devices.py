"""Andockfenster „Geräte“: suchen, Status, Historie, Einstellungen und Live-Aufzeichnung.

Bluetooth arbeitet mit ``asyncio``. Damit die Oberfläche nicht hängt, läuft eine eigene
Ereignisschleife in einem Hintergrund-Thread (:class:`AsyncThread`). Ergebnisse kommen über ein
Qt-Signal zurück in den Hauptthread.

Verbindung und Status
---------------------

Jeder Befehl braucht etwa 1 s, das Verbinden 6 bis 16 s (siehe :mod:`radonlab.device.bluetooth`).
Darum hält die Oberfläche Verbindungen offen (Menü Werkzeuge, „Geräteverbindung offen halten“);
dann kommt der Status in etwa 2 s. Solange radonlab verbunden ist, kommt die Handy-App nicht an
das Gerät. Ausschalten trennt sofort.

Außerdem fragt sie den Status aller gefundenen Geräte im Hintergrund ab, gleich nach der Suche
und dann alle 10 Minuten (abschaltbar im selben Menü). „Status“ zeigt sofort den gemerkten Stand
mit seinem Alter und liest nur nach, was sich seither geändert hat. Auch eine laufende
Aufzeichnung erneuert den gemerkten Stand.

Aufzeichnungen landen als CSV im Ordner ``~/radonlab/live`` (Einstellung ``log_dir``).
Jede neue Zeile aktualisiert zwei Reihen im Arbeitsbereich: den Gerätewert und die
Konzentration aus den Impulsen (siehe :mod:`radonlab.device.logger`). Geladene Historien werden
dort ebenfalls als FTLAB-Datei abgelegt, damit die Rohdaten erhalten bleiben.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Coroutine
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from radonlab.analysis.saturation import mark_saturation
from radonlab.cli.device import log_name
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.device.base import ALARM_INTERVALS, Backend, DeviceInfo, DeviceStatus
from radonlab.device.logger import DEFAULT_POLL_S, LiveLogger, LogRecord, read_live_log
from radonlab.device.reads import find_reads
from radonlab.device.service import (
    apply_settings,
    beep,
    format_status,
    read_history,
    read_status,
    split_history,
    write_ftlab,
)
from radonlab.gui.settings import Settings
from radonlab.gui.workspace import Workspace

#: Zeitraffer des Simulators in der Oberfläche: ein 10-Minuten-Wert alle 10 Sekunden.
SIM_SPEED = 60.0
#: Abstand der Statusabfragen im Hintergrund (das Gerät erneuert seinen Wert alle 10 min).
BACKGROUND_S = 600.0
#: Ein gemerkter Status, der jünger ist, wird bei „Status“ nicht nachgelesen.
FRESH_S = 60.0


def default_log_dir() -> Path:
    return Path.home() / "radonlab" / "live"


class AsyncThread(QObject):
    """Ereignisschleife in einem Hintergrund-Thread; Ergebnisse kommen im Hauptthread an."""

    _finished = Signal(object, object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self.loop.run_forever, daemon=True,
                                        name="radonlab-devices")
        self._thread.start()
        self._finished.connect(lambda callback, value: callback(value))

    def submit(self, coroutine: Coroutine, on_done: Callable | None = None,
               on_error: Callable[[str], None] | None = None) -> None:
        """Führt ``coroutine`` aus und ruft danach ``on_done`` oder ``on_error`` auf."""
        if not self._thread.is_alive():  # schon beendet, etwa beim zweiten Schließen
            coroutine.close()
            return
        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)

        def finished(done) -> None:
            try:
                value = done.result()
            except RadonlabError as error:
                if on_error is not None:
                    self._finished.emit(on_error, str(error))
                return
            except Exception as error:  # Bluetooth-Stapel: alles melden, nichts verschlucken
                if on_error is not None:
                    self._finished.emit(on_error, f"{type(error).__name__}: {error}")
                return
            if on_done is not None:
                self._finished.emit(on_done, value)

        future.add_done_callback(finished)

    def call(self, function: Callable[[], None]) -> None:
        """Ruft ``function`` im Hauptthread auf (aus dem Hintergrund-Thread heraus)."""
        self._finished.emit(lambda _value: function(), None)

    def stop(self, timeout: float = 5.0) -> None:
        """Lässt laufende Aufgaben auslaufen (höchstens ``timeout``) und beendet die Schleife."""
        if not self._thread.is_alive():
            return

        async def drain() -> None:
            tasks = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
            if tasks:
                await asyncio.wait(tasks, timeout=timeout)

        try:
            asyncio.run_coroutine_threadsafe(drain(), self.loop).result(timeout=timeout + 1)
        except Exception:  # noqa: BLE001 - beim Beenden zählt nur, dass es endet
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=timeout)


class SettingsDialog(QDialog):
    """Anzeigeeinheit und Alarm eines Geräts."""

    def __init__(self, status: dict | None, lang: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("dev_settings_title", lang))
        self.unit = QComboBox()
        self.unit.addItem("Bq/m³", "bq/m3")
        self.unit.addItem("pCi/L", "pci/l")
        self.enabled = QCheckBox(tr("dev_alarm_on", lang))
        self.level = QDoubleSpinBox()
        self.level.setRange(0, 3700)
        self.level.setDecimals(0)
        self.level.setSuffix(" Bq/m³")
        self.interval = QComboBox()
        for minutes in ALARM_INTERVALS:
            self.interval.addItem(f"{minutes} min", minutes)
        status = status or {}
        self.unit.setCurrentIndex(max(self.unit.findData(status.get("display_unit")), 0))
        self.enabled.setChecked(bool(status.get("alarm_enabled", False)))
        self.level.setValue(float(status.get("alarm_level_bq_m3", 300.0)))
        self.interval.setCurrentIndex(
            max(self.interval.findData(status.get("alarm_interval_minutes", 60)), 0))
        form = QFormLayout()
        form.addRow(tr("dev_unit", lang), self.unit)
        form.addRow(self.enabled)
        form.addRow(tr("dev_alarm_level", lang), self.level)
        form.addRow(tr("dev_alarm_interval", lang), self.interval)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)


class DevicePanel(QWidget):
    """Geräte suchen und bedienen (siehe Modulbeschreibung).

    Args:
        backend_factory: Liefert die Anbindung zu „Simulator an/aus“; austauschbar für Tests.
    """

    def __init__(self, workspace: Workspace, settings: Settings,
                 backend_factory: Callable[[bool], Backend] | None = None, parent=None) -> None:
        super().__init__(parent)
        self.workspace, self.settings = workspace, settings
        self.backend_factory = backend_factory or _default_backend
        self.runner = AsyncThread(self)
        self.backend: Backend | None = None
        #: Zuletzt gelesener Status je Adresse (auch aus Hintergrund und Aufzeichnung)
        self.statuses: dict[str, DeviceStatus] = {}
        #: Adressen mit laufender Hintergrundabfrage und solche, deren letzte fehlschlug
        self._polling: set[str] = set()
        self._poll_failed: set[str] = set()
        #: Adresse → Seriennummer aus dem Bluetooth-Namen
        self.labels: dict[str, str] = {}
        #: Laufende Aufzeichnungen: Adresse → (Logger, Stopp-Ereignis, Schlüssel der Reihen)
        self.loggers: dict[str, tuple[LiveLogger, asyncio.Event, list[int]]] = {}

        self.simulate = QCheckBox()
        self.simulate.setChecked(settings.get("device_simulate") == "1")
        self.simulate.toggled.connect(self._simulate_toggled)
        self.scan_button = QPushButton()
        self.list = QListWidget()
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(500)
        self.buttons = {key: QPushButton() for key in
                        ("dev_status", "dev_beep", "dev_history", "dev_settings", "dev_log")}
        grid = QGridLayout()
        for index, button in enumerate(self.buttons.values()):
            grid.addWidget(button, index // 2, index % 2)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.simulate)
        layout.addWidget(self.scan_button)
        layout.addWidget(self.list, 1)
        layout.addLayout(grid)
        layout.addWidget(self.output, 1)

        self.scan_button.clicked.connect(self.scan)
        self.buttons["dev_status"].clicked.connect(self.show_status)
        self.buttons["dev_beep"].clicked.connect(self.beep)
        self.buttons["dev_history"].clicked.connect(self.load_history)
        self.buttons["dev_settings"].clicked.connect(self.edit_settings)
        self.buttons["dev_log"].clicked.connect(self.toggle_log)
        self.list.currentItemChanged.connect(lambda *_: self._enable())

        self.act_keep_open = QAction(self, checkable=True)
        self.act_keep_open.setData("act_dev_keep_open")
        self.act_keep_open.setChecked(settings.get("device_keep_open") == "1")
        self.act_keep_open.toggled.connect(self._keep_open_toggled)
        self.act_background = QAction(self, checkable=True)
        self.act_background.setData("act_dev_background")
        self.act_background.setChecked(settings.get("device_background") == "1")
        self.act_background.toggled.connect(self._background_toggled)
        self.background_timer = QTimer(self, interval=int(BACKGROUND_S * 1000))
        self.background_timer.timeout.connect(self.poll_background)
        if self.act_background.isChecked():
            self.background_timer.start()
        self.retranslate()

    # Hilfen
    @property
    def lang(self) -> str:
        return self.settings.language

    def log_dir(self) -> Path:
        text = self.settings.get("log_dir")
        return Path(text) if text else default_log_dir()

    def _backend(self) -> Backend:
        if self.backend is None:
            self.backend = self.backend_factory(self.simulate.isChecked())
            self.backend.keep_open = self.act_keep_open.isChecked()
        return self.backend

    def _simulate_toggled(self, checked: bool) -> None:
        self.settings.set("device_simulate", "1" if checked else "0")
        self.stop_all()
        self._disconnect()
        self.backend = None
        self.statuses.clear()
        self.list.clear()
        self._enable()

    def selected(self) -> str | None:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def message(self, text: str) -> None:
        self.output.appendPlainText(text)

    def _error(self, text: str) -> None:
        self.message(f"{tr('dev_error', self.lang)}: {text}")
        self._enable()

    def _enable(self) -> None:
        chosen = self.selected() is not None
        for button in self.buttons.values():
            button.setEnabled(chosen)
        logging = self.selected() in self.loggers
        self.buttons["dev_log"].setText(tr("dev_log_stop" if logging else "dev_log_start",
                                           self.lang))

    def _disconnect(self) -> None:
        if self.backend is not None:
            self.runner.submit(self.backend.close(), None, self._error)

    def _keep_open_toggled(self, checked: bool) -> None:
        self.settings.set("device_keep_open", "1" if checked else "0")
        if self.backend is not None:
            self.backend.keep_open = checked
            if not checked:
                self._disconnect()
                self.message(tr("dev_disconnected", self.lang))

    def _background_toggled(self, checked: bool) -> None:
        self.settings.set("device_background", "1" if checked else "0")
        if checked:
            self.background_timer.start()
            self.poll_background()
        else:
            self.background_timer.stop()

    def _addresses(self) -> list[str]:
        return [self.list.item(row).data(Qt.ItemDataRole.UserRole)
                for row in range(self.list.count())]

    def _reading(self, address: str) -> str:
        """Hinweis vor einem Zugriff: bei offener Verbindung geht es schneller."""
        backend = self._backend()
        return tr("dev_reading" if backend.is_open(address) else "dev_connecting", self.lang)

    def retranslate(self) -> None:
        for action in (self.act_keep_open, self.act_background):
            action.setText(tr(action.data(), self.lang))
            tip = tr(action.data().replace("act_", "tip_", 1), self.lang)
            action.setToolTip(tip)
            action.setStatusTip(tip)
        self.simulate.setText(tr("dev_simulator", self.lang))
        self.scan_button.setText(tr("dev_scan", self.lang))
        for key, button in self.buttons.items():
            button.setText(tr(key, self.lang))
        self._enable()

    # Aktionen
    def scan(self) -> None:
        self.message(tr("dev_searching", self.lang))
        self.scan_button.setEnabled(False)
        self.runner.submit(self._backend().discover(), self._found, self._scan_failed)

    def _scan_failed(self, text: str) -> None:
        self.scan_button.setEnabled(True)
        self._error(text)

    def _found(self, devices: list[DeviceInfo]) -> None:
        self.scan_button.setEnabled(True)
        current = self.selected()
        self.list.clear()
        for device in devices:
            item = QListWidgetItem(f"{device.name.strip()}\n{device.address}")
            item.setData(Qt.ItemDataRole.UserRole, device.address)
            self.labels[device.address] = device.serial
            self.list.addItem(item)
            if device.address == current:
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        self.message(tr("dev_found", self.lang, n=len(devices)))
        self._enable()
        if self.act_background.isChecked():
            self.poll_background()

    def _age(self, status: DeviceStatus) -> float:
        return (self._backend().now() - status.read_at).total_seconds()

    def poll_background(self) -> None:
        """Liest still den Status aller gefundenen Geräte, damit „Status“ sofort etwas zeigt."""
        if self.backend is None:
            return
        for address in self._addresses():
            if address in self._polling or address in self.loggers:
                continue  # eine Aufzeichnung liest ohnehin regelmäßig
            self._polling.add(address)

            def done(status, address=address) -> None:
                self._polling.discard(address)
                self._poll_failed.discard(address)
                self.statuses[address] = status

            def failed(text: str, address=address) -> None:
                self._polling.discard(address)
                if address not in self._poll_failed:  # nicht alle 10 min dieselbe Meldung
                    self._poll_failed.add(address)
                    self.message(tr("dev_background_failed", self.lang, error=text))

            self.runner.submit(read_status(self.backend, address), done, failed)

    def show_status(self) -> None:
        """Zeigt den gemerkten Stand sofort; ist er älter als eine Minute, liest es nach."""
        address = self.selected()
        if address is None:
            return
        tz = self.settings.tz
        cached = self.statuses.get(address)
        if cached is not None:
            lines = format_status(cached, tz)
            self.message("\n".join(lines[:-1] + [tr(
                "dev_cached", self.lang, time=f"{cached.read_at.tz_convert(tz):%H:%M:%S}",
                minutes=f"{self._age(cached) / 60:.0f}")]))
            if self._age(cached) < FRESH_S:
                return

        def done(status) -> None:
            self.statuses[address] = status
            fresh = format_status(status, tz)
            if cached is None:
                self.message("\n".join(fresh))
                return
            changed = [line for line, old in zip(fresh[:-1], lines[:-1], strict=True)
                       if line != old]
            self.message("\n".join([fresh[-1]] + (changed or [tr("dev_unchanged", self.lang)])))

        self.message(self._reading(address))
        self.runner.submit(read_status(self._backend(), address), done, self._error)

    def beep(self) -> None:
        address = self.selected()
        if address is not None:
            self.message(self._reading(address))
            self.runner.submit(beep(self._backend(), address),
                               lambda _: self.message(tr("dev_beeped", self.lang)), self._error)

    def load_history(self) -> None:
        address = self.selected()
        if address is None:
            return
        self.message(tr("dev_reading_history", self.lang))

        def done(result) -> None:
            series, status = result
            self.statuses[address] = status
            folder = self.log_dir()
            folder.mkdir(parents=True, exist_ok=True)
            serial = str(series.metadata.get("serial", ""))[-4:]
            end = series.end_time.tz_convert(self.settings.tz)
            path = folder / f"SN{serial}_{end:%Y-%m-%d_%H%M}.txt"
            write_ftlab(series, path, self.settings.tz)
            series.source = path
            reads = find_reads(folder, status.serial, exclude=path)
            parts = split_history(series, status, reads, self.settings.tz)
            self.message(tr("dev_history_done", self.lang, n=len(series), path=str(path)))
            if len(parts) > 1:
                self.message(tr("dev_history_split", self.lang, n=len(parts)))
            for part in parts:
                part.source = path
                self.workspace.add_series(mark_saturation(part)[0])
                for note in part.notes:
                    self.message(note)

        self.runner.submit(read_history(self._backend(), address), done, self._error)

    def edit_settings(self) -> None:
        """Liest erst die jetzigen Einstellungen, damit der Dialog nichts Falsches vorgibt.

        Ein gemerkter Status genügt nicht: Die Handy-App kann sie inzwischen geändert haben, und
        „OK“ würde das überschreiben.
        """
        address = self.selected()
        if address is None:
            return

        def ready(status) -> None:
            self.statuses[address] = status
            self._settings_dialog(address)

        self.message(self._reading(address))
        self.runner.submit(read_status(self._backend(), address), ready, self._error)

    def _settings_dialog(self, address: str) -> None:
        status = self.statuses.get(address)
        dialog = SettingsDialog(status.raw if status is not None else None, self.lang, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        backend = self._backend()
        unit, enabled = dialog.unit.currentData(), dialog.enabled.isChecked()
        level, interval = dialog.level.value(), dialog.interval.currentData()

        def done(status) -> None:
            self.statuses[address] = status
            self.message(tr("dev_settings_done", self.lang))
            self.message(format_status(status, self.settings.tz)[4])  # Anzeige und Alarm

        self.message(self._reading(address))
        self.runner.submit(apply_settings(backend, address, unit, enabled, level, interval),
                           done, self._error)

    # Aufzeichnung
    def toggle_log(self) -> None:
        address = self.selected()
        if address is None:
            return
        if address in self.loggers:
            self.stop_log(address)
        else:
            self.start_log(address)
        self._enable()

    def start_log(self, address: str) -> None:
        backend = self._backend()
        # Beim Simulator mit Zeitraffer: zweimal je simuliertem 10-Minuten-Intervall abfragen.
        clock = getattr(backend, "clock", None)
        poll = DEFAULT_POLL_S if clock is None or clock.speed <= 0 else \
            min(max(300.0 / clock.speed, 0.2), DEFAULT_POLL_S)
        label = self.labels.get(address, address)
        path = self.log_dir() / log_name(label, backend.now(), self.settings.tz)

        def record(_record: LogRecord) -> None:
            self.runner.call(lambda: self._update_live(address))

        def error(text: str) -> None:
            self.runner.call(lambda: self.message(f"{tr('dev_error', self.lang)}: {text}"))

        logger = LiveLogger(backend, address, path, poll, on_record=record, on_error=error)
        stop = asyncio.Event()  # bindet sich erst beim Warten an die Schleife des Threads
        self.loggers[address] = (logger, stop, [])
        self.runner.submit(logger.run(stop), lambda _: self.message(
            tr("dev_log_stopped", self.lang, path=str(path))), self._error)
        self.message(tr("dev_log_started", self.lang, path=str(path)))

    def _update_live(self, address: str) -> None:
        """Liest die Aufzeichnung neu und aktualisiert ihre Reihen im Arbeitsbereich."""
        if address not in self.loggers:
            return
        logger, stop, keys = self.loggers[address]
        if logger.last_status is not None:
            self.statuses[address] = logger.last_status
        try:
            fresh = read_live_log(logger.path.read_text(encoding="utf-8"), logger.path.stem)
        except RadonlabError:
            return
        known = {entry.key for entry in self.workspace.entries()}
        if not keys or any(key not in known for key in keys):
            keys[:] = []
            for series in fresh:
                series.source = logger.path
                keys.append(self.workspace.add_series(series).key)
        else:
            for key, series in zip(keys, fresh, strict=True):
                series.source = logger.path
                self.workspace.replace_series(key, series)

    def stop_log(self, address: str) -> None:
        if address not in self.loggers:
            return
        _logger, stop, _keys = self.loggers.pop(address)
        self.runner.loop.call_soon_threadsafe(stop.set)

    def stop_all(self) -> None:
        for address in list(self.loggers):
            self.stop_log(address)

    def shutdown(self) -> None:
        """Beendet Aufzeichnungen, trennt und beendet die Ereignisschleife (beim Schließen)."""
        self.background_timer.stop()
        self.stop_all()
        self._disconnect()
        self.runner.stop()


def _default_backend(simulate: bool) -> Backend:
    if simulate:
        from radonlab.device.simulator import SimClock, SimulatorBackend, demo_devices

        clock = SimClock(speed=SIM_SPEED)
        return SimulatorBackend(demo_devices(clock.now(), 3), clock, delay=0.3)
    from radonlab.device.bluetooth import BluetoothBackend

    return BluetoothBackend()
