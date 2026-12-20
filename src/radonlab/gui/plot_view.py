"""Interaktiver Zeitverlauf aller sichtbaren Messreihen (pyqtgraph).

Bedienung mit der Maus:

* Mausrad: zoomen, linke Taste ziehen: verschieben, rechte Taste ziehen: Achsen strecken
* Die y-Achse passt sich beim Verschieben an den sichtbaren Ausschnitt an.
* Das Fadenkreuz zeigt Zeitpunkt und Werte aller Reihen unter dem Mauszeiger.
* **Umschalt + Ziehen** markiert einen Bereich. Seine Ränder lassen sich verschieben, ein
  Rechtsklick hinein öffnet die Aktionen (Ausschließen, Aussparen, Zoomen), Esc blendet ihn aus.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QSplitter, QVBoxLayout, QWidget

from radonlab.core.i18n import tr, weekday_names
from radonlab.core.quantities import RADON, axis_label
from radonlab.core.series import Flag, epoch_seconds
from radonlab.core.units import BQ_M3, convert
from radonlab.gui.settings import Settings
from radonlab.gui.time_axis import TimeAxis
from radonlab.gui.workspace import Entry, Workspace
from radonlab.plotting.gaps import AxisGaps
from radonlab.plotting.mpl import LIGHT, Theme
from radonlab.plotting.spec import PanelSpec, PlotSpec, _rolling_mean, stacked_timeseries_spec

_AXIS_WIDTH = 64
_DASH = {"solid": Qt.PenStyle.SolidLine, "dash": Qt.PenStyle.DashLine,
         "dot": Qt.PenStyle.DotLine}


def entry_color(entry: Entry, theme: Theme) -> str:
    """Farbe einer Reihe: eigene Farbe oder die ihres Platzes im Farbschema."""
    return entry.style.color or theme.series[entry.slot]


class _SelectViewBox(pg.ViewBox):
    """Ansicht, in der Umschalt + Ziehen einen Bereich markiert statt zu verschieben.

    Beim Rechtsklick merkt sie sich die Position, damit Einträge dort angelegt werden können.
    """

    region_drawn = Signal(float, float)
    context_position = (0.0, 0.0)

    def raiseContextMenu(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        point = self.mapSceneToView(event.scenePos())
        self.context_position = (point.x(), point.y())
        super().raiseContextMenu(event)

    def mouseDragEvent(self, event, axis=None) -> None:  # noqa: N802 - Qt-Namensschema
        shift = event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        if event.button() == Qt.MouseButton.LeftButton and shift:
            event.accept()
            start = self.mapSceneToView(event.buttonDownScenePos()).x()
            current = self.mapSceneToView(event.scenePos()).x()
            self.region_drawn.emit(start, current)
            return
        super().mouseDragEvent(event, axis)


class _Region(pg.LinearRegionItem):
    """Markierter Bereich; ein Rechtsklick hinein fordert das Aktionsmenü an."""

    menu_requested = Signal(object)

    def mouseClickEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            self.menu_requested.emit(event.screenPos().toPoint())
            return
        super().mouseClickEvent(event)


class _NoteItem(pg.TextItem):
    """Angeheftete Notiz; Rechtsklick fordert das Notizmenü an."""

    menu_requested = Signal(int, object)

    def __init__(self, index: int, text: str, theme: Theme) -> None:
        super().__init__(text, color=theme.text, anchor=(0, 1),
                         fill=pg.mkBrush(theme.surface), border=pg.mkPen(theme.grid))
        self.index = index

    def mouseClickEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            self.menu_requested.emit(self.index, event.screenPos().toPoint())


class TimeSeriesView(QWidget):
    """Zeitverlauf mit Fadenkreuz, Grenzwertlinien, Sättigung und Bereichsauswahl.

    Signale:
        cursor_text(str): Text zur Mausposition für die Statusleiste.
        region_visibility(bool): Der markierte Bereich wurde ein- oder ausgeblendet.
        region_menu(QPoint): Rechtsklick in den Bereich, an dieser Bildschirmposition.
        event_requested(float): „Ereignis hier eintragen“, Zeitpunkt in Sekunden (UTC).
        note_requested(float, float): „Notiz hier anheften“, Zeitpunkt und Wert (Anzeigeeinheit).
        note_menu(int, QPoint): Rechtsklick auf eine angeheftete Notiz.
    """

    cursor_text = Signal(str)
    region_visibility = Signal(bool)
    region_menu = Signal(object)
    event_requested = Signal(float)
    note_requested = Signal(float, float)
    note_menu = Signal(int, object)

    def __init__(self, workspace: Workspace, settings: Settings, parent=None) -> None:
        super().__init__(parent)
        self.workspace, self.settings = workspace, settings
        self.theme = LIGHT
        self.mode = "time"
        self.smoothing_h = 0.0
        self.hidden_names: list[str] = []
        self.main_kind = RADON  # Größe im oberen Feld; Notizen werden nur für Radon umgerechnet
        self._drawn: list[tuple[Entry, np.ndarray, np.ndarray]] = []
        self._items: list = []

        self.view_box = _SelectViewBox()
        self.plot = pg.PlotWidget(viewBox=self.view_box)
        self.item = self.plot.getPlotItem()
        self.item.showGrid(x=False, y=True, alpha=0.25)
        self.item.getViewBox().setAutoVisible(y=True)
        self.item.getAxis("left").setWidth(_AXIS_WIDTH)  # gleiche Breite: Zeitachsen fluchten
        self.legend = self.item.addLegend(offset=(10, 6))
        self.crosshair = pg.InfiniteLine(angle=90, movable=False)
        self.item.addItem(self.crosshair, ignoreBounds=True)
        self.region = _Region()
        self.region.setZValue(10)
        self.region.hide()
        self.item.addItem(self.region, ignoreBounds=True)
        self.region.menu_requested.connect(self.region_menu)
        self.view_box.region_drawn.connect(self._region_drawn)

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.hide()
        self.region_hint = QLabel()
        self.region_hint.setWordWrap(True)
        self.region_hint.hide()
        # Weitere Größen (Temperatur, Druck …) je in einem eigenen Feld darunter, x gekoppelt.
        self.extra = pg.GraphicsLayoutWidget()
        self.extra.hide()
        self.extra_plots: dict[str, pg.PlotItem] = {}
        self.extra_crosshairs: list[pg.InfiniteLine] = []
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(self.plot)
        self.splitter.addWidget(self.extra)
        self.splitter.setChildrenCollapsible(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.banner)
        layout.addWidget(self.region_hint)
        layout.addWidget(self.splitter)

        self._proxy = pg.SignalProxy(self.plot.scene().sigMouseMoved, rateLimit=30,
                                     slot=self._mouse_moved)
        self._extra_proxy = pg.SignalProxy(self.extra.scene().sigMouseMoved, rateLimit=30,
                                           slot=self._extra_mouse_moved)
        self._timer = QTimer(self, singleShot=True, interval=0)
        self._timer.timeout.connect(self.refresh)
        for signal in (workspace.entries_changed, workspace.entry_updated,
                       workspace.gaps_changed, workspace.current_changed,
                       workspace.diary_changed):
            signal.connect(self.schedule)
        menu = self.view_box.menu
        menu.addSeparator()
        self.act_event_here = menu.addAction("", self._event_here)
        self.act_note_here = menu.addAction("", self._note_here)
        self.retranslate()
        settings.changed.connect(self.schedule)
        self._set_axis()

    # Einstellungen
    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.plot.setBackground(theme.surface)
        self.extra.setBackground(theme.surface)
        for axis in ("left", "bottom"):
            self.item.getAxis(axis).setPen(theme.muted)
            self.item.getAxis(axis).setTextPen(theme.muted)
        self.crosshair.setPen(pg.mkPen(theme.muted, width=1, style=Qt.PenStyle.DotLine))
        self.region.setBrush(pg.mkBrush(QColor(theme.series[0]).lighter(110).name() + "30"))
        self.legend.setLabelTextColor(theme.text)
        self.schedule()

    def set_mode(self, mode: str) -> None:
        """``time`` für Datum und Uhrzeit, ``elapsed`` für Stunden seit Messbeginn."""
        if mode != self.mode:
            self.mode = mode
            self._set_axis()
            self.refresh()
            self.fit()

    def retranslate(self) -> None:
        lang = self.settings.language
        self.act_event_here.setText(tr("act_event_here", lang))
        self.act_note_here.setText(tr("act_note_here", lang))
        self.region_hint.setText(tr("region_hint", lang))

    def _context_seconds(self) -> float | None:
        if self.mode != "time":
            return None
        return float(self.gaps.expand([self.view_box.context_position[0]])[0])

    def _event_here(self) -> None:
        seconds = self._context_seconds()
        if seconds is not None:
            self.event_requested.emit(seconds)

    def _note_here(self) -> None:
        seconds = self._context_seconds()
        if seconds is not None:
            self.note_requested.emit(seconds, self.view_box.context_position[1])

    def set_smoothing(self, hours: float) -> None:
        self.smoothing_h = hours
        self.schedule()

    def schedule(self, *_args) -> None:
        """Fasst mehrere Änderungen zu einem Neuzeichnen zusammen."""
        self._timer.start()

    @property
    def gaps(self) -> AxisGaps:
        return AxisGaps(self.workspace.gaps if self.mode == "time" else ())

    def _set_axis(self) -> None:
        lang = self.settings.language
        if self.mode == "time":
            axis = TimeAxis(self.settings.tz, self.gaps, lang, caption=True)
        else:
            axis = pg.AxisItem("bottom")
            axis.setLabel(tr("axis_elapsed_h", lang))
        self.item.setAxisItems({"bottom": axis})
        axis.setPen(self.theme.muted)
        axis.setTextPen(self.theme.muted)

    # Zeichnen
    def _clear(self) -> None:
        for item in self._items:
            self.item.removeItem(item)
        self._items.clear()
        self.legend.clear()
        self._drawn.clear()

    def _add(self, item, target: pg.PlotItem | None = None) -> None:
        # Kurven mit Namen landen dabei automatisch in der Legende.
        if target is None or target is self.item:
            self.item.addItem(item)
            self._items.append(item)
        else:
            target.addItem(item)  # Felder darunter werden bei jedem Neuzeichnen ersetzt

    def _x_values(self, entry: Entry) -> tuple[np.ndarray, np.ndarray] | None:
        series = entry.series
        if self.mode == "elapsed":
            return series.elapsed_h, np.zeros(len(series), dtype=bool)
        if series.times is None:
            return None
        seconds = epoch_seconds(series.times)
        gaps = self.gaps
        return gaps.compress(seconds), gaps.hidden(seconds)

    def _build_extras(self, kinds: list[str]) -> None:
        """Legt je weiterer Größe ein Feld an, gekoppelt an die Zeitachse oben."""
        lang = self.settings.language
        was_visible = self.extra.isVisible()
        self.extra.clear()
        self.extra_plots, self.extra_crosshairs = {}, []
        for row, kind in enumerate(kinds):
            if self.mode == "time":
                axis = TimeAxis(self.settings.tz, self.gaps, lang)
            else:
                axis = pg.AxisItem("bottom")
            plot = self.extra.addPlot(row=row, col=0, axisItems={"bottom": axis})
            plot.setXLink(self.item)
            plot.showGrid(x=False, y=True, alpha=0.25)
            plot.getAxis("left").setWidth(_AXIS_WIDTH)
            plot.getViewBox().setAutoVisible(y=True)
            plot.addLegend(offset=(10, 4)).setLabelTextColor(self.theme.text)
            for side in ("left", "bottom"):
                plot.getAxis(side).setPen(self.theme.muted)
                plot.getAxis(side).setTextPen(self.theme.muted)
            crosshair = pg.InfiniteLine(angle=90, movable=False,
                                        pen=pg.mkPen(self.theme.muted, width=1,
                                                     style=Qt.PenStyle.DotLine))
            plot.addItem(crosshair, ignoreBounds=True)
            self.extra_crosshairs.append(crosshair)
            self.extra_plots[kind] = plot
        self.extra.setVisible(bool(kinds))
        if kinds and not was_visible:
            total = max(self.splitter.height(), 400)
            share = min(0.6, 0.22 * len(kinds))
            self.splitter.setSizes([int(total * (1 - share)), int(total * share)])

    def refresh(self) -> None:
        """Zeichnet alle sichtbaren Reihen neu; je Größe ein Feld, Radon oben."""
        lang = self.settings.language
        axis = self.item.getAxis("bottom")
        if isinstance(axis, TimeAxis):
            axis.configure(self.settings.tz, self.gaps, lang)
        self._clear()
        self.hidden_names = []
        current = self.workspace.current_entry()
        kinds: list[str] = []
        for entry in self.workspace.visible():
            if entry.series.quantity not in kinds:
                kinds.append(entry.series.quantity)
        kinds.sort(key=lambda key: key != "radon")
        main_kind = kinds[0] if kinds else "radon"
        self.main_kind = main_kind
        self._build_extras(kinds[1:])
        unit = self.settings.unit
        main_unit = unit
        for entry in self.workspace.visible():
            if entry.series.quantity == main_kind:
                main_unit = entry.series.display_unit(unit)
                break
        self.item.setLabel("left", axis_label(main_kind, main_unit, lang))

        for entry in self.workspace.visible():
            xs = self._x_values(entry)
            if xs is None:
                self.hidden_names.append(entry.name)
                continue
            x, hidden = xs
            series = entry.series
            target = self.item if series.quantity == main_kind else \
                self.extra_plots[series.quantity]
            own_unit = series.display_unit(unit)
            if target is not self.item:
                target.setLabel("left", axis_label(series.quantity, own_unit, lang))
            values = series.values_in(own_unit)
            excluded = (series.flags & (Flag.EXCLUDED | Flag.INVALID)) != 0
            y = np.where(excluded | hidden, np.nan, values)
            color = entry_color(entry, self.theme)
            emphasis = 0.6 if current is not None and entry.key == current.key else 0.0
            width = entry.style.width + emphasis
            style = _DASH.get(entry.style.line, Qt.PenStyle.SolidLine)

            if self.smoothing_h > 0:
                raw = QColor(color)
                raw.setAlpha(90)
                self._add_curve(x, y, pg.mkPen(raw, width=0.8), target=target)
                smooth = _rolling_mean(y, series.step_h, self.smoothing_h)
                curve = self._add_curve(x, smooth, pg.mkPen(color, width=width + 0.6, style=style),
                                        entry.name, target)
            else:
                curve = self._add_curve(x, y, pg.mkPen(color, width=width, style=style),
                                        entry.name, target)
            curve.setZValue(5 if emphasis else 3)
            if excluded.any():
                ghost = np.where(excluded & ~hidden, values, np.nan)
                self._add_curve(x, ghost, pg.mkPen(self.theme.muted, width=0.8,
                                                   style=Qt.PenStyle.DotLine), target=target)
            self._add_saturation(series, x, target)
            self._drawn.append((entry, x, values))

        for limit in self.settings.thresholds if main_kind == "radon" else ():
            level = convert(limit, BQ_M3, unit)
            line = pg.InfiniteLine(
                pos=level, angle=0, movable=False,
                pen=pg.mkPen(self.theme.muted, width=1, style=Qt.PenStyle.DashLine),
                label=f"{level:g} {unit}",
                labelOpts={"position": 0.97, "color": self.theme.muted,
                           "anchors": [(1, 1), (1, 1)]},
            )
            self.item.addItem(line, ignoreBounds=True)
            self._items.append(line)
        if self.mode == "time":
            for cut in self.gaps.cuts():
                marker = pg.InfiniteLine(pos=cut, angle=90, movable=False,
                                         pen=pg.mkPen(self.theme.muted, width=2,
                                                      style=Qt.PenStyle.DotLine))
                self.item.addItem(marker, ignoreBounds=True)
                self._items.append(marker)
            self._add_diary(unit)
        self.act_event_here.setEnabled(self.mode == "time")
        self.act_note_here.setEnabled(self.mode == "time")

        if self.hidden_names and self.mode == "time":
            self.banner.setText(tr("hidden_unanchored", lang, names=", ".join(self.hidden_names)))
            self.banner.show()
        else:
            self.banner.hide()

    def _add_diary(self, unit: str) -> None:
        """Tagebuch als violette Linien und Flächen, angeheftete Notizen als Textkästen."""
        color = QColor(self.theme.series[6])
        fill = QColor(color)
        fill.setAlpha(28)
        gaps = self.gaps
        for event in self.workspace.events:
            start, end = event.seconds()
            x0 = float(gaps.compress([start])[0])
            line = pg.InfiniteLine(
                pos=x0, angle=90, movable=False,
                pen=pg.mkPen(color, width=1, style=Qt.PenStyle.DashLine),
                label=event.label(),
                labelOpts={"position": 0.97, "color": color, "anchors": [(0, 0), (0, 0)]},
            )
            line.setToolTip(event.text or event.label())
            self.item.addItem(line, ignoreBounds=True)
            self._items.append(line)
            if end is not None:
                x1 = float(gaps.compress([end])[0])
                span = pg.LinearRegionItem(values=(x0, x1), movable=False, brush=fill,
                                           pen=pg.mkPen(None))
                span.setZValue(-6)
                self.item.addItem(span, ignoreBounds=True)
                self._items.append(span)
        for index, note in enumerate(self.workspace.annotations):
            x = float(gaps.compress([note.time.timestamp()])[0])
            y = float(convert(note.value, BQ_M3, unit)) if self.main_kind == RADON \
                else float(note.value)
            dot = pg.ScatterPlotItem([x], [y], size=7, brush=pg.mkBrush(self.theme.text),
                                     pen=pg.mkPen(None))
            label = _NoteItem(index, note.text, self.theme)
            label.setPos(x, y)
            label.menu_requested.connect(self.note_menu)
            for item in (dot, label):
                item.setZValue(20)
                self.item.addItem(item, ignoreBounds=True)
                self._items.append(item)

    def _add_curve(self, x, y, pen, name: str | None = None, target=None):
        curve = pg.PlotDataItem(x, y, pen=pen, connect="finite", name=name)
        self._add(curve, target)
        # Erst nach dem Einfügen setzen, sonst findet pyqtgraph die Ansicht noch nicht.
        curve.setDownsampling(auto=True, method="peak")
        curve.setClipToView(True)
        return curve

    def _add_saturation(self, series, x: np.ndarray, target=None) -> None:
        saturated = (series.flags & Flag.SATURATED) != 0
        if not saturated.any():
            return
        edges = np.flatnonzero(np.diff(np.concatenate(([0], saturated.astype(int), [0]))))
        brush = QColor(self.theme.band)
        brush.setAlpha(140)
        # Die Fläche deckt die Messintervalle ab; ein einzelner gesättigter Wert bliebe sonst
        # eine unsichtbare Fläche ohne Breite.
        step = series.step_s if self.mode == "time" else series.step_h
        begin = x - step if series.stamp_at == "interval_end" else x
        for first, stop in zip(edges[::2], edges[1::2], strict=True):
            band = pg.LinearRegionItem(values=(begin[first], begin[stop - 1] + step),
                                       movable=False,
                                       brush=brush, pen=pg.mkPen(None))
            band.setZValue(-5)
            if target is None or target is self.item:
                self.item.addItem(band, ignoreBounds=True)
                self._items.append(band)
            else:
                target.addItem(band, ignoreBounds=True)

    # Maus
    def _mouse_moved(self, event) -> None:
        position = event[0]
        if not self.plot.sceneBoundingRect().contains(position) or not self._drawn:
            return
        self._cursor_at(self.item.getViewBox().mapSceneToView(position).x())

    def _extra_mouse_moved(self, event) -> None:
        position = event[0]
        for plot in self.extra_plots.values():
            if plot.sceneBoundingRect().contains(position) and self._drawn:
                self._cursor_at(plot.getViewBox().mapSceneToView(position).x())
                return

    def _cursor_at(self, x: float) -> None:
        """Fadenkreuz in allen Feldern und Werte aller Reihen in der Statusleiste."""
        self.crosshair.setPos(x)
        for line in self.extra_crosshairs:
            line.setPos(x)
        lang, unit = self.settings.language, self.settings.unit
        axis = self.item.getAxis("bottom")
        if isinstance(axis, TimeAxis):
            moment = axis.real_time(x)
            day = weekday_names(lang)[moment.weekday()]
            parts = [f"{day} {moment:%d.%m.%Y %H:%M}"]
        else:
            parts = [f"t = {x:.1f} h"]
        for entry, xs, values in self._drawn:
            index = int(np.clip(np.searchsorted(xs, x), 0, xs.size - 1))
            if index > 0 and abs(xs[index - 1] - x) < abs(xs[index] - x):
                index -= 1
            step = entry.series.step_s if self.mode == "time" else entry.series.step_h
            if abs(xs[index] - x) <= 1.5 * step and np.isfinite(values[index]):
                parts.append(f"{entry.name}: {values[index]:.1f} "
                             f"{entry.series.display_unit(unit)}")
        self.cursor_text.emit("   ·   ".join(parts))

    # Bereich
    def show_region(self, visible: bool) -> None:
        """Blendet den verschiebbaren Bereich ein, beim ersten Mal im mittleren Drittel."""
        if visible and not self.region.isVisible():
            low, high = self.item.getViewBox().viewRange()[0]
            third = (high - low) / 3
            self.region.setRegion((low + third, high - third))
        self._set_region_visible(visible)

    def _set_region_visible(self, visible: bool) -> None:
        changed = visible != self.region.isVisible()
        self.region.setVisible(visible)
        self.region_hint.setVisible(visible)
        if changed:
            self.region_visibility.emit(visible)

    def _region_drawn(self, start: float, end: float) -> None:
        """Umschalt + Ziehen: Bereich folgt der Maus."""
        self.region.setRegion((min(start, end), max(start, end)))
        self._set_region_visible(True)

    def selection_mask(self, entry: Entry) -> np.ndarray | None:
        """Wahr für Werte einer Reihe im gewählten Bereich, ``None`` ohne Bereich."""
        if not self.region.isVisible():
            return None
        low, high = sorted(self.region.getRegion())
        series = entry.series
        if self.mode == "elapsed":
            position = series.elapsed_h
        else:
            # Dieselben Zeitpunkte wie die gezeichneten Punkte, sonst träfe die Auswahl Werte
            # einen halben Messabstand neben dem markierten Bereich.
            if series.times is None:
                return None
            gaps = self.gaps
            low, high = (float(value) for value in gaps.expand([low, high]))
            position = epoch_seconds(series.times)
        return (position >= low) & (position <= high)

    def selected_seconds(self) -> tuple[float, float] | None:
        """Gewählter Bereich in echter Zeit (Sekunden UTC), nur auf der Datumsachse."""
        if not self.region.isVisible() or self.mode != "time":
            return None
        low, high = sorted(self.region.getRegion())
        real = self.gaps.expand([low, high])
        return float(real[0]), float(real[1])

    def zoom_to_region(self) -> None:
        if self.region.isVisible():
            low, high = sorted(self.region.getRegion())
            self.item.getViewBox().setXRange(low, high, padding=0)

    def fit(self) -> None:
        self.item.getViewBox().autoRange(items=[item for item in self._items
                                                if isinstance(item, pg.PlotDataItem)] or None)
        self.item.getViewBox().enableAutoRange(axis="y")
        self.item.getViewBox().setAutoVisible(y=True)
        for plot in self.extra_plots.values():
            plot.getViewBox().enableAutoRange(axis="y")

    # Export
    def export_spec(self) -> PlotSpec | PanelSpec | None:
        """Plotbeschreibung für den Export mit matplotlib, inklusive eigener Farben.

        ``None``, wenn keine Reihe zu sehen ist (alle ausgeblendet oder ohne Uhrzeit).

        Raises:
            RadonlabError: Mehr Reihen als ein Plot unterscheidbar zeigen kann.
        """
        entries = [entry for entry in self.workspace.visible()
                   if self.mode == "elapsed" or entry.series.anchor is not None]
        if not entries:
            return None
        xaxis = "time" if self.mode == "time" else "hours"
        session = self.workspace.to_session()
        spec = stacked_timeseries_spec([entry.series for entry in entries], self.settings.unit,
                                       self.settings.tz, xaxis, self.settings.thresholds,
                                       self.smoothing_h or None, self.settings.language,
                                       session.events, session.annotations, session.gaps)
        # Zuordnung über die Lage, nicht über den Namen: Namen dürfen gleich sein oder „:“
        # enthalten. Je Feld eine Größe in derselben Reihenfolge wie in der Plotbeschreibung,
        # ``line.slot`` ist der Platz der Reihe in ihrem Feld.
        kinds: list[str] = []
        for entry in entries:
            if entry.series.quantity not in kinds:
                kinds.append(entry.series.quantity)
        kinds.sort(key=lambda key: key != RADON)
        groups = [[entry for entry in entries if entry.series.quantity == kind] for kind in kinds]
        panels = spec.panels if isinstance(spec, PanelSpec) else [spec]
        for panel, group in zip(panels, groups, strict=True):
            for line in panel.lines:
                if line.slot >= len(group):
                    continue
                self._style_line(line, group[line.slot])
        return spec

    @staticmethod
    def _style_line(line, entry: Entry) -> None:
        """Übernimmt Farbe, Stärke und Linienart einer Reihe in die Exportlinie."""
        line.color = entry_color(entry, LIGHT)
        line.width = entry.style.width if line.emphasis == "normal" else None
        line.dashed = entry.style.line == "dash"
        line.dotted = entry.style.line == "dot"
