import numpy as np
import pytest

from radonlab.core.errors import EmptyMeasurementError, FormatError, NotAMeasurementError
from radonlab.core.series import localize
from radonlab.io.ftlab import parse_ftlab
from radonlab.io.loader import load
from radonlab.io.module_dump import parse_module_dump


def test_buero_file(data_dir):
    series = load(data_dir / "messwerte_buero.txt")
    assert len(series) == 5944
    assert series.step_s == 3600
    assert series.metadata["serial"] == "SN0489"
    assert series.metadata["model"] == "RD200"
    assert series.values[0] == 97 and series.values[-1] == 133
    assert series.times[-1] == localize("2025-07-28 12:03")
    assert series.notes == []


def test_empty_export_gives_clear_message(data_dir):
    with pytest.raises(EmptyMeasurementError, match="29.07.2025 18:15"):
        load(data_dir / "messwerte_urlaub.txt")


@pytest.mark.parametrize(
    "filename", ["print.await.client.history.txt", "print.json.dumps.await.client.history.txt"]
)
def test_module_history_both_notations(data_dir, filename):
    series = load(data_dir / filename)
    assert len(series) == 481
    assert series.anchor is None
    assert series.values[:2].tolist() == [91.0, 74.0]  # wie die App (values_pci_l), nicht 75


def test_status_is_rejected(data_dir):
    with pytest.raises(NotAMeasurementError):
        load(data_dir / "print.await.client.status.txt")


def test_unknown_format(tmp_path):
    path = tmp_path / "x.txt"
    path.write_text("hallo welt\n")
    with pytest.raises(FormatError):
        load(path)


def test_pci_file_is_converted():
    series = parse_ftlab("Unit: pCi/L\nTime step: 10min\n1) 2\n2) 3\n", "t")
    assert series.values.tolist() == [74.0, 111.0]
    assert series.step_s == 600


def test_missing_year_is_taken_from_other_date():
    text = ";Start: 29.7 18:15 Uhr\n;Ende: 4.8.2025 18:44 Uhr\nUnit: Bq/m3\n"
    text += "".join(f"{i + 1}) 5\n" for i in range(144))
    series = parse_ftlab(text, "t")
    # Das Ende rückt auf Start + 144 volle Stunden (siehe radonlab.io.ftlab).
    assert series.end_time == localize("2025-08-04 18:15")
    assert series.notes[0] == "Kein Zeitabstand im Dateikopf, 1 h angenommen."
    assert "gesetzt" in series.notes[1]


def test_contradicting_start_and_end_is_reported():
    text = "Start: 1.1.2025 00:00\nEnde: 9.1.2025 00:00\nUnit: Bq/m3\nTime step: 1hour\n1) 5\n"
    series = parse_ftlab(text, "t")
    assert any("passen nicht" in note for note in series.notes)


def test_end_wins_over_start_and_delay_is_reported():
    text = ";Start: 29.7 18:15\n;Ende: 4.8.2025 18:44\nUnit: Bq/m3\nTime step: 1hour\n"
    text += "".join(f"{i + 1}) 5\n" for i in range(143))
    series = parse_ftlab(text, "t")
    assert series.times[-1] == localize("2025-08-04 18:15")
    assert any("fehlenden liegen vermutlich am Anfang" in note for note in series.notes)


def test_commented_header_lines():
    text = "#FTLAB RADON DATA FILE\n#MODEL NAME:\tRD200\n#S/N:\tSN0489\n#Unit:\tpCi/L\n"
    text += "#Time step:\t1hour\n#Data No :\t2 ; Bemerkung\n1)\t2\n2)\t3\n"
    series = parse_ftlab(text, "t")
    assert series.values.tolist() == [74.0, 111.0]
    assert series.metadata["model"] == "RD200" and series.metadata["serial"] == "SN0489"
    assert series.notes == []


def test_holiday_data_match_module_history(data_dir):
    export = load(data_dir / "example-urlaub-gl.txt")
    module = load(data_dir / "print.await.client.history.txt")
    assert len(export) == 143
    assert np.abs(module.values[:143] - export.values).max() <= 1


def test_count_mismatch_is_reported():
    series = parse_ftlab("Unit: Bq/m3\nTime step: 1hour\nData No : 3\n1) 5\n", "t")
    assert any("gefunden wurden 1" in note for note in series.notes)


def test_broken_module_dump():
    with pytest.raises(FormatError):
        parse_module_dump("{kaputt", "t")


def test_latin1_file(tmp_path):
    path = tmp_path / "x.txt"
    path.write_bytes("FTLAB RADON DATA FILE\nOrt: Büro\nUnit: Bq/m3\n1) 5\n".encode("latin-1"))
    assert np.isclose(load(path).values[0], 5)
