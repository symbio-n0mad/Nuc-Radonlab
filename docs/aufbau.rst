Aufbau des Codes
================

.. code-block:: text

   src/radonlab/
     core/      Datenmodell, Einheiten, Fehler, Texte
     io/        Dateien lesen
     analysis/  Sättigung, Kennzahlen, Faltung, Zeiträume, Periodogramm, Zerlegung
     plotting/  Plotbeschreibung und Ausgabe
     cli/       Kommandozeile
     gui/       Oberfläche (PySide6, pyqtgraph)

Der Weg der Daten bei ``radonlab info``:

#. :func:`radonlab.io.loader.load` liest die Datei und liefert eine
   :class:`~radonlab.core.series.Series`.
#. Die CLI setzt den Zeitanker und ruft
   :func:`~radonlab.analysis.saturation.mark_saturation` auf.
#. :func:`~radonlab.analysis.stats.summarize` berechnet die Kennzahlen.
#. :func:`radonlab.cli.report.format_table` schreibt die Tabelle.

Regeln für Änderungen
---------------------

* Rechnen gehört nach ``analysis``, nicht in CLI oder Oberfläche.
* Plots entstehen in zwei Schritten: Eine Funktion in :mod:`radonlab.plotting.spec` beschreibt,
  was zu sehen ist; :mod:`radonlab.plotting.mpl` zeichnet es. Die spätere Oberfläche nutzt
  dieselben Beschreibungen.
* Rohwerte nie verändern, sondern Flags setzen.
* Neue Formeln kommen samt Herleitung in den Docstring und bekommen einen Test mit einem
  Ergebnis, das von Hand nachprüfbar ist.
