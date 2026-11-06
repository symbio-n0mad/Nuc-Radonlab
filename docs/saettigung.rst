Sättigung
=========

Bei sehr hoher Konzentration zeigt das Gerät einen konstanten Höchstwert. Solche Werte sind
Untergrenzen, die wahre Konzentration ist unbekannt.

Das RD200 begrenzt bei 3696 Bq/m³ (99,9 pCi/L). Diese Grenze gilt für RD200-Daten automatisch.
Zusätzlich erkennt radonlab ein rauschfreies Plateau am oberen Ende der Messreihe, auch bei
anderen Geräten. Die genauen Regeln stehen bei :mod:`radonlab.analysis.saturation`.

Folgen in der Auswertung:

* Rohwerte bleiben erhalten, die Werte bekommen nur eine Markierung.
* Mittelwert und Perzentile lassen sie aus. Der Mittelwert ist dann eine Untergrenze und wird
  mit ``≥`` angezeigt, ebenso das Maximum.
* Im Plot erscheint der Abschnitt als graue Fläche.
* Spätere Fits schließen ihn aus.

Einen abweichenden Sättigungswert gibt man an: ``--sat-level 9999``. Die Mindestlänge des
Plateaus stellt ``--sat-min-run`` ein.
