Physik: Halbwertszeit und Dichtigkeit
=====================================

Der Abklingversuch
------------------

Radonhaltige Luft wird mit dem Messgerät in ein dicht verschlossenes Gefäß gegeben, ohne
Radonquelle. Wäre das Gefäß vollkommen dicht, fiele die Konzentration nur durch den radioaktiven
Zerfall, mit der Halbwertszeit von Radon-222 von 3,8235 Tagen (91,76 h). Jedes Leck lässt die
Konzentration schneller fallen. Aus der gemessenen, *scheinbaren* Halbwertszeit lässt sich darum
die Dichtigkeit des Gefäßes bestimmen.

Kommandozeile:

.. code-block:: bash

   radonlab decay HWZ-hermetisch-Fass.txt --volume 4.5 --wall 3 --ambient 100 -o fass.png

Oberfläche: Reihe auswählen, Reiter **Halbwertszeit**. Das Fitfenster wird automatisch bestimmt
oder mit der Maus im oberen Plot aufgezogen; **Automatisch** stellt es zurück.

Ergebnis für ``HWZ-hermetisch-Fass.txt`` (5-L-Fass):

* Scheinbare Halbwertszeit 78,9 h ± 0,3 h (statistisch) ± 0,8 h (Fensterwahl), also 86 % der
  Halbwertszeit von Radon.
* Leckrate 0,0012 1/h; das Leck verursacht 14 % des Verlusts.
* Mit 4,5 L Gasvolumen und 3 mm Wand entspricht das einem 0,8-mm-Loch, wenn nur Diffusion
  wirkte. Volumen und Wand sind hier Annahmen.

Modell und Fit
--------------

Modell, Wahl des Fitfensters, Gewichtung, Unsicherheiten und Prüfungen sind bei
:mod:`radonlab.physics.decay` beschrieben. Das Wichtigste in Kürze:

* Gesättigte Werte (3696 Bq/m³) und die ersten 6 h danach gehen nie in den Fit ein.
* Das Fenster endet automatisch dort, wo vom Zerfall nur noch so viel übrig ist wie das Rauschen
  eines Einzelwerts. Was danach kommt, ist Hintergrund und bringt keine Information über die
  Halbwertszeit.
* Der Offset :math:`B` muss in aller Regel mitgefittet werden. Mit Offset null ergäbe der
  Fass-Datensatz 110 h statt 79 h.
* Die logarithmische Darstellung zeigt einen reinen Zerfall als Gerade. Darunter stehen die
  Abweichungen in Vielfachen der Zählstatistik; sie sollten zufällig um null streuen.

Dichtigkeit
-----------

Die Herleitung aus der Massenbilanz, die Leckrate, der Leckfluss, die Kennzahl
:math:`A/L_\text{eff}` nach dem Fickschen Gesetz und das gleichwertige Loch stehen bei
:mod:`radonlab.physics.leak`.

Was die Angaben bedeuten:

``Gasvolumen``
   Luftvolumen im Gefäß, also Gefäßvolumen minus Volumen des Messgeräts und anderer Einbauten.
``Wanddicke``
   Für das gleichwertige Loch. Ohne Angabe gibt es nur :math:`A/L_\text{eff}`.
``Radon außen``
   Konzentration in der Raumluft um das Gefäß. Damit wird der Offset aufgeteilt in den Anteil,
   der durch das Leck hereinkommt, und den Rest (Gerät, Wände).

Grenzen
-------

* Das Modell nimmt eine konstante Leckrate an. Schwankt sie, etwa durch Luftdruck oder
  Temperatur, zeigt das der Residuentest.
* Ein reales Leck ist selten ein rundes Loch: undichte Dichtungen und Permeation durch
  Kunststoff wirken ähnlich. Das gleichwertige Loch ist eine Einordnung, keine Messung.
* Die Empfindlichkeit des RD200 auf Thoron-Folgeprodukte ist nicht bekannt. Ob ein Thoron-Rest
  prüfbar ist, hängt davon ab, wie früh das Fitfenster beginnt.

Quellen
-------

* Massenbilanz und Begriffe: M. Pourkiaei, F. Pourfayaz, J. Wang, *Bridging the scale gap for
  indoor radon transport and exposure modeling: a systematic review*, npj Clean Air 2 (2026) 43.
  Die stationäre Formel in Fig. 13 ist ohne Division durch das Volumen angegeben; radonlab nutzt
  die einheitenrichtige Form mit :math:`E/V`.
* Sättigungskurve, Quellstärke und Luftwechsel (Formeln 1 bis 14): Bundesamt für
  Strahlenschutz, *Untersuchung des Einflusses baulicher Energiesparmaßnahmen auf die
  Radonkonzentration in Innenräumen* (Ressortforschung).
