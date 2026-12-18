"""Tests der Oberfläche. Sie laufen ohne Bildschirm (offscreen)."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import pandas as pd  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QDialog  # noqa: E402

from radonlab.core.series import Flag, TimeAnchor, localize  # noqa: E402
from radonlab.gui.dialogs import AnchorDialog, StyleDialog  # noqa: E402
from radonlab.gui.main_window import MainWindow  # noqa: E402
from radonlab.gui.settings import Settings, parse_thresholds  # noqa: E402
from radonlab.gui.workspace import Workspace  # noqa: E402
from radonlab.plotting.mpl import DARK  # noqa: E402

TIMEOUT = 30_000


@pytest.fixture
def settings(tmp_path):
    return Settings(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))


def make_window(settings, tmp_path, dwd_client=None):
    return MainWindow(settings, autosave_path=tmp_path / "autosave.rdeproj", ask_user=False,
                      profiles_folder=tmp_path / "profiles", dwd_client=dwd_client)


@pytest.fixture
def window(qtbot, settings, data_dir, tmp_path):
    window = make_window(settings, tmp_path)
    qtbot.addWidget(window)
    window.resize(1400, 850)
    window.show()
    window.load_paths([data_dir / "messwerte_buero.txt", data_dir / "HWZ-hermetisch-Fass.txt"])
    return window


def wait_for_summaries(qtbot, window):
    qtbot.waitUntil(lambda: all(entry.summary is not None
                                for entry in window.workspace.visible()), timeout=TIMEOUT)


class _Drop:
    """Einfacher Ersatz für ein Qt-Drop-Ereignis."""

    def __init__(self, paths):
        from PySide6.QtCore import QMimeData, QUrl

        self.data = QMimeData()
        self.data.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])

    def mimeData(self):  # noqa: N802
        return self.data

    def acceptProposedAction(self):  # noqa: N802
        pass


def test_thresholds_text():
    assert parse_thresholds("100, 300") == (100.0, 300.0)
    assert parse_thresholds("") == ()
    with pytest.raises(ValueError):
        parse_thresholds("hundert")


def test_workspace_slots_and_errors(qapp, data_dir):
    workspace = Workspace()
    added, errors = workspace.load_files(
        [data_dir / "messwerte_buero.txt", data_dir / "messwerte_urlaub.txt",
         data_dir / "example-urlaub-gl.txt"]
    )
    assert [entry.slot for entry in added] == [0, 1]
    assert len(errors) == 1 and "keine Messwerte" in errors[0]
    workspace.remove(added[0].key)
    assert workspace.current == added[1].key
    assert workspace.add_series(added[0].series).slot == 0  # freier Platz wird wiederverwendet


def test_start_shows_drop_hint(qtbot, settings, tmp_path):
    window = make_window(settings, tmp_path)
    qtbot.addWidget(window)
    assert window.series_stack.currentIndex() == 0
    assert not window.act_export.isEnabled()


def test_loading_fills_list_plot_and_metrics(qtbot, window):
    assert window.series_stack.currentIndex() == 1
    assert window.series_panel.list.count() == 2
    assert "HWZ-hermetisch-Fass" in window.plot_view.banner.text()  # ohne Uhrzeit
    wait_for_summaries(qtbot, window)
    # Seitenleiste: nur die ausgewählte Reihe, Bezeichnung und Wert als eigene Spalten
    sidebar = window.stats_panel
    assert sidebar.columnCount() == 2 and sidebar.verticalHeader().isHidden()
    sidebar_labels = [sidebar.item(row, 0).text() for row in range(sidebar.rowCount())]
    mean = sidebar.item(sidebar_labels.index("Mittelwert"), 1).text()
    assert "Bq/m³" in mean
    assert sidebar.columnWidth(1) >= sidebar.fontMetrics().horizontalAdvance(mean)
    assert window.compare_panel.columnCount() == 2  # Vergleich: alle sichtbaren
    labels = [window.compare_panel.verticalHeaderItem(row).text()
              for row in range(window.compare_panel.rowCount())]
    assert "Mittelwert" in labels
    window.workspace.set_current(window.workspace.entries()[1].key)
    assert window.stats_panel.horizontalHeaderItem(0).text() == "HWZ-hermetisch-Fass"


def test_drop_and_error_message(qtbot, window, data_dir):
    window.dropEvent(_Drop([data_dir / "example-urlaub-gl.txt", data_dir / "messwerte_urlaub.txt"]))
    assert len(window.workspace.entries()) == 3
    assert window.error_box is not None and "keine Messwerte" in window.error_box.text()


def test_exclude_range_updates_flags_and_metrics(qtbot, window):
    wait_for_summaries(qtbot, window)
    entry = window.workspace.entries()[0]
    window.workspace.set_current(entry.key)
    window.plot_view.show_region(True)
    seconds = window.plot_view.gaps.compress(
        [localize("2025-05-01 00:00").timestamp(), localize("2025-05-07 23:59").timestamp()]
    )
    window.plot_view.region.setRegion(tuple(seconds))
    window.mark_selection(True)
    flags = window.workspace.get(entry.key).series.flags
    assert np.count_nonzero(flags & Flag.EXCLUDED) == 7 * 24
    qtbot.waitUntil(lambda: window.workspace.get(entry.key).summary is not None
                    and window.workspace.get(entry.key).summary.n_excluded == 168,
                    timeout=TIMEOUT)
    window.mark_selection(False)
    assert not np.any(window.workspace.get(entry.key).series.flags & Flag.EXCLUDED)


def test_hide_range_on_axis(window):
    window.plot_view.show_region(True)
    window.hide_selection()
    assert len(window.workspace.gaps) == 1
    assert not window.plot_view.region.isVisible()
    window.workspace.clear_gaps()
    assert window.workspace.gaps == []


def test_elapsed_mode_shows_series_without_clock(window):
    window.xmode.setCurrentIndex(window.xmode.findData("elapsed"))
    window.plot_view.refresh()
    assert len(window.plot_view._drawn) == 2
    assert window.plot_view.banner.isHidden()


def test_anchor_and_style_dialogs(qtbot, window):
    entry = window.workspace.entries()[1]
    dialog = AnchorDialog(entry, "Europe/Berlin", "de")
    qtbot.addWidget(dialog)
    dialog.end_button.setChecked(True)
    dialog.time_edit.setDateTime(dialog.time_edit.dateTime().fromString("23.09.2021 08:00",
                                                                         "dd.MM.yyyy HH:mm"))
    anchor, stamp_at = dialog.result_anchor()
    assert anchor == TimeAnchor("end", localize("2021-09-23 08:00"))
    assert "05.08.2021 14:00" in dialog.preview.text()
    window.workspace.set_anchor(entry.key, anchor, stamp_at)
    assert window.workspace.get(entry.key).series.anchor is not None

    style_dialog = StyleDialog(entry, window.theme, "de")
    qtbot.addWidget(style_dialog)
    style_dialog.name.setText("Fass 5 L")
    style_dialog.width.setValue(2.0)
    style, name = style_dialog.result_style()
    window.workspace.set_style(entry.key, style, name)
    assert window.workspace.get(entry.key).name == "Fass 5 L"
    assert window.series_panel.list.item(1).text().startswith("Fass 5 L")


@pytest.mark.parametrize("index", [1, 2, 3, 4, 5])
def test_analysis_tabs_compute(qtbot, window, index):
    window.tabs.setCurrentIndex(index)
    tab = window.tabs.currentWidget()
    qtbot.waitUntil(lambda: tab.spec is not None, timeout=TIMEOUT)
    assert tab.stack.currentIndex() == 1


def test_analysis_needs_clock_time(qtbot, window):
    first = window.workspace.entries()[0]
    window.workspace.set_visible(first.key, False)
    window.tabs.setCurrentIndex(1)
    tab = window.tabs.currentWidget()
    qtbot.waitUntil(lambda: "Uhrzeit" in tab.message.text(), timeout=TIMEOUT)


def test_export_current_view(qtbot, window, tmp_path, monkeypatch):
    target = tmp_path / "verlauf.png"
    monkeypatch.setattr("radonlab.gui.main_window.QFileDialog.getSaveFileName",
                        lambda *args, **kwargs: (str(target), ""))
    window.export_plot()
    assert target.stat().st_size > 1000


def test_language_and_theme_switch(qtbot, window, settings):
    settings.set("language", "en")
    assert window.tabs.tabText(0) == "Time series"
    assert window.menu_file.title() == "&File"
    settings.set("theme", "dark")
    assert window.theme is DARK
    settings.set("unit", "pCi/L")
    window.plot_view.refresh()
    assert "pCi/L" in window.plot_view.item.getAxis("left").labelText


def test_decay_tab_and_mouse_window(qtbot, window):
    from radonlab.gui.analysis_tabs import DecayTab

    window.workspace.set_current(window.workspace.entries()[1].key)
    tab = next(tab for tab in window.analysis_tabs if isinstance(tab, DecayTab))
    window.tabs.setCurrentWidget(tab)
    qtbot.waitUntil(lambda: "78.9" in tab.summary.text(), timeout=TIMEOUT)
    assert tab.selector is not None
    tab.volume.setText("4.5")
    tab._window_selected(200.4, 700.2)
    assert (tab.start.text(), tab.end.text()) == ("200", "700")
    qtbot.waitUntil(lambda: "200 h bis 700 h" in tab.summary.text(), timeout=TIMEOUT)
    assert "Leckfluss" in tab.summary.text()
    tab.reset_window()
    assert tab.start.text() == ""


def test_shift_drag_marks_range_and_enables_actions(window):
    assert not window.act_exclude.isEnabled()
    window.plot_view._region_drawn(10.0, 5.0)
    assert window.plot_view.region.isVisible()
    assert sorted(window.plot_view.region.getRegion()) == [5.0, 10.0]
    assert window.act_exclude.isEnabled() and window.act_select.isChecked()
    assert window.plot_view.region_hint.isVisible()
    window.act_hide_region.trigger()
    assert not window.plot_view.region.isVisible() and not window.act_exclude.isEnabled()


def test_docs_location():
    from radonlab.gui.main_window import docs_index

    assert docs_index().parts[-4:] == ("docs", "_build", "html", "index.html")


def test_session_save_and_reopen_restores_everything(qtbot, window, settings, tmp_path,
                                                     monkeypatch):
    from radonlab.io.session import Annotation, Event

    wait_for_summaries(qtbot, window)
    first, second = window.workspace.entries()
    window.workspace.mark_mask(first.key, np.arange(len(first.series)) < 10, True)
    window.workspace.set_anchor(second.key, TimeAnchor("end", localize("2021-09-23 08:00")),
                                "interval_end")
    style, _ = StyleDialog(second, window.theme, "de").result_style()
    style.color = "#abcdef"
    window.workspace.set_style(second.key, style, "Fass")
    window.workspace.add_gap(1.735e9, 1.736e9)
    window.workspace.add_event(Event(localize("2025-05-01 08:00"), None, "Lüften"))
    window.workspace.add_annotation(Annotation(localize("2025-05-03 16:00"), 539.0, "Max"))
    window.workspace.set_notes("Sitzungsnotiz")
    window.workspace.set_comment(first.key, "Büro EG")
    window.workspace.set_current(second.key)
    window.xmode.setCurrentIndex(window.xmode.findData("elapsed"))
    profile = window.analysis_tabs[0]
    profile.group.setCurrentIndex(profile.group.findData("weekday"))
    window.tabs.setCurrentIndex(3)
    assert window.dirty and window.windowTitle().endswith("*")

    target = tmp_path / "sitzung.rdeproj"
    monkeypatch.setattr("radonlab.gui.main_window.QFileDialog.getSaveFileName",
                        lambda *args, **kwargs: (str(target), ""))
    assert window.save_session()
    assert not window.dirty and window.windowTitle() == "radonlab – sitzung"

    other = make_window(settings, tmp_path)
    qtbot.addWidget(other)
    other.load_paths([target])
    entries = other.workspace.entries()
    assert [entry.name for entry in entries] == ["messwerte_buero", "Fass"]
    assert np.count_nonzero(entries[0].series.flags & Flag.EXCLUDED) == 10
    assert entries[1].series.anchor.when == localize("2021-09-23 08:00")
    assert entries[1].style.color == "#abcdef" and entries[0].comment == "Büro EG"
    assert other.workspace.current == entries[1].key
    assert other.workspace.gaps == [(1.735e9, 1.736e9)]
    assert other.workspace.events[0].category == "Lüften"
    assert other.workspace.annotations[0].text == "Max"
    assert other.notes_panel.notes.toPlainText() == "Sitzungsnotiz"
    assert other.plot_view.mode == "elapsed" and other.tabs.currentIndex() == 3
    assert other.analysis_tabs[0].group.currentData() == "weekday"
    assert not other.dirty


def test_autosave_only_when_changed(window):
    window.dirty = False
    window.autosave()
    assert not window.autosave_path.exists()
    window.workspace.set_notes("geändert")
    window.autosave()
    assert window.autosave_path.exists()
    window.close()
    assert not window.autosave_path.exists()


def test_empty_export_lands_in_diary(window, data_dir):
    window.load_paths([data_dir / "messwerte_urlaub.txt"])
    assert window.workspace.events[0].category == "messwerte_urlaub"
    assert window.diary_panel.table.rowCount() == 1
    assert "Tagebuch" in window.error_box.text()


def test_notes_panel_writes_to_workspace(qtbot, window):
    window.notes_panel.notes.setPlainText("Hallo")
    window.notes_panel.comment.setPlainText("Kommentar")
    qtbot.waitUntil(lambda: window.workspace.notes == "Hallo", timeout=TIMEOUT)
    assert window.workspace.current_entry().comment == "Kommentar"


def test_note_and_event_from_plot(window, monkeypatch):
    from radonlab.gui.diary import EventDialog

    monkeypatch.setattr("radonlab.gui.main_window.QInputDialog.getText",
                        lambda *args, **kwargs: ("Spitze", True))
    window.add_note_at(1.746e9, 400.0)
    assert window.workspace.annotations[0].text == "Spitze"
    monkeypatch.setattr(EventDialog, "exec", lambda self: True)
    window.plot_view._region_drawn(*window.plot_view.gaps.compress([1.74e9, 1.741e9]))
    window.add_event_from_region()
    event = window.workspace.events[0]
    assert event.end is not None and event.end > event.start
    window.plot_view.refresh()
    window._note_index = 0
    window._delete_note()
    assert window.workspace.annotations == []


def test_report_and_data_export(qtbot, window, tmp_path, monkeypatch):
    report = tmp_path / "bericht.html"
    monkeypatch.setattr("radonlab.gui.main_window.QFileDialog.getSaveFileName",
                        lambda *args, **kwargs: (str(report), ""))
    window.create_report()
    # Erst die Fertig-Meldung: Die Datei entsteht im Hintergrund und kann noch halb sein.
    qtbot.waitUntil(lambda: str(report) in window.statusBar().currentMessage(), timeout=TIMEOUT)
    assert "messwerte_buero" in report.read_text()
    data = tmp_path / "daten.csv"
    monkeypatch.setattr("radonlab.gui.main_window.QFileDialog.getSaveFileName",
                        lambda *args, **kwargs: (str(data), ""))
    window.export_data()
    assert data.read_text().startswith("time_local,time_utc")



SENSOR_CSV = "Zeit;Temperatur °C;Feuchte %\n" + "\n".join(
    f"{(pd.Timestamp('2025-05-01') + pd.Timedelta(minutes=10 * i)):%d.%m.%Y %H:%M};"
    + f"{20 + (i % 50) / 10:.1f}".replace(".", ",") + f";{min(100, 60 + i % 45)}"
    for i in range(6 * 24 * 10))


def test_sensor_table_with_wizard_and_saved_profile(qtbot, window, tmp_path, monkeypatch):
    from radonlab.gui.importer import ImportWizard

    path = tmp_path / "klima.csv"
    path.write_text(SENSOR_CSV)
    wizard = ImportWizard(path, "Europe/Berlin", "de", window.profiles_folder)
    qtbot.addWidget(wizard)
    assert wizard.time_column.currentData() == 0
    wizard.profile_name.setText("Klimalogger")
    monkeypatch.setattr(QDialog, "accept", lambda self: None)
    wizard.accept()
    assert [item.quantity for item in wizard.result_series()] == ["temperature", "humidity"]
    assert (window.profiles_folder / "Klimalogger.json").exists()

    window.load_paths([path])  # passendes Profil: ohne Assistent
    kinds = [entry.series.quantity for entry in window.workspace.entries()]
    assert kinds.count("temperature") == 1 and kinds.count("humidity") == 1
    humidity = window.workspace.entries()[-1].series
    assert np.count_nonzero(humidity.flags & Flag.SATURATED) > 0  # 100 % markiert
    window.plot_view.refresh()
    assert set(window.plot_view.extra_plots) == {"temperature", "humidity"}
    assert window.plot_view.extra.isVisible()


def test_table_without_profile_needs_wizard(window, tmp_path):
    path = tmp_path / "unbekannt.txt"
    path.write_text("1 2\n3 4\n5 6\n")
    window.load_paths([path])
    assert "Assistent" in window.error_box.text()


def test_correlation_tab_and_difference(qtbot, window, tmp_path, monkeypatch):
    from radonlab.gui.analysis_tabs import CorrelationTab
    from radonlab.gui.sensors import DifferenceDialog

    path = tmp_path / "klima.csv"
    path.write_text(SENSOR_CSV)
    window.ask_user = True
    monkeypatch.setattr("radonlab.gui.importer.ImportWizard.exec", lambda self: (
        self.accept(), QDialog.DialogCode.Accepted)[1])
    window.load_paths([path])
    window.ask_user = False
    tab = next(tab for tab in window.analysis_tabs if isinstance(tab, CorrelationTab))
    tab.first.setCurrentIndex(tab.first.findText("messwerte_buero"))
    tab.second.setCurrentIndex(tab.second.findText("klima Temperatur °C"))
    window.tabs.setCurrentWidget(tab)
    qtbot.waitUntil(lambda: "r = " in tab.summary.text(), timeout=TIMEOUT)
    tab.matrix.setChecked(True)
    qtbot.waitUntil(lambda: tab.spec is not None and type(tab.spec).__name__ == "MatrixSpec",
                    timeout=TIMEOUT)
    monkeypatch.setattr(DifferenceDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    before = len(window.workspace.entries())
    window.add_difference()
    assert len(window.workspace.entries()) == before + 1


def test_weather_dialog_with_fake_server(qtbot, settings, tmp_path, monkeypatch):
    from test_sensors import FakeDwd

    from radonlab.gui.sensors import WeatherDialog
    from radonlab.io import dwd

    client = dwd.Client(tmp_path / "cache", FakeDwd())
    window = make_window(settings, tmp_path, client)
    qtbot.addWidget(window)
    dialog = WeatherDialog(window.workspace, window.runner, "Europe/Berlin", "de", client)
    qtbot.addWidget(dialog)
    dialog.query.setText("Freiburg")
    dialog.search()
    qtbot.waitUntil(lambda: dialog.results.count() == 1, timeout=TIMEOUT)
    station, parameters, start, end = dialog.request()
    assert station.name == "Freiburg" and parameters == ["temperature", "pressure"]
    # Die Fake-Station hat keine Luftdruck-Dateien: Temperatur kommt trotzdem, mit Hinweis.
    loaded = client.load(station, parameters, localize("2025-01-01"),
                         localize("2025-01-01 05:00"))
    window._weather_loaded(loaded)
    assert [entry.name for entry in window.workspace.entries()] == ["DWD Freiburg Temperatur"]
    assert window.weather_notes == ["Freiburg misst keine Luftdruck-Werte."]


def test_window_fits_small_screens(window, qtbot):
    """Die Bedienleisten brechen um; das Fenster passt auch auf kleine Bildschirme."""
    for index in range(window.tabs.count()):
        window.tabs.setCurrentIndex(index)
        hint = window.minimumSizeHint()
        assert hint.width() <= 1000, window.tabs.tabText(index)
        assert hint.height() <= 600, window.tabs.tabText(index)
    window.resize(980, 600)
    qtbot.waitUntil(lambda: window.width() == 980)


def test_no_stale_dock_tab_bars(window, qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QTabBar

    direct = Qt.FindChildOption.FindDirectChildrenOnly

    def visible_groups():
        return [frozenset(bar.tabText(i) for i in range(bar.count()))
                for bar in window.findChildren(QTabBar, options=direct) if bar.isVisible()]

    qtbot.waitUntil(lambda: len(visible_groups()) == 2)
    assert sorted(len(group) for group in visible_groups()) == [2, 3]


def test_nucdb_setting_and_fallback(qtbot, settings, tmp_path):
    from radonlab.physics import nuclides

    window = make_window(settings, tmp_path)
    qtbot.addWidget(window)
    assert "CC BY 4.0" in window._nucdb_text("de")
    location = str(nuclides.database().location)
    try:
        settings.set("nucdb_path", location)
        assert nuclides.configured_path() == location
        settings.set("nucdb_path", str(tmp_path))
        assert nuclides.configured_path() is None
        assert "automatische" in window.statusBar().currentMessage()
    finally:
        nuclides.configure(None)
    assert window.act_nucdb in window.menu_view.actions()
    window.settings.set("language", "en")
    assert window.act_nucdb.text() == "Nuclear database …"
