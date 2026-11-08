Aufbau des Codes
================

Diese Seite ist der Einstieg für alle, die am Code arbeiten. Die Einzelheiten stehen in den
Docstrings, gesammelt unter :doc:`api`.

Ordner
------

.. code-block:: text

   src/radonlab/
     core/      Datenmodell (Series, Zeitanker, Flags), Einheiten, Größen, Fehler, Texte (de/en)
     io/        Dateien lesen und schreiben: FTLAB, Modul-Dumps, Tabellen, Sitzungen, DWD, CSV
     analysis/  Sättigung, Kennzahlen, Faltung (Muster), Zeiträume, Periodogramm, Zerlegung,
                Zusammenhänge
     physics/   Box-Modell: Abklingen, Leck, Anstieg, Raum, Lüftungen, Was-wäre-wenn,
                Kalibrierkurve, Atmen des Gefäßes
     plotting/  Plotbeschreibungen (spec, room_spec) und Ausgabe mit matplotlib (mpl)
     device/    Geräte: Schnittstelle (base), Bluetooth, Simulator, Dienste, Live-Logger
     cli/       Kommandozeile, ein Modul je Themenbereich
     gui/       Oberfläche (PySide6, pyqtgraph)
     report.py  Bericht als HTML oder PDF
     shortcut.py  Startmenü-Eintrag
   tests/       pytest; GUI-Tests mit pytest-qt
   docs/        diese Doku (Sphinx)
   hatch_build.py  legt die gebaute Doku ins Wheel

Die Schichten bauen aufeinander auf: ``core`` ← ``io``/``analysis``/``physics`` ←
``plotting`` ← ``cli``/``gui``. Nichts unterhalb von ``cli`` und ``gui`` importiert Qt oder
gibt etwas aus; alles dort lässt sich ohne Oberfläche testen und aus eigenen Skripten nutzen.

Der Weg der Daten
-----------------

Am Beispiel ``radonlab info``:

#. :func:`radonlab.io.loader.load_many` erkennt das Format und liefert je Datei eine
   :class:`~radonlab.core.series.Series`: Werte in Bq/m³ (bzw. der Grundeinheit der Größe),
   Messabstand, Flags und Metadaten. Ohne bekannte Uhrzeit hat sie nur relative Zeiten.
#. Die CLI setzt den Zeitanker (:doc:`zeitachse`) und ruft
   :func:`~radonlab.analysis.saturation.mark_saturation` auf.
#. :func:`~radonlab.analysis.stats.summarize` berechnet die Kennzahlen.
#. :func:`radonlab.cli.report.format_table` schreibt die Tabelle.

Bei einem Plot beschreibt eine Funktion aus :mod:`radonlab.plotting.spec` als Daten, was zu
sehen ist (Linien, Bänder, Achsen, Markierungen). :mod:`radonlab.plotting.mpl` zeichnet das
für Dateien, Bericht und die Auswertungs-Reiter der Oberfläche. Nur der Verlauf in der Oberfläche
nutzt pyqtgraph, weil er auch Millionen Werte flüssig zoomen muss.

Die Oberfläche
--------------

* :mod:`radonlab.gui.workspace` hält die geladenen Reihen samt Anzeige-Einstellungen und meldet
  Änderungen per Signal. Alle Ansichten hören darauf.
* :mod:`radonlab.gui.main_window` baut Fenster, Menüs und Andockfenster; jeder Reiter ist eine
  eigene Klasse (``analysis_tabs``, ``room_tabs``).
* Rechnungen laufen über :class:`radonlab.gui.worker.TaskRunner` im Hintergrund, damit das
  Fenster nicht stockt. Ein veralteter Auftrag wird übersprungen.
* Geräte sprechen ``asyncio``; :class:`radonlab.gui.devices.AsyncThread` führt die Aufrufe in
  einem eigenen Thread aus und meldet Ergebnisse per Qt-Signal zurück.
* Alle sichtbaren Texte stehen zweisprachig in :mod:`radonlab.gui.texts` (Oberfläche) und
  :mod:`radonlab.core.i18n` (Plots, Bericht, Kommandozeile).

Regeln für Änderungen
---------------------

* Rechnen gehört nach ``analysis`` oder ``physics``, nicht in CLI oder Oberfläche.
* Rohwerte nie verändern, sondern Flags setzen (gesättigt, ausgeschlossen, ungültig).
* Intern wird in UTC und in Bq/m³ gerechnet. Ortszeit und Anzeigeeinheit gibt es erst bei der
  Ausgabe.
* Neue Formeln kommen samt Herleitung in den Docstring und bekommen einen Test mit einem
  Ergebnis, das von Hand nachprüfbar ist.
* Ausgabedateien werden nicht überschrieben: Die CLI hängt eine Nummer an
  (:func:`radonlab.cli.patterns.unique_path`), die Oberfläche fragt im Speichern-Dialog.
* Neue Texte immer in beiden Sprachen anlegen.

Häufige Erweiterungen
---------------------

**Ein neuer CLI-Befehl:** Parser und Handler in das passende Modul unter ``cli/`` (Muster:
``add_commands`` und ``HANDLERS`` in :mod:`radonlab.cli.room`), in
:func:`radonlab.cli.main.main` eintragen, Test in ``tests/test_cli*.py``, Abschnitt in der Doku.

**Ein neuer Reiter:** Unterklasse von :class:`radonlab.gui.analysis_tabs.WindowTab` (mit
Fenster per Maus) oder eines einfacheren Reiters, in ``MainWindow.__init__`` anhängen. Die
Rechnung selbst steht in ``analysis`` oder ``physics`` und wird über den ``TaskRunner``
aufgerufen.

**Ein neues Dateiformat:** Leser in ``io/``, Erkennung in :func:`radonlab.io.loader.load`.
Für Tabellen reicht oft ein Importprofil (:doc:`sensoren`).

**Eine neue Messgröße** (etwa CO₂): Eintrag in :mod:`radonlab.core.quantities`. Danach kennen
Import, Plot und Kennzahlen sie.

**Ein neues Gerät:** Eine Klasse mit den Methoden aus :class:`radonlab.device.base.Backend`.
Logger, Oberfläche und CLI funktionieren dann ohne Änderung.

Prüfen vor dem Commit
---------------------

.. code-block:: bash

   .venv/bin/pytest
   .venv/bin/ruff check .
   .venv/bin/sphinx-build -W docs docs/_build/html

Die Tests brauchen etwa zwei Minuten. Einzelne Dateien gehen schneller, etwa
``.venv/bin/pytest tests/test_room.py``. Tests mit dem DWD-Server laufen nur mit
``RADONLAB_ONLINE=1``; GUI-Tests werden übersprungen, wenn PySide6 fehlt. Testdaten liegen in
``tests/data``, synthetische Messreihen mit bekannten Parametern erzeugt ``tests/synthetic.py``.

Eine neue Version
-----------------

#. Versionsnummer in ``pyproject.toml`` und ``src/radonlab/__init__.py`` erhöhen.
#. Doku bauen und Wheel erzeugen (:doc:`installation`, Abschnitt „Paket bauen“).
#. Das Wheel in einer frischen Umgebung installieren und kurz ausprobieren.
