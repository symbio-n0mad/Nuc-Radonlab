# radonlab

Auswertung und Darstellung von RadonEYE-Messdaten. Der Projektplan steht in [PLAN.md](PLAN.md).

## Installation

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[gui,dev,docs]"
```

Unter Windows heißt der Pfad `.venv\Scripts\pip`.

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
mit Zeitversatz) und `report` (Bericht als HTML oder PDF). Alle Befehle nehmen auch gespeicherte
Sitzungen (`.rdeproj`) und Sensortabellen (`--profile` oder `--interval`) als Eingabe;
`--dwd STATION` lädt Wetterdaten des DWD dazu.

## Dokumentation

```bash
.venv/bin/sphinx-build docs docs/_build/html
xdg-open docs/_build/html/index.html
```

In der Oberfläche: Hilfe → Dokumentation (F1).
`radonlab BEFEHL --help` zeigt alle Optionen.

## Entwicklung

```bash
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/sphinx-build -W docs docs/_build/html
```
