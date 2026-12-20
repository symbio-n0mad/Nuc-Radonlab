Oberfläche
==========

Start
-----

.. code-block:: bash

   .venv/bin/pip install -e ".[gui]"
   .venv/bin/radonlab-gui
   .venv/bin/radonlab-gui messwerte_buero.txt keller.txt

Dateien lassen sich auch auf das Fenster ziehen. Dateien ohne Messwerte oder mit unbekanntem
Format werden in einer Meldung genannt; die übrigen werden trotzdem geladen.

Aufbau
------

**Links: Messreihen.** Das Häkchen schaltet eine Reihe ein oder aus. Die ausgewählte Reihe wird im
Verlauf etwas kräftiger gezeichnet und ist die Reihe für Heatmap, Zerlegung, gruppierte Muster und
das Ausschließen von Werten. Doppelklick öffnet den Zeitanker, das Kontextmenü (rechte Maustaste)
die Darstellung: Name, Farbe, Linienstärke, Linienart.

**Mitte: Ansichten.**

``Verlauf``
   Alle sichtbaren Reihen über Datum und Uhrzeit oder über die Messdauer ab Start. Die zweite
   Ansicht legt Messungen mit verschiedenem Beginn übereinander und zeigt auch Reihen ohne
   Uhrzeit.
``Muster``
   Tages-, Wochen- und Zyklusverläufe mit Rotationstest, siehe :doc:`muster`. Bei Gruppierung
   „gesamt“ werden alle sichtbaren Reihen verglichen, sonst gilt die ausgewählte.
``Zeiträume``
   Mittel je Tag, Woche, Monat oder Jahr mit Abdeckung, siehe :ref:`muster-zeitraeume`
   (Befehl ``radonlab means``).
``Heatmap``
   Jede Stunde als Farbfeld, Tage gegen Uhrzeit, siehe :ref:`muster-heatmap`
   (Befehl ``radonlab heatmap``).
``Periodogramm``
   Welche Perioden in der Messung stecken, siehe :ref:`muster-periodogramm`
   (Befehl ``radonlab spectrum``).
``Zerlegung``
   Trend, periodischer Anteil und Rest, siehe :ref:`muster-zerlegung`
   (Befehl ``radonlab decompose``).
``Halbwertszeit``
   Abklingversuch der ausgewählten Reihe mit Fit, Fenster per Maus und Dichtigkeit, siehe
   :doc:`physik`. Mit einer Luftdruck-Reihe zeigt der Text auch das „Atmen“ des Gefäßes.
   Ein fester Offset und die Raumluft stehen in der eingestellten Einheit; beim Wechsel der
   Einheit werden die Felder umgerechnet.
``Anstieg``
   Anstieg nach dem Lüften (Raum) oder mit Quelle im Gefäß: Luftwechsel bzw. Leckrate und
   Quellstärke, siehe :doc:`raum` und :doc:`physik`.
``Lüften``
   Lüftungen erkennen und ins Tagebuch übernehmen; Luftwechsel oder Quellstärke als Zeitreihe,
   auf Wunsch als neue Messreihe, siehe :doc:`raum`.
``Zusammenhang``
   Korrelation zweier Reihen mit Zeitversatz oder Matrix aller sichtbaren, siehe
   :doc:`sensoren`.
``Vergleich``
   Die Kennzahlen aller sichtbaren Reihen nebeneinander.

**Links daneben: Geräte.** Geräte suchen, Status und Historie lesen, einstellen und live
aufzeichnen, auch mit dem Simulator (siehe :doc:`geraete`).

**Rechts: Kennzahlen** der ausgewählten Reihe, außerdem als Reiter **Notizen** und **Tagebuch**
(siehe :doc:`sitzungen`). Die Kennzahlen werden im Hintergrund berechnet, das dauert pro Reihe
etwa eine Sekunde.

Der Verlauf mit der Maus
------------------------

* **Mausrad:** zoomen. **Linke Taste ziehen:** verschieben. **Rechte Taste ziehen:** Achsen
  einzeln strecken.
* Die y-Achse passt sich beim Verschieben an den sichtbaren Ausschnitt an.
* Unter der Zeitachse stehen das sichtbare Datum (oder der Datumsbereich) und das Format der
  Uhrzeit, etwa „So 20.12.2026 · Uhrzeit hh:mm“. Weit hineingezoomt zeigen die Ticks sonst nur
  Uhrzeiten ohne Datum.
* Das **Fadenkreuz** zeigt unten in der Statusleiste Wochentag, Datum, Uhrzeit und den Wert jeder
  Reihe an dieser Stelle.
* **Alles zeigen** (Strg+0) stellt den ganzen Verlauf wieder her.

Bereiche
--------

