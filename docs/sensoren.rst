Sensoren, Wetter und Zusammenhänge
==================================

Radon allein zeigt, *wie viel* Radon da ist. Warum es schwankt, zeigt erst der Vergleich mit
Temperatur, Luftdruck, Feuchte, Wind oder dem Verhalten im Raum.

Weitere Größen
--------------

radonlab kennt Temperatur, relative Feuchte, Luftdruck, VOC (Gaswiderstand), CO₂, Wind und
Niederschlag (:mod:`radonlab.core.quantities`). Weitere Größen legt man im Import-Assistenten
einfach mit Namen und Einheit an; sie werden mit dem Sensorprofil gespeichert.

Messbereichsgrenzen werden wie Sättigung behandelt: Eine relative Feuchte von 100 % ist der
Endanschlag des Sensors und geht nicht in die Statistik ein. In ``sensordata.TXT`` betrifft das
1724 von 23 302 Werten.

Sensortabellen importieren
--------------------------

**Oberfläche:** Die Datei auf das Fenster ziehen. Kennt radonlab das Format nicht, öffnet sich
der Import-Assistent. Er zeigt den Anfang der Datei, schlägt Trennzeichen, Kopfzeile, Zeitspalte und
für jede Spalte Größe, Einheit und Faktor vor. Hat die Datei keine Zeitspalte, gibt man den Abstand
der Zeilen und Beginn oder Ende an. Mit einem Profilnamen wird alles gespeichert; Dateien mit
denselben Spaltennamen lädt radonlab danach ohne Rückfrage.

**Kommandozeile:**

.. code-block:: bash

   radonlab info sensordata.TXT --interval 1min --start "2025-03-01 00:00"
   radonlab plot logger.csv --profile ~/.local/share/radonlab/radonlab/profiles/Klima.json

Sensorwerte gelten als Momentaufnahmen: Ihr Zeitstempel ist der Zeitpunkt der Messung, nicht der
Anfang eines Intervalls. Datumsangaben wie ``08/12/2026`` werden für die ganze Spalte einheitlich
gelesen (Tag vor Monat, außer die Werte zeigen das Gegenteil). Ortszeiten über die Zeitumstellung
ordnet radonlab nach der Reihenfolge der Zeilen zu; läuft die Uhr des Loggers ohne Sommerzeit, weist
ein Hinweis auf eine feste Zeitzone im Profil hin. Spaltennamen mit „kPa“ werden mit Faktor 10 in hPa
umgerechnet, „Pa“ mit 0,01.

Wie die Erkennung arbeitet und wie Dateien mit Zeitspalte aufs Raster kommen:
:mod:`radonlab.io.table`.

Gestapelte Felder statt zweiter y-Achse
---------------------------------------

Verschiedene Größen stehen je in einem eigenen Feld untereinander, mit gemeinsamer Zeitachse; Radon
oben. Zoomen, Verschieben und das Fadenkreuz wirken in allen Feldern gleichzeitig. Eine zweite
y-Achse im selben Feld gibt es bewusst nicht: Mit frei wählbarer Skalierung lässt sie zwei Kurven
nach Belieben übereinanderlegen und täuscht so Zusammenhänge vor.

Wetterdaten vom DWD
-------------------

**Daten → Wetterdaten vom DWD …** sucht eine Station nach Kennung, Name oder als nächstgelegene zu
einer Position und lädt Stundenwerte für den Zeitraum der geladenen Messungen. Auf der
Kommandozeile hängt ``--dwd`` sie an jeden Befehl an:

.. code-block:: bash

   radonlab correlate buero.txt --dwd Freiburg --dwd-params temperature,pressure

**Welche Station?** Viele DWD-Stationen sind geschlossen, und nicht jede misst alles: Von rund
670 Stationen mit Temperatur liefern nur etwa 330 auch Luftdruck. radonlab zeigt alle Stationen,
die wenigstens eine der gewählten Größen messen, und unter jeder, was sie für den Zeitraum
liefert, etwa „Temperatur ✓, Luftdruck –, Wind (teilweise)“. Vorn stehen die Stationen mit den
meisten vollständigen Größen; blasse Einträge liefern nicht alles. Geladen wird, was da ist;
fehlende Größen oder Zeiträume stehen danach als Hinweis da. Auf der Kommandozeile nimmt
``--dwd Berlin`` die beste passende Station und schreibt die Hinweise dazu.

Woher die Daten kommen, welche Größen es gibt und wie sie zwischengespeichert werden:
:mod:`radonlab.io.dwd`. Gesendet wird dabei nur die Anfrage an den DWD-Server. Temperatur, Feuchte
und Luftdruck sind Werte zur vollen Stunde; Niederschlag (Stundensumme) und Wind (Stundenmittel)
gelten für die Stunde, die mit dem Zeitstempel endet.

Muss das gepflegt werden?
~~~~~~~~~~~~~~~~~~~~~~~~~

Der DWD bietet keine Programmierschnittstelle mit Schlüssel, sondern einen frei zugänglichen
Dateiserver (Open Data, Climate Data Center). radonlab liest dort Verzeichnislisten,
Stationslisten und ZIP-Dateien. Solange der DWD diesen Aufbau beibehält, ist nichts zu tun; er ist
seit vielen Jahren gleich. Stellt der DWD um, gilt:

* radonlab meldet das mit dem Hinweis auf den Abschnitt „Wartung“ bei :mod:`radonlab.io.dwd`.
  Alles andere funktioniert weiter. Bereits geladene Wetterdaten stecken in den gespeicherten
  Sitzungen.
* Anzupassen sind dann nur die Angaben oben in ``src/radonlab/io/dwd.py``: Adresse, Kürzel und
  Spaltennamen.
* Ob alles noch passt, prüft ein Online-Test (lädt wenige kleine Dateien):

  .. code-block:: bash

     RADONLAB_ONLINE=1 pytest tests/test_dwd_online.py

Die Nutzung ist frei, verlangt wird nur die Quellenangabe „Deutscher Wetterdienst“. Der Bericht
fügt sie automatisch ein, sobald DWD-Reihen dabei sind.

Differenzen
-----------

**Daten → Differenz zweier Reihen …** bildet A − B auf gemeinsamem Raster, etwa Temperatur innen
minus außen. Diese Differenz treibt den Kamineffekt, der Bodenluft ins Haus zieht (BfS-Bericht).

Zusammenhänge
-------------

Reiter **Zusammenhang** oder ``radonlab correlate``: Streudiagramm mit Ausgleichsgerade und daneben
die Korrelation je Zeitversatz; mit „Alle sichtbaren“ eine Korrelationsmatrix.

Wichtig für die Deutung, ausführlich bei :mod:`radonlab.analysis.correlate`:

* **Drei Ebenen:** Rohdaten, Rohdaten ohne mittleren Tagesgang und Tagesmittel. Zwei Größen mit
  Tagesgang korrelieren immer; ohne Tagesgang bleibt, was nicht an der Uhrzeit hängt.
* **p-Wert mit effektiver Stichprobengröße:** Aufeinanderfolgende Stunden sind nicht unabhängig.
  Aus 5944 Stundenwerten werden so je nach Trägheit nur rund 300 unabhängige.
* **Zeitversatz** in Worten: „Temperatur folgt Radon mit 12 h Verzögerung“. Liegt der beste
  Versatz am Rand des Suchbereichs, weist radonlab darauf hin.
* Eine Korrelation zeigt einen Zusammenhang, keine Ursache.
