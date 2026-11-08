# radonlab

Auswertung und Darstellung von RadonEYE-Messdaten. Der Projektplan steht in [PLAN.md](PLAN.md).

## Installation

Für die Nutzung, aus einem fertigen Wheel (Linux; Windows siehe Doku, Kapitel „Installation“):

```bash
python3 -m venv ~/radonlab-env
~/radonlab-env/bin/pip install "radonlab-0.1.0-py3-none-any.whl[all]"
~/radonlab-env/bin/radonlab shortcut      # Eintrag im Startmenü
```

Für die Arbeit am Code:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[all,dev,docs]"
```

Unter Windows heißt der Pfad `.venv\Scripts\pip`. Extras: `gui` (Oberfläche), `device`
(Bluetooth), `all` (beides), `docs`, `dev`.

## Oberfläche

```bash
.venv/bin/radonlab-gui
```

Dateien lassen sich auf das Fenster ziehen. Bedienung: siehe Doku, Kapitel „Oberfläche“.

## Kommandozeile

```bash
.venv/bin/radonlab info plotRDE/messwerte_buero.txt
.venv/bin/radonlab plot plotRDE/messwerte_buero.txt -o buero.pdf
.venv/bin/radonlab profile plotRDE/messwerte_buero.txt --position day_of_week
.venv/bin/radonlab profile plotRDE/messwerte_buero.txt --polar --clock 12 --group workday
.venv/bin/radonlab means plotRDE/messwerte_buero.txt --by month
.venv/bin/radonlab heatmap plotRDE/messwerte_buero.txt
```

Weitere Befehle: `spectrum` (Periodogramm), `decompose` (Trend, periodischer Anteil, Rest),
`decay` (Halbwertszeit und Dichtigkeit aus einem Abklingversuch), `correlate` (Zusammenhang
mit Zeitversatz), `buildup`, `ventilation`, `airchange`, `building`, `whatif`, `source`
(Raum: Quellstärke, Luftwechsel, Lüften), `calibrate` (Kalibrierkurve), `device` (Geräte über
Bluetooth oder Simulator, Live-Aufzeichnung) und `report` (Bericht als HTML oder PDF). Alle Befehle nehmen auch gespeicherte
Sitzungen (`.rdeproj`) und Sensortabellen (`--profile` oder `--interval`) als Eingabe;
`--dwd STATION` lädt Wetterdaten des DWD dazu.

## Dokumentation

```bash
.venv/bin/sphinx-build docs docs/_build/html
xdg-open docs/_build/html/index.html
```

In der Oberfläche: Hilfe → Dokumentation (F1).
`radonlab BEFEHL --help` zeigt alle Optionen.

## Paket bauen

```bash
.venv/bin/sphinx-build -W docs docs/_build/html
.venv/bin/pip wheel --no-deps -w dist .
```

Das Wheel in `dist/` enthält die Doku, damit die Hilfe auch ohne Projektordner geht.

## Entwicklung

```bash
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/sphinx-build -W docs docs/_build/html
```
