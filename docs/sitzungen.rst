Sitzungen, Tagebuch, Bericht
============================

Sitzung speichern
-----------------

**Datei → Sitzung speichern** (Strg+S) legt eine ``.rdeproj``-Datei an. Sie enthält alles, was zur
Auswertung gehört:

* alle Messreihen mit Zeitanker, Ausschlüssen, Sättigungsmarken, Farbe, Name und Kommentar,
* ausgesparte Zeiträume, das Tagebuch, angeheftete Notizen und die Notizen zur Sitzung,
* die gewählte Reihe, den offenen Reiter, die x-Achse, die Glättung und die Einstellungen jeder
  Analyse.

**Sitzung öffnen** (Strg+Umschalt+O) oder die Datei auf das Fenster ziehen stellt alles wieder
her. Ein Stern im Fenstertitel zeigt ungespeicherte Änderungen; beim Schließen fragt radonlab nach.

Aufbau der Datei: siehe :mod:`radonlab.io.session`. Kurz: ein ZIP-Archiv mit lesbarem JSON und je
einer CSV-Datei pro Reihe, also auch ohne radonlab zu öffnen.

Automatische Sicherung
   Alle zwei Minuten sichert radonlab ungespeicherte Änderungen in eine eigene Datei im
   Datenordner. Wurde das Programm nicht regulär beendet, bietet es beim nächsten Start an, diese
   Sicherung zu öffnen.

Sitzungen gehen auch auf der Kommandozeile als Eingabe:

.. code-block:: bash

   radonlab info auswertung.rdeproj
   radonlab plot auswertung.rdeproj -o verlauf.pdf

Ereignis-Tagebuch
-----------------

Das Tagebuch hält fest, was während der Messung passiert ist: Lüften, Heizung an, Urlaub, ein
Experiment. Ein Eintrag ist ein Zeitpunkt oder ein Zeitraum mit Kategorie und Text.

Einträge anlegen:

* Seitenleiste **Tagebuch → Neu …**,
* Rechtsklick in den Verlauf → **Ereignis hier eintragen …**,
* markierter Bereich (Umschalt + Ziehen) → Rechtsklick → **Als Ereignis ins Tagebuch …**,
* **CSV importieren …** (Spalten ``start, end, category, text``; radonlab schreibt die Zeiten mit
  Abstand zu UTC wie ``2025-10-26 02:30+01:00``, damit die doppelte Stunde im Herbst eindeutig
  bleibt),
* eine Datei ohne Messwerte, aber mit Start und Ende laden (wie ``messwerte_urlaub.txt``): Sie
  wird als Zeitraum übernommen.

Im Verlauf erscheinen Zeitpunkte als violette gestrichelte Linie, Zeiträume als violette Fläche.

**Auswerten nach Tagebuch:** Im Reiter *Muster* gibt es die Gruppierungen *nach Tagebuch:
Zeiträume* (Werte innerhalb der Zeiträume je Kategorie gegen den Rest) und *nach Tagebuch: Tage*
(ganze Tage mit einem Ereignis der Kategorie, etwa „Tage mit Lüften“). Auf der Kommandozeile:

.. code-block:: bash

   radonlab profile buero.txt --events tagebuch.csv --group event_day

Notizen
-------

* **Seitenleiste Notizen:** Notizen zur ganzen Sitzung und ein Kommentar zur ausgewählten Reihe.
  Beides kommt in den Bericht.
* **Angeheftete Notiz:** Rechtsklick in den Verlauf → **Notiz hier anheften …** setzt einen Text an
  diese Stelle. Rechtsklick auf die Notiz bearbeitet oder löscht sie.

Export
------

``Plot exportieren`` (Strg+E)
   Die sichtbare Ansicht als PDF, PNG oder SVG. Der Verlauf enthält Tagebuch, Notizen und
   ausgesparte Zeiträume.
``Daten exportieren (CSV)``
   Die ausgewählte Reihe mit Ortszeit, UTC, Messdauer, Wert in der Anzeigeeinheit, den
   Markierungen „gesättigt“, „ausgeschlossen“ und „ungültig“ sowie der Lage des Zeitstempels. Die
   Datei lässt sich wieder öffnen. Beschreibung der Spalten: :func:`radonlab.io.export.series_frame`.

Bericht
-------

**Datei → Bericht erstellen …** schreibt einen Bericht als HTML (eine Datei mit eingebetteten
Bildern) oder PDF: Übersicht mit Notizen und Kommentaren, Kennzahlen, Verlauf mit Tagebuch,
Wochen- und Tagesverlauf mit Rotationstest, Monatsmittel, ein berechneter Abklingversuch und das
Tagebuch. Abschnitte ohne Daten entfallen. Einzelheiten: :mod:`radonlab.report`.

.. code-block:: bash

   radonlab report auswertung.rdeproj -o bericht.html --title "Büro Winter 2024/25"
   radonlab report buero.txt keller.txt -o bericht.pdf --events tagebuch.csv
