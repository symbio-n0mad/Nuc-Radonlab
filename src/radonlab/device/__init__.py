r"""Geräte: RadonEYE über Bluetooth oder als Simulator.

Aufbau
------

* :mod:`radonlab.device.base`: gemeinsame Schnittstelle (:class:`~radonlab.device.base.Backend`)
  und der Gerätestatus.
* :mod:`radonlab.device.bluetooth`: echte Geräte über das Modul ``radoneye`` (optional,
  ``pip install radonlab[device]``).
* :mod:`radonlab.device.simulator`: simulierte Geräte mit derselben Schnittstelle. Damit läuft
  alles ohne Bluetooth, auch die Tests.
* :mod:`radonlab.device.service`: Historie als Messreihe mit Zeitanker, Speichern im
  FTLAB-Format.
* :mod:`radonlab.device.reads`: frühere Auslesungen, Uhrzeiten nach einem Neustart.
* :mod:`radonlab.device.logger`: Dauer-Aufzeichnung der 10-Minuten-Werte.

Was das Gerät kann
------------------

Das Modul ``radoneye`` 3.0.0 bietet: Geräte suchen, Status lesen, Historie lesen, piepen, Alarm
und Anzeigeeinheit setzen. Daten löschen, Messung starten oder stoppen und die Uhr stellen geht
nicht; das Gerät hat keine Uhr. Die Historie enthält darum keine Zeitstempel. radonlab setzt
den Zeitanker aus dem Zeitpunkt des Auslesens und der Laufzeit des Geräts.
"""
