Zeitachse
=========

Das RadonEYE speichert keine Zeitstempel, sondern nur Werte im festen Abstand. Ein Zeitpunkt
entsteht erst, wenn Start oder Ende bekannt sind.

Reihenfolge der Quellen:

#. Angabe auf der Kommandozeile (``--start`` vor ``--end``)
#. Angabe in der Datei (Start vor Ende)
#. Keine Angabe: nur die relative Messdauer ist bekannt. Zeitabhängige Kennzahlen entfallen.

Lage des Zeitstempels
---------------------

Ein Stundenwert fasst eine ganze Stunde zusammen. radonlab legt seinen Zeitstempel an das *Ende*
dieser Stunde:

.. math::

   t_i = t_\mathrm{Start} + (i + 1)\,\Delta t, \quad i = 0, 1, \dots, n - 1

Damit fällt der letzte Wert genau auf das Messende. Mit ``--stamp start`` liegt er am Anfang des
Intervalls. Ob die Annahme für das Gerät zutrifft, wird am echten RadonEYE noch geprüft.

Zeitumstellung
--------------

Der Messabstand ist physikalisch immer gleich, die Uhr macht aber im Frühjahr einen Sprung.
Darum rechnet radonlab in UTC und zeigt Ortszeit an. Eine Messung über den 30.3.2025 hat
lückenlose Stundenwerte, in Ortszeit fehlt die Stunde von 2 bis 3 Uhr. Tagesprofile und
Nacht/Tag-Vergleich nutzen die Ortszeit, weil sich Menschen danach richten.

Die Zeitzone stellt ``--tz`` ein. Standard ist ``Europe/Berlin``.

Der Code dazu steht in :class:`radonlab.core.series.Series`.
