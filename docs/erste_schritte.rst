Erste Schritte
==============

Installiert ist radonlab nach :doc:`installation`. Die Beispiele gehen davon aus, dass die
Befehle ``radonlab`` und ``radonlab-gui`` gefunden werden (Umgebung aktiv oder Ordner in
``PATH``).

Oberfläche
----------

.. code-block:: bash

   radonlab-gui
   radonlab-gui messwerte_buero.txt

oder über den Eintrag im Startmenü. Messdateien lassen sich auf das Fenster ziehen. Links stehen
die Messreihen, in der Mitte die Reiter mit Verlauf und Auswertungen, rechts die Kennzahlen.
Eine Arbeitssitzung mit allen Einstellungen, Markierungen und Notizen speichert Datei →
Sitzung speichern. Alles Weitere: :doc:`oberflaeche`, Antworten auf typische Fragen:
:doc:`rezepte`.

Kommandozeile
-------------

Jeder Befehl hat eine Hilfe, etwa ``radonlab plot --help``. Ohne ``-o`` öffnen Plots ein Fenster.

Kennzahlen ausgeben
~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

   radonlab info messwerte_buero.txt
   radonlab info keller.txt buero.txt --unit pCi/L
   radonlab info messwerte_buero.txt --from 2025-06-01 --to 2025-06-30
   radonlab info messwerte_buero.txt --json

Mehrere Dateien erscheinen als Spalten nebeneinander. Das eignet sich zum Vergleichen. Eine
fehlerhafte Datei wird gemeldet, die übrigen werden trotzdem ausgewertet.

Plotten
~~~~~~~

.. code-block:: bash

   radonlab plot messwerte_buero.txt
   radonlab plot messwerte_buero.txt --smooth 24 -o buero.pdf
   radonlab plot keller.txt buero.txt --separate -o vergleich.png
   radonlab plot messung.txt --xaxis days

Ohne ``-o`` öffnet sich ein Fenster. Die Ausgabedatei wird nie überschrieben: Gibt es sie schon,
bekommt die neue eine Nummer. Das Format folgt aus der Dateiendung.

Zeitliche Muster
~~~~~~~~~~~~~~~~

.. code-block:: bash

   radonlab profile messwerte_buero.txt --position day_of_week
   radonlab profile messwerte_buero.txt --polar --clock 12 --group workday
   radonlab means messwerte_buero.txt --by month
   radonlab heatmap messwerte_buero.txt -o heatmap.png

Mehr dazu unter :doc:`muster`.

Halbwertszeit
~~~~~~~~~~~~~

.. code-block:: bash

   radonlab decay HWZ-hermetisch-Fass.txt --volume 4.5 --wall 3 --ambient 100

Mehr dazu unter :doc:`physik`.

Zeitachse angeben
~~~~~~~~~~~~~~~~~

.. code-block:: bash

   radonlab plot messung.txt --end "2025-07-28 12:03"
   radonlab plot messung.txt --start "2025-01-05 08:30"
   radonlab plot messung.txt --end now
   radonlab plot a.txt b.txt -b "2025-01-05 08:30" -b "2025-02-01 10:00"

Alle Optionen zeigt ``radonlab plot --help``.
