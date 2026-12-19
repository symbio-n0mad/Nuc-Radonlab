import json
import zipfile

import numpy as np
import pandas as pd
import pytest
from synthetic import hourly

from radonlab.analysis.fold import FoldSpec, fold
from radonlab.core.errors import EmptyMeasurementError, FormatError, RadonlabError
from radonlab.core.series import Flag, localize
from radonlab.io.export import series_frame, write_series_csv
from radonlab.io.loader import load
from radonlab.io.session import (
    Annotation,
    Event,
    Session,
    SessionEntry,
    event_from_empty_file,
    event_tuples,
    load_session,
    read_events_csv,
    save_session,
    write_events_csv,
)


@pytest.fixture
def office(data_dir):
    series = load(data_dir / "messwerte_buero.txt")
    series.flags[10:20] = Flag.EXCLUDED
    series.flags[30] = Flag.SATURATED | Flag.EXCLUDED
    return series


def test_session_round_trip(office, tmp_path):
    session = Session(
        entries=[SessionEntry(office, {"color": "#123456", "width": 2.0}, 3, "Büro, Fensterseite")],
        events=[Event(localize("2025-05-01 08:00"), localize("2025-05-02 08:00"), "Lüften", "x"),
                Event(localize("2025-06-01 12:00"), None, "Heizung")],
        annotations=[Annotation(localize("2025-05-03 16:00"), 539.0, "Maximum")],
        notes="Zeile 1\n\nZeile 2",
        gaps=[(localize("2025-01-01"), localize("2025-02-01"))],
        view={"tab": 2, "analysis": {"ProfileTab": {"group": "weekday"}}},
    )
    path = save_session(session, tmp_path / "test")
    assert path.suffix == ".rdeproj"
    back = load_session(path)
    series = back.entries[0].series
    assert np.array_equal(series.values, office.values)
    assert np.array_equal(series.flags, office.flags)
    assert series.anchor.when == office.anchor.when and series.stamp_at == office.stamp_at
    assert series.metadata["serial"] == "SN0489"
    assert back.entries[0].style == {"color": "#123456", "width": 2.0}
    assert back.entries[0].slot == 3 and back.entries[0].comment == "Büro, Fensterseite"
    assert back.events[0].end == session.events[0].end and back.events[1].end is None
    assert back.annotations[0].value == 539.0
    assert back.gaps[0][0] == session.gaps[0][0]
    assert back.notes == session.notes and back.view == session.view


def test_session_file_is_readable_without_radonlab(office, tmp_path):
    path = save_session(Session([SessionEntry(office)]), tmp_path / "x.rdeproj")
    with zipfile.ZipFile(path) as archive:
        document = json.loads(archive.read("session.json"))
        first_lines = archive.read("series/1.csv").decode().splitlines()[:2]
    assert document["format"] == "radonlab-session"
    assert first_lines == ["value,flags", "97.0,0"]


def test_broken_and_foreign_files(tmp_path):
    (tmp_path / "a.rdeproj").write_text("kein zip")
    with pytest.raises(FormatError):
        load_session(tmp_path / "a.rdeproj")
    with zipfile.ZipFile(tmp_path / "b.rdeproj", "w") as archive:
        archive.writestr("session.json", json.dumps({"format": "radonlab-session",
                                                     "version": 99}))
    with pytest.raises(FormatError, match="neueren"):
        load_session(tmp_path / "b.rdeproj")


def test_events_csv_round_trip_and_semicolons(tmp_path):
    events = [Event(localize("2025-05-01 08:00"), localize("2025-05-01 09:30"), "Lüften", "a, b"),
              Event(localize("2025-05-02 07:00"), None, "Heizung", "")]
    write_events_csv(events, tmp_path / "e.csv")
    assert read_events_csv(tmp_path / "e.csv") == events
    (tmp_path / "s.csv").write_text("start;end;category;text\n2025-05-01 08:00;;Lüften;\n")
    assert read_events_csv(tmp_path / "s.csv")[0].category == "Lüften"
    (tmp_path / "bad.csv").write_text("start,end\nmorgen,\n")
    with pytest.raises(FormatError):
        read_events_csv(tmp_path / "bad.csv")


def test_empty_export_becomes_diary_event(data_dir):
    with pytest.raises(EmptyMeasurementError) as caught:
        load(data_dir / "messwerte_urlaub.txt")
    event = event_from_empty_file(caught.value, "messwerte_urlaub")
    assert event.start == localize("2025-07-29 18:15")
    assert event.end == localize("2025-08-04 18:44")


def test_group_by_diary():
    series = hourly(np.arange(24 * 7, dtype=float), start="2025-01-06 00:00")
    events = [Event(localize("2025-01-07 06:00"), localize("2025-01-07 12:00"), "Lüften"),
              Event(localize("2025-01-09 15:00"), None, "Heizung")]
    by_range = fold(series, FoldSpec("hour_of_day", "event", events=event_tuples(events)),
                    permutations=0)
    assert [(curve.label, int(curve.n.sum())) for curve in by_range.curves] == [
        ("ohne Ereignis", 162), ("Lüften", 6)]
    by_day = fold(series, FoldSpec("hour_of_day", "event_day", events=event_tuples(events)),
                  permutations=0)
    assert [(curve.label, int(curve.n.sum())) for curve in by_day.curves] == [
        ("ohne Ereignis", 120), ("Heizung", 24), ("Lüften", 24)]
    with pytest.raises(RadonlabError):
        FoldSpec("hour_of_day", "event")


def test_series_csv_export(office, tmp_path):
    frame = series_frame(office, "pCi/L")
    assert list(frame.columns) == ["time_local", "time_utc", "elapsed_h", "value", "unit",
                                   "quantity", "saturated", "excluded", "invalid", "stamp"]
    assert frame["value"].iloc[0] == pytest.approx(97 / 37)
    assert frame["excluded"].sum() == 11 and frame["saturated"].sum() == 1
    assert frame["time_local"].iloc[-1] == "2025-07-28 12:03:00"
    path = write_series_csv(office, tmp_path / "x.csv")
    assert pd.read_csv(path).shape[0] == len(office)
