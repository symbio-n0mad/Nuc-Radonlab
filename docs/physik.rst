Physik: Gefäß, Halbwertszeit und Dichtigkeit
============================================

Der Abklingversuch
------------------

Radonhaltige Luft wird mit dem Messgerät in ein dicht verschlossenes Gefäß gegeben, ohne
Radonquelle. Wäre das Gefäß vollkommen dicht, fiele die Konzentration nur durch den radioaktiven
Zerfall, mit der Halbwertszeit von Radon-222 (3,8232 Tage oder 91,76 h laut DDEP, siehe
:ref:`physik-nukliddaten`). Jedes Leck lässt die
Konzentration schneller fallen. Aus der gemessenen, *scheinbaren* Halbwertszeit lässt sich darum
die Dichtigkeit des Gefäßes bestimmen.

Kommandozeile:

.. code-block:: bash

   radonlab decay HWZ-hermetisch-Fass.txt --volume 4.5 --wall 3 --ambient 100 -o fass.png

Oberfläche: Reihe auswählen, Reiter **Halbwertszeit**. Das Fitfenster wird automatisch bestimmt
oder mit der Maus im oberen Plot aufgezogen; **Automatisch** stellt es zurück.

Ergebnis für ``HWZ-hermetisch-Fass.txt`` (5-L-Fass):

* Scheinbare Halbwertszeit 78,9 h ± 0,3 h (statistisch) ± 0,6 h (Fensterwahl), also 86 % der
  Halbwertszeit von Radon. Die statistische Unsicherheit enthält schon den Faktor 1,24 für
  korrelierte Abweichungen (siehe unten).
* Leckrate 0,0012 1/h; das Leck verursacht 14 % des Verlusts.
* Mit 4,5 L Gasvolumen und 3 mm Wand entspricht das einem 0,8-mm-Loch, wenn nur Diffusion
  wirkte. Volumen und Wand sind hier Annahmen.

Modell und Fit
--------------

Modell, Wahl des Fitfensters, Gewichtung, Unsicherheiten und Prüfungen sind bei
:mod:`radonlab.physics.decay` beschrieben. Das Wichtigste in Kürze:

* Gesättigte Werte (3696 Bq/m³) gehen nie in den Fit ein, beim automatisch bestimmten Fenster
  auch nicht die ersten 6 h danach. Bei mehreren gesättigten Abschnitten gilt der längste
  Abschnitt ohne Sättigung.
* Das Fenster endet automatisch dort, wo vom Zerfall nur noch so viel übrig ist wie das Rauschen
  eines Einzelwerts. Was danach kommt, ist Hintergrund und bringt keine Information über die
  Halbwertszeit.
* Der Offset :math:`B` muss in aller Regel mitgefittet werden. Mit Offset null ergäbe der
  Fass-Datensatz 110 h statt 79 h.
* **Unsicherheiten:** Die statistische kommt aus der Kovarianzmatrix des Fits. Sind
  aufeinanderfolgende Abweichungen korreliert (beim Fass: 0,12 zur Nachbarstunde), wird sie mit
  :math:`f = \sqrt{1 + 2\sum_k \rho_k}` vergrößert; die Summe der Autokorrelationen
  :math:`\rho_k` bricht nach Geyer ab, sobald zwei aufeinanderfolgende Glieder zusammen nicht
  mehr positiv sind. Die Fensterunsicherheit vergleicht Fits mit später beginnendem Fenster. Ein
  kürzeres Fenster streut schon durch das Rauschen um :math:`\sqrt{\sigma_s^2 - \sigma^2}`;
  gezählt wird nur, was darüber hinausgeht. Ohne echte Abhängigkeit vom Fenster ist sie darum
  meist null. Simuliert mit dem Fass-Verlauf ohne jede Fensterabhängigkeit: Die Halbwertszeit
  streut um 0,25 h, die statistische Unsicherheit beträgt 0,27 h, die Fensterunsicherheit im
  Mittel 0,14 h (vorher 0,96 h). Am echten Fass bleiben 0,6 h; das Ergebnis hängt dort also
  wirklich etwas vom Fenster ab.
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

Plausibilität
-------------

Zu jedem Fit prüft radonlab, ob die Angaben zum Versuch zum Kurvenverlauf passen. Das Ergebnis
lautet „in Ordnung“, „Achtung“ oder „nicht prüfbar“:

