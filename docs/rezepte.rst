Rezepte
=======

Typische Fragen und der kürzeste Weg zur Antwort. Jedes Rezept nennt die Befehle für die
Kommandozeile und den Weg in der Oberfläche. Die Dateinamen sind Beispiele. Zahlen in den
Beispielausgaben stammen aus einer echten Büromessung (Nov. 2024 bis Juli 2025).

.. contents:: Übersicht
   :local:
   :depth: 1

Wie hoch ist die Belastung?
---------------------------

.. code-block:: bash

   radonlab info buero.txt
   radonlab means buero.txt --by month -o monate.png

``info`` zeigt Mittelwert, Median, geometrisches Mittel, Zeitanteile über 100 und 300 Bq/m³ und
die Unsicherheit aus der Zählstatistik. Das **Jahresmittel** schätzt radonlab erst, wenn alle
zwölf Monate vorkommen. Fehlen Monate, steht dort, wie viele es sind: Radon schwankt über das
Jahr stark (im Beispiel April 184, Juni 76 Bq/m³), ein Wert aus wenigen Monaten wäre irreführend.

Andere Schwellen: ``--thresholds 100,200,300``. Nur ein Zeitraum: ``--from 2025-01-01 --to
2025-03-31``.

*Oberfläche:* Datei auf das Fenster ziehen. Die Werte stehen im Andockfenster „Kennzahlen“, die
Monatsmittel im Reiter „Zeiträume“.

Räume vergleichen
-----------------

.. code-block:: bash

   radonlab info keller.txt buero.txt schlafzimmer.txt
   radonlab plot keller.txt buero.txt --smooth 24 -o vergleich.png
   radonlab building keller.txt buero.txt --volumes 60,40

Die Tabelle von ``info`` stellt die Räume als Spalten nebeneinander. ``--smooth 24`` zeigt das
Tagesmittel über den Rohwerten. ``building`` gewichtet die Räume nach ihrem Volumen zum
Gebäudemittel (siehe :doc:`raum`).

Liefen die Geräte nicht gleichzeitig, verschiebt ``--start`` bzw. ``--end`` je Datei die
Zeitachse (siehe :doc:`zeitachse`).

Wann ist es hoch?
-----------------

.. code-block:: bash

   radonlab profile buero.txt --position day_of_week
   radonlab profile buero.txt --position hour_of_day --group workday
   radonlab heatmap buero.txt -o heatmap.png

Der Wochenverlauf zeigt, ob das Wochenende (wenig Lüften) heraussticht; im Beispiel ja: Mo 150,
Sa 162, So 169 Bq/m³. Der Tagesverlauf getrennt nach Werktag und Wochenende zeigt den Einfluss der
Nutzung. Die Heatmap (Tag gegen Stunde) macht einzelne auffällige Tage sichtbar. Ob ein Muster
echt ist oder Zufall, sagt der Rotationstest in der Legende (siehe :doc:`muster`).

*Oberfläche:* Reiter „Muster“.

Wirkt das Lüften?
-----------------

Erst nachsehen, wie oft und wie wirksam gelüftet wurde:

.. code-block:: bash

   radonlab ventilation buero.txt --ambient 10 --list

Im Beispiel: 137 Lüftungen in 248 Tagen, meist gegen 17 Uhr, je Lüftung sinkt der Wert um etwa
ein Drittel. Dann einen ungestörten Anstieg nach einer Lüftung fitten. Das ergibt Luftwechsel und
Quellstärke des Raums:

.. code-block:: bash

   radonlab buildup buero.txt --kind room --volume 30m3 --ambient 10 --fit-start 1350h --fit-end 1380h

Mit diesen Werten rechnet der Was-wäre-wenn-Rechner durch, wie oft gelüftet werden müsste:

.. code-block:: bash

   radonlab whatif --source 16.5 --exchange 0.09 --ambient 10 --per-day 0,1,3 --target 100

Ergebnis im Beispiel: ohne Lüften 178 Bq/m³, einmal täglich 124, dreimal 75. Für höchstens
100 Bq/m³ reicht zweimal am Tag. Die Ergebnisse sind Schätzungen; die Grenzen stehen unter
:doc:`raum`.

*Oberfläche:* Reiter „Lüften“ (erkannte Lüftungen lassen sich ins Tagebuch übernehmen), Reiter
„Anstieg“ (Fenster mit der Maus ziehen), Menü Werkzeuge → Lüftungsrechner.

Ist mein Gefäß dicht?
---------------------

Gefäß mit Radon beladen, Gerät hinein, verschließen, ein bis zwei Wochen messen. Dann:

