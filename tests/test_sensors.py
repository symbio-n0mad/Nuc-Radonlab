import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from radonlab.analysis.correlate import (
    align,
    at_level,
    correlate,
    correlation_matrix,
    difference,
)
from radonlab.analysis.saturation import mark_saturation
from radonlab.analysis.stats import summarize
from radonlab.cli.report import format_table
from radonlab.core.errors import FormatError, RadonlabError
from radonlab.core.quantities import axis_label, quantity
from radonlab.core.series import Flag, Series, TimeAnchor, localize
from radonlab.core.units import convert
from radonlab.io import dwd
from radonlab.io.export import write_series_csv
from radonlab.io.loader import load, load_many, looks_like_table
from radonlab.io.table import (
    detect_profile,
    list_profiles,
    load_profile,
    profile_matches,
    read_table,
    save_profile,
)
from radonlab.plotting import mpl
from radonlab.plotting.spec import PanelSpec, correlation_spec, matrix_spec, stacked_timeseries_spec

START = localize("2025-01-06 00:00")


def sensor(values, step_s=60.0, kind="temperature", unit="°C", name="T"):
    return Series(name, np.asarray(values, float), step_s, quantity=kind, unit=unit,
                  anchor=TimeAnchor("start", START), stamp_at="interval_start")


def lagged_pair(lag_h=12, days=40, seed=0):
    rng = np.random.default_rng(seed)
    minutes = np.arange(60 * 24 * days)
    weekly = lambda t: np.sin(2 * np.pi * t / (24 * 7))  # noqa: E731
    temperature = 10 + 5 * weekly(minutes / 60) + 2 * np.sin(2 * np.pi * minutes / 1440)
    hours = np.arange(24 * days)
    radon = (150 - 30 * weekly(hours - lag_h) + 20 * np.sin(2 * np.pi * hours / 24 + 1)
             + rng.normal(0, 10, hours.size))
    return (sensor(temperature + rng.normal(0, 0.2, minutes.size)),
            Series("Rn", radon, 3600.0, anchor=TimeAnchor("start", START)))


def test_quantities_and_units():
    assert axis_label("humidity", "%", "en") == "Relative humidity [%]"
    assert quantity("xyz").label() == "xyz"
    assert convert(21.5, "Bq/m³", "°C") == 21.5  # keine Radoneinheit: unverändert
    assert convert(37.0, "Bq/m³", "pCi/L") == pytest.approx(1.0)
    assert sensor([1.0]).display_unit("pCi/L") == "°C"


def test_limits_mark_humidity_but_not_constant_temperature():
    humidity = mark_saturation(sensor([90, 100, 100, 95], kind="humidity", unit="%"))[0]
    assert (humidity.flags == Flag.SATURATED).tolist() == [False, True, True, False]
    constant = mark_saturation(sensor([21.0] * 20))[0]
    assert not constant.flags.any()


def test_summary_of_sensor_uses_own_unit_and_aligns_rows(data_dir):
    radon = summarize(load(data_dir / "messwerte_buero.txt"))
    temperature = summarize(sensor(np.linspace(20, 22, 3000)))
    assert temperature.quantity == "temperature" and temperature.annual_mean is None
    table = format_table([radon, temperature], "Bq/m³", "Europe/Berlin", "de")
    assert "21.0 °C" in table
    lines = [line for line in table.splitlines() if line.startswith("Integrierte Exposition")]
    assert lines and lines[0].rstrip().endswith("–")


def test_detects_sensordata_layout(tmp_path):
    text = "21.3 101424 91.4 8071 #Temp-C Druck-Pa Feucht-% VOC-Ohm\n" + \
           "\n".join(f"21.{i} 1014{i:02d} 92.0 {300000 + i}" for i in range(50))
    profile = detect_profile(text)
    assert profile.delimiter == "whitespace" and profile.time_column is None
    assert [(c.quantity, c.unit, c.factor) for c in profile.columns] == [
        ("temperature", "°C", 1.0), ("pressure", "hPa", 0.01), ("humidity", "%", 1.0),
        ("voc", "Ω", 1.0)]
    with pytest.raises(FormatError):
        read_table(text, profile)  # ohne Zeitspalte fehlt der Abstand
    profile.interval_s, profile.warmup_s = 60, 300
    series = read_table(text, profile, "s", TimeAnchor("start", START))
    assert [item.quantity for item in series] == ["temperature", "pressure", "humidity", "voc"]
    assert series[1].values[0] == pytest.approx(1014.24)
    assert np.count_nonzero(series[0].flags & Flag.EXCLUDED) == 5
    assert series[0].times[1] - series[0].times[0] == pd.Timedelta(minutes=1)


