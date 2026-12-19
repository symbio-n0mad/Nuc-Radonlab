Zeitliche Muster
================

Fragen wie „Ist dienstags weniger Radon?“ oder „Wie sieht ein typischer Tag aus?“ beantwortet die
**Faltung**: Alle Werte werden nach ihrer Lage in einem Zyklus sortiert und je Abschnitt (Bin)
gemittelt. Die Rechnung steht in :mod:`radonlab.analysis.fold`.

Position und Gruppierung
------------------------

Zwei Einstellungen sind frei kombinierbar:

* ``--position`` bestimmt die x-Achse: ``hour_of_day``, ``hour_of_week``, ``day_of_week``,
  ``day_of_month``, ``week_of_year``, ``month_of_year`` oder ``custom`` (frei).
* ``--group`` bestimmt, welche Werte eine eigene Kurve bilden: ``all``, ``weekday``,
  ``workday``, ``month_of_year``, ``day``, ``week``, ``month``, ``year``, ``cycle`` oder
  ``cycle_day``.

Beispiele:

.. code-block:: bash

   radonlab profile buero.txt --position day_of_week
   radonlab profile buero.txt --position hour_of_day --group month
   radonlab profile buero.txt --position hour_of_day --group workday --polar --clock 12
   radonlab profile buero.txt --position day_of_month
   radonlab profile versuch.txt --position custom --period 10d --origin "2025-03-01 08:00"
   radonlab profile versuch.txt --position hour_of_day --group cycle_day --period 10d

Das letzte Beispiel zeigt für einen 10-Tage-Rhythmus je Zyklustag einen eigenen Tagesverlauf.
Mit ``--group event`` oder ``event_day`` und einem Tagebuch wird nach Ereignissen getrennt, siehe
:doc:`sitzungen`.
Bei mehr als acht Kurven entsteht automatisch ein Raster mit einem Feld je Kurve.

Welche Uhrzeit hat ein Stundenwert?
-----------------------------------

Ein Stundenwert beschreibt eine ganze Stunde. Zugeordnet wird er nach der **Mitte** dieser Stunde in
Ortszeit: Der Wert mit Stempel 01:03 umfasst 00:03 bis 01:03 und zählt zur Stunde 0 Uhr. Kalender-
Positionen folgen der Uhr samt Zeitumstellung. Freie Perioden zählen echte Stunden ab
``--origin``, denn ein Experiment richtet sich nicht nach der Uhr.

Was die Kurven zeigen
---------------------

Die Linie ist der Mittelwert je Bin (``--stat median`` für den Median). Die Fläche zeigt wahlweise:

``iqr``
   Die mittleren 50 % der Werte. Das beschreibt, wie stark es schwankt.
``std``
   Mittelwert ± eine Standardabweichung.
``ci``
   Den 95-%-Vertrauensbereich des Mittelwerts. Er wird aus den Mittelwerten je Zyklus berechnet,
   weil aufeinanderfolgende Stunden nicht unabhängig sind. Weil auch aufeinanderfolgende Tage
   bzw. Wochen zusammenhängen, zählt nur die effektive Zahl der Zyklen; im Büro wird der Bereich
   dadurch etwa doppelt so breit. Die Formel steht bei :mod:`radonlab.analysis.fold`.

Ist das Muster echt? Der Rotationstest
--------------------------------------

Jede Kurve bekommt einen p-Wert aus :func:`radonlab.analysis.fold.rotation_test`. Die Idee:
Jeder Zyklus (etwa jede Woche) wird einzeln zufällig gegen den Kalender verdreht. Ein echtes
Wochenmuster verschwimmt dabei, ein zufälliges ändert sich kaum. Der p-Wert ist der Anteil der
Verdrehungen, die ein mindestens so starkes Muster erzeugen.

* p unter 0,01: **deutlich**
* p unter 0,05: **wahrscheinlich**
* sonst: **nicht nachweisbar**

