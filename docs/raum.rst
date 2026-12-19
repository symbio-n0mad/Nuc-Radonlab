Raum: Quellstärke, Luftwechsel und Lüften
=========================================

Diese Seite beschreibt die Auswertungen für einen Raum. Sie folgen dem Bericht des Bundesamts für
Strahlenschutz (BfS) „Untersuchung des Einflusses baulicher Energiesparmaßnahmen auf die
Radonkonzentration in Innenräumen“. Die Formelnummern beziehen sich auf diesen Bericht.

Das Modell
----------

Ein gut durchmischter Raum mit dem Volumen :math:`V` verliert Radon durch Zerfall und Luftwechsel
und bekommt es aus Boden und Baustoffen nachgeliefert (Formel 1):

.. math::

   \frac{dC}{dt} = Q + k\,C_a - (k + \lambda)\,C

=================  ==========================================================================
:math:`C`          Radonkonzentration im Raum in Bq/m³
:math:`Q = E/V`    Quellstärke, bezogen auf das Raumvolumen, in Bq/(m³·h)
:math:`k`          Luftwechsel in 1/h: so viele Raumvolumina werden je Stunde ausgetauscht
:math:`C_a`        Radonkonzentration außen; ohne Messung meist 5 bis 30 Bq/m³
:math:`\lambda`    Zerfallskonstante von Radon-222, 0,00755 1/h
=================  ==========================================================================

Bei konstanten Bedingungen stellt sich :math:`C_\infty = (Q + k C_a)/(k + \lambda)` ein. Lüften
erhöht :math:`k` kurzzeitig, danach steigt die Konzentration mit der Zeitkonstante
:math:`\tau = 1/(k + \lambda)` wieder an.

Anstieg nach dem Lüften
-----------------------

Das ist die belastbarste Messung für einen Raum: lüften, Fenster schließen, den Raum in Ruhe
lassen und den Anstieg aufzeichnen.

Oberfläche: Reiter **Anstieg**, Versuch „Raum nach dem Lüften“. Das Fenster vom Schließen bis zur
nächsten Störung mit der Maus aufziehen. Kommandozeile:

.. code-block:: bash

   radonlab buildup buero.txt --kind room --fit-start 1350 --fit-end 1380 --volume 40m3 --ambient 10

radonlab fittet :math:`C(t) = C_\infty + (C_0 - C_\infty)\,e^{-t/\tau}` (Formel 5) und liefert den
Luftwechsel :math:`k = 1/\tau - \lambda` und die Quellstärke (Formel 6)

.. math::

   Q = \frac{C_\infty}{\tau} - C_a\left(\frac{1}{\tau} - \lambda\right)

Ohne Angabe von :math:`C_a` ist :math:`Q` eine **Obergrenze**. Mit dem Volumen kommt die
gesamte Quelle :math:`E = Q V` in Bq/h dazu. Fit, Unsicherheiten und Prüfungen stehen bei
:mod:`radonlab.physics.buildup`.

Beispiel ``messwerte_buero.txt``, Anstieg nach einer Lüftung (1350 h bis 1380 h): τ = 10 h,
Luftwechsel 0,09 ± 0,07 1/h, Quellstärke 17 ± 12 Bq/(m³·h). Ein einzelner Anstieg in einem
genutzten Büro ist also sehr unsicher. Mehrere Anstiege, etwa an Wochenenden, oder ein Anstieg
über eine ganze Nacht geben bessere Werte.

Lüftungen erkennen
------------------

Reiter **Lüften**, Ansicht „Lüftungen erkennen“, oder:

.. code-block:: bash

   radonlab ventilation buero.txt --list

radonlab sucht schnelle, deutliche Abfälle (mindestens 25 % und deutlich über der Zählstatistik)
und gibt aus, wie oft gelüftet wurde, wie tief, wie schnell sich der Raum erholt und zu welcher
Uhrzeit meist gelüftet wird. **Ins Tagebuch übernehmen** trägt die erkannten Lüftungen als
Ereignisse ein. Danach lassen sie sich etwa im Tagesverlauf als Gruppe nutzen. Das Verfahren steht
bei :mod:`radonlab.physics.ventilation`.

Beispiel ``messwerte_buero.txt``: 137 Lüftungen in 248 Tagen (3,9 je Woche), meist gegen 17 Uhr,
typische Tiefe 66 Bq/m³ (35 %).

.. note::

   Stundenwerte mitteln über die ganze Stunde. Eine 10-minütige Stoßlüftung erscheint darum flach.
   Tiefe, Luftaustausch und Luftwechsel beim Lüften sind **Untergrenzen**. Genauer wird es mit
   der Live-Aufzeichnung in 10-Minuten-Schritten.

Luftwechsel als Zeitreihe (Formel 3)
------------------------------------

Bei bekannter Quellstärke lässt sich die Massenbilanz nach :math:`k` auflösen:

.. math::

   k(t) = \frac{dC/dt - Q + \lambda C}{C_a - C}