def test_time_column_with_gap_and_decimal_comma():
    text = ("Zeit;Temperatur °C;Druck hPa\n01.03.2025 00:00;21,3;1013,2\n"
            "01.03.2025 00:01;21,4;1013,1\n01.03.2025 00:03;21,5;1013,0\n")
    profile = detect_profile(text)
    assert (profile.delimiter, profile.decimal, profile.header, profile.time_column) == \
        (";", ",", True, 0)
    temperature = read_table(text, profile)[0]
    assert temperature.step_s == 60 and np.isnan(temperature.values[2])
    assert temperature.times[0] == localize("2025-03-01 00:00")


def test_profiles_save_match_and_list(tmp_path):
    text = "a,b\n1,2\n3,4\n"
    profile = detect_profile(text)
    profile.name = "Logger"
    path = save_profile(profile, tmp_path / "Logger")
    assert load_profile(path).columns == profile.columns
    assert profile_matches(load_profile(path), "a,b\n5,6\n")
    assert not profile_matches(load_profile(path), "x,y\n5,6\n")
    (tmp_path / "kaputt.json").write_text("{")
    assert [item.name for item in list_profiles(tmp_path)] == ["Logger"]


def test_export_round_trip_and_table_detection(data_dir, tmp_path):
    radon = load(data_dir / "messwerte_buero.txt")
    back = load_many(write_series_csv(radon, tmp_path / "r.csv", "pCi/L"))[0]
    assert np.allclose(back.values, radon.values) and back.times[-1] == radon.times[-1]
    temperature = sensor(np.arange(10.0))
    again = load_many(write_series_csv(temperature, tmp_path / "t.csv"))[0]
    assert again.quantity == "temperature" and again.times[0] == temperature.times[0]
    (tmp_path / "s.txt").write_text("1 2\n3 4\n5 6\n")
    assert looks_like_table(tmp_path / "s.txt")
    assert not looks_like_table(data_dir / "messwerte_buero.txt")
    with pytest.raises(FormatError, match="Sensorprofil"):
        load_many(tmp_path / "s.txt")


def test_alignment_and_levels():
    temperature, radon = lagged_pair(days=10)
    aligned = align([temperature, radon])
    assert aligned.step_s == 3600 and aligned.values.shape[1] == 2
    daily, step = at_level(aligned, "daily")
    assert step == 24 and len(daily) == 10
    deseasoned, _ = at_level(aligned, "deseasoned")
    hours = aligned.times.tz_convert("Europe/Berlin").hour
    assert deseasoned.groupby(np.asarray(hours)).mean().abs().max().max() < 1e-9


def test_correlation_finds_lag_without_daily_cycle():
    temperature, radon = lagged_pair(lag_h=12)
    result = correlate(temperature, radon, "deseasoned", 48)
    assert result.r < -0.5 and result.strength in ("medium", "strong")
    assert result.best_lag_h == pytest.approx(12, abs=2)
    assert result.n_eff < result.n / 5 and result.p < 1e-3


def test_matrix_and_difference():
    temperature, radon = lagged_pair(days=10)
    names, values, p_values = correlation_matrix([temperature, radon])
    assert names == ["T", "Rn"] and values[0, 1] == values[1, 0] and values[0, 0] == 1
    inside = sensor(np.full(600, 21.0), name="innen")
    outside = sensor(np.full(600, 5.0), name="außen")
    delta = difference(inside, outside)
    assert delta.name == "innen − außen" and np.allclose(delta.values, 16.0)
    assert delta.quantity == "temperature" and delta.step_s == 60


def test_correlation_needs_clock_and_overlap():
    with pytest.raises(RadonlabError):
        correlate(Series("a", np.ones(50), 3600.0), Series("b", np.ones(50), 3600.0))
    later = Series("b", np.ones(50), 3600.0,
                   anchor=TimeAnchor("start", localize("2030-01-01 00:00")))
    with pytest.raises(RadonlabError):
        correlate(sensor(np.ones(50), 3600.0), later)


def test_plots_for_sensors(tmp_path):
    temperature, radon = lagged_pair(days=10)
    stacked = stacked_timeseries_spec([temperature, radon], thresholds=(100.0,))
    assert isinstance(stacked, PanelSpec)
    assert [panel.title for panel in stacked.panels] == ["Radonkonzentration", "Temperatur"]
    assert stacked.panels[1].references == []
    result = correlate(temperature, radon, "raw", 24)
    mpl.save(correlation_spec(result, "°C", "Bq/m³", "temperature", "radon"),
             tmp_path / "c.png", dpi=40)
    names, values, p_values = correlation_matrix([temperature, radon])
    mpl.save(matrix_spec(names, values, p_values, "raw"), tmp_path / "m.png", dpi=40)
    mpl.save(stacked, tmp_path / "s.png", dpi=40)
    assert all((tmp_path / name).stat().st_size > 1000 for name in ("c.png", "m.png", "s.png"))


