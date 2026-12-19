"""Eintrag im Startmenü (Linux und Windows) für die Oberfläche.

``radonlab shortcut`` legt ihn an, ``radonlab shortcut --remove`` entfernt ihn wieder. Der
Eintrag startet genau die Python-Umgebung, in der radonlab gerade installiert ist.

* **Linux:** eine Datei ``radonlab.desktop`` nach dem freedesktop-Standard in
  ``~/.local/share/applications`` (bzw. ``$XDG_DATA_HOME/applications``). Dateien, die man im
  Dateimanager mit radonlab öffnet, lädt die Oberfläche gleich.
* **Windows:** eine Verknüpfung ``radonlab.lnk`` im Startmenü des Benutzers. Angelegt wird sie
  über PowerShell (``WScript.Shell``), das in jedem Windows enthalten ist.
"""

from __future__ import annotations

import os
import subprocess
import sys
import sysconfig
from pathlib import Path

from radonlab.core.errors import RadonlabError

NAME = "radonlab"
COMMENT = "Auswertung und Darstellung von RadonEYE-Messdaten"


def icon_path(suffix: str) -> Path:
    """Pfad des mitgelieferten Icons (``svg``, ``png`` oder ``ico``)."""
    return Path(__file__).resolve().parent / "gui" / "icons" / f"radonlab.{suffix}"


def gui_command(windows: bool | None = None) -> list[str]:
    """Befehl, der die Oberfläche dieser Umgebung startet.

    Bevorzugt das Startprogramm ``radonlab-gui`` aus dem Skriptordner der Umgebung; fehlt es
    (etwa bei einer Installation ohne Skripte), dann ``python -m radonlab.gui``. Unter Windows
    nimmt der Ersatz ``pythonw.exe``, damit kein Konsolenfenster aufgeht.
    """
    windows = sys.platform == "win32" if windows is None else windows
    scripts = Path(sysconfig.get_path("scripts"))
    launcher = scripts / ("radonlab-gui.exe" if windows else "radonlab-gui")
    if launcher.exists():
        return [str(launcher)]
    python = Path(sys.executable)
    if windows and (python.parent / "pythonw.exe").exists():
        python = python.parent / "pythonw.exe"
    return [str(python), "-m", "radonlab.gui"]


def _quote_exec(argument: str) -> str:
    """Quotet ein Argument für die Zeile ``Exec=`` (freedesktop Desktop Entry Spec).

    Ein ``%`` wird zu ``%%``, sonst gilt es als Feldcode wie ``%F``.
    """
    escaped = argument.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`")
    return '"' + escaped.replace("$", "\\$").replace("%", "%%") + '"'


def desktop_entry(command: list[str], icon: Path) -> str:
    """Inhalt der Datei ``radonlab.desktop``."""
    exec_line = " ".join(_quote_exec(part) for part in command) + " %F"
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name={NAME}",
        f"Comment={COMMENT}",
        f"Exec={exec_line}",
        f"Icon={icon}",
        "Terminal=false",
        "Categories=Science;Physics;",
        "StartupWMClass=radonlab",
        "",
    ])


def linux_target(environ: dict[str, str] | None = None) -> Path:
    """Ort der ``.desktop``-Datei."""
    environ = os.environ if environ is None else environ
    data = environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data) / "applications" / f"{NAME}.desktop"


def windows_target(environ: dict[str, str] | None = None) -> Path:
    """Ort der Verknüpfung im Startmenü des Benutzers."""
    environ = os.environ if environ is None else environ
    appdata = environ.get("APPDATA")
    if not appdata:
        raise RadonlabError("APPDATA ist nicht gesetzt, das Startmenü ist nicht zu finden.")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{NAME}.lnk"


def _ps(text: str) -> str:
    """Zeichenkette in einfachen Anführungszeichen für PowerShell."""
    return "'" + text.replace("'", "''") + "'"


def powershell_script(target: Path, command: list[str], icon: Path) -> str:
    """PowerShell-Befehl, der die Verknüpfung anlegt."""
    arguments = subprocess.list2cmdline(command[1:])
    return "; ".join([
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + _ps(str(target)) + ")",
        "$s.TargetPath = " + _ps(command[0]),
        "$s.Arguments = " + _ps(arguments),
        "$s.IconLocation = " + _ps(str(icon)),
        "$s.Description = " + _ps(COMMENT),
        "$s.WorkingDirectory = " + _ps(str(Path.home())),
        "$s.Save()",
    ])


def install() -> Path:
    """Legt den Eintrag an (überschreibt einen alten) und gibt seinen Pfad zurück."""
    if sys.platform == "win32":
        target = windows_target()
        target.parent.mkdir(parents=True, exist_ok=True)
        script = powershell_script(target, gui_command(True), icon_path("ico"))
        result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                 script], capture_output=True, text=True)
        if result.returncode != 0:
            raise RadonlabError("Verknüpfung nicht angelegt: " + result.stderr.strip())
        return target
    if sys.platform.startswith("linux") or "bsd" in sys.platform:
        target = linux_target()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(desktop_entry(gui_command(False), icon_path("png")), encoding="utf-8")
        return target
    raise RadonlabError(f"Startmenü-Einträge gibt es nur unter Linux und Windows, nicht unter "
                        f"{sys.platform}. Start mit: radonlab-gui")


def remove() -> Path | None:
    """Entfernt den Eintrag; gibt seinen Pfad zurück oder None, wenn keiner da war."""
    target = windows_target() if sys.platform == "win32" else linux_target()
    if not target.exists():
        return None
    target.unlink()
    return target
