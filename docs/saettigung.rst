Sättigung
=========

Bei sehr hoher Konzentration zeigt das Gerät einen konstanten Höchstwert. Solche Werte sind
Untergrenzen, die wahre Konzentration ist unbekannt.

radonlab erkennt das an einem rauschfreien Plateau am oberen Ende der Messreihe. Die genauen Regeln
stehen bei :mod:`radonlab.analysis.saturation`.

Folgen in der Auswertung:

* Rohwerte bleiben erhalten, die Werte bekommen nur eine Markierung.
* Mittelwert und Perzentile lassen sie aus. Der Mittelwert ist dann eine Untergrenze und wird
  mit ``≥`` angezeigt, ebenso das Maximum.
* Im Plot erscheint der Abschnitt als graue Fläche.
* Spätere Fits schließen ihn aus.

Kennt man den Sättigungswert, gibt man ihn an: ``--sat-level 9999``. Die Mindestlänge des
Plateaus stellt ``--sat-min-run`` ein.