.. code-block:: bash

   radonlab decay gefaess.txt --volume 4.5 --wall 3 --ambient 100 -o abklingen.png

radonlab fittet die Halbwertszeit und vergleicht sie mit der von Radon-222 (91,76 h, aus NucDB). Ist sie
kürzer, leckt das Gefäß. Die Ausgabe nennt Leckrate, Leckfluss und den Durchmesser eines
gleichwertigen Lochs in einer Wand von 3 mm. Dazu kommen Prüfungen, ob die Angaben zum
Experiment zum Verlauf passen. Mit Druck- und Temperaturdaten (``--dwd`` oder eigene
Sensortabelle) schätzt radonlab, wie viel des Lecks das „Atmen“ des Gefäßes erklärt.

Mehrere Versuche mit bekannten Löchern ergeben eine Kalibrierkurve (``radonlab calibrate``).
Details: :doc:`physik`.

*Oberfläche:* Reiter „Halbwertszeit“; Kalibrierkurve unter Werkzeuge → Kalibrierkurve.

Hängt Radon mit dem Wetter zusammen?
------------------------------------

.. code-block:: bash

   radonlab correlate buero.txt --dwd Freiburg --dwd-params temperature,pressure,wind_speed --level daily

``--dwd`` lädt die Stundenwerte einer DWD-Station dazu (Name oder Kennung). radonlab vergleicht
auf drei Ebenen: Rohdaten, ohne Tagesgang und Tagesmittel. Erst die beiden letzten zählen, denn
ein gemeinsamer Tagesgang täuscht fast jeden Zusammenhang vor. ``--level daily`` wählt die Ebene
für den Plot. Ausgegeben werden Korrelation, Versatz und eine Einschätzung mit der effektiven
Zahl unabhängiger Werte. Im Beispiel: Tagesmittel und Außentemperatur r = −0,43 (kälter, mehr
Radon), mit dem Luftdruck kein Zusammenhang. Mehr unter :doc:`sensoren`.

*Oberfläche:* Menü Daten → Wetterdaten vom DWD, dann Reiter „Zusammenhang“.

Ein Wochenende live aufzeichnen
-------------------------------

.. code-block:: bash

   radonlab device scan
   radonlab device log -o live/ --duration 3d

Jeder neue 10-Minuten-Wert landet als Zeile in ``live/live_SN…_DATUM.csv``. Die Datei lässt
sich jederzeit öffnen, auch während die Aufzeichnung läuft. Sie ergibt zwei Reihen: den
geglätteten Gerätewert und die ungeglättete Konzentration aus den Impulsen. Letztere zeigt
eine Stoßlüftung auf zehn Minuten genau. Ausprobieren ohne Gerät: ``radonlab device
--simulate --speed 600 log -o live/ --poll 1 --duration 1d``.

*Oberfläche:* Andockfenster „Geräte“, Gerät wählen, „Aufzeichnung starten“. Details:
:doc:`geraete`.

Ergebnis weitergeben
--------------------

.. code-block:: bash

   radonlab report buero.txt -o bericht.pdf --title "Radon im Büro" --notes "Gerät im Regal, 1,5 m Höhe"

Der Bericht enthält Übersicht, Kennzahlen, Verlauf, Tages- und Wochenmuster, Monatsmittel und,
aus einer Sitzung, das Tagebuch und die Notizen. HTML (``-o bericht.html``) lässt sich per Mail verschicken und im
Browser öffnen.

Wer weiterrechnen will, exportiert die Werte: in der Oberfläche über Datei → Daten exportieren
(CSV), auf der Kommandozeile mit ``--csv`` bei ``profile``, ``means``, ``airchange`` und
``building``.

*Oberfläche:* Datei → Bericht erstellen. Am besten vorher die Sitzung speichern (``.rdeproj``): Sie hält
Zeitanker, Markierungen, Tagebuch und Notizen fest, und ``radonlab report sitzung.rdeproj``
nimmt das alles mit.

Eine fremde Sensortabelle einlesen
----------------------------------

Für Temperatur, Feuchte, CO₂ oder ein anderes Radongerät:

.. code-block:: bash

   radonlab plot buero.txt sensor.csv --profile sensor-profil.json

Das Profil (Trennzeichen, Spalten, Zeitformat, Einheiten) legt am bequemsten der Import-Assistent
der Oberfläche an: Datei auf das Fenster ziehen, Spalten zuordnen, Profil speichern. Fehlt eine
Zeitspalte, gibt ``--interval 5min`` den Abstand der Zeilen an. Siehe :doc:`sensoren`.
