Zeitachse
=========

Das RadonEYE speichert keine Zeitstempel, sondern nur Werte im festen Abstand. Ein Zeitpunkt
entsteht erst, wenn Start oder Ende bekannt sind.

Reihenfolge der Quellen:

#. Angabe auf der Kommandozeile (``--end`` vor ``--start``)
#. Angabe in der Datei (Ende vor Start)
#. Keine Angabe: nur die relative Messdauer ist bekannt. Zeitabhängige Kennzahlen entfallen.

Lage des Zeitstempels
---------------------

Ein Stundenwert fasst eine ganze Stunde zusammen. radonlab legt seinen Zeitstempel an das *Ende*
dieser Stunde:

.. math::

   t_i = t_\mathrm{Start} + (i + 1)\,\Delta t, \quad i = 0, 1, \dots, n - 1

Damit fällt der letzte Wert genau auf das Messende. Mit ``--stamp start`` liegt er am Anfang des
Intervalls. Am RD200 bestätigt (Dezember 2026): Ein Stundenwert entsteht nach jeder vollen Stunde
Laufzeit, der erste also eine Stunde nach dem Start.

Sensorwerte und die DWD-Werte für Temperatur, Feuchte und Luftdruck sind Momentaufnahmen
(``stamp_at="point"``): Ihr Zeitstempel gilt für genau diesen Zeitpunkt, nicht für ein Intervall.
Für Tagesprofile und Vergleiche zählt sonst die Intervallmitte.

Von Hand notiert ist meist die Uhrzeit des Auslesens, nicht das Ende des letzten Stundenwerts; sie
liegt bis zu einer Stunde später. Stehen Start und Ende in der Datei, setzt radonlab das Ende darum
auf Start plus volle Stunden zurück und schreibt einen Hinweis dazu. Bei den Urlaubsdaten liegen
zwischen Start (29.7. 18:15) und Ende (4.8. 18:44) 144,5 h, also 144 volle Stunden, aber nur
143 Werte: Der letzte Wert endet um 18:15, und ein Wert fehlt, vermutlich am Anfang. Früher hieß es
hier, der erste Wert komme rund 1,5 h nach dem Start; das sind aber die 29 Minuten der
angefangenen Stunde beim Auslesen und ein fehlender Wert. Kennt man nur das Ende, ist es bis zu
einer Stunde zu spät; kennt man nur den Start, stimmt er, solange kein Wert fehlt.

Im Dialog **Zeitanker** (Doppelklick auf eine Reihe) gibt es dafür „Messung beendet um (letzter
Wert davor)“: Man trägt die Uhrzeit ein, zu der die Messung beendet wurde, und den
Einschaltzeitpunkt des Geräts. Der letzte Wert endet dann mit der letzten vollen Stunde seit dem
Einschalten. Das gilt auch nach dem Löschen der Daten, denn das Gerät behält seinen Stundentakt.
Den Einschaltzeitpunkt schlägt radonlab vor, wenn es das Gerät seit dem Einschalten einmal
ausgelesen hat (aus der Reihe selbst oder aus den gespeicherten Historien im Aufzeichnungsordner,
passend zur Seriennummer, also auch für einen App-Export). Ist er unbekannt, setzt radonlab die
Mitte der letzten Stunde an, auf ±30 min genau.

Zeitraum wählen
---------------

``--from`` und ``--to`` behalten die Werte, deren Intervallmitte im Zeitraum liegt. Bei Stempeln am
Intervallende käme sonst vorn ein Wert hinzu, der vor dem Beginn gemessen wurde. Ein reines Datum als
Ende meint den ganzen Tag: ``--to 2025-06-30`` schließt den 30. Juni ein.

Zeitumstellung
--------------

Der Messabstand ist physikalisch immer gleich, die Uhr macht aber im Frühjahr einen Sprung.
Darum rechnet radonlab in UTC und zeigt Ortszeit an. Eine Messung über den 30.3.2025 hat
lückenlose Stundenwerte, in Ortszeit fehlt die Stunde von 2 bis 3 Uhr. Tagesprofile und
Nacht/Tag-Vergleich nutzen die Ortszeit, weil sich Menschen danach richten.

Die Zeitzone stellt ``--tz`` ein. Standard ist ``Europe/Berlin``.

Der Code dazu steht in :class:`radonlab.core.series.Series`.