Ein naheliegender Fehler wäre, die ganze Zeitreihe zu verschieben. Damit wandert ein echtes
Tagesmuster einfach mit und behält seine Stärke; der Test fände nie etwas. Das ist beim Bau
von radonlab tatsächlich aufgefallen und der Grund für das Verdrehen je Zyklus.

Ergebnisse am Büro-Datensatz:

=========================  ============  ===========
Muster                     Spanne        p
=========================  ============  ===========
Wochenverlauf              33 Bq/m³      0,001
Tagesverlauf (gesamt)      14 Bq/m³      0,04
Tag im Monat               44 Bq/m³      0,82
=========================  ============  ===========

Der Tag im Monat hat zwar eine große Spanne, aber kein festes Muster: Die Spanne entsteht durch
Zufall. Ohne Test wäre das nicht zu erkennen.

.. _muster-zeitraeume:

Mittel je Zeitraum
------------------

``radonlab means --by day|week|month|year`` mittelt je Kalenderzeitraum. Die Abdeckung zeigt, wie
vollständig ein Zeitraum gemessen wurde. Unter 50 % wird der Balken blass. Einzelheiten:
:mod:`radonlab.analysis.periods`.

.. _muster-heatmap:

Heatmap
-------

``radonlab heatmap`` zeigt jede Stunde der Messung als Farbfeld: Zeilen sind Tage, Spalten
Uhrzeiten. Einzelne Ereignisse, Wochenenden und Lüftungsgewohnheiten fallen so sofort auf.

.. _muster-periodogramm:

Periodogramm
------------

``radonlab spectrum`` zeigt, welche Perioden in der Messung stecken und mit welcher Amplitude in
Bq/m³. Gemeldet werden nur Gipfel über der Rauschgrenze (95 %, rotes Rauschen); Lücken werden in
der Amplitude berücksichtigt, ihr Anteil steht in der Ausgabe. Rechnung und Gipfelregel:
:mod:`radonlab.analysis.spectrum`. Ein Wochenmuster erzeugt neben dem Gipfel bei 7 Tagen oft auch
Obertöne bei 3,5 und 2,3 Tagen; ein breites Wochenend-Hoch erreicht die Grenze oft nicht, dafür
ist der Rotationstest da.

Im Büro liegen die Gipfel bei 23,9 h, 28,0 h, 12,0 h und 6,0 h. Die Linie bei 28 h passt zu einem
Seitenband aus Tages- und Wochenmuster (1/23,9 h − 1/168 h ≈ 1/28 h). Auffällig ist,
dass die Tageslinie bei 23,91 h liegt und bei genau 24,00 h fast nichts ist (0,7 statt 8,7
Bq/m³). Das Tagesmuster wandert also gegen die Uhr der Zeitachse, um etwa 2,7 h je 4 Wochen.
radonlab gibt dann bei ``spectrum`` und beim Tagesverlauf einen Hinweis aus. Ein Tagesverlauf über
die ganze Messung verwischt das Muster (Spanne nur 14 Bq/m³, p = 0,04); je Monat
(``--group month``) ist es deutlich. Mögliche Ursachen sind ein Neustart oder eine Pause des Geräts
(die Uhrzeiten älterer Werte sind dann verschoben, siehe :doc:`geraete`) oder ein Rhythmus im
Raum, der nicht der Uhr folgt.

.. _muster-zerlegung:

Zerlegung
---------

``radonlab decompose --period 24h`` trennt Trend, periodischen Anteil und Rest. Die Anteile an der
Streuung zeigen, wie viel ein Tages- oder Wochengang überhaupt ausmacht. Im Büro sind es für den
Tagesgang 0,3 %, für den Wochengang 6 %. Der kleine Tagesanteil kommt auch daher, dass das
Tagesmuster im Büro gegen die Uhr wandert (siehe Periodogramm). Rechnung: :mod:`radonlab.analysis.decompose`.

CSV-Export
----------

``profile`` und ``means`` schreiben mit ``--csv DATEI`` alle Zahlen in eine Tabelle: Komma als
Trennzeichen, Punkt als Dezimalzeichen, Werte in der gewählten Einheit.