* **Residuen:** Wechseln die Abweichungen zufällig das Vorzeichen?
* **Thoron:** Passt eine Pb-212-Komponente deutlich besser? Nicht prüfbar, wenn das Fenster zu
  spät beginnt (beim Fass: 181 h nach Messbeginn).
* **Zerfallsprodukte:** Weichen die ersten 3 h des Fensters systematisch ab? Dann schwingen die
  Folgeprodukte im Gerät noch ein. Nicht prüfbar (und unschädlich), wenn das Fenster lange nach
  der Sättigung beginnt.
* **Halbwertszeit über der von Radon-222:** nur mit Nachlieferung möglich.
* **Offset gegen Raumluft:** Mit „Radon außen“ wird geprüft, ob der Offset zum Leck passt. Ein
  deutlich größerer Offset spricht für Untergrund des Geräts oder Radon aus den Gefäßwänden, ein
  kleinerer für einen zu hoch angesetzten Raumluftwert. Beim Fass mit angenommenen 100 Bq/m³
  bleiben 12 Bq/m³ übrig.

Atmen: Luftdruck und Temperatur
-------------------------------

Ein Leck lässt nicht nur Radon hinausdiffundieren. Steigt der Luftdruck oder sinkt die
Temperatur, strömt Raumluft hinein; im umgekehrten Fall strömt Gefäßluft mit Radon hinaus. Wählt
man im Reiter **Halbwertszeit** eine Luftdruck-Reihe, etwa den DWD-Stationsdruck, und optional
die Temperatur im Raum am Gefäß, zeigt radonlab, wie groß dieser Verlust im Fitfenster war,
verglichen mit der Leckrate. Auf der Kommandozeile genügt es, die Reihen mitzuladen:

.. code-block:: bash

   radonlab decay HWZ-hermetisch-Fass.txt -e "2024-03-01 12:00" --dwd Freiburg --dwd-params pressure

Ist das Atmen klein gegen die Leckrate, ist das Leck vor allem Diffusion, und das gleichwertige
Loch passt. Liegt es in derselben Größenordnung, genügt schon ein feiner Spalt. Herleitung und
Hinweise: :mod:`radonlab.physics.pumping`.

Anstieg im Gefäß
----------------

Bleibt eine Quelle im Gefäß, steigt die Konzentration bis zu einem Endwert an. Reiter
**Anstieg**, Versuch „Gefäß mit Quelle“, oder:

.. code-block:: bash

   radonlab buildup gefaess.txt --volume 4.5 --ambient 100 --thoron unknown

Der Fit liefert die Rate :math:`\Lambda = \lambda_\text{Rn} + \lambda_L` (daraus die Leckrate)
und die Quelle :math:`E/V = \Lambda C_\infty - \lambda_L C_a`, mit dem Gasvolumen auch
:math:`E` in Bq/h. Die drei Thoron-Fälle gelten wie beim Zerfall. Spricht das Gerät auf Thoron
selbst an, ist dieser Anteil konstant und steckt in :math:`C_0` und :math:`C_\infty`; die
berechnete Radonquelle ist dann um :math:`\Lambda` mal diesen Anteil zu hoch. Bei einer Quelle mit Thoron
wächst Pb-212 mit gut 10 h Halbwertszeit heran; der Fit kann diesen Anteil mitbestimmen. Gesättigte Werte am
Ende werden mit Schutzabstand ausgelassen. Liegt der Endwert über 3696 Bq/m³, ist er nur
hochgerechnet; radonlab weist darauf hin. Die Raum-Variante steht unter :doc:`raum`.

Kalibrierkurve
--------------

Das gleichwertige Loch beruht auf dem Diffusionsgesetz. Ob es für ein Gefäß stimmt, zeigt eine
Versuchsreihe: nacheinander Löcher bekannter Größe bohren und jedes Mal einen Abklingversuch
machen. **Werkzeuge → Kalibrierkurve …** trägt die Leckraten gegen
:math:`A/L_\text{eff}` auf und legt eine gewichtete Gerade hindurch:

* Die **Steigung** ergibt mit dem Gasvolumen einen effektiven Diffusionskoeffizienten. Liegt er
  nahe 1,1·10⁻⁵ m²/s, beschreibt reine Diffusion das Leck. Liegt er deutlich darüber, kommt
  Konvektion (Atmen) dazu.
* Der **Achsenabschnitt** ist die Grunddichtigkeit des Gefäßes ohne Loch.
* Ein **unbekanntes Leck** (etwa ein anderer Deckel) lässt sich einordnen: Aus seiner Leckrate
  folgt :math:`A/L_\text{eff}` mit Unsicherheit und das gleichwertige Loch.

