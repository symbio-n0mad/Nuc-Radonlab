#!/usr/bin/env bash
# =============================================================================
# radonlab – Auswertung von RadonEYE-Messdaten starten
# =============================================================================
#
# Aufruf:
#   ./start.sh                                   -> Oberfläche (PySide6 + pyqtgraph)
#   ./start.sh plotRDE/messwerte_buero.txt       -> Oberfläche, lädt die Datei(en)
#   ./start.sh radonlab.rdeproj                  -> Oberfläche mit gespeicherter Sitzung
#   ./start.sh info plotRDE/messwerte_buero.txt  -> Kommandozeile
#   ./start.sh plot plotRDE/messwerte_buero.txt -o buero.pdf
#   ./start.sh --help                            -> alle Befehle (info, plot,
#                                                   profile, means, heatmap, decay,
#                                                   device, report, …)
#
# WIE es gestartet wird:
#   pyproject.toml: "radonlab" ([project.scripts], CLI) und "radonlab-gui"
#   ([project.gui-scripts]). Die CLI öffnet KEIN Fenster von selbst, darum
#   entscheidet dieses Skript:
#     keine Argumente oder erstes Argument ist eine Datei -> GUI (mit den Dateien)
#     sonst                                               -> CLI
#   (Dateien lassen sich auch einfach auf das Fenster ziehen.)
#
# WANN WAS:
#   - Messreihen anschauen, vergleichen, Raum-Modelle:  GUI
#   - Bericht/Plots wiederholbar erzeugen, Live-Aufzeichnung über Bluetooth
#     (radonlab device …):                              CLI
#   - Für andere Rechner: dist/radonlab-*.whl in eine eigene venv installieren
#     (README "Installation"), dann "radonlab shortcut" für den Startmenü-Eintrag.
#   - plotRDE/plotRDE.py ist das alte Vorgänger-Skript, nur noch Referenz.
#
# WARUM die venv: numpy, pandas, scipy, matplotlib, PySide6, pyqtgraph und für
#   das Messgerät das Paket radoneye – alles nur dort (Extras gui, device).
set -euo pipefail
# Ordner dieses Skripts – auch wenn es über einen Symlink (z. B. ~/bin/...)
# aufgerufen wird. Bewusst KEIN "cd": relative Dateipfade, die du als Argument
# übergibst, gelten weiterhin relativ zu dem Ordner, in dem du gerade stehst.
HIER="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

# Die Projekt-venv (.venv) enthält Python 3.13 und alle Abhängigkeiten.
# Wir rufen die Programme direkt aus .venv/bin auf – "source .venv/bin/activate"
# ist dafür nicht nötig (activate setzt nur PATH, mehr nicht).
if [[ ! -x "$HIER/.venv/bin/radonlab-gui" ]]; then
    echo "Fehlt: $HIER/.venv/bin/radonlab-gui" >&2
    echo "Umgebung einrichten:" >&2
    echo "  python3 -m venv .venv" >&2
    echo "  .venv/bin/pip install -e \".[all,dev,docs]\"" >&2
    exit 1
fi

if [[ $# -eq 0 || -f ${1:-} ]]; then
    exec "$HIER/.venv/bin/radonlab-gui" "$@"
fi
exec "$HIER/.venv/bin/radonlab" "$@"
