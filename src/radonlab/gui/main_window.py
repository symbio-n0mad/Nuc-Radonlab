"""Hauptfenster: Messreihen links, Ansichten in der Mitte, Kennzahlen rechts.

Aufbau:

* **Links** die Liste der Messreihen (Sichtbarkeit, Farbe, Zeitanker per Doppelklick).
* **Mitte** die Ansichten als Reiter: Verlauf, Muster, Zeiträume, Heatmap, Periodogramm,
  Zerlegung.
* **Rechts** die Kennzahlen aller sichtbaren Reihen nebeneinander.
* **Oben** die Werkzeugleiste für den Verlauf: x-Achse, Glättung, Bereichsauswahl.

Dateien lassen sich auf das Fenster ziehen.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QFont, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QStackedWidget,
    QTabWidget,
    QToolBar,
    QToolButton,
)

import radonlab
from radonlab import __version__
from radonlab.core.i18n import tr
from radonlab.core.units import BQ_M3, PCI_L
from radonlab.gui import texts  # noqa: F401 - registriert die Texte der Oberfläche
from radonlab.gui import theme as themes
from radonlab.gui.analysis_tabs import (
    AnalysisTab,
    DecayTab,
    DecomposeTab,
    HeatmapTab,
    MeansTab,
    ProfileTab,
    SpectrumTab,
)
from radonlab.gui.dialogs import AnchorDialog, StyleDialog
from radonlab.gui.plot_view import TimeSeriesView
from radonlab.gui.series_panel import SeriesPanel
from radonlab.gui.settings import Settings, parse_thresholds
from radonlab.gui.stats_panel import StatsPanel
from radonlab.gui.worker import TaskRunner
from radonlab.gui.workspace import Workspace
from radonlab.plotting import mpl

_FILE_FILTER = "Messdaten (*.txt *.TXT *.csv *.json);;Alle Dateien (*)"


def docs_index() -> Path:
    """Startseite der gebauten Dokumentation im Projektordner."""
    return Path(radonlab.__file__).resolve().parents[2] / "docs" / "_build" / "html" / "index.html"


class MainWindow(QMainWindow):
    """Das Anwendungsfenster."""

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.workspace = Workspace()
        self.runner = TaskRunner(self)
        self.theme = themes.apply(QApplication.instance(), settings.get("theme"))
        self.error_box: QMessageBox | None = None
        self.setAcceptDrops(True)
        self.resize(1400, 860)

        self.plot_view = TimeSeriesView(self.workspace, settings)
        self.drop_hint = QLabel()
        self.drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = QFont(self.drop_hint.font())
        font.setPointSize(font.pointSize() + 4)
        self.drop_hint.setFont(font)
        self.series_stack = QStackedWidget()
        self.series_stack.addWidget(self.drop_hint)
        self.series_stack.addWidget(self.plot_view)
        self.analysis_tabs: list[AnalysisTab] = [
            cls(self.workspace, settings, self.runner)
            for cls in (ProfileTab, MeansTab, HeatmapTab, SpectrumTab, DecomposeTab, DecayTab)
        ]
        self.compare_panel = StatsPanel(self.workspace, settings, self.runner)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self.series_stack, "")
        for tab in self.analysis_tabs:
            self.tabs.addTab(tab, "")
        self.tabs.addTab(self.compare_panel, "")
        self.setCentralWidget(self.tabs)

        self.series_panel = SeriesPanel(self.workspace, settings)
        self.series_panel.setMinimumWidth(270)
        self.stats_panel = StatsPanel(self.workspace, settings, self.runner, only_current=True)
        self.stats_panel.setMinimumWidth(360)
        self.series_dock = self._dock("series", self.series_panel,
                                      Qt.DockWidgetArea.LeftDockWidgetArea)
        self.stats_dock = self._dock("stats", self.stats_panel,
                                     Qt.DockWidgetArea.RightDockWidgetArea)

        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self.cursor_label = QLabel()
        self.statusBar().addPermanentWidget(self.cursor_label, 1)

        self.plot_view.cursor_text.connect(self.cursor_label.setText)
        self.plot_view.region_visibility.connect(self._region_visibility)
        self.plot_view.region_menu.connect(lambda position: self.region_menu.exec(position))
        self.series_panel.open_requested.connect(self.open_files)
        self.series_panel.anchor_requested.connect(self.edit_anchor)
        self.series_panel.style_requested.connect(self.edit_style)
        self.workspace.entries_changed.connect(self._update_empty)
        settings.changed.connect(self._settings_changed)

        self._apply_theme()
        self.retranslate()
        self._update_empty()
        self._restore_layout()

    # Aufbau
    def _dock(self, name: str, widget, area) -> QDockWidget:
        dock = QDockWidget(self)
        dock.setObjectName(f"dock_{name}")
        dock.setWidget(widget)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.addDockWidget(area, dock)
        return dock

    def _action(self, key: str, slot, shortcut=None, checkable: bool = False) -> QAction:
        action = QAction(self)
        action.setData(key)
        action.setCheckable(checkable)
        if shortcut is not None:
            action.setShortcut(shortcut)
        action.triggered.connect(slot)
        return action

    def _build_actions(self) -> None:
        self.act_open = self._action("act_open", self.open_files, QKeySequence.StandardKey.Open)
        self.act_export = self._action("act_export", self.export_plot, "Ctrl+E")
        self.act_quit = self._action("act_quit", self.close, QKeySequence.StandardKey.Quit)
        self.act_thresholds = self._action("act_thresholds", self.edit_thresholds)
        self.act_about = self._action("act_about", self.show_about)
        self.act_select = self._action("act_select", self.plot_view.show_region, "Ctrl+R",
                                       checkable=True)
        self.act_exclude = self._action("act_exclude", lambda: self.mark_selection(True))
        self.act_include = self._action("act_include", lambda: self.mark_selection(False))
        self.act_hide = self._action("act_hide", self.hide_selection)
        self.act_unhide = self._action("act_unhide", self.workspace.clear_gaps)
        self.act_zoom = self._action("act_zoom_range", self.plot_view.zoom_to_region)
        self.act_fit = self._action("act_fit", self.plot_view.fit, "Ctrl+0")
        self.act_hide_region = self._action("act_hide_region",
                                            lambda: self.plot_view.show_region(False), "Esc")
        self.act_docs = self._action("act_docs", self.open_docs,
                                     QKeySequence.StandardKey.HelpContents)
        self.region_actions = [self.act_exclude, self.act_include, self.act_hide, self.act_zoom,
                               self.act_hide_region]
        self.region_menu = QMenu(self)
        self.region_menu.addActions([self.act_exclude, self.act_include, self.act_hide,
                                     self.act_zoom])
        self.region_menu.addSeparator()
        self.region_menu.addAction(self.act_hide_region)
        self.choices: dict[str, QActionGroup] = {}
        for setting, options in (
            ("unit", [(BQ_M3, None), (PCI_L, None)]),
            ("theme", [("system", "theme_system"), ("light", "theme_light"),
                       ("dark", "theme_dark")]),
            ("language", [("de", None), ("en", None)]),
        ):
            group = QActionGroup(self)
            for value, key in options:
                action = QAction(self, checkable=True)
                action.setData((value, key))
                action.setChecked(self.settings.get(setting) == value)
                action.triggered.connect(
                    lambda _checked, setting=setting, value=value: self.settings.set(setting,
                                                                                     value))
                group.addAction(action)
            self.choices[setting] = group

    def _build_menus(self) -> None:
        bar = self.menuBar()
        self.menu_file = bar.addMenu("")
        self.menu_file.addActions([self.act_open, self.act_export])
        self.menu_file.addSeparator()
        self.menu_file.addAction(self.act_quit)
        self.menu_view = bar.addMenu("")
        self.submenus = {}
        for setting in ("unit", "theme", "language"):
            menu = self.menu_view.addMenu("")
            menu.addActions(self.choices[setting].actions())
            self.submenus[setting] = menu
        self.menu_view.addAction(self.act_thresholds)
        self.menu_view.addSeparator()
        self.menu_view.addActions([self.series_dock.toggleViewAction(),
                                   self.stats_dock.toggleViewAction()])
        self.menu_help = bar.addMenu("")
        self.menu_help.addActions([self.act_docs, self.act_about])

    def _build_toolbar(self) -> None:
        bar = QToolBar(self)
        bar.setObjectName("toolbar_main")
        bar.setMovable(False)
        self.addToolBar(bar)
        bar.addActions([self.act_open, self.act_export])
        bar.addSeparator()
        self.xmode_label = QLabel()
        self.xmode = QComboBox()
        self.xmode.currentIndexChanged.connect(
            lambda: self.plot_view.set_mode(self.xmode.currentData() or "time"))
        self.smooth_label = QLabel()
        self.smoothing = QDoubleSpinBox()
        self.smoothing.setRange(0, 24 * 30)
        self.smoothing.setDecimals(0)
        self.smoothing.setSuffix(" h")
        self.smoothing.valueChanged.connect(self.plot_view.set_smoothing)
        for widget in (self.xmode_label, self.xmode, self.smooth_label, self.smoothing):
            bar.addWidget(widget)
        bar.addSeparator()
        self.region_button_menu = QMenu(self)
        self.region_button_menu.addAction(self.act_select)
        self.region_button_menu.addSeparator()
        self.region_button_menu.addActions(self.region_actions)
        self.region_button_menu.addSeparator()
        self.region_button_menu.addAction(self.act_unhide)
        self.region_button = QToolButton()
        self.region_button.setMenu(self.region_button_menu)
        self.region_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.region_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        bar.addWidget(self.region_button)
        bar.addAction(self.act_fit)

    # Sprache und Farbschema
    def retranslate(self) -> None:
        """Beschriftet alles neu, etwa nach einem Sprachwechsel."""
        lang = self.settings.language
        self.setWindowTitle("radonlab")
        for action in self.findChildren(QAction):
            data = action.data()
            if isinstance(data, str) and data.startswith("act_"):
                action.setText(tr(data, lang))
            elif isinstance(data, tuple):
                value, key = data
                action.setText(tr(key, lang) if key else
                               {"de": "Deutsch", "en": "English"}.get(value, value))
        for action, key in ((self.act_select, "tip_select"), (self.act_exclude, "tip_exclude"),
                            (self.act_hide, "tip_hide")):
            action.setToolTip(tr(key, lang))
            action.setStatusTip(tr(key, lang))
        self.region_button.setText(f"{tr('menu_region', lang)} ▾")
        self.region_button.setToolTip(tr("tip_region", lang))
        self.region_menu.setToolTipsVisible(True)
        self.region_button_menu.setToolTipsVisible(True)
        self.menu_file.setTitle(tr("menu_file", lang))
        self.menu_view.setTitle(tr("menu_view", lang))
        self.menu_help.setTitle(tr("menu_help", lang))
        for setting, key in (("unit", "menu_unit"), ("theme", "menu_theme"),
                             ("language", "menu_language")):
            self.submenus[setting].setTitle(tr(key, lang))
        self.series_dock.setWindowTitle(tr("dock_series", lang))
        self.stats_dock.setWindowTitle(tr("dock_stats", lang))
        for index, key in enumerate(("tab_series", "tab_profile", "tab_means", "tab_heatmap",
                                     "tab_spectrum", "tab_decompose", "tab_decay",
                                     "tab_compare")):
            self.tabs.setTabText(index, tr(key, lang))
        self.drop_hint.setText(tr("drop_hint", lang))
        self.xmode_label.setText(f" {tr('xmode', lang)} ")
        self.smooth_label.setText(f"  {tr('smoothing', lang)} ")
        self.smoothing.setSpecialValueText(tr("smoothing_off", lang))
        mode = self.xmode.currentData() or "time"
        self.xmode.blockSignals(True)
        self.xmode.clear()
        self.xmode.addItem(tr("xmode_time", lang), "time")
        self.xmode.addItem(tr("xmode_elapsed", lang), "elapsed")
        self.xmode.setCurrentIndex(self.xmode.findData(mode))
        self.xmode.blockSignals(False)
        self.series_panel.retranslate()
        for tab in self.analysis_tabs:
            tab.retranslate()
        self.stats_panel.refresh()
        self.compare_panel.refresh()

    def _apply_theme(self) -> None:
        self.theme = themes.apply(QApplication.instance(), self.settings.get("theme"))
        self.drop_hint.setStyleSheet(f"color: {self.theme.muted};")
        self.plot_view.set_theme(self.theme)
        self.series_panel.set_theme(self.theme)
        for tab in self.analysis_tabs:
            tab.set_theme(self.theme)

    def _settings_changed(self, key: str) -> None:
        if key == "language":
            self.retranslate()
        elif key == "theme":
            self._apply_theme()
        if key == "language":
            self.plot_view.set_mode(self.plot_view.mode)

    def _update_empty(self) -> None:
        has_entries = bool(self.workspace.entries())
        self.series_stack.setCurrentIndex(1 if has_entries else 0)
        for action in (self.act_export, self.act_select, self.act_fit):
            action.setEnabled(has_entries)
        self._region_visibility(self.plot_view.region.isVisible())

    def _region_visibility(self, visible: bool) -> None:
        """Hält Häkchen und Aktionen passend zum markierten Bereich."""
        self.act_select.blockSignals(True)
        self.act_select.setChecked(visible)
        self.act_select.blockSignals(False)
        for action in self.region_actions:
            action.setEnabled(visible)
        if visible:
            self.statusBar().showMessage(tr("region_hint", self.settings.language), 8000)

    # Dateien
    def load_paths(self, paths) -> None:
        """Lädt Dateien und meldet Probleme, ohne das Fenster zu blockieren."""
        paths = [str(path) for path in paths]
        if not paths:
            return
        added, errors = self.workspace.load_files(paths, self.settings.tz)
        self.settings.set("last_dir", str(Path(paths[-1]).parent))
        self.statusBar().showMessage(tr("loaded", self.settings.language, n=len(added)), 5000)
        if added:
            self.plot_view.refresh()
            self.plot_view.fit()
        if errors:
            self.error_box = QMessageBox(QMessageBox.Icon.Warning,
                                         tr("load_errors", self.settings.language),
                                         "\n\n".join(errors), parent=self)
            self.error_box.open()

    def open_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, tr("act_open", self.settings.language),
                                                self.settings.get("last_dir"), _FILE_FILTER)
        self.load_paths(paths)

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        self.load_paths([url.toLocalFile() for url in event.mimeData().urls()
                         if url.isLocalFile()])
        event.acceptProposedAction()

    # Reihen bearbeiten
    def edit_anchor(self, key: int) -> None:
        dialog = AnchorDialog(self.workspace.get(key), self.settings.tz,
                              self.settings.language, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            anchor, stamp_at = dialog.result_anchor()
            self.workspace.set_anchor(key, anchor, stamp_at)
            self.plot_view.refresh()
            self.plot_view.fit()

    def edit_style(self, key: int) -> None:
        dialog = StyleDialog(self.workspace.get(key), self.theme, self.settings.language, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            style, name = dialog.result_style()
            self.workspace.set_style(key, style, name)

    def mark_selection(self, exclude: bool) -> None:
        """Schließt Werte der ausgewählten Reihe im gewählten Bereich aus oder ein."""
        lang = self.settings.language
        entry = self.workspace.current_entry()
        if entry is None:
            self.statusBar().showMessage(tr("select_series_first", lang), 5000)
            return
        mask = self.plot_view.selection_mask(entry)
        if mask is None:
            self.statusBar().showMessage(tr("range_needed", lang), 5000)
            return
        count = self.workspace.mark_mask(entry.key, mask, exclude)
        verb = tr("act_exclude" if exclude else "act_include", lang)
        self.statusBar().showMessage(f"{entry.name}: {verb} {count}", 5000)

    def hide_selection(self) -> None:
        """Spart den gewählten Bereich auf der Zeitachse aus."""
        selected = self.plot_view.selected_seconds()
        if selected is None:
            self.statusBar().showMessage(tr("range_needed", self.settings.language), 5000)
            return
        self.act_select.setChecked(False)
        self.plot_view.show_region(False)
        self.workspace.add_gap(*selected)

    def edit_thresholds(self) -> None:
        lang = self.settings.language
        text, accepted = QInputDialog.getText(self, tr("act_thresholds", lang),
                                              tr("thresholds_prompt", lang),
                                              text=self.settings.get("thresholds"))
        if not accepted:
            return
        try:
            parse_thresholds(text)
        except ValueError:
            QMessageBox.warning(self, tr("act_thresholds", lang), tr("invalid_thresholds", lang))
            return
        self.settings.set("thresholds", text)

    # Export und Info
    def current_spec(self):
        """Plotbeschreibung der sichtbaren Ansicht für den Export."""
        widget = self.tabs.currentWidget()
        if isinstance(widget, AnalysisTab):
            return widget.spec
        if widget is not self.series_stack:
            return None
        return self.plot_view.export_spec() if self.workspace.entries() else None

    def export_plot(self) -> None:
        lang = self.settings.language
        spec = self.current_spec()
        if spec is None:
            self.statusBar().showMessage(tr("needs_series", lang), 5000)
            return
        start = str(Path(self.settings.get("last_dir") or ".") / "radonlab.pdf")
        path, _ = QFileDialog.getSaveFileName(self, tr("act_export", lang), start,
                                              "PDF (*.pdf);;PNG (*.png);;SVG (*.svg)")
        if path:
            mpl.save(spec, path)
            self.statusBar().showMessage(tr("export_done", lang, path=path), 8000)

    def open_docs(self) -> None:
        """Öffnet die Dokumentation im Browser; baut sie vorher, falls nötig."""
        lang = self.settings.language
        index = docs_index()
        if index.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(index)))
            return
        source = index.parents[2]
        if importlib.util.find_spec("sphinx") is None or not (source / "conf.py").exists():
            QMessageBox.information(self, tr("act_docs", lang), tr("docs_missing", lang))
            return
        self.statusBar().showMessage(tr("docs_building", lang))

        def build() -> Path:
            subprocess.run([sys.executable, "-m", "sphinx", "-q", str(source), str(index.parent)],
                           check=True, capture_output=True)
            return index

        self.runner.submit(
            "docs", build,
            lambda path: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))),
            lambda error: QMessageBox.warning(self, tr("act_docs", lang), error),
        )

    def show_about(self) -> None:
        QMessageBox.about(self, tr("act_about", self.settings.language),
                          tr("about_text", self.settings.language, version=__version__))

    # Fensterlage merken
    def _restore_layout(self) -> None:
        store = self.settings.store()
        geometry, state = store.value("geometry"), store.value("window_state")
        if isinstance(geometry, QByteArray):
            self.restoreGeometry(geometry)
        if isinstance(state, QByteArray):
            self.restoreState(state)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        store = self.settings.store()
        store.setValue("geometry", self.saveGeometry())
        store.setValue("window_state", self.saveState())
        super().closeEvent(event)