STATIONS = """Stations_id von_datum bis_datum Stationshoehe geoBreite geoLaenge Stationsname Bundesland Abgabe
----------- --------- --------- ------------- --------- --------- ----------------------------------------- ---------- ------
01443 19510101 20261106            237     48.0232    7.8343 Freiburg                                 Baden-Württemberg                        Frei
05792 19500101 20261106           2956     47.4210   10.9848 Zugspitze                                Bayern                                   Frei
"""


def product_zip(rows: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("produkt_tu_stunde_x_01443.txt",
                         "STATIONS_ID;MESS_DATUM;QN_9;TT_TU;RF_TU;eor\n" + rows)
    return buffer.getvalue()


class FakeDwd:
    def __init__(self):
        self.calls = []

    def __call__(self, url: str) -> bytes:
        self.calls.append(url)
        if url.endswith("Stationen.txt"):
            return STATIONS.encode("latin-1")
        if url.endswith("/historical/"):
            return b'<a href="stundenwerte_TU_01443_19510101_20251231_hist.zip">'
        if url.endswith("/recent/"):
            return b'<a href="stundenwerte_TU_01443_akt.zip">'
        if "hist.zip" in url:
            return product_zip("1443;2025010100;3;1.5;80.0;eor\n1443;2025010101;3;-999;81.0;eor\n")
        return product_zip("1443;2025010102;3;2.5;82.0;eor\n1443;2025010101;3;2.0;81.0;eor\n")


def test_dwd_stations_search_and_nearest(tmp_path):
    client = dwd.Client(tmp_path, FakeDwd())
    stations = client.stations()
    assert [station.name for station in stations] == ["Freiburg", "Zugspitze"]
    assert dwd.find_stations(stations, "1443")[0].name == "Freiburg"
    near = dwd.nearest_stations(stations, 48.0, 7.85, localize("2025-01-01"),
                                localize("2025-02-01"))
    assert near[0][0].name == "Freiburg" and near[0][1] < 5


def test_dwd_series_merges_files_and_handles_missing(tmp_path):
    fetch = FakeDwd()
    client = dwd.Client(tmp_path, fetch)
    station = client.stations()[0]
    temperature, humidity = client.series(station, ["temperature", "humidity"],
                                          localize("2025-01-01 00:00"),
                                          localize("2025-01-01 05:00"))
    assert temperature.quantity == "temperature" and temperature.unit == "°C"
    assert temperature.values.tolist()[:1] == [1.5]
    assert temperature.values[1] == pytest.approx(2.0)  # „recent“ ersetzt den fehlenden Wert
    assert humidity.values.tolist() == [80.0, 81.0, 82.0]
    assert temperature.times[0] == pd.Timestamp("2025-01-01 00:00", tz="UTC")
    calls = len(fetch.calls)
    client.series(station, ["temperature"], localize("2025-01-01"), localize("2025-01-02"))
    assert len(fetch.calls) == calls  # alles aus dem Zwischenspeicher
    with pytest.raises(RadonlabError):
        client.series(station, ["schnee"], localize("2025-01-01"), localize("2025-01-02"))


CLOSED = """Stations_id von_datum bis_datum Stationshoehe geoBreite geoLaenge Stationsname Bundesland Abgabe
----------- --------- --------- ------------- --------- --------- ----------------------------------------- ---------- ------
00399 19691201 20110801             37     52.5198   13.4057 Berlin-Alexanderplatz                    Berlin                                   Frei
00433 19510101 20261106             48     52.4675   13.4021 Berlin-Tempelhof                         Berlin                                   Frei
00400 19910101 20261106             60     52.6309   13.5022 Berlin-Buch                              Berlin                                   Frei
"""
PRESSURE = """Stations_id von_datum bis_datum Stationshoehe geoBreite geoLaenge Stationsname Bundesland Abgabe
----------- --------- --------- ------------- --------- --------- ----------------------------------------- ---------- ------
00399 19691201 20110801             37     52.5198   13.4057 Berlin-Alexanderplatz                    Berlin                                   Frei
00433 19600101 20240630             48     52.4675   13.4021 Berlin-Tempelhof                         Berlin                                   Frei
"""


def test_station_search_ranks_complete_stations_but_keeps_partial_ones(tmp_path):
    def fetch(url: str) -> bytes:
        return (PRESSURE if "/pressure/" in url else CLOSED).encode("latin-1")

    client = dwd.Client(tmp_path, fetch)
    start, end = localize("2025-01-01"), localize("2025-06-01")
    # Nach Kennung sortiert käme die 2011 geschlossene Station zuerst.
    found = dwd.find_stations(client.stations("temperature"), "Berlin", start, end)
    assert [station.id for station in found] == ["00400", "00433", "00399"]
    assert found[0].covers(start, end) and not found[-1].covers(start, end)
    assert found[-1].period_text() == "1969–2011"
    # Mit Luftdruck: alle Stationen mit wenigstens einer Größe; was fehlt, steht dabei.
    wanted = ["temperature", "pressure"]
    stations = {station.id: station for station in client.stations(wanted)}
    assert set(stations) == {"00399", "00400", "00433"}
    assert stations["00400"].offer_text(wanted, start, end) == "Temperatur ✓, Luftdruck –"
    assert stations["00433"].offer_text(wanted, start, end) == "Temperatur ✓, Luftdruck –"
    assert stations["00433"].offer_text(wanted, localize("2024-01-01"),
                                        localize("2025-01-01")) == ("Temperatur ✓, "
                                                                    "Luftdruck (teilweise)")
    assert not stations["00433"].covers(start, end, wanted)
    assert stations["00433"].covers(localize("2023-01-01"), localize("2023-02-01"), wanted)
    ranked = dwd.find_stations(list(stations.values()), "Berlin", localize("2024-01-01"),
                               localize("2025-01-01"), wanted)
    assert ranked[0].id == "00433"  # Temperatur ganz, Luftdruck teilweise
    near = dwd.nearest_stations(list(stations.values()), 52.5, 13.4, start, end, 5, wanted)
    assert {station.id for station, _ in near} == {"00400", "00433"}


def test_partial_load_keeps_what_exists(tmp_path):
    client = dwd.Client(tmp_path, FakeDwd())
    station = client.stations(["temperature", "pressure"])[0]
    loaded = client.load(station, ["temperature", "pressure"], localize("2025-01-01 00:00"),
                         localize("2025-01-01 02:00"))
    assert [series.quantity for series in loaded.series] == ["temperature"]
    assert loaded.notes == ["Freiburg misst keine Luftdruck-Werte."]
    with pytest.raises(RadonlabError, match="misst keine Luftdruck"):
        client.load(station, ["pressure"], localize("2025-01-01"), localize("2025-01-02"))


def test_dwd_error_names_available_period(tmp_path):
    client = dwd.Client(tmp_path, FakeDwd())
    station = client.stations()[0]
    with pytest.raises(RadonlabError, match=r"vorhanden von 01\.01\.2025 bis 01\.01\.2025"):
        client.series(station, ["temperature"], localize("2020-01-01"), localize("2020-02-01"))
    # Teilweise im Zeitraum: geladen, mit Hinweis.
    loaded = client.load(station, ["temperature"], localize("2024-12-20"),
                         localize("2025-01-10"))
    assert loaded.notes == ["Freiburg: Temperatur nur von 01.01.2025 bis 01.01.2025."]


def test_checked_historical_values_win_over_recent(tmp_path):
    """Bei Überschneidung gilt „historical“ (geprüft); „recent“ füllt nur Lücken."""
    client = dwd.Client(tmp_path, FakeDwd())
    station = client.stations()[0]
    temperature = client.series(station, ["temperature"], localize("2025-01-01 00:00"),
                                localize("2025-01-01 05:00"))[0]
    # 01:00 fehlt in historical (-999) und kommt aus recent, 00:00 nur aus historical.
    assert temperature.values.tolist() == [1.5, 2.0, 2.5]


def test_historical_wins_on_conflicting_values(tmp_path):
    fake = FakeDwd()

    def fetch(url: str) -> bytes:
        if url.endswith("_akt.zip"):
            # recent meldet für 00:00 einen anderen (ungeprüften) Wert
            return product_zip("1443;2025010100;1;9.9;10.0;eor\n1443;2025010101;1;2.0;81.0;eor\n")
        return fake(url)

    client = dwd.Client(tmp_path, fetch)
    station = client.stations()[0]
    temperature, humidity = client.series(station, ["temperature", "humidity"],
                                          localize("2025-01-01 00:00"),
                                          localize("2025-01-01 01:00"))
    assert temperature.values.tolist() == [1.5, 2.0]
    assert humidity.values.tolist() == [80.0, 81.0]
