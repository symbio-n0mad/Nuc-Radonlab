"""Layout, das seine Elemente wie Text in Zeilen legt und bei Platzmangel umbricht.

Die Bedienleisten der Reiter nutzen es. So bestimmt nicht die Summe aller Felder die
Mindestbreite des Fensters, sondern nur das breiteste einzelne Feld. Nach dem Muster
„Flow Layout“ aus den Qt-Beispielen.
"""

from __future__ import annotations

from PySide6.QtCore import QMargins, QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QLayoutItem, QSizePolicy, QWidget


class FlowLayout(QLayout):
    """Ordnet Elemente nebeneinander und bricht um, wenn die Zeile voll ist."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._spacing = spacing
        self.setContentsMargins(QMargins(0, 0, 0, 0))

    # Wie QHBoxLayout, damit bestehender Code unverändert bleibt
    def addStretch(self, stretch: int = 0) -> None:  # noqa: N802 - Qt-Namen
        """Ohne Wirkung: Zeilen sind ohnehin linksbündig."""

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._arrange(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._visible():
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _visible(self) -> list[QLayoutItem]:
        return [item for item in self._items
                if not (item.widget() is not None and item.widget().isHidden())]

    def _arrange(self, rect: QRect, apply: bool) -> int:
        """Legt die Elemente an; gibt die benötigte Höhe zurück."""
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y, line_height = area.x(), area.y(), 0
        for item in self._visible():
            hint = item.sizeHint()
            width = min(hint.width(), max(area.width(), item.minimumSize().width()))
            height = hint.height()
            widget = item.widget()
            if widget is not None and widget.sizePolicy().hasHeightForWidth():
                height = max(height, widget.heightForWidth(width))
            if x > area.x() and x + width > area.right() + 1:
                x, y = area.x(), y + line_height + self._spacing
                line_height = 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), QSize(width, height)))
            x += width + self._spacing
            line_height = max(line_height, height)
        return y + line_height - rect.y() + margins.bottom()


def labeled(label: QWidget, widget: QWidget) -> QWidget:
    """Hält Beschriftung und Feld zusammen, damit der Umbruch sie nicht trennt."""
    from PySide6.QtWidgets import QHBoxLayout

    box = QWidget()
    box.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(label)
    row.addWidget(widget)
    return box
