Dateiformate
============

:func:`radonlab.io.loader.load` erkennt das Format am Inhalt, nicht an der Endung.

FTLAB-Textdatei
---------------

Das ist der Export der RadonEYE-App. Einzelheiten stehen bei :mod:`radonlab.io.ftlab`.

Kopfzeilen dürfen mit ``#`` oder ``;`` beginnen. Start und Ende dürfen von Hand in den Kopf
geschrieben werden, etwa
``Time step: 1hour; Meas-End: 28.7.2025, 12:03 Uhr`` oder als Kommentar ``;Start: 29.7 18:15 Uhr``.

Ein zweistelliges Jahr (``4.8.25``) gilt als 2025. Fehlt einer Angabe das Jahr, übernimmt sie das
der anderen; liegt der Start dann nach dem Ende, liegt ein Jahreswechsel dazwischen. Angaben, die sich
nicht lesen lassen, und ein unlesbarer Zeitabstand erscheinen als Hinweis. Stehen Start und Ende in
der Datei, rückt das Ende auf Start plus volle Stunden (siehe :doc:`zeitachse`).

Enthält eine Datei keine Messwerte, meldet radonlab das klar und nennt die gefundenen Zeitangaben.

Ausgabe des Moduls radoneye
---------------------------

Gelesen werden gespeicherte Ausgaben von ``await client.history()``, entweder direkt per
``print`` oder als ``json.dumps``. Sie enthalten keine Zeitstempel, siehe :doc:`zeitachse`.
Eine gespeicherte Statusausgabe ist keine Messreihe und wird abgelehnt. Die Werte rechnet radonlab
aus ``values_pci_l`` wie die Handy-App; ``values_bq_m3`` des Moduls liegt bei etwa der Hälfte der
Werte 1 Bq/m³ höher (Einzelheiten: :mod:`radonlab.io.module_dump`).

Eigene CSV-Exporte und Live-Aufzeichnungen
------------------------------------------

Mit ``Daten exportieren (CSV)`` geschriebene Dateien und Live-Aufzeichnungen des Loggers lassen sich
wieder öffnen, auf der Kommandozeile wie in der Oberfläche. Eine Live-Aufzeichnung ergibt zwei Reihen:
den Gerätewert und die Konzentration aus den Impulsen.

Einheiten
---------

Radon wird intern immer in Bq/m³ geführt, siehe :mod:`radonlab.core.units`.
