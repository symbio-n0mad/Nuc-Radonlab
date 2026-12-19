import json

import numpy as np
import pytest

from radonlab.cli.main import main
from radonlab.cli.report import format_duration
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Series
from radonlab.core.units import PCI_L
from radonlab.plotting.spec import MAX_SERIES, timeseries_spec


def test_info_table(data_dir, capsys):
    assert main(["info", str(data_dir / "messwerte_buero.txt")]) == 0
    output = capsys.readouterr().out
    assert "148.9 Bq/m³" in output and "28.07.2025 12:03" in output


def test_info_in_pci_and_english(data_dir, capsys):
    path = str(data_dir / "messwerte_buero.txt")
    assert main(["info", path, "-u", "pCi/L", "--lang", "en"]) == 0
    output = capsys.readouterr().out
    assert "4.03 pCi/L" in output and "Mean" in output


def test_info_json(data_dir, capsys):
    assert main(["info", str(data_dir / "messwerte_buero.txt"), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["n_total"] == 5944


def test_cli_end_overrides_file(data_dir, capsys):
    path = str(data_dir / "messwerte_buero.txt")
    assert main(["info", path, "--end", "2026-01-01 00:00"]) == 0
    assert "01.01.2026 00:00" in capsys.readouterr().out


def test_end_wins_over_start_on_command_line(data_dir, capsys):
    path = str(data_dir / "messwerte_buero.txt")
    assert main(["info", path, "-b", "2020-01-01 00:00", "-e", "2026-01-01 00:00"]) == 0
    assert "01.01.2026 00:00" in capsys.readouterr().out


def test_crop_by_date(data_dir, capsys):
    path = str(data_dir / "messwerte_buero.txt")
    assert main(["info", path, "--from", "2025-06-01", "--to", "2025-06-30", "--json"]) == 0
    # Ein Ende ohne Uhrzeit schließt den Tag ein: ganzer Juni.
    assert json.loads(capsys.readouterr().out)[0]["n_total"] == 30 * 24


def test_bad_file_does_not_stop_good_file(data_dir, capsys):
    code = main(["info", str(data_dir / "messwerte_urlaub.txt"),
                 str(data_dir / "messwerte_buero.txt")])
    captured = capsys.readouterr()
    assert code == 1
    assert "keine Messwerte" in captured.err and "148.9" in captured.out


def test_wrong_number_of_anchors(data_dir, capsys):
    path = str(data_dir / "messwerte_buero.txt")
    code = main(["info", path, path, "-b", "2025-01-01 00:00", "-b", "2025-01-02 00:00",
                 "-b", "2025-01-03 00:00"])
    assert code == 1


def test_plot_writes_file_without_overwriting(data_dir, tmp_path, capsys):
    target = tmp_path / "x.png"
    path = str(data_dir / "messwerte_buero.txt")
    assert main(["plot", path, "-o", str(target), "--smooth", "24"]) == 0
    assert main(["plot", path, "-o", str(target)]) == 0
    assert target.stat().st_size > 1000
    assert (tmp_path / "x_1.png").exists()


def test_plot_relative_axis_without_anchor(data_dir, tmp_path):
    target = tmp_path / "x.pdf"
    assert main(["plot", str(data_dir / "print.await.client.history.txt"), "-o", str(target)]) == 0
    assert target.exists()


def test_date_axis_needs_anchor():
    with pytest.raises(RadonlabError):
        timeseries_spec([Series("t", [1.0, 2.0], 3600.0)], xaxis="time")


def test_too_many_series_are_refused():
    series = Series("t", [1.0, 2.0], 3600.0)
    with pytest.raises(RadonlabError):
        timeseries_spec([series] * (MAX_SERIES + 1))


def test_saturation_becomes_band_and_unit_is_applied():
    series = Series("t", [9999.0] * 8 + [37.0], 3600.0)
    series.flags[:8] = 1
    spec = timeseries_spec([series], unit=PCI_L, xaxis="hours")
    assert len(spec.bands) == 1
    assert np.isclose(spec.lines[0].y[-1], 1.0)


def test_format_duration():
    assert format_duration(5944) == "247 d 16 h"
    assert format_duration(5) == "5 h"


@pytest.mark.parametrize(
    "command",
    [
        ["profile", "--position", "day_of_week", "--permutations", "49"],
        ["profile", "--group", "workday", "--polar", "--clock", "12", "--permutations", "0"],
        ["profile", "--position", "custom", "--period", "10d", "--permutations", "0"],
        ["means", "--by", "week"],
        ["heatmap"],
        ["spectrum"],
        ["decompose", "--period", "1w"],
    ],
)
def test_pattern_commands_write_plots(data_dir, tmp_path, command):
    target = tmp_path / "out.png"
    args = [command[0], str(data_dir / "messwerte_buero.txt"), "-o", str(target), *command[1:]]
    assert main(args) == 0
    assert target.stat().st_size > 1000


def test_profile_csv_and_text(data_dir, tmp_path, capsys):
    target = tmp_path / "w.csv"
    args = ["profile", str(data_dir / "messwerte_buero.txt"), "--position", "day_of_week",
            "--csv", str(target), "-o", str(tmp_path / "w.png")]
    assert main(args) == 0
    assert "max So 168.6 Bq/m³" in capsys.readouterr().out
    header = target.read_text().splitlines()[0]
    assert header.startswith("file,group,bin,bin_center,mean")


def test_pattern_command_without_anchor_is_explained(data_dir, capsys):
    code = main(["profile", str(data_dir / "HWZ-hermetisch-Fass.txt")])
    assert code == 1
    assert "--end" in capsys.readouterr().err


def test_info_shows_patterns(data_dir, capsys):
    assert main(["info", str(data_dir / "messwerte_buero.txt")]) == 0
    output = capsys.readouterr().out
    assert "Wochengang (Spanne)" in output and "nur 8 von 12 Monaten" in output


def test_bad_duration_is_rejected(data_dir, capsys):
    with pytest.raises(SystemExit):
        main(["profile", str(data_dir / "messwerte_buero.txt"), "--period", "zehn"])


def test_decay_command(data_dir, tmp_path, capsys):
    target = tmp_path / "decay.png"
    args = ["decay", str(data_dir / "HWZ-hermetisch-Fass.txt"), "--volume", "4.5", "--wall", "3",
            "--ambient", "100", "-o", str(target)]
    assert main(args) == 0
    output = capsys.readouterr().out
    assert "Scheinbare Halbwertszeit: 78.9" in output and "Lochdurchmesser" not in output
    assert "runden Loch" in output
    assert target.stat().st_size > 1000


def test_decay_command_manual_window_and_fixed_offset(data_dir, tmp_path, capsys):
    args = ["decay", str(data_dir / "HWZ-hermetisch-Fass.txt"), "--fit-start", "200",
            "--fit-end", "30d", "--offset", "30", "--no-log", "-o", str(tmp_path / "d.png")]
    assert main(args) == 0
    output = capsys.readouterr().out
    assert "200 h bis 720 h" in output and "(fest)" in output


def _session(data_dir, tmp_path):
    from radonlab.core.series import localize
    from radonlab.io.session import Event, Session, SessionEntry, save_session

    series = load_office(data_dir)
    events = [Event(localize("2025-04-28 00:00"), localize("2025-05-04 23:00"), "Experiment")]
    return save_session(Session([SessionEntry(series, comment="EG")], events, notes="Notiz"),
                        tmp_path / "s.rdeproj")


def load_office(data_dir):
    from radonlab.io.loader import load

    return load(data_dir / "messwerte_buero.txt")


def test_session_as_input_and_report(data_dir, tmp_path, capsys):
    session = _session(data_dir, tmp_path)
    assert main(["info", str(session), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["n_total"] == 5944
    target = tmp_path / "bericht.html"
    assert main(["report", str(session), "-o", str(target), "--title", "T"]) == 0
    text = target.read_text()
    assert "Notiz" in text and "Experiment" in text and "EG" in text


def test_profile_by_diary_from_csv(data_dir, tmp_path, capsys):
    diary = tmp_path / "d.csv"
    diary.write_text("start,end,category,text\n2025-04-28 00:00,2025-05-04 23:00,Experiment,\n")
    args = ["profile", str(data_dir / "messwerte_buero.txt"), "--events", str(diary),
            "--group", "event", "--permutations", "0", "-o", str(tmp_path / "e.png")]
    assert main(args) == 0
    assert "Experiment" in capsys.readouterr().out


def test_sensor_table_and_correlate(data_dir, tmp_path, capsys):
    from radonlab.core.series import Series as S
    from radonlab.core.series import TimeAnchor
    from radonlab.io.export import write_series_csv

    radon = load_office(data_dir)
    hours = np.arange(len(radon))
    outside = S("aussen", 10 + 5 * np.sin(hours / 30), 3600.0, quantity="temperature",
                unit="°C", anchor=TimeAnchor("start", radon.start_time),
                stamp_at="interval_start")
    other = write_series_csv(outside, tmp_path / "aussen.csv")
    table = tmp_path / "logger.txt"
    table.write_text("#Temp-C Feucht-%\n" + "\n".join(f"2{i % 10}.0 {50 + i % 30}"
                                                      for i in range(600)))
    assert main(["info", str(table), "--interval", "1min", "-b", "2025-03-01 00:00"]) == 0
    assert "Relative Feuchte" not in capsys.readouterr().err
    target = tmp_path / "c.png"
    assert main(["correlate", str(data_dir / "messwerte_buero.txt"), str(other), "-o",
                 str(target)]) == 0
    output = capsys.readouterr().out
    assert "ohne Tagesgang" in output and "Tagesmittel" in output and target.exists()
    assert main(["correlate", str(data_dir / "messwerte_buero.txt"), str(other), str(other),
                 "-o", str(tmp_path / "m.png")]) == 0


def test_dwd_option_uses_client(data_dir, tmp_path, monkeypatch, capsys):
    from test_sensors import FakeDwd

    from radonlab.io import dwd

    monkeypatch.setattr("radonlab.cli.main.DwdClient",
                        lambda: dwd.Client(tmp_path / "cache", FakeDwd()))
    path = tmp_path / "kurz.txt"
    path.write_text("Unit: Bq/m3\nTime step: 1hour\n" + "".join(f"{i + 1}) {100 + i}\n"
                                                                 for i in range(5)))
    code = main(["info", str(path), "-e", "2025-01-01 06:00", "--dwd", "1443",
                 "--dwd-params", "temperature"])
    assert code == 0
    assert "DWD Freiburg Temperatur" in capsys.readouterr().out