Kommandozeile mit einer Tabelle (Semikolon oder Komma als Trenner, Pfade relativ zur Tabelle):

.. code-block:: text

   label;file;diameter_mm;wall_mm
   ohne Loch;deckel_dicht.txt;0;3
   0,5 mm;deckel_05.txt;0.5;3
   1 mm;deckel_10.txt;1;3

.. code-block:: bash

   radonlab calibrate reihe.csv --volume 4.5 --predict neuer_deckel.txt --wall 3

Statt ``file`` gehen auch die Spalten ``lambda`` und ``sigma`` (Leckrate in 1/h), statt
Durchmesser und Wand die Spalte ``a_over_l_mm``. Formeln: :mod:`radonlab.physics.calibration`.

Grenzen
-------

* Das Modell nimmt eine konstante Leckrate an. Schwankt sie, etwa durch Luftdruck oder
  Temperatur, zeigt das der Residuentest.
* Ein reales Leck ist selten ein rundes Loch: undichte Dichtungen und Permeation durch
  Kunststoff wirken ähnlich. Das gleichwertige Loch ist eine Einordnung, keine Messung.
* Die Empfindlichkeit des RD200 auf Thoron-Folgeprodukte ist nicht bekannt. Ob ein Thoron-Rest
  prüfbar ist, hängt davon ab, wie früh das Fitfenster beginnt.

.. _physik-nukliddaten:

Nukliddaten
-----------

radonlab trägt keine Halbwertszeiten selbst ein. Die Werte für Radon-222 und Blei-212 kommen aus
der Nukliddatenbank **NucDB**, die als Paket ``nucdb`` mitinstalliert wird. Derzeit sind das
(Datenstand 2026.11.3):

=========  =====================  ======
Nuklid     Halbwertszeit          Quelle
=========  =====================  ======
Rn-222     3,8232(8) d = 91,76 h  DDEP
Pb-212     10,630(7) h            DDEP
=========  =====================  ======

Welche Datenbank geladen ist und welche Werte gelten, zeigt **Hilfe → Über radonlab** oder
**Ansicht → Nukliddatenbank …**, auf der Kommandozeile ``radonlab nucdb``. Gesucht wird in
dieser Reihenfolge:

#. ein selbst gewählter Ordner: in der Oberfläche über **Ansicht → Nukliddatenbank …**, auf der
   Kommandozeile mit ``--nucdb ORDNER`` (vor oder nach dem Befehl),
#. die gemeinsame Datenbank von NucOffice, falls dort eine liegt
   (Linux ``~/.local/share/nucoffice/data/nucdb/``, Windows
   ``%LOCALAPPDATA%\NucOffice\data\nucdb\``),
#. die mit ``nucdb`` mitgelieferte Datenbank.

Eigene Werte aus der gemeinsamen Ergänzungsdatenbank der NucOffice-Tools (etwa eine eigene
Halbwertszeit) gelten in radonlab mit und sind in der Anzeige als „eigener Eintrag“ markiert.
radonlab selbst schreibt dort nichts hinein.

Bis Ende November 2026 rechnete radonlab mit festen Werten: Rn-222 3,8235 d (nach Pourkiaei et
al.), Pb-212 10,64 h. Für das Fass (``HWZ-hermetisch-Fass.txt``) ändert der Wechsel nichts
Sichtbares: scheinbare Halbwertszeit 78,94 h, 86,0 % von Rn-222, Leckrate 0,00123 1/h, alles
in allen angezeigten Stellen gleich.

Nukliddaten: NucDB (CC BY 4.0), nach DDEP (LNHB), ENSDF (IAEA LiveChart), NUBASE2020 und
AME2020.

Quellen
-------

* Massenbilanz und Begriffe: M. Pourkiaei, F. Pourfayaz, J. Wang, *Bridging the scale gap for
  indoor radon transport and exposure modeling: a systematic review*, npj Clean Air 2 (2026) 43.
  Die stationäre Formel in Fig. 13 ist ohne Division durch das Volumen angegeben; radonlab nutzt
  die einheitenrichtige Form mit :math:`E/V`.
* Sättigungskurve, Quellstärke und Luftwechsel (Formeln 1 bis 14): Bundesamt für
  Strahlenschutz, *Untersuchung des Einflusses baulicher Energiesparmaßnahmen auf die
  Radonkonzentration in Innenräumen* (Ressortforschung).