Reiter **Lüften**, Ansicht „Luftwechsel (Formel 3)“. Die Quellstärke wird zusammen mit der dort
angegebenen Außenkonzentration aus dem Reiter **Anstieg** übernommen, wenn dort zuletzt ein Raum
ausgewertet wurde; ebenso Quellstärke, Luftwechsel und Außenkonzentration im Lüftungsrechner.
Beim Wechsel der Ansicht wird das Wertfeld geleert, weil es je nach Ansicht eine Quellstärke oder
einen Luftwechsel enthält. Kommandozeile:

.. code-block:: bash

   radonlab airchange buero.txt --source 17 --ambient 10 --csv luftwechsel.csv

Weil die Formel die Änderung :math:`dC/dt` braucht, ist sie sehr rauschempfindlich. radonlab
glättet vorher mit einem Hann-Fenster (Standard 6 h, einstellbar). Andersherum ergibt ein
bekannter Luftwechsel die **Quellstärke als Zeitreihe** (Ansicht „Quellstärke als Zeitreihe“
bzw. ``--exchange``). Damit sieht man etwa, ob die Quelle bei Regen oder Frost zunimmt.

**Als Reihe anlegen** macht aus dem Ergebnis eine Messreihe. Sie lässt sich mit allen anderen
Werkzeugen auswerten, etwa im Tagesverlauf oder im Vergleich mit Wetterdaten. Details:
:mod:`radonlab.physics.room`.

Quellstärke ohne Fit (Formeln 10, 7 und 8)
------------------------------------------

**Werkzeuge → Lüftungsrechner …**, unterer Teil, oder ``radonlab source``:

* **Zwei Werte (Formel 10):** Steigt die Konzentration bei bekanntem Luftwechsel in :math:`t`
  Stunden von :math:`c_0` auf :math:`c_1`, ist

  .. math::

     Q = \frac{L c_1 e^{Lt} - L c_0 - k C_a (e^{Lt} - 1)}{e^{Lt} - 1}, \qquad L = k + \lambda

  .. code-block:: bash

     radonlab source --c0 50 --c1 120 --hours 3h --exchange 0.3

* **Volumenstrom (Formeln 7, 8):** Bläst ein Lüfter :math:`\dot V` m³/h durch den Raum, ist
  :math:`k = \dot V/V`, und im Gleichgewicht folgt :math:`Q = (k+\lambda)C - kC_a`.

  .. code-block:: bash

     radonlab source --flow 60 --volume 30m3 --conc 100

Was wäre, wenn …?
-----------------

**Werkzeuge → Lüftungsrechner …** oder ``radonlab whatif`` rechnet aus, wie stark Lüften das
Tagesmittel senkt. Eingaben sind Quellstärke und Grundluftwechsel (aus dem Anstieg), dazu, wie oft,
wie lange und wie kräftig gelüftet wird. Der Plot zeigt den Tagesverlauf und die Stundenmittel,
wie das Gerät sie messen würde. Mit einem Ziel für das Tagesmittel sagt der Rechner, wie oft am
Tag dafür gelüftet werden müsste.

.. code-block:: bash

   radonlab whatif --source 40 --exchange 0.3 --per-day 0,1,3,6 --target 100

Beispiel: Quellstärke 40 Bq/(m³·h) und Grundluftwechsel 0,3 1/h ergeben ohne Lüften 130 Bq/m³.
Dreimal täglich 10 Minuten Stoßlüften (10 1/h) senkt das Tagesmittel auf etwa 90 Bq/m³ (−31 %).
Die Rechnung ist exakt, die Annahmen dahinter stehen bei :mod:`radonlab.physics.whatif`.

Gebäudemittel (Formeln 12, 13)
------------------------------

Mit mehreren Geräten in verschiedenen Räumen ergibt **Werkzeuge → Gebäudemittel …** das
volumengewichtete Mittel als neue Reihe:

.. math::

   \bar C(t) = \frac{\sum_x C_x(t)\,V_x}{\sum_x V_x}, \qquad
   \bar Q = \frac{\sum_x Q_x V_x}{\sum_x V_x}

.. code-block:: bash

   radonlab building keller.txt wohnen.txt --volumes 40,60 --sources 80,20 -e "2025-03-01 12:00"

Die mittlere Quellstärke :math:`\bar Q` erscheint, wenn für jeden Raum eine Quellstärke angegeben
ist. Mit :math:`\bar C(t)` und :math:`\bar Q` liefert Formel 3 den Luftwechsel des ganzen Gebäudes
(Formel 14 im Bericht).

Grenzen
-------

* Das Modell kennt einen gut durchmischten Raum. Zwischen Räumen strömt in Wirklichkeit Luft, und
  ein Keller kann einen Wohnraum speisen.
* Quellstärke und Luftwechsel schwanken mit Wetter, Heizung und Nutzung. Ein Anstieg beschreibt
  nur die Bedingungen während des Anstiegs.
* Der Außenwert :math:`C_a` ist selten gemessen. Bei typischen 5 bis 30 Bq/m³ ist sein Einfluss
  auf :math:`Q` klein, solange :math:`k` klein ist.
