"""Regressionstests zur Prüfung von Datenmodell und Ein-/Ausgabe (Dezember 2026)."""

import json
import zipfile

import numpy as np
import pandas as pd
import pytest

from radonlab.core.errors import FormatError
from radonlab.core.series import Series, TimeAnchor, localize, range_bound
from radonlab.io.export import write_series_csv
from radonlab.io.ftlab import parse_ftlab
from radonlab.io.loader import load, load_many
from radonlab.io.session import (
    Event,
    Session,
    SessionEntry,
    load_session,
    read_events_csv,
    save_session,
    write_events_csv,
)
from radonlab.io.table import detect_profile, guess_column, read_table

HEAD = "FTLAB RADON DATA FILE\nUnit: Bq/m3\nTime step: 1hour\n"


def ftlab(header: str, n: int = 143) -> Series:
    return parse_ftlab(HEAD + header + "\n" + "".join(f"{i + 1}) 50\n" for i in range(n)), "t")


def test_headerless_table_with_time_column_keeps_first_row():
    text = "\n".join(f"2025-01-01 00:{m:02d},{20 + m / 10:.1f}" for m in range(0, 60, 10))
    profile = detect_profile(text)
    assert not profile.header and profile.time_column == 0
    series = read_table(text, profile)[0]
    assert len(series) == 6 and series.values[0] == pytest.approx(20.0)
    assert series.times[0] == localize("2025-01-01 00:00")


def test_slash_dates_are_read_consistently():
    rows = ["time,temp"] + [f"{day:02d}/12/2026 10:00,{day}" for day in range(8, 16)]
    series = read_table("\n".join(rows), detect_profile("\n".join(rows)))[0]
    assert len(series) == 8 and series.step_s == 86400
    assert series.times[0] == localize("2026-12-08 10:00")
    us = ["time,temp"] + [f"12/{day:02d}/2026 10:00,{day}" for day in range(8, 16)]
    assert read_table("\n".join(us), detect_profile("\n".join(us)))[0].times[0] == \
        localize("2026-12-08 10:00")
    mixed = "time,temp\n13/12/2026 10:00,1\n12/14/2026 10:00,2\n"
    with pytest.raises(FormatError):
        read_table(mixed, detect_profile(mixed))


def test_year_change_moves_the_end_forward():
    series = ftlab(";Start: 30.12.2025 10:00\n;Ende: 5.1 10:00")
    assert series.end_time == localize("2026-01-05 10:00")
    series = ftlab(";Start: 30.12 10:00\n;Ende: 5.1.2026 10:00")
    assert series.end_time == localize("2026-01-05 10:00")


def test_gui_workspace_opens_exports_and_both_live_series(data_dir, tmp_path, qapp):
    from radonlab.gui.workspace import Workspace

    export = write_series_csv(load(data_dir / "messwerte_buero.txt"), tmp_path / "e.csv")
    log = tmp_path / "live_x.csv"
    log.write_text("# radonlab live\n# serial: RE1\n"
                   "time_utc,uptime_min,bq_m3,counts_previous,counts_current\n"
                   "2025-03-04T10:20:00+00:00,4330,152,14,3\n"
                   "2025-03-04T10:30:00+00:00,4340,150,20,3\n")
    workspace = Workspace()
    added, messages = workspace.load_files([export, log])
    assert messages == []
    assert [entry.series.name for entry in added] == ["e", "x live", "x Impulse"]


def test_hand_written_end_snaps_to_full_hours_since_start():
    series = ftlab(";Start: 29.7 18:15 Uhr\n;Ende: 4.8.2025 18:44 Uhr")
    assert series.end_time == localize("2025-08-04 18:15")
    assert series.times[0] == localize("2025-07-29 20:15")
    assert any("144" in note and "143" in note for note in series.notes)
    # Passen Start und Ende gar nicht zur Anzahl, bleibt das Ende unverändert.
    far = ftlab(";Start: 1.1.2025 00:00\n;Ende: 9.1.2025 00:00")
    assert far.end_time == localize("2025-01-09 00:00")
    assert any("passen nicht" in note for note in far.notes)


def test_module_dump_rounds_like_the_app_and_is_rd200(data_dir):
    module = load(data_dir / "print.await.client.history.txt")
    export = load(data_dir / "example-urlaub-gl.txt")
    assert np.array_equal(module.values[:143], export.values)
    assert module.metadata["model"] == "RD200"


def test_column_guesses_kpa_and_rn():
    assert (guess_column("Pressure kPa", 0).quantity, guess_column("Pressure kPa", 0).factor) == \
        ("pressure", 10.0)
    assert guess_column("Druck-Pa", 0).factor == 0.01
    assert guess_column("Temp intern", 0).quantity == "temperature"
    assert guess_column("Luftdruck Bern", 0).quantity == "pressure"
    assert guess_column("Rn-222", 0).quantity == "radon"


def test_crop_uses_interval_centre_and_whole_days():
    series = Series("h", np.arange(72.0), 3600.0,
                    anchor=TimeAnchor("start", localize("2024-12-31 00:00")))
    day = series.crop(range_bound("2025-01-01"), range_bound("2025-01-01", end=True))
    assert len(day) == 24
    assert day.start_time == localize("2025-01-01 00:00")
    assert day.end_time == localize("2025-01-02 00:00")
    assert range_bound("2025-06-30 12:00", end=True) == localize("2025-06-30 12:00")


