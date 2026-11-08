"""Startmenü-Eintrag, Konsole unter Windows, Ablageorte und Schutz vor Überschreiben."""

import io
import sys

import pytest

from radonlab import shortcut
from radonlab.cli.main import main, safe_console
from radonlab.io import dwd


def test_icons_are_shipped():
    for suffix in ("svg", "png", "ico"):
        assert shortcut.icon_path(suffix).exists()


def test_desktop_entry_quotes_paths():
    text = shortcut.desktop_entry(["/opt/my env/bin/radonlab-gui"], shortcut.icon_path("png"))
    assert 'Exec="/opt/my env/bin/radonlab-gui" %F' in text
    assert text.startswith("[Desktop Entry]\n")
    assert "Terminal=false" in text
    quoted = shortcut._quote_exec('a"b$c')
    assert quoted == '"a\\"b\\$c"'


def test_targets_follow_environment(tmp_path):
    linux = shortcut.linux_target({"XDG_DATA_HOME": str(tmp_path)})
    assert linux == tmp_path / "applications" / "radonlab.desktop"
    windows = shortcut.windows_target({"APPDATA": str(tmp_path)})
    assert windows.name == "radonlab.lnk"
    assert windows.parent.name == "Programs"


def test_windows_target_needs_appdata():
    with pytest.raises(Exception, match="APPDATA"):
        shortcut.windows_target({})


def test_powershell_script_escapes_quotes(tmp_path):
    script = shortcut.powershell_script(tmp_path / "radonlab.lnk",
                                        [r"C:\Users\O'Neil\env\pythonw.exe", "-m", "radonlab.gui"],
                                        shortcut.icon_path("ico"))
    assert r"'C:\Users\O''Neil\env\pythonw.exe'" in script
    assert "$s.Arguments = '-m radonlab.gui'" in script
    assert script.endswith("$s.Save()")


def test_gui_command_falls_back_to_module(monkeypatch, tmp_path):
    monkeypatch.setattr(shortcut.sysconfig, "get_path", lambda name: str(tmp_path))
    command = shortcut.gui_command(windows=False)
    assert command == [sys.executable, "-m", "radonlab.gui"]
    (tmp_path / "radonlab-gui").write_text("", encoding="utf-8")
    assert shortcut.gui_command(windows=False) == [str(tmp_path / "radonlab-gui")]


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="nur Linux")
def test_shortcut_command_installs_and_removes(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert main(["shortcut"]) == 0
    target = tmp_path / "applications" / "radonlab.desktop"
    assert target.exists()
    assert "Icon=" in target.read_text(encoding="utf-8")
    assert main(["shortcut", "--remove"]) == 0
    assert not target.exists()
    assert main(["shortcut", "--remove"]) == 0
    assert "keinen Eintrag" in capsys.readouterr().out


def test_safe_console_replaces_unencodable_characters():
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252")
    safe_console([stream])
    stream.write("Λ → 3 Bq/m³ ± 1\n")
    stream.flush()
    assert raw.getvalue().decode("cp1252") == "? ? 3 Bq/m³ ± 1\n"


def test_safe_console_keeps_utf8():
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="utf-8")
    safe_console([stream])
    assert stream.errors == "strict"


def test_dwd_cache_follows_xdg(monkeypatch, tmp_path):
    monkeypatch.setattr(dwd.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert dwd.default_cache() == tmp_path / "radonlab" / "dwd"
    monkeypatch.setattr(dwd.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert dwd.default_cache() == tmp_path / "local" / "radonlab" / "dwd"


def test_report_does_not_overwrite(data_dir, tmp_path, capsys):
    source = str(data_dir / "example-urlaub-gl.txt")
    target = tmp_path / "bericht.html"
    assert main(["report", source, "-o", str(target)]) == 0
    assert main(["report", source, "-o", str(target)]) == 0
    assert target.exists()
    assert (tmp_path / "bericht_1.html").exists()
    assert main(["report", source, "-o", str(tmp_path / "ohne_endung")]) == 0
    assert (tmp_path / "ohne_endung.html").exists()
