"""Liste der geladenen Messreihen mit Sichtbarkeit, Farbe und Kurzinfo."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from radonlab.cli.report import format_duration
from radonlab.core.i18n import tr
from radonlab.gui.plot_view import entry_color
from radonlab.gui.settings import Settings
from radonlab.gui.workspace import Entry, Workspace
from radonlab.plotting.mpl import LIGHT, Theme

_KEY = Qt.ItemDataRole.UserRole


def color_icon(color: str, line: str = "solid") -> QIcon:
    """Kleines Farbfeld; gestrichelte Reihen bekommen eine Lücke im Feld."""
    pixmap = QPixmap(QSize(14, 14))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(1, 1, 12, 12, 3, 3)
    if line != "solid":
        painter.setBrush(Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.drawRect(6, 1, 2, 12)
    painter.end()
    return QIcon(pixmap)


class SeriesPanel(QWidget):
    """Messreihen-Liste. Häkchen schaltet die Sichtbarkeit, Doppelklick öffnet den Zeitanker.

    Signale:
        open_requested: Knopf „Öffnen“ gedrückt.
        anchor_requested(key), style_requested(key): Kontextmenü oder Doppelklick.
    """

    open_requested = Signal()
    anchor_requested = Signal(int)
    style_requested = Signal(int)

    def __init__(self, workspace: Workspace, settings: Settings, parent=None) -> None:
        super().__init__(parent)
        self.workspace, self.settings = workspace, settings
        self.theme: Theme = LIGHT
        self.list = QListWidget()
        self.list.setIconSize(QSize(14, 14))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.setAlternatingRowColors(True)
        # Lange Namen und Zeiträume umbrechen statt waagerecht zu rollen.
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.open_button = QPushButton()
        self.remove_button = QPushButton()
        buttons = QHBoxLayout()
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.remove_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.list)
        layout.addLayout(buttons)

        self.open_button.clicked.connect(self.open_requested)
        self.remove_button.clicked.connect(self.remove_selected)
        self.list.currentItemChanged.connect(self._current_changed)
        self.list.itemChanged.connect(self._item_changed)
        self.list.itemDoubleClicked.connect(
            lambda item: self.anchor_requested.emit(item.data(_KEY))
        )
        self.list.customContextMenuRequested.connect(self._context_menu)
        workspace.entries_changed.connect(self.rebuild)
        workspace.entry_updated.connect(self._update_item)
        settings.changed.connect(lambda _key: self.rebuild())
        self.retranslate()

    def retranslate(self) -> None:
        lang = self.settings.language
        self.open_button.setText(tr("act_open", lang))
        self.remove_button.setText(tr("act_remove", lang))
        self.rebuild()

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.rebuild()

    def _describe(self, entry: Entry) -> str:
        lang = self.settings.language
        series = entry.series
        count = tr("values_count", lang, n=len(series))
        if series.quantity != "radon":
            count += f" · {series.unit or series.quantity}"
        if series.anchor is None:
            return f"{entry.name}\n{count}\n{tr('no_anchor', lang)}"
        local_start = series.start_time.tz_convert(self.settings.tz)
        local_end = series.end_time.tz_convert(self.settings.tz)
        span = f"{local_start:%d.%m.%Y %H:%M} – {local_end:%d.%m.%Y %H:%M}"
        return f"{entry.name}\n{count} · {format_duration(series.duration_h)}\n{span}"

    def _fill(self, item: QListWidgetItem, entry: Entry) -> None:
        item.setText(self._describe(entry))
        item.setIcon(color_icon(entry_color(entry, self.theme), entry.style.line))
        item.setCheckState(Qt.CheckState.Checked if entry.style.visible
                           else Qt.CheckState.Unchecked)
        item.setToolTip("\n".join([str(entry.series.source or "")] + entry.series.notes))

    def rebuild(self) -> None:
        """Baut die Liste aus dem Arbeitsbereich neu auf."""
        self.list.blockSignals(True)
        self.list.clear()
        current = self.workspace.current_entry()
        for entry in self.workspace.entries():
            item = QListWidgetItem()
            item.setData(_KEY, entry.key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            self._fill(item, entry)
            self.list.addItem(item)
            if current is not None and entry.key == current.key:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        self.remove_button.setEnabled(bool(self.workspace.entries()))

    def _find(self, key: int) -> QListWidgetItem | None:
        for row in range(self.list.count()):
            if self.list.item(row).data(_KEY) == key:
                return self.list.item(row)
        return None

    def _update_item(self, key: int) -> None:
        item = self._find(key)
        if item is not None:
            self.list.blockSignals(True)
            self._fill(item, self.workspace.get(key))
            self.list.blockSignals(False)

    def _current_changed(self, item: QListWidgetItem | None, _previous) -> None:
        self.workspace.set_current(item.data(_KEY) if item is not None else None)

    def _item_changed(self, item: QListWidgetItem) -> None:
        visible = item.checkState() == Qt.CheckState.Checked
        key = item.data(_KEY)
        if self.workspace.get(key).style.visible != visible:
            self.workspace.set_visible(key, visible)

    def selected_key(self) -> int | None:
        item = self.list.currentItem()
        return item.data(_KEY) if item is not None else None

    def remove_selected(self) -> None:
        key = self.selected_key()
        if key is not None:
            self.workspace.remove(key)

    def _context_menu(self, position) -> None:
        item = self.list.itemAt(position)
        if item is None:
            return
        key, lang = item.data(_KEY), self.settings.language
        menu = QMenu(self)
        menu.addAction(tr("act_anchor", lang), lambda: self.anchor_requested.emit(key))
        menu.addAction(tr("act_style", lang), lambda: self.style_requested.emit(key))
        menu.addSeparator()
        menu.addAction(tr("act_remove", lang), lambda: self.workspace.remove(key))
        menu.exec(self.list.mapToGlobal(position))
