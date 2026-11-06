Dateiformate
============

:func:`radonlab.io.loader.load` erkennt das Format am Inhalt, nicht an der Endung.

FTLAB-Textdatei
---------------

Das ist der Export der RadonEYE-App. Einzelheiten stehen bei :mod:`radonlab.io.ftlab`.

Kopfzeilen dürfen mit ``#`` oder ``;`` beginnen. Start und Ende dürfen von Hand in den Kopf
geschrieben werden, etwa
``Time step: 1hour; Meas-End: 28.7.2025, 12:03 Uhr`` oder als Kommentar ``;Start: 29.7 18:15 Uhr``.

Enthält eine Datei keine Messwerte, meldet radonlab das klar und nennt die gefundenen Zeitangaben.

Ausgabe des Moduls radoneye
---------------------------

Gelesen werden gespeicherte Ausgaben von ``await client.history()``, entweder direkt per
``print`` oder als ``json.dumps``. Sie enthalten keine Zeitstempel, siehe :doc:`zeitachse`.
Eine gespeicherte Statusausgabe ist keine Messreihe und wird abgelehnt.

Einheiten
---------

Radon wird intern immer in Bq/m³ geführt, siehe :mod:`radonlab.core.units`.
