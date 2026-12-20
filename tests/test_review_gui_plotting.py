"""Regressionstests zur Prüfung von Oberfläche und Plots (Dezember 2026)."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from matplotlib.figure import Figure  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402

from radonlab.analysis.correlate import correlate  # noqa: E402
from radonlab.core.errors import RadonlabError  # noqa: E402
from radonlab.core.series import Flag, Series, TimeAnchor, epoch_seconds, localize  # noqa: E402
from radonlab.core.units import BQ_M3, PCI_L  # noqa: E402
from radonlab.gui.dialogs import AnchorDialog  # noqa: E402
from radonlab.gui.main_window import MainWindow  # noqa: E402
from radonlab.gui.sensors import DifferenceDialog  # noqa: E402
from radonlab.gui.settings import Settings  # noqa: E402
from radonlab.gui.workspace import SeriesStyle  # noqa: E402
from radonlab.plotting import mpl  # noqa: E402
from radonlab.plotting.spec import (  # noqa: E402
    _rolling_mean,
    correlation_in_units,
    heatmap_spec,
    timeseries_spec,
)

TIMEOUT = 30_000


@pytest.fixture
def settings(tmp_path):
    return Settings(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))


def make_window(settings, tmp_path):
    return MainWindow(settings, autosave_path=tmp_path / "autosave.rdeproj", ask_user=False,
                      profiles_folder=tmp_path / "profiles")


@pytest.fixture
def window(qtbot, settings, tmp_path):
    window = make_window(settings, tmp_path)
    qtbot.addWidget(window)
    window.resize(1400, 850)
    window.show()
    return window


def hourly(name, n=48, start="2025-01-06 00:00", quantity="radon", unit=BQ_M3, values=None):
    values = np.arange(n, dtype=float) * 10 + 100 if values is None else values
    return Series(name, values, 3600.0, quantity=quantity, unit=unit,
                  anchor=TimeAnchor("start", localize(start)))


def tab_of(window, name):
    return next(tab for tab in window.analysis_tabs if type(tab).__name__ == name)


def wavy(name, offset, amplitude, seed):
    rng = np.random.default_rng(seed)
    return hourly(name, 400, values=offset + amplitude * np.sin(np.arange(400) / 5)
                  + rng.normal(0, 5, 400))


# 1: Korrelation in der Anzeigeeinheit
def test_correlation_shown_in_display_unit(window, settings):
    a, b = wavy("A", 100, 50, 1), wavy("B", 200, 80, 2)
    raw = correlate(a, b, "raw", 48.0)
    shown = correlation_in_units(raw, a, b, PCI_L)
    assert np.allclose(shown.x, raw.x / 37) and np.allclose(shown.y, raw.y / 37)
    assert shown.slope == pytest.approx(raw.slope)
    assert shown.intercept == pytest.approx(raw.intercept / 37)
    assert shown.r == raw.r
    temperature = hourly("T", 400, quantity="temperature", unit="°C", values=np.asarray(a.values))
    mixed = correlation_in_units(correlate(a, temperature, "raw", 48.0), a, temperature, PCI_L)
    assert mixed.slope == pytest.approx(correlate(a, temperature, "raw", 48.0).slope * 37)

    window.workspace.add_series(a)
    window.workspace.add_series(b)
    settings.set("unit", PCI_L)
    tab = tab_of(window, "CorrelationTab")
    tab._fill_series()
    tab.second.setCurrentIndex(1)
    tab.level.setCurrentIndex(tab.level.findData("raw"))
    spec, _ = tab.prepare()()
    assert "pCi/L" in spec.panels[0].xlabel
    assert np.max(spec.panels[0].lines[0].x) < 5  # pCi/L, nicht Bq/m³


# 2: Offset und Raumluft folgen dem Einheitenwechsel
def test_decay_fields_follow_unit(window, settings):
    tab = tab_of(window, "DecayTab")
    tab.offset_value.setText("37")
    tab.ambient.setText("74")
    settings.set("unit", PCI_L)
    assert float(tab.offset_value.text()) == pytest.approx(1.0)
    assert float(tab.ambient.text()) == pytest.approx(2.0)
    assert tab.offset_value.placeholderText() == PCI_L
    state = tab.state()
    settings.set("unit", BQ_M3)
    tab.restore(state)  # gespeichert in pCi/L, jetzt Bq/m³
    assert float(tab.offset_value.text()) == pytest.approx(37.0)


# 3: Glätten neben einem ausgesparten Zeitraum wie in der Oberfläche
def test_export_smoothing_ignores_hidden_range(window):
    values = np.full(200, 100.0)
    values[80:120] = 1000.0
    entry = window.workspace.add_series(hourly("A", 200, values=values))
    times = epoch_seconds(entry.series.times)
    window.workspace.add_gap(times[79] + 1, times[120] - 1)
    window.smoothing.setValue(12)
    spec = window.plot_view.export_spec()
    smooth = next(line for line in spec.lines if line.emphasis == "smooth")
    finite = smooth.y[np.isfinite(smooth.y)]
    assert np.allclose(finite, 100.0)


# 4: Bericht ohne veraltete Ergebnisse
def test_report_skips_stale_decay(qtbot, window, data_dir):
    window.load_paths([data_dir / "HWZ-hermetisch-Fass.txt", data_dir / "messwerte_buero.txt"])
    fass = window.workspace.entries()[0]
    window.workspace.set_current(fass.key)
    decay = tab_of(window, "DecayTab")
    window.tabs.setCurrentWidget(decay)
    qtbot.waitUntil(lambda: decay.spec is not None, timeout=60_000)
    assert [title for title, _, _ in window.report_input().extra]
    window.tabs.setCurrentIndex(0)
    window.workspace.remove(fass.key)
    assert window.report_input().extra == []


# 5: Export ohne sichtbare Reihe und mit zu vielen Reihen
def test_export_without_or_with_too_many_series(window, monkeypatch):
    entry = window.workspace.add_series(hourly("A"))
    window.workspace.set_visible(entry.key, False)
    assert window.current_spec() is None
    window.workspace.set_visible(entry.key, True)
    for index in range(8):
        window.workspace.add_series(hourly(f"S{index}"))
    warnings = []
    monkeypatch.setattr("radonlab.gui.main_window.QMessageBox.warning",
                        lambda *args: warnings.append(args[2]))
    window.export_plot()
    assert warnings and "8" in warnings[0]


# 6: Bereichsauswahl trifft die gezeichneten Punkte
def test_selection_matches_drawn_points(window):
    entry = window.workspace.add_series(hourly("A"))
    window.plot_view.refresh()
    low = localize("2025-01-06 12:45").timestamp()
    high = localize("2025-01-06 14:15").timestamp()
    window.plot_view.show_region(True)
    window.plot_view.region.setRegion((low, high))
    mask = window.plot_view.selection_mask(entry)
    hours = entry.series.local_times()[mask].hour.tolist()
    assert hours == [13, 14]


# 7: Sitzung stellt die gewählten Reihen wieder her
def test_session_restores_series_choice(qtbot, window, settings, tmp_path):
    rng = np.random.default_rng(3)
    first = window.workspace.add_series(hourly("A", 200))
    b = window.workspace.add_series(hourly("B", 200, values=rng.normal(100, 10, 200)))
    c = window.workspace.add_series(hourly("C", 200, values=rng.normal(100, 10, 200)))
    window.workspace.remove(first.key)
    tab = tab_of(window, "CorrelationTab")
    tab._fill_series()
    tab.first.setCurrentIndex(tab.first.findData(b.key))
    tab.second.setCurrentIndex(tab.second.findData(c.key))
    path = tmp_path / "corr.rdeproj"
    window._write_session(path)
    other = make_window(settings, tmp_path)
    qtbot.addWidget(other)
    other.open_session_file(path, ask=False)
    restored = tab_of(other, "CorrelationTab")
    assert (restored.first.currentText(), restored.second.currentText()) == ("B", "C")


# 8: Ausgeblendete Reihe einer anderen Größe bestimmt die Ansicht nicht
def test_profile_ignores_hidden_current_series(window):
    window.workspace.add_series(hourly("Radon", 24 * 21))
    temperature = window.workspace.add_series(
        hourly("Temp", 24 * 21, quantity="temperature", unit="°C",
               values=20 + np.sin(np.arange(24 * 21) / 24 * 2 * np.pi)))
    window.workspace.set_current(temperature.key)
    window.workspace.set_visible(temperature.key, False)
    spec, _ = tab_of(window, "ProfileTab").prepare()()
    assert spec.title.startswith("Radon")


# 9: Exportfarben auch bei gleichen Namen und Namen mit Doppelpunkt
def test_export_colours_by_position(window, data_dir):
    window.load_paths([data_dir / "messwerte_buero.txt", data_dir / "messwerte_buero.txt"])
    spec = window.plot_view.export_spec()
    assert [line.color for line in spec.lines] == ["#2a78d6", "#eb6834"]
    window.workspace.clear()
    entry = window.workspace.add_series(hourly("Keller: Nord"))
    window.workspace.set_style(entry.key, SeriesStyle(color="#ff00ff", line="dot"))
    window.smoothing.setValue(6)
    spec = window.plot_view.export_spec()
    assert all(line.color == "#ff00ff" for line in spec.lines)


# 11: Fehlermeldung der Kennzahlen bleibt stehen
def test_failed_summary_stays_visible(qtbot, window):
    entry = window.workspace.add_series(hourly("A"))
    qtbot.waitUntil(lambda: window.workspace.get(entry.key).summary is not None, timeout=TIMEOUT)
    window.workspace.mark_mask(entry.key, np.ones(48, bool), True)

    def cell():
        item = window.stats_panel.item(0, 0)
        return item.text() if item else ""

    qtbot.waitUntil(lambda: "Keine gültigen" in cell(), timeout=TIMEOUT)
    window.workspace.set_style(entry.key, window.workspace.get(entry.key).style)
    assert "Keine gültigen" in cell()


# 12: Unbekannte gespeicherte Einheit
def test_unknown_unit_setting_falls_back(settings):
    settings.store().setValue("unit", "mBq/L")
    assert settings.unit == BQ_M3


# 13: Nach dem Speichern keine alte Sicherung mehr
def test_save_removes_autosave(window, tmp_path):
    window.workspace.add_series(hourly("A"))
    window.autosave()
    assert window.autosave_path.exists()
    window._write_session(tmp_path / "s.rdeproj")
    assert not window.autosave_path.exists()


# 14: Notiz auf einer anderen Größe als Radon
def test_note_on_temperature_keeps_value(window, settings, monkeypatch):
    window.workspace.add_series(hourly("Temp", quantity="temperature", unit="°C",
                                       values=np.full(48, 20.0)))
    settings.set("unit", PCI_L)
    window.plot_view.refresh()
    monkeypatch.setattr("radonlab.gui.main_window.QInputDialog.getText",
                        lambda *args, **kwargs: ("Fenster", True))
    window.add_note_at(localize("2025-01-06 12:00").timestamp(), 20.0)
    assert window.workspace.annotations[0].value == 20.0


# 15: Sprachwechsel behält die Wahl der Zeiträume
def test_language_switch_keeps_means_choice(window, settings):
    tab = tab_of(window, "MeansTab")
    assert tab.by.currentData() == "month"
    tab.by.setCurrentIndex(tab.by.findData("day"))
    settings.set("language", "en" if settings.language == "de" else "de")
    assert tab.by.currentData() == "day"


# 16: Texte in der gewählten Sprache
def test_texts_follow_language(window, settings, data_dir):
    settings.set("language", "en")
    assert tab_of(window, "SpectrumTab").max_period.placeholderText() == "automatic"
    from radonlab.io.loader import load
    series = load(data_dir / "messwerte_buero.txt")
    figure = Figure(figsize=(10, 5), layout="constrained")
    mpl.draw(timeseries_spec([series], lang="de"), figure)
    figure.canvas.draw()
    labels = [label.get_text() for label in figure.axes[0].get_xticklabels()]
    assert "Dez" in labels and "Mai" in labels and "May" not in labels


def test_time_axis_weekday_in_german(qtbot):
    import pyqtgraph as pg

    from radonlab.gui.time_axis import TimeAxis
    from radonlab.plotting.gaps import AxisGaps

    axis = TimeAxis("Europe/Berlin", AxisGaps(), "de")
    from PySide6.QtGui import QFont, QFontMetrics

    widget = pg.PlotWidget(axisItems={"bottom": axis})
    qtbot.addWidget(widget)
    axis.fontMetrics = QFontMetrics(QFont())  # wie in test_gui_axis: sonst erst beim Zeichnen
    low = localize("2025-10-25 20:00").timestamp()
    high = localize("2025-10-26 10:00").timestamp()
    levels = dict(axis.tickValues(low, high, 900))
    label = axis.tickStrings(levels[86400], 1, 86400)[0]
    assert label.startswith("So") and "Sun" not in label


# 17: Zeitanker behält Sekunden, wenn die Zeit nicht geändert wird
def test_anchor_dialog_keeps_seconds(qtbot, window):
    series = hourly("A").with_anchor(TimeAnchor("end", localize("2026-12-18 12:51:37")))
    entry = window.workspace.add_series(series)
    dialog = AnchorDialog(entry, "Europe/Berlin", "de")
    qtbot.addWidget(dialog)
    anchor, _ = dialog.result_anchor()
    assert anchor.when == localize("2026-12-18 12:51:37")


# 18: Differenz braucht zwei verschiedene Reihen
def test_difference_dialog_needs_two_series(qtbot, window):
    dialog = DifferenceDialog(window.workspace, "de")
    qtbot.addWidget(dialog)
    assert not dialog.ok_button.isEnabled()
    window.workspace.add_series(hourly("A"))
    dialog = DifferenceDialog(window.workspace, "de")
    qtbot.addWidget(dialog)
    assert not dialog.ok_button.isEnabled()
    window.workspace.add_series(hourly("B"))
    dialog = DifferenceDialog(window.workspace, "de")
    qtbot.addWidget(dialog)
    assert dialog.ok_button.isEnabled()


# 19: Heatmap ohne gültige Werte
def test_heatmap_without_valid_values():
    series = hourly("A")
    series.flags[:] = Flag.EXCLUDED
    with pytest.raises(RadonlabError, match="Keine gültigen Messwerte"):
        heatmap_spec(series)


# 20: Ein einzelner gesättigter Wert ist sichtbar
def test_single_saturated_value_has_width():
    series = hourly("A")
    series.flags[10] = Flag.SATURATED
    band = timeseries_spec([series]).bands[0]
    assert (band.x1 - band.x0) == np.timedelta64(3600, "s")
    assert pd.Timestamp(band.x1) == pd.Timestamp(series.times[10].tz_convert(None))


# 21: Gerades Glättungsfenster ist zentriert
def test_even_smoothing_window_is_centred():
    ramp = np.arange(100, dtype=float)
    assert _rolling_mean(ramp, 1.0, 24)[50] == pytest.approx(50.0)
    assert _rolling_mean(ramp, 1.0, 5)[50] == pytest.approx(50.0)
    with_gap = ramp.copy()
    with_gap[40:60] = np.nan
    smoothed = _rolling_mean(with_gap, 1.0, 4)
    assert np.isnan(smoothed[50]) and smoothed[30] == pytest.approx(30.0)


def test_anchor_dialog_stopped_at_snaps_to_the_device_rhythm(qtbot):
    from PySide6.QtCore import QDateTime
    from PySide6.QtWidgets import QDialogButtonBox

    from radonlab.gui.workspace import Workspace

    workspace = Workspace()
    entry = workspace.add_series(hourly("A"))
    power_on = localize("2026-12-20 12:00")
    dialog = AnchorDialog(entry, "Europe/Berlin", "de", power_ons=[(power_on, "Test")])
    qtbot.addWidget(dialog)
    dialog.stop_button.setChecked(True)
    dialog.time_edit.setDateTime(QDateTime.fromString("20.12.2026 14:35", "dd.MM.yyyy HH:mm"))
    assert "Test" in dialog.power_source.text()
    anchor, _ = dialog.result_anchor()
    assert anchor.when == localize("2026-12-20 14:00")
    dialog.power_unknown.setChecked(True)
    anchor, _ = dialog.result_anchor()
    assert anchor.when == localize("2026-12-20 14:05")  # Mitte der letzten Stunde
    assert "±30 min" in dialog.preview.text()
    dialog.power_unknown.setChecked(False)
    dialog.time_edit.setDateTime(QDateTime.fromString("20.12.2026 12:30", "dd.MM.yyyy HH:mm"))
    assert dialog.result_anchor()[0] is None
    assert not dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
