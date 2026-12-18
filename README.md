# radonlab

Auswertung und Darstellung von Messdaten des **RadonEYE** (FTLAB RD200): laden, auswerten,
mit Wetterdaten vergleichen, Räume und Gefäße physikalisch auswerten, Geräte live auslesen und
einen Bericht erzeugen. Es gibt eine grafische Oberfläche und eine Kommandozeile mit denselben
Funktionen.

![Radonverlauf mit Temperatur und Luftdruck des DWD](docs/bilder/verlauf-wetter.png)

*Gut acht Monate Büro-Werte eines RD200, darunter Temperatur und Luftdruck der DWD-Station
Freiburg. Die Wetterdaten lädt radonlab selbst vom Deutschen Wetterdienst nach.*

## Was es kann

- **Laden und prüfen:** RadonEYE-Dateien, eigene Sensortabellen und gespeicherte Sitzungen
  (`.rdeproj`); Zeitachse festlegen, Sättigung des Geräts erkennen, Lücken zählen.
- **Kennzahlen:** Mittelwert, Median, geometrisches Mittel mit GSD, Perzentile, steilste
  Anstiege und Abfälle, Schwellenwerte (Standard 100 und 300 Bq/m³).
- **Muster:** Tagesgang und Wochenprofil, Mittelwerte nach Zeiträumen, Heatmap nach Datum und
  Uhrzeit, Periodogramm, Zerlegung in Trend, periodischen Anteil und Rest.
- **Wetter:** Stundenwerte des DWD (Temperatur, Feuchte, Luftdruck, Wind, Niederschlag) als
  weitere Reihen; Zusammenhang mit Zeitversatz zu Radon.
- **Physik:** Halbwertszeit und Dichtigkeit aus Abklingversuchen, Anstieg und Quellstärke,
  Luftwechsel, Lüften, Was-wäre-wenn-Rechnungen, Kalibrierkurve. Nukliddaten kommen aus NucDB.
- **Geräte:** Bluetooth-Anbindung und Simulator, Live-Aufzeichnung.
- **Ausgabe:** Plots als PDF, PNG oder SVG; Bericht als HTML oder PDF.

![Heatmap: Radon nach Datum und Uhrzeit](docs/bilder/heatmap.png)

*Die Heatmap zeigt jede Stunde als Farbfläche: Tage untereinander, Uhrzeit nach rechts. Tagesgang
und Phasen mit hohen oder niedrigen Werten fallen sofort auf.*

![Tagesgang als Polarplot mit 12-h-Uhr](docs/bilder/polar-12h.png)

*Der Tagesgang als Polarplot mit 12-h-Uhr: Ein Tag sind zwei Umdrehungen, durchgezogen 0–12 Uhr,
gestrichelt 12–24 Uhr. Die Fläche zeigt die mittleren 50 % der Werte. Im Büro liegt das Maximum
zwischen 9 und 10 Uhr, das Minimum zwischen 12 und 13 Uhr (Spanne 14 Bq/m³, Rotationstest
p = 0,036).*

![Periodogramm: Amplitude nach Periodendauer](docs/bilder/periodogramm.png)

*Das Periodogramm zerlegt den Verlauf in Schwingungen. Am deutlichsten ist der Wochenrhythmus
(7 Tage, 17 Bq/m³), kleiner sind Tagesgang (24 h) und Halbtagesgang (12 h). Die großen Amplituden
ganz rechts gehören zum jahreszeitlichen Verlauf.*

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

Wer an NucDB selbst arbeitet, nimmt danach dessen Arbeitskopie statt der Git-Fassung:
`.venv/bin/pip install -e /pfad/zu/nc-database-editor`.

Voraussetzung ist Python 3.11 oder neuer. Unter Windows heißt der Pfad `.venv\Scripts\pip`.
Extras: `gui` (Oberfläche), `device` (Bluetooth), `all` (beides), `docs`, `dev`.

## Oberfläche

```bash
.venv/bin/radonlab-gui
```

Dateien lassen sich auf das Fenster ziehen. Wetterdaten kommen über das Menü dazu; jede
Auswertung hat einen eigenen Tab (Verlauf, Muster, Zeiträume, Heatmap, Periodogramm, Zerlegung,
Halbwertszeit, Anstieg, Lüften, Zusammenhang, Vergleich). Bedienung: siehe Doku, Kapitel
„Oberfläche“.

## Kommandozeile

```bash
radonlab info plotRDE/messwerte_buero.txt
radonlab plot plotRDE/messwerte_buero.txt --dwd Freiburg -o buero.pdf
radonlab profile plotRDE/messwerte_buero.txt --position day_of_week
radonlab profile plotRDE/messwerte_buero.txt --polar --clock 12 --group workday
radonlab means plotRDE/messwerte_buero.txt --by month
radonlab heatmap plotRDE/messwerte_buero.txt
```

Weitere Befehle:

| Befehl | Zweck |
| --- | --- |
| `spectrum`, `decompose` | Periodogramm; Trend, periodischer Anteil, Rest |
| `decay` | Halbwertszeit und Dichtigkeit aus einem Abklingversuch |
| `correlate` | Zusammenhang mit Zeitversatz, etwa Radon gegen Luftdruck |
| `buildup`, `ventilation`, `airchange`, `building`, `whatif`, `source` | Raum: Quellstärke, Luftwechsel, Lüften |
| `calibrate` | Kalibrierkurve |
| `device` | Geräte über Bluetooth oder Simulator, Live-Aufzeichnung |
| `report` | Bericht als HTML oder PDF |

Alle Befehle nehmen auch gespeicherte Sitzungen (`.rdeproj`) und Sensortabellen
(`--profile` oder `--interval`) als Eingabe. `--dwd STATION` lädt Wetterdaten des DWD dazu
(Name oder Kennung, `--dwd-params` wählt die Messgrößen). `radonlab BEFEHL --help` zeigt alle
Optionen.

## Dokumentation

```bash
.venv/bin/sphinx-build docs docs/_build/html
xdg-open docs/_build/html/index.html
```

In der Oberfläche: Hilfe → Dokumentation (F1).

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

## Lizenz und Quellen

radonlab steht unter der [GPL-3.0-or-later](https://www.gnu.org/licenses/gpl-3.0.html). Die
Nukliddaten kommen aus NucDB (CC BY 4.0), nach DDEP (LNHB), ENSDF (IAEA LiveChart), NUBASE2020
und AME2020. Wetterdaten: Deutscher Wetterdienst (Climate Data Center, Open Data).