**Umschalt + Ziehen** im Verlauf markiert einen Bereich. Alternativ blendet **Bereich ▾ → Bereich
wählen** (Strg+R) einen ein. Seine Ränder lassen sich ziehen. Ein **Rechtsklick in den Bereich**
zeigt, was man damit tun kann; dieselben Punkte stehen im Knopf **Bereich ▾**. **Esc** blendet den
Bereich aus.

``Ausschließen``
   Die Werte der ausgewählten Reihe in diesem Bereich zählen nicht mehr für Kennzahlen und
   Muster. Maßgeblich sind die gezeichneten Punkte (Zeitstempel der Werte). Sie bleiben als graue gepunktete Linie sichtbar, die Rohdaten bleiben erhalten.
``Wieder einschließen``
   Hebt das Ausschließen im Bereich auf.
``Achse aussparen``
   Schneidet den Zeitraum aus der Zeitachse heraus, für alle Reihen, etwa einen Urlaub ohne
   Messung. Eine gepunktete Linie markiert die Schnittstelle. ``Aussparungen aufheben`` stellt die
   Achse wieder her. Auch der Export und der Bericht zeigen die Aussparungen.
``Auf Bereich zoomen``
   Zeigt genau den Bereich.
``Als Ereignis ins Tagebuch …``
   Trägt den Zeitraum ins Tagebuch ein.

Ein Rechtsklick außerhalb eines Bereichs bietet zusätzlich **Ereignis hier eintragen …** und
**Notiz hier anheften …**.

Gesättigte Abschnitte erscheinen als graue Fläche hinter der Kurve. Die Fläche deckt die
Messintervalle der gesättigten Werte ab, so ist auch ein einzelner gesättigter Wert zu sehen.

Die **Glättung** ist ein zentriertes gleitendes Mittel über die eingestellte Dauer. Bei einer
geraden Anzahl von Werten im Fenster zählen die beiden Randwerte halb, damit das Mittel genau auf
dem Zeitpunkt liegt. Werte in ausgesparten Zeiträumen gehen nicht ein, im Verlauf wie im Export.

Einstellungen
-------------

Im Menü **Werkzeuge**: Lüftungsrechner (Was wäre, wenn, dazu Quellstärke ohne Fit),
Gebäudemittel mehrerer Räume und Kalibrierkurve aus einer Leck-Reihe (siehe :doc:`raum` und
:doc:`physik`).

Im Menü **Ansicht**: Einheit (Bq/m³ oder pCi/L), Farbschema (wie System, hell, dunkel), Sprache
(Deutsch, Englisch), die Grenzwertlinien und die Nukliddatenbank (siehe
:ref:`physik-nukliddaten`). Die Einstellungen und die Fensteraufteilung bleiben
beim nächsten Start erhalten.

Dokumentation
-------------

**Hilfe → Dokumentation** (F1) öffnet diese Doku im Browser. Ein installiertes Paket bringt sie
fertig mit. Im Projektordner baut die Oberfläche sie beim ersten Aufruf; dafür muss Sphinx
installiert sein (``pip install -e ".[docs]"``).

Export
------

**Plot exportieren** (Strg+E) speichert die gerade sichtbare Ansicht als PDF, PNG oder SVG. Der
Export ist immer hell, damit er sich drucken lässt, und nutzt die eigenen Farben der Reihen, auch
bei gleichen Namen. Ohne sichtbare Reihe gibt es nichts zu exportieren; mehr als acht Reihen in
einem Plot meldet das Programm. Der Bericht übernimmt Ergebnisse aus Halbwertszeit, Anstieg und
Lüften nur, solange sie zur ausgewählten Reihe und zur eingestellten Einheit passen.
Sitzungen, Datenexport und Bericht: siehe :doc:`sitzungen`.

Für Entwickler
--------------

Die Oberfläche rechnet nicht selbst. Sie ruft dieselben Funktionen auf wie die Kommandozeile und
zeichnet Analysen mit derselben Plotbeschreibung (:mod:`radonlab.plotting.spec`). Nur der Verlauf
nutzt pyqtgraph, weil er auch Millionen Werte flüssig zoomen muss.

* :mod:`radonlab.gui.workspace`: alle geladenen Reihen; jede Ansicht hört auf seine Signale.
* :mod:`radonlab.gui.worker`: Rechnungen im Hintergrund, veraltete Ergebnisse verfallen.
* :mod:`radonlab.plotting.gaps` und :mod:`radonlab.gui.time_axis`: ausgesparte Zeiträume und die
  Zeitachse mit Zeitzone.
* :mod:`radonlab.gui.texts`: alle Texte der Oberfläche auf Deutsch und Englisch.

Die Tests der Oberfläche laufen ohne Bildschirm (``QT_QPA_PLATFORM=offscreen``).
