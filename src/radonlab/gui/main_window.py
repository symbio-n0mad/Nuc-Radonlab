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

import pandas as pd
from PySide6.QtCore import QByteArray, QEvent, QStandardPaths, Qt, QTimer, QUrl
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
    QTabBar,
    QTabWidget,
    QToolBar,
    QToolButton,
)

import radonlab
from radonlab import __version__
from radonlab.analysis.correlate import difference
from radonlab.analysis.saturation import mark_saturation
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.units import BQ_M3, PCI_L, convert
from radonlab.device.reads import find_reads
from radonlab.gui import texts  # noqa: F401 - registriert die Texte der Oberfläche
from radonlab.gui import theme as themes
from radonlab.gui.analysis_tabs import (
    AnalysisTab,
    CorrelationTab,
    DecayTab,
    DecomposeTab,
    HeatmapTab,
    MeansTab,
    ProfileTab,
    SpectrumTab,
)
from radonlab.gui.devices import DevicePanel
from radonlab.gui.dialogs import AnchorDialog, StyleDialog
from radonlab.gui.diary import DiaryPanel, EventDialog, NotesPanel
from radonlab.gui.importer import ImportWizard, matching_profile, profiles_dir
from radonlab.gui.plot_view import TimeSeriesView
from radonlab.gui.room_tabs import BuildupTab, VentilationTab
from radonlab.gui.screen import fit_resize, keep_on_screen
from radonlab.gui.sensors import DifferenceDialog, WeatherDialog
from radonlab.gui.series_panel import SeriesPanel
from radonlab.gui.settings import Settings, parse_thresholds
from radonlab.gui.stats_panel import StatsPanel
from radonlab.gui.tools import BuildingDialog, CalibrationDialog, WhatIfDialog
from radonlab.gui.worker import TaskRunner
from radonlab.gui.workspace import Workspace
from radonlab.io.dwd import Client as DwdClient
from radonlab.io.export import write_series_csv
from radonlab.io.loader import looks_like_table, read_text
from radonlab.io.session import (
    SUFFIX,
    Annotation,
    Event,
    load_session,
    read_events_csv,
    save_session,
    write_events_csv,
)
from radonlab.io.table import read_table
from radonlab.physics import nuclides
from radonlab.plotting import mpl
from radonlab.plotting.mpl import LIGHT
from radonlab.report import ReportInput, write_report

_FILE_FILTER = "Messdaten (*.txt *.TXT *.csv *.json);;Alle Dateien (*)"


def docs_index() -> Path:
    """Startseite der Dokumentation.

    Ein installiertes Paket bringt sie fertig mit (``radonlab/_docs``, siehe ``hatch_build.py``).
    Sonst gilt der Projektordner (``docs/_build/html``), wo sie bei Bedarf gebaut wird.
    """
    package = Path(radonlab.__file__).resolve().parent
    bundled = package / "_docs" / "index.html"
    if bundled.exists():
        return bundled
    return package.parents[1] / "docs" / "_build" / "html" / "index.html"


def default_autosave_path() -> Path:
    """Ort der automatischen Sicherung im Datenordner des Benutzers."""
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    return Path(folder or Path.home() / ".radonlab") / f"autosave{SUFFIX}"


