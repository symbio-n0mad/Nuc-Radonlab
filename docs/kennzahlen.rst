Kennzahlen
==========

Alle Kennzahlen berechnet :func:`radonlab.analysis.stats.summarize`. In die Statistik gehen nur
gültige Werte ein, also endliche Werte ohne Markierung. Im Folgenden sind :math:`C_1 \dots C_n`
diese Werte und :math:`\Delta t` der Messabstand.

Lage und Streuung
-----------------

Mittelwert und empirische Standardabweichung:

.. math::

   \bar C = \frac{1}{n}\sum_{i=1}^{n} C_i, \qquad
   s = \sqrt{\frac{1}{n-1}\sum_{i=1}^{n} (C_i - \bar C)^2}

Median und Perzentile
   Der Median ist der mittlere Wert der sortierten Reihe, das Perzentil *p* der Wert, unter dem
   *p* % der Messungen liegen. Der Interquartilsabstand ist :math:`P_{75} - P_{25}`. Einzelne
   Ausreißer verschieben diese Werte kaum.

Geometrisches Mittel und GSD
   Radonwerte sind meist log-normalverteilt, das ist im Fach die übliche Beschreibung:

   .. math::

      \mathrm{GM} = \exp\Bigl(\frac{1}{n}\sum_i \ln C_i\Bigr), \qquad
      \mathrm{GSD} = \exp\bigl(s(\ln C)\bigr)

   Werte kleiner oder gleich null bleiben dabei außen vor.

Steilste Steigung
-----------------

Siehe :func:`radonlab.analysis.stats.steepest_slopes`. Der Vergleich zweier Mittelwerte statt
zweier Einzelwerte ist wichtig: In ``messwerte_buero.txt`` springt ein einzelner Wert von 123 auf
434 Bq/m³. Die Fensterbreite stellt ``--slope-window`` ein, Standard sind 3 h.

Exposition
----------

Die integrierte Exposition ist die Summe aus Konzentration mal Zeit:

.. math::

   X = \sum_i C_i\,\Delta t

Sie hat die Einheit Bq·h/m³. Lücken und gesättigte Werte fehlen darin. Bei Sättigung ist sie also
zu niedrig.

Zeitanteil über einer Schwelle
------------------------------

Anteil der gültigen Werte über der Schwelle. Standard sind 100 Bq/m³ (WHO-Empfehlung) und
300 Bq/m³ (deutscher Referenzwert). Die Referenzwerte gelten für Jahresmittel; der Zeitanteil ist
nur eine Orientierung.

Zählstatistik
-------------

Die Messunsicherheit eines Einzelwerts schätzt :func:`radonlab.analysis.stats.counting_sigma`.
Sie nimmt die **wirksame Empfindlichkeit** von 0,35 Impulsen/min je pCi/L, bestimmt aus dem
Rauschen der Messung ``HWZ-hermetisch-Fass.txt``. Dieselbe Zahl gewichtet die Fits und steckt in
der Lüftungserkennung.

Das ist **nicht** der Faktor, mit dem das Gerät Impulse in Bq/m³ umrechnet. Der liegt bei 0,58
Impulsen/min je pCi/L, ein Impuls in 10 Minuten entspricht also 6,4 Bq/m³. Die Messwerte streuen
aber stärker, als diese Zählung allein erklärt. Für die Unsicherheit zählt die tatsächliche
Streuung, darum die kleinere Zahl. Für Stundenwerte und Exporte rechnet radonlab nichts um, das
Gerät liefert sie fertig in Bq/m³.

Beide Zahlen sind an einem einzigen Gerät gemessen (RD200 SN0489). Bei einem anderen Gerät
sollten sie geprüft werden, siehe :doc:`geraete` („Werte, die für ein bestimmtes Gerät
gelten“).

Korrelationszeit
----------------

Siehe :func:`radonlab.analysis.stats.decorrelation_time_h`. Sie zeigt, dass Stundenwerte nicht
unabhängig sind. Ein aus 5944 Stundenwerten berechneter Standardfehler wäre darum viel zu klein.

Tagesgang und Wochengang
------------------------

Spanne zwischen höchstem und niedrigstem Mittel je Stunde bzw. je Wochentag, dazu der p-Wert des
Rotationstests (siehe :doc:`muster`). In der Übersicht läuft der Test mit 199 Durchläufen, der
kleinste mögliche p-Wert ist also 0,005. Der Tagesgang braucht mindestens 2 Tage, der Wochengang
2 Wochen.

Jahresmittel
------------

Referenzwerte beziehen sich auf Jahresmittel. Geschätzt wird es nur, wenn alle zwölf
Kalendermonate zu mindestens 50 % gemessen wurden; sonst steht dort, wie viele Monate fehlen.
Formel: :func:`radonlab.analysis.periods.annual_mean_estimate`.

Nacht/Tag und Wochenende/Werktag
--------------------------------

Quotient der Mittelwerte. Als Nacht gelten 22 bis 6 Uhr Ortszeit, als Wochenende Samstag und
Sonntag. Ein Wert über 1 heißt: In der Nacht bzw. am Wochenende ist mehr Radon in der Luft.
