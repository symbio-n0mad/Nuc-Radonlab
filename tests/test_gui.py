"""Tests der Oberfläche. Sie laufen ohne Bildschirm (offscreen)."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QSettings  # noqa: E402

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


def make_window(settings, tmp_path):
    return MainWindow(settings, autosave_path=tmp_path / "autosave.rdeproj", ask_user=False)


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
    assert window.stats_panel.columnCount() == 1  # Seitenleiste: nur die ausgewählte Reihe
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
    qtbot.waitUntil(report.exists, timeout=TIMEOUT)
    assert "messwerte_buero" in report.read_text()
    data = tmp_path / "daten.csv"
    monkeypatch.setattr("radonlab.gui.main_window.QFileDialog.getSaveFileName",
                        lambda *args, **kwargs: (str(data), ""))
    window.export_data()
    assert data.read_text().startswith("time_local,time_utc")