class MainWindow(QMainWindow):
    """Das Anwendungsfenster.

    Args:
        settings: Dauerhafte Einstellungen.
        autosave_path: Datei für die automatische Sicherung; Standard im Datenordner.
        ask_user: Rückfragen anzeigen (beim Schließen, beim Wiederherstellen). Tests schalten
            sie ab.
    """

    #: Abstand der automatischen Sicherung in Millisekunden.
    AUTOSAVE_MS = 120_000
    STATS_WIDTH = 340

    def __init__(self, settings: Settings, autosave_path: Path | None = None,
                 ask_user: bool = True, profiles_folder: Path | None = None,
                 dwd_client: DwdClient | None = None, device_backend=None) -> None:
        super().__init__()
        self.settings = settings
        self.workspace = Workspace()
        self.runner = TaskRunner(self)
        self.theme = themes.apply(QApplication.instance(), settings.get("theme"))
        self.error_box: QMessageBox | None = None
        self.session_path: Path | None = None
        self.dirty = False
        self.ask_user = ask_user
        self.autosave_path = autosave_path or default_autosave_path()
        self.profiles_folder = profiles_folder or profiles_dir()
        self.dwd_client = dwd_client
        self.setAcceptDrops(True)
        fit_resize(self, 1400, 860)

        self.plot_view = TimeSeriesView(self.workspace, settings)
        self.drop_hint = QLabel()
        self.drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_hint.setWordWrap(True)
        font = QFont(self.drop_hint.font())
        font.setPointSize(font.pointSize() + 4)
        self.drop_hint.setFont(font)
        self.series_stack = QStackedWidget()
        self.series_stack.addWidget(self.drop_hint)
        self.series_stack.addWidget(self.plot_view)
        self.analysis_tabs: list[AnalysisTab] = [
            cls(self.workspace, settings, self.runner)
            for cls in (ProfileTab, MeansTab, HeatmapTab, SpectrumTab, DecomposeTab, DecayTab,
                        BuildupTab, VentilationTab, CorrelationTab)
        ]
        self.buildup_tab = next(tab for tab in self.analysis_tabs if isinstance(tab, BuildupTab))
        self.ventilation_tab = next(tab for tab in self.analysis_tabs
                                    if isinstance(tab, VentilationTab))
        self.ventilation_tab.suggest = lambda: self.buildup_tab.last
        self._calibration: CalibrationDialog | None = None
        self.compare_panel = StatsPanel(self.workspace, settings, self.runner)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self.series_stack, "")
        for tab in self.analysis_tabs:
            self.tabs.addTab(tab, "")
        self.tabs.addTab(self.compare_panel, "")
        self.setCentralWidget(self.tabs)

        self.series_panel = SeriesPanel(self.workspace, settings)
        self.series_panel.setMinimumWidth(200)
        self.stats_panel = StatsPanel(self.workspace, settings, self.runner, only_current=True)
        self.stats_panel.setMinimumWidth(240)
        self.series_dock = self._dock("series", self.series_panel,
                                      Qt.DockWidgetArea.LeftDockWidgetArea)
        self.stats_dock = self._dock("stats", self.stats_panel,
                                     Qt.DockWidgetArea.RightDockWidgetArea)
        self.notes_panel = NotesPanel(self.workspace, settings)
        self.diary_panel = DiaryPanel(self.workspace, settings)
        self.notes_dock = self._dock("notes", self.notes_panel,
                                     Qt.DockWidgetArea.RightDockWidgetArea)
        self.diary_dock = self._dock("diary", self.diary_panel,
                                     Qt.DockWidgetArea.RightDockWidgetArea)
        self.device_panel = DevicePanel(self.workspace, settings, device_backend)
        self.devices_dock = self._dock("devices", self.device_panel,
                                       Qt.DockWidgetArea.LeftDockWidgetArea)
        self.tabifyDockWidget(self.series_dock, self.devices_dock)
        self.series_dock.raise_()
        self.tabifyDockWidget(self.stats_dock, self.notes_dock)
        self.tabifyDockWidget(self.notes_dock, self.diary_dock)
        self.stats_dock.raise_()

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
        self.plot_view.event_requested.connect(self.add_event_at)
        self.plot_view.note_requested.connect(self.add_note_at)
        self.plot_view.note_menu.connect(self.show_note_menu)
        self.diary_panel.edit_requested.connect(self.edit_event)
        self.diary_panel.import_requested.connect(self.import_diary)
        self.diary_panel.export_requested.connect(self.export_diary)
        self.workspace.entries_changed.connect(self._update_empty)
        self.workspace.modified.connect(self._mark_dirty)
        settings.changed.connect(self._settings_changed)
        self.apply_nucdb()

        self._apply_theme()
        self.retranslate()
        self._update_empty()
        self._restore_layout()
        self._autosave_timer = QTimer(self, interval=self.AUTOSAVE_MS)
        self._autosave_timer.timeout.connect(self.autosave)
        self._autosave_timer.start()
        if ask_user:
            QTimer.singleShot(0, self._offer_restore)
        self.settings.set("clean_exit", "0")

    # Aufbau
    def _dock(self, name: str, widget, area) -> QDockWidget:
        dock = QDockWidget(self)
        dock.setObjectName(f"dock_{name}")
        dock.setWindowTitle(tr(f"dock_{name}", self.settings.language))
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
        self.act_new_session = self._action("act_new_session", self.new_session,
                                            QKeySequence.StandardKey.New)
        self.act_open_session = self._action("act_open_session", self.open_session,
                                             "Ctrl+Shift+O")
        self.act_save_session = self._action("act_save_session", self.save_session,
                                             QKeySequence.StandardKey.Save)
        self.act_save_as = self._action("act_save_as", self.save_session_as,
                                        QKeySequence.StandardKey.SaveAs)
        self.act_export_data = self._action("act_export_data", self.export_data)
        self.act_report = self._action("act_report", self.create_report)
        self.act_event_range = self._action("act_event_range", self.add_event_from_region)
        self.act_note_edit = self._action("act_note_edit", self._edit_note)
        self.act_note_delete = self._action("act_note_delete", self._delete_note)
        self.note_menu = QMenu(self)
        self.note_menu.addActions([self.act_note_edit, self.act_note_delete])
        self._note_index = -1
        self.act_open = self._action("act_open", self.open_files, QKeySequence.StandardKey.Open)
        self.act_weather = self._action("act_weather", self.load_weather)
        self.act_difference = self._action("act_difference", self.add_difference)
        self.act_whatif = self._action("act_whatif", self.show_whatif)
        self.act_building = self._action("act_building", self.add_building_mean)
        self.act_calibration = self._action("act_calibration", self.show_calibration)
        self.act_export = self._action("act_export", self.export_plot, "Ctrl+E")
        self.act_quit = self._action("act_quit", self.close, QKeySequence.StandardKey.Quit)
        self.act_thresholds = self._action("act_thresholds", self.edit_thresholds)
        self.act_nucdb = self._action("act_nucdb", self.choose_nucdb)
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
                               self.act_event_range, self.act_hide_region]
        self.region_menu = QMenu(self)
        self.region_menu.addActions([self.act_exclude, self.act_include, self.act_hide,
                                     self.act_zoom, self.act_event_range])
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
        self.menu_file.addActions([self.act_new_session, self.act_open_session,
                                   self.act_save_session, self.act_save_as])
        self.menu_file.addSeparator()
        self.menu_file.addAction(self.act_open)
        self.menu_file.addSeparator()
        self.menu_file.addActions([self.act_export, self.act_export_data, self.act_report])
        self.menu_file.addSeparator()
        self.menu_file.addAction(self.act_quit)
        self.menu_data = bar.addMenu("")
        self.menu_data.addActions([self.act_open, self.act_weather, self.act_difference])
        self.menu_tools = bar.addMenu("")
        self.menu_tools.addActions([self.act_whatif, self.act_building, self.act_calibration])
        self.menu_tools.addSeparator()
        self.menu_tools.addActions([self.device_panel.act_keep_open,
                                    self.device_panel.act_background])
        self.menu_tools.setToolTipsVisible(True)
        self.menu_view = bar.addMenu("")
        self.submenus = {}
        for setting in ("unit", "theme", "language"):
            menu = self.menu_view.addMenu("")
            menu.addActions(self.choices[setting].actions())
            self.submenus[setting] = menu
        self.menu_view.addActions([self.act_thresholds, self.act_nucdb])
        self.menu_view.addSeparator()
        self.menu_view.addActions([dock.toggleViewAction() for dock in
                                   (self.series_dock, self.devices_dock, self.stats_dock,
                                    self.notes_dock, self.diary_dock)])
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
        self.menu_data.setTitle(tr("menu_data", lang))
        self.menu_tools.setTitle(tr("menu_tools", lang))
        for setting, key in (("unit", "menu_unit"), ("theme", "menu_theme"),
                             ("language", "menu_language")):
            self.submenus[setting].setTitle(tr(key, lang))
        self.series_dock.setWindowTitle(tr("dock_series", lang))
        self.stats_dock.setWindowTitle(tr("dock_stats", lang))
        self.notes_dock.setWindowTitle(tr("dock_notes", lang))
        self.diary_dock.setWindowTitle(tr("dock_diary", lang))
        self.devices_dock.setWindowTitle(tr("dock_devices", lang))
        self.device_panel.retranslate()
        self.notes_panel.retranslate()
        self.diary_panel.retranslate()
        self.plot_view.retranslate()
        self._update_title()
        for index, key in enumerate(("tab_series", "tab_profile", "tab_means", "tab_heatmap",
                                     "tab_spectrum", "tab_decompose", "tab_decay",
                                     "tab_buildup", "tab_ventilation", "tab_correlation",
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
        if key == "nucdb_path":
            self.apply_nucdb()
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
        """Lädt Dateien und meldet Probleme, ohne das Fenster zu blockieren.

        Eine Sitzungsdatei (``.rdeproj``) wird als Sitzung geöffnet.
        """
        paths = [str(path) for path in paths]
        sessions = [path for path in paths if path.endswith(SUFFIX)]
        if sessions:
            self.open_session_file(sessions[0])
            paths = [path for path in paths if not path.endswith(SUFFIX)]
        if not paths:
            return
        tables = [path for path in paths if looks_like_table(path)]
        paths = [path for path in paths if path not in tables]
        added, errors = self.workspace.load_files(paths, self.settings.tz)
        for path in tables:
            try:
                added.extend(self.import_table(Path(path)))
            except RadonlabError as error:
                errors.append(str(error))
        self.settings.set("last_dir", str(Path((paths or tables)[-1]).parent))
        self.statusBar().showMessage(tr("loaded", self.settings.language, n=len(added)), 5000)
        if added:
            self.plot_view.refresh()
            self.plot_view.fit()
        if errors:
            self.error_box = QMessageBox(QMessageBox.Icon.Warning,
                                         tr("load_errors", self.settings.language),
                                         "\n\n".join(errors), parent=self)
            self.error_box.open()

    def import_table(self, path: Path) -> list:
        """Liest eine Sensortabelle: mit passendem Profil direkt, sonst über den Assistenten."""
        text = read_text(path)
        profile = matching_profile(text, self.profiles_folder)
        if profile is not None and (profile.time_column is not None or not self.ask_user):
            series_list = read_table(text, profile, path.stem)
        elif self.ask_user:
            wizard = ImportWizard(path, self.settings.tz, self.settings.language,
                                  self.profiles_folder, self)
            if profile is not None:
                wizard.profile_name.setText(profile.name)
            if wizard.exec() != QDialog.DialogCode.Accepted:
                return []
            series_list = wizard.result_series()
        else:
            raise RadonlabError(f"{path.name}: {tr('import_needs_wizard', self.settings.language)}")
        added = []
        for series in series_list:
            series.source = path
            added.append(self.workspace.add_series(mark_saturation(series)[0]))
        return added

    def load_weather(self) -> None:
        """Wetterdaten vom DWD laden (Dialog, Download im Hintergrund)."""
        lang = self.settings.language
        dialog = WeatherDialog(self.workspace, self.runner, self.settings.tz, lang,
                               self.dwd_client, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        station, parameters, start, end = dialog.request()
        client = dialog.client
        self.statusBar().showMessage(tr("weather_loading", lang))
        self.runner.submit(
            "dwd-series", lambda: client.load(station, parameters, start, end),
            self._weather_loaded,
            lambda error: QMessageBox.warning(self, tr("weather_title", lang), error),
        )

    def _weather_loaded(self, loaded) -> None:
        series_list = loaded.series
        for series in series_list:
            self.workspace.add_series(mark_saturation(series)[0])
        self.statusBar().showMessage(tr("loaded", self.settings.language, n=len(series_list)),
                                     5000)
        self.plot_view.refresh()
        self.plot_view.fit()
        self.weather_notes = list(loaded.notes)
        if loaded.notes and self.ask_user:
            QMessageBox.information(self, tr("weather_notes", self.settings.language),
                                    "\n".join(loaded.notes))

    def add_difference(self) -> None:
        """Neue Reihe A − B, etwa Temperatur innen minus außen."""
        lang = self.settings.language
        dialog = DifferenceDialog(self.workspace, lang, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        keys = dialog.keys()
        if None in keys or keys[0] == keys[1]:
            QMessageBox.warning(self, tr("difference_title", lang), tr("difference_two", lang))
            return
        first, second = (self.workspace.get(key).series for key in keys)
        try:
            self.workspace.add_series(difference(first, second))
        except RadonlabError as error:
            QMessageBox.warning(self, tr("difference_title", lang), str(error))

    def show_whatif(self) -> None:
        """Lüftungsrechner; übernimmt Quellstärke und Luftwechsel aus dem Reiter „Anstieg“."""
        dialog = WhatIfDialog(self.settings.unit, self.settings.language, self.theme,
                              lambda: self.buildup_tab.last, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.show()

    def add_building_mean(self) -> None:
        """Volumengewichtetes Gebäudemittel als neue Reihe (BfS-Formeln 12/13)."""
        lang = self.settings.language
        dialog = BuildingDialog(self.workspace, lang, self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                message = dialog.run()
            except RadonlabError as error:
                QMessageBox.warning(self, tr("building_title", lang), str(error))
                continue
            if message:
                QMessageBox.information(self, tr("building_title", lang), message)
            self.plot_view.refresh()
            break

    def show_calibration(self) -> None:
        """Kalibrierkurve; der Dialog behält seine Tabelle, solange das Fenster offen ist."""
        if self._calibration is None:
            self._calibration = CalibrationDialog(self.workspace, self.settings.language,
                                                  self.theme, self)
        self._calibration.show()
        self._calibration.raise_()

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
        entry = self.workspace.get(key)
        dialog = AnchorDialog(entry, self.settings.tz, self.settings.language, self,
                              power_ons=self._power_ons(entry.series))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            anchor, stamp_at = dialog.result_anchor()
            self.workspace.set_anchor(key, anchor, stamp_at)
            self.plot_view.refresh()
            self.plot_view.fit()

    def _power_ons(self, series) -> list[tuple[pd.Timestamp, str]]:
        """Bekannte Einschaltzeitpunkte des Geräts einer Reihe, für den Zeitanker-Dialog."""
        lang = self.settings.language
        found = []
        meta = series.metadata
        if "read_at" in meta and "uptime_minutes" in meta:
            try:
                start = (pd.Timestamp(meta["read_at"])
                         - pd.Timedelta(minutes=int(meta["uptime_minutes"])))
                found.append((start, tr("anchor_power_series", lang)))
            except (TypeError, ValueError):
                pass
        if serial := str(meta.get("serial", "")):
            for read in find_reads(self.device_panel.log_dir(), serial):
                when = read.read_at.tz_convert(self.settings.tz).strftime("%d.%m.%Y %H:%M")
                found.append((read.started_at, tr("anchor_power_read", lang, when=when)))
        return found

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
        return self.plot_view.export_spec()

    def export_plot(self) -> None:
        lang = self.settings.language
        spec = self._export_spec_or_warn()
        if spec is False:
            return
        if spec is None:
            self.statusBar().showMessage(tr("needs_series", lang), 5000)
            return
        start = str(Path(self.settings.get("last_dir") or ".") / "radonlab.pdf")
        path, _ = QFileDialog.getSaveFileName(self, tr("act_export", lang), start,
                                              "PDF (*.pdf);;PNG (*.png);;SVG (*.svg)")
        if path:
            mpl.save(spec, path)
            self.statusBar().showMessage(tr("export_done", lang, path=path), 8000)

    def _export_spec_or_warn(self):
        """Plotbeschreibung für den Export; zu viele Reihen werden gemeldet statt abzustürzen."""
        try:
            return self.current_spec()
        except RadonlabError as error:
            QMessageBox.warning(self, tr("act_export", self.settings.language), str(error))
            return False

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
        lang = self.settings.language
        QMessageBox.about(self, tr("act_about", lang),
                          tr("about_text", lang, version=__version__) + "\n\n"
                          + self._nucdb_text(lang))

    @staticmethod
    def _nucdb_text(lang: str) -> str:
        try:
            return nuclides.describe(lang)
        except RadonlabError as error:
            return f"{error}\n{nuclides.attribution(lang)}"

    def apply_nucdb(self) -> None:
        """Stellt die Nukliddatenbank aus den Einstellungen ein; fehlt sie, gilt „automatisch“."""
        path = self.settings.get("nucdb_path")
        if path:
            try:
                nuclides.check(path)
            except RadonlabError as error:
                nuclides.configure(None)
                self.statusBar().showMessage(
                    tr("nucdb_fallback", self.settings.language, error=error), 15000)
                return
        nuclides.configure(path or None)

    def choose_nucdb(self) -> None:
        """Zeigt die geladene Nukliddatenbank und lässt eine andere wählen."""
        lang = self.settings.language
        box = QMessageBox(QMessageBox.Icon.Information, tr("act_nucdb", lang),
                          self._nucdb_text(lang), QMessageBox.StandardButton.Close, self)
        box.setInformativeText(tr("nucdb_hint", lang))
        choose = box.addButton(tr("nucdb_choose", lang), QMessageBox.ButtonRole.ActionRole)
        automatic = box.addButton(tr("nucdb_auto", lang), QMessageBox.ButtonRole.ResetRole)
        box.exec()
        if box.clickedButton() is automatic:
            self.settings.set("nucdb_path", "")
        elif box.clickedButton() is choose:
            start = self.settings.get("nucdb_path") or str(nuclides.database().location)
            path = QFileDialog.getExistingDirectory(self, tr("act_nucdb", lang), start)
            if not path:
                return
            try:
                nuclides.check(path)
            except RadonlabError as error:
                QMessageBox.warning(self, tr("act_nucdb", lang), str(error))
                return
            self.settings.set("nucdb_path", path)

    # Sitzung
    def _mark_dirty(self) -> None:
        if not self.dirty:
            self.dirty = True
            self._update_title()

    def _set_clean(self) -> None:
        self.dirty = False
        self._update_title()

    def _update_title(self) -> None:
        lang = self.settings.language
        name = self.session_path.stem if self.session_path else tr("untitled", lang)
        self.setWindowTitle(f"radonlab – {name}{' *' if self.dirty else ''}")

    def _may_discard(self) -> bool:
        """Fragt bei ungespeicherten Änderungen nach. ``False`` heißt: abbrechen."""
        if not self.dirty or not self.ask_user or not self.workspace.entries():
            return True
        lang = self.settings.language
        buttons = (QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                   | QMessageBox.StandardButton.Cancel)
        answer = QMessageBox.question(self, tr("unsaved_title", lang), tr("unsaved_text", lang),
                                      buttons, QMessageBox.StandardButton.Save)
        if answer == QMessageBox.StandardButton.Save:
            return self.save_session()
        return answer == QMessageBox.StandardButton.Discard

    def view_state(self) -> dict:
        """Zustand der Ansichten für die Sitzungsdatei."""
        return {
            "xmode": self.plot_view.mode,
            "smoothing": self.plot_view.smoothing_h,
            "tab": self.tabs.currentIndex(),
            "analysis": {type(tab).__name__: tab.state() for tab in self.analysis_tabs},
        }

    def _restore_view(self, view: dict) -> None:
        self.xmode.setCurrentIndex(max(self.xmode.findData(view.get("xmode", "time")), 0))
        self.smoothing.setValue(float(view.get("smoothing", 0.0)))
        for tab in self.analysis_tabs:
            tab.restore(view.get("analysis", {}).get(type(tab).__name__, {}))
        index = view.get("tab", 0)
        if isinstance(index, int) and 0 <= index < self.tabs.count():
            self.tabs.setCurrentIndex(index)

    def new_session(self) -> None:
        if self._may_discard():
            self.workspace.clear()
            self.session_path = None
            self._set_clean()

    def open_session(self) -> None:
        if not self._may_discard():
            return
        lang = self.settings.language
        path, _ = QFileDialog.getOpenFileName(self, tr("act_open_session", lang),
                                              self.settings.get("last_dir"),
                                              f"radonlab (*{SUFFIX})")
        if path:
            self.open_session_file(path, ask=False)

    def open_session_file(self, path, ask: bool = True) -> bool:
        """Öffnet eine Sitzung; mit ``ask`` vorher Rückfrage bei ungespeicherten Änderungen."""
        if ask and not self._may_discard():
            return False
        try:
            session = load_session(path)
        except RadonlabError as error:
            QMessageBox.warning(self, tr("act_open_session", self.settings.language), str(error))
            return False
        self.workspace.load_session(session)
        self._restore_view(session.view)
        self.plot_view.refresh()
        self.plot_view.fit()
        self.session_path = Path(path)
        self.settings.set("last_dir", str(Path(path).parent))
        self._set_clean()
        return True

    def save_session(self) -> bool:
        """Speichert unter dem bisherigen Namen oder fragt nach einem."""
        if self.session_path is None:
            return self.save_session_as()
        return self._write_session(self.session_path)

    def save_session_as(self) -> bool:
        lang = self.settings.language
        start = str(self.session_path or Path(self.settings.get("last_dir") or ".")
                    / f"radonlab{SUFFIX}")
        path, _ = QFileDialog.getSaveFileName(self, tr("act_save_as", lang), start,
                                              f"radonlab (*{SUFFIX})")
        return self._write_session(Path(path)) if path else False

    def _write_session(self, path: Path) -> bool:
        written = save_session(self.workspace.to_session(self.view_state()), path)
        # Die automatische Sicherung ist jetzt älter als die Datei; nach einem Absturz soll sie
        # nicht mehr angeboten werden.
        if written.resolve() != self.autosave_path.resolve():
            self.autosave_path.unlink(missing_ok=True)
        self.session_path = written
        self.settings.set("last_dir", str(written.parent))
        self._set_clean()
        self.statusBar().showMessage(tr("session_saved", self.settings.language,
                                        path=str(written)), 6000)
        return True

    def autosave(self) -> None:
        """Sichert ungespeicherte Änderungen nebenbei; die eigentliche Datei bleibt unberührt."""
        if self.dirty and self.workspace.entries():
            self.autosave_path.parent.mkdir(parents=True, exist_ok=True)
            save_session(self.workspace.to_session(self.view_state()), self.autosave_path)

    def _offer_restore(self) -> None:
        """Bietet nach einem Absturz die automatische Sicherung an."""
        if not self.autosave_path.exists() or self.workspace.entries():
            return
        lang = self.settings.language
        answer = QMessageBox.question(self, tr("restore_title", lang), tr("restore_text", lang))
        if answer == QMessageBox.StandardButton.Yes and self.open_session_file(
                self.autosave_path, ask=False):
            self.session_path = None
            self.dirty = True
            self._update_title()

    # Tagebuch und Notizen
    def _event_dialog(self, event: Event) -> Event | None:
        dialog = EventDialog(event, self.settings.tz, self.settings.language, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return dialog.result_event()
        return None

    def edit_event(self, index: int) -> None:
        """Bearbeitet einen Tagebuch-Eintrag; ``-1`` legt einen neuen an."""
        if index < 0:
            template = Event(pd.Timestamp.now(tz=self.settings.tz).floor("min"))
        else:
            template = self.workspace.events[index]
        event = self._event_dialog(template)
        if event is None:
            return
        if index < 0:
            self.workspace.add_event(event)
        else:
            self.workspace.replace_event(index, event)

    def add_event_at(self, seconds: float) -> None:
        start = pd.Timestamp(seconds, unit="s", tz="UTC").tz_convert(self.settings.tz).floor("min")
        event = self._event_dialog(Event(start))
        if event is not None:
            self.workspace.add_event(event)

    def add_event_from_region(self) -> None:
        selected = self.plot_view.selected_seconds()
        if selected is None:
            self.statusBar().showMessage(tr("range_needed", self.settings.language), 5000)
            return
        tz = self.settings.tz
        start, end = (pd.Timestamp(value, unit="s", tz="UTC").tz_convert(tz).floor("min")
                      for value in selected)
        event = self._event_dialog(Event(start, end))
        if event is not None:
            self.workspace.add_event(event)

    def add_note_at(self, seconds: float, value: float) -> None:
        lang = self.settings.language
        text, accepted = QInputDialog.getText(self, tr("act_note_here", lang),
                                              tr("note_prompt", lang))
        if accepted and text.strip():
            time = pd.Timestamp(seconds, unit="s", tz="UTC")
            # Radon wird in Bq/m³ gespeichert; zeigt das obere Feld eine andere Größe, bleibt der
            # Wert in deren Einheit.
            stored = float(convert(value, self.settings.unit, BQ_M3)) \
                if self.plot_view.main_kind == "radon" else float(value)
            self.workspace.add_annotation(Annotation(time, stored, text.strip()))

    def show_note_menu(self, index: int, position) -> None:
        self._note_index = index
        self.note_menu.exec(position)

    def _edit_note(self) -> None:
        lang = self.settings.language
        note = self.workspace.annotations[self._note_index]
        text, accepted = QInputDialog.getText(self, tr("act_note_edit", lang),
                                              tr("note_prompt", lang), text=note.text)
        if accepted and text.strip():
            self.workspace.replace_annotation(self._note_index,
                                              Annotation(note.time, note.value, text.strip()))

    def _delete_note(self) -> None:
        self.workspace.remove_annotation(self._note_index)

    def import_diary(self) -> None:
        lang = self.settings.language
        path, _ = QFileDialog.getOpenFileName(self, tr("diary_import", lang),
                                              self.settings.get("last_dir"), "CSV (*.csv)")
        if not path:
            return
        try:
            events = read_events_csv(path, self.settings.tz)
        except RadonlabError as error:
            QMessageBox.warning(self, tr("diary_import", lang), str(error))
            return
        for event in events:
            self.workspace.add_event(event)

    def export_diary(self) -> None:
        lang = self.settings.language
        path, _ = QFileDialog.getSaveFileName(self, tr("diary_export", lang),
                                              str(Path(self.settings.get("last_dir") or ".")
                                                  / "tagebuch.csv"), "CSV (*.csv)")
        if path:
            write_events_csv(self.workspace.events, path, self.settings.tz)

    # Daten und Bericht
    def export_data(self) -> None:
        """Schreibt die ausgewählte Reihe als CSV."""
        lang = self.settings.language
        entry = self.workspace.current_entry()
        if entry is None:
            self.statusBar().showMessage(tr("select_series_first", lang), 5000)
            return
        start = str(Path(self.settings.get("last_dir") or ".") / f"{entry.name}.csv")
        path, _ = QFileDialog.getSaveFileName(self, tr("act_export_data", lang), start,
                                              "CSV (*.csv)")
        if path:
            write_series_csv(entry.series, path, self.settings.unit, self.settings.tz)
            self.statusBar().showMessage(tr("export_done", lang, path=path), 8000)

    def report_input(self) -> ReportInput:
        """Inhalt des Berichts aus dem Arbeitsbereich: sichtbare Reihen, Notizen, Tagebuch."""
        entries = self.workspace.visible()
        session = self.workspace.to_session()
        extra = []
        for tab in self.analysis_tabs:
            keys = {DecayTab: "tab_decay", BuildupTab: "tab_buildup",
                    VentilationTab: "tab_ventilation"}
            # Nur Ergebnisse, die noch zur ausgewählten Reihe passen: Ein verdeckter Reiter
            # rechnet nicht nach, sein altes Ergebnis kann zu einer geänderten Reihe gehören.
            if type(tab) in keys and tab.result_is_current():
                extra.append((tr(keys[type(tab)], self.settings.language), tab.spec,
                              tab.summary.text().splitlines()))
        title = self.session_path.stem if self.session_path else ""
        return ReportInput(
            series=[entry.series for entry in entries],
            title=title,
            notes=self.workspace.notes,
            comments={entry.name: entry.comment for entry in entries if entry.comment},
            events=session.events,
            annotations=session.annotations,
            gaps=session.gaps,
            unit=self.settings.unit,
            tz=self.settings.tz,
            lang=self.settings.language,
            thresholds=self.settings.thresholds,
            colors={entry.name: entry.style.color or LIGHT.series[entry.slot]
                    for entry in entries},
            extra=extra,
        )

    def create_report(self) -> None:
        lang = self.settings.language
        if not self.workspace.visible():
            self.statusBar().showMessage(tr("needs_series", lang), 5000)
            return
        name = (self.session_path.stem if self.session_path else "bericht") + ".html"
        path, _ = QFileDialog.getSaveFileName(self, tr("act_report", lang),
                                              str(Path(self.settings.get("last_dir") or ".")
                                                  / name),
                                              "HTML (*.html);;PDF (*.pdf)")
        if not path:
            return
        report = self.report_input()
        self.statusBar().showMessage(tr("computing", lang))
        self.runner.submit(
            "report", lambda: write_report(report, path),
            lambda written: self.statusBar().showMessage(tr("export_done", lang,
                                                            path=str(written)), 8000),
            lambda error: QMessageBox.warning(self, tr("act_report", lang), error),
        )

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        # Eigene Einträge anderer NucOffice-Tools übernehmen, sobald das Fenster aktiv wird.
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            nuclides.refresh()
        super().changeEvent(event)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        super().showEvent(event)
        QTimer.singleShot(0, self.hide_stale_tab_bars)
        if not self._layout_restored:
            # Ohne gespeicherte Fensterlage: rechts genug Platz, damit die Kennzahlen lesbar
            # sind. Vor dem ersten Anzeigen übernimmt Qt die Breite nicht.
            self._layout_restored = True
            QTimer.singleShot(0, lambda: self.resizeDocks(
                [self.stats_dock], [self.STATS_WIDTH], Qt.Orientation.Horizontal))

    def hide_stale_tab_bars(self) -> None:
        """Blendet Reiterleisten der Andockfenster aus, die Qt beim Gruppieren liegen lässt.

        Werden drei Andockfenster nacheinander zu Reitern gruppiert, legt Qt für die Gruppe eine
        neue Leiste an und lässt die alte mit nur zwei Reitern sichtbar stehen. Sie lag dann
        mitten im Fenster über dem Plot. Ausgeblendet wird jede Leiste, deren Reiter vollständig
        in einer anderen, größeren Leiste vorkommen.
        """
        direct = Qt.FindChildOption.FindDirectChildrenOnly
        bars = [bar for bar in self.findChildren(QTabBar, options=direct) if bar.isVisible()]
        tabs = {bar: {bar.tabText(i) for i in range(bar.count())} for bar in bars}
        for bar in bars:
            if any(other is not bar and tabs[bar] < tabs[other] for other in bars):
                bar.hide()

    # Fensterlage merken
    def _restore_layout(self) -> None:
        store = self.settings.store()
        geometry, state = store.value("geometry"), store.value("window_state")
        if isinstance(geometry, QByteArray):
            self.restoreGeometry(geometry)
        self._layout_restored = isinstance(state, QByteArray) and self.restoreState(state)
        keep_on_screen(self)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt-Namensschema
        if not self._may_discard():
            event.ignore()
            return
        self._autosave_timer.stop()
        self.runner.cancel_all()
        self.device_panel.shutdown()
        self.autosave_path.unlink(missing_ok=True)
        self.settings.set("clean_exit", "1")
        store = self.settings.store()
        store.setValue("geometry", self.saveGeometry())
        store.setValue("window_state", self.saveState())
        super().closeEvent(event)