def test_point_stamps_have_no_half_step_shift():
    series = Series("t", np.zeros(3), 3600.0, quantity="temperature", unit="°C",
                    anchor=TimeAnchor("start", localize("2025-01-01 12:00")), stamp_at="point")
    assert series.mid_times.equals(series.times)
    assert series.times[0] == localize("2025-01-01 12:00")
    table = read_table("t,temp\n2025-01-01 00:00,1\n2025-01-01 00:01,2\n",
                       detect_profile("t,temp\n2025-01-01 00:00,1\n2025-01-01 00:01,2\n"))[0]
    assert table.stamp_at == "point"


def test_dwd_stamps_per_parameter(tmp_path):
    from radonlab.io.dwd import STAMPS, Client, Station

    rows = "".join(f"433;20250101{hour:02d};3;{hour}.0;1.0;0;eor\n" for hour in range(6))
    product = "STATIONS_ID;MESS_DATUM;QN_8;R1;RS_IND;WRTR;eor\n" + rows
    buffer = __import__("io").BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("produkt_rr_stunde_00433.txt", product)
    data = buffer.getvalue()

    def fetch(url: str) -> bytes:
        if url.endswith("/"):
            return b'<a href="stundenwerte_RR_00433_akt.zip">'
        return data

    station = Station("00433", "Test", "Berlin", 52.0, 13.0, 50.0,
                      pd.Timestamp("2000-01-01", tz="UTC"), pd.Timestamp("2030-01-01", tz="UTC"))
    client = Client(tmp_path, fetch)
    rain = client.load(station, ["precipitation"], localize("2025-01-01 01:00"),
                       localize("2025-01-01 06:00")).series[0]
    assert STAMPS["precipitation"] == "interval_end" and rain.stamp_at == "interval_end"
    assert rain.times[0] == pd.Timestamp("2025-01-01 00:00", tz="UTC")  # = MESS_DATUM
    assert rain.mid_times[0] == pd.Timestamp("2024-12-31 23:30", tz="UTC")


def test_events_csv_keeps_the_doubled_autumn_hour(tmp_path):
    events = [Event(pd.Timestamp("2025-10-26 00:30", tz="UTC")),
              Event(pd.Timestamp("2025-10-26 01:30", tz="UTC"))]
    write_events_csv(events, tmp_path / "e.csv")
    text = (tmp_path / "e.csv").read_text()
    assert "2025-10-26 02:30+02:00" in text and "2025-10-26 02:30+01:00" in text
    back = read_events_csv(tmp_path / "e.csv")
    assert [event.start for event in back] == [event.start for event in events]


def test_local_time_table_over_autumn_change_keeps_all_rows():
    times = pd.date_range("2025-10-26 00:00", "2025-10-26 04:00", freq="30min",
                          tz="Europe/Berlin")
    text = "time,temp\n" + "\n".join(f"{t:%Y-%m-%d %H:%M},{i}" for i, t in enumerate(times))
    series = read_table(text, detect_profile(text))[0]
    assert series.values.tolist() == list(range(11)) and series.notes == []
    utc = pd.date_range("2025-03-30 00:00", periods=8, freq="30min", tz="UTC")
    winter = "time,temp\n" + "\n".join(
        f"{(t + pd.Timedelta(hours=1)).tz_localize(None):%Y-%m-%d %H:%M},{i}"
        for i, t in enumerate(utc))
    assert any("Etc/GMT-1" in note for note in read_table(winter, detect_profile(winter))[0].notes)


def test_single_value_export_and_invalid_flag(tmp_path):
    series = Series("x", np.array([5.0]), 600.0,
                    anchor=TimeAnchor("start", localize("2025-01-01 00:00")))
    back = load_many(write_series_csv(series, tmp_path / "a.csv"))[0]
    assert back.step_s == pytest.approx(600) and back.times[0] == series.times[0]
    flagged = Series("x", np.array([1.0, 2.0, 3.0]), 3600.0,
                     flags=np.array([4, 3, 0], dtype=np.uint8), stamp_at="point")
    back = load_many(write_series_csv(flagged, tmp_path / "b.csv"))[0]
    assert back.flags.tolist() == [4, 3, 0] and back.stamp_at == "point"


def test_ftlab_header_problems_are_reported():
    assert ftlab(";Ende: 4.8.25 18:44").end_time == localize("2025-08-04 18:44")
    assert len(ftlab(";Start: 29.7 18:15\n;Ende: 4.8 18:44").notes) == 2
    assert ftlab("# Neustart: 1.8.2025 10:00").anchor is None
    assert ftlab("# Messende: 4.8.2025 18:44").end_time == localize("2025-08-04 18:44")
    daily = parse_ftlab("Unit: Bq/m3\nTime step: 1day\n1) 5\n", "t")
    assert daily.step_s == 86400 and daily.notes == []
    odd = parse_ftlab("Unit: Bq/m3\nTime step: alle 2 Stunden\n1) 5\n", "t")
    assert "nicht lesbar" in odd.notes[0]


def test_session_save_converts_numpy_and_leaves_no_temporary(tmp_path):
    session = Session(entries=[SessionEntry(Series("x", np.ones(2), 3600.0))],
                      view={"current": np.int64(0), "level": np.float32(1.5)})
    path = save_session(session, tmp_path / "s.rdeproj")
    assert load_session(path).view == {"current": 0, "level": 1.5}
    session.view = {"bad": object()}
    with pytest.raises(FormatError):
        save_session(session, tmp_path / "t.rdeproj")
    assert sorted(item.name for item in tmp_path.iterdir()) == ["s.rdeproj"]
    with zipfile.ZipFile(path) as archive:
        assert json.loads(archive.read("session.json"))["view"]["current"] == 0
