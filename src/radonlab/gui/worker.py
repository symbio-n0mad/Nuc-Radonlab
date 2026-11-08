"""Rechnungen im Hintergrund, damit das Fenster bedienbar bleibt.

:class:`TaskRunner` führt eine Funktion in einem Hintergrund-Thread aus und meldet das Ergebnis
im Hauptthread. Wird für denselben Schlüssel eine neue Aufgabe gestartet, verfällt das Ergebnis
der alten: So zeigt eine Ansicht nie veraltete Zahlen. Eine Aufgabe, die beim Start schon
veraltet ist, wird gar nicht erst gerechnet; das hält den Thread-Pool frei, wenn sich Daten
schnell ändern (etwa bei einer Live-Aufzeichnung) oder ein Fenster geschlossen wurde.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from radonlab.core.errors import RadonlabError


class _Signals(QObject):
    finished = Signal(str, int, object, str)


class _Task(QRunnable):
    def __init__(self, key: str, generation: int, function: Callable, signals: _Signals,
                 current: Callable[[str, int], bool]) -> None:
        super().__init__()
        self.key, self.generation, self.function, self.signals = key, generation, function, signals
        self.current = current

    def run(self) -> None:
        if not self.current(self.key, self.generation):
            return
        try:
            result, error = self.function(), ""
        except RadonlabError as exc:
            result, error = None, str(exc)
        except Exception as exc:  # noqa: BLE001 - Fehler sollen in der Oberfläche ankommen
            result, error = None, f"{type(exc).__name__}: {exc}"
        try:
            self.signals.finished.emit(self.key, self.generation, result, error)
        except RuntimeError:
            pass  # Fenster schon geschlossen: Das Ergebnis wird nicht mehr gebraucht.


class TaskRunner(QObject):
    """Startet Aufgaben und ruft ``on_done(result)`` bzw. ``on_error(text)`` im Hauptthread."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool.globalInstance()
        self._signals = _Signals()
        self._signals.finished.connect(self._finished)
        self._generation: dict[str, int] = {}
        self._callbacks: dict[str, tuple[Callable, Callable]] = {}
        self._cancelled = False

    def submit(self, key: str, function: Callable, on_done: Callable,
               on_error: Callable[[str], None]) -> None:
        generation = self._generation.get(key, 0) + 1
        self._generation[key] = generation
        self._callbacks[key] = (on_done, on_error)
        self._pool.start(_Task(key, generation, function, self._signals, self._is_current))

    def _is_current(self, key: str, generation: int) -> bool:
        return not self._cancelled and self._generation.get(key) == generation

    def cancel_all(self) -> None:
        """Verwirft alle wartenden Aufgaben, etwa beim Schließen des Fensters."""
        self._cancelled = True

    def busy(self) -> bool:
        """Wahr, solange noch Aufgaben laufen."""
        return self._pool.activeThreadCount() > 0

    def _finished(self, key: str, generation: int, result: object, error: str) -> None:
        if self._generation.get(key) != generation:
            return
        on_done, on_error = self._callbacks.pop(key)
        if error:
            on_error(error)
        else:
            on_done(result)
