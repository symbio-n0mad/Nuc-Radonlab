Geräte und Live-Aufzeichnung
============================

radonlab spricht RadonEYE-Geräte (RD200) über Bluetooth an: Geräte suchen, Status und Historie
lesen, Anzeigeeinheit und Alarm einstellen, piepen lassen und die 10-Minuten-Werte dauerhaft
aufzeichnen. Ein **Simulator** verhält sich genauso, damit sich alles ohne Gerät ausprobieren
und testen lässt.

Einrichten
----------

Für echte Geräte braucht radonlab das Modul ``radoneye`` (es bringt ``bleak`` für Bluetooth mit):

.. code-block:: bash

   pip install "radonlab[device]"

* **Linux:** Bluetooth über BlueZ. Der Benutzer braucht Zugriff auf Bluetooth (meist schon
  gegeben). Mit mehreren Adaptern lässt sich einer wählen, etwa ``--adapter hci1``.
* **Windows:** läuft über die Bluetooth-Schnittstelle von Windows, ohne weitere Einrichtung.
* Die **Handy-App** darf nicht gleichzeitig verbunden sein, sonst kommt radonlab nicht ans
  Gerät.

Ohne ``radoneye`` funktioniert alles andere weiter; nur echte Geräte sind dann nicht erreichbar,
und radonlab sagt, was zu installieren ist.

Oberfläche
----------

Andockfenster **Geräte** (links, neben „Messreihen“; Menü **Ansicht** blendet es ein und aus):

* **Simulator statt Bluetooth:** drei simulierte Geräte im Zeitraffer (ein 10-Minuten-Wert alle
  10 Sekunden).
* **Geräte suchen**, dann ein Gerät wählen.
* **Status:** aktueller Wert, Impulse, Mittelwerte, Laufzeit, geschätzter Start, Einstellungen.
* **Historie laden:** alle Stundenwerte des Geräts als neue Reihe, mit Zeitanker (siehe unten).
  Eine Kopie im FTLAB-Format landet im Aufzeichnungsordner, damit die Rohdaten erhalten bleiben.
* **Einstellungen:** Anzeigeeinheit und Alarm (Schwelle, Wiederholung 10 min, 1 h oder 6 h).
* **Aufzeichnung starten/beenden:** schreibt die 10-Minuten-Werte fortlaufend in eine CSV-Datei
  und zeigt sie als zwei Reihen im Verlauf, die mit jedem neuen Wert wachsen. Mehrere Geräte
  lassen sich gleichzeitig aufzeichnen.

Der Aufzeichnungsordner ist ``~/radonlab/live``. Gespeicherte Aufzeichnungen und Historien
öffnet radonlab wie jede andere Messdatei.

Kommandozeile
-------------

.. code-block:: bash

   radonlab device scan
   radonlab device status
   radonlab device history -o messungen/
   radonlab device unit pci/l F4:4D:33:33:75:B9
   radonlab device alarm --level 300 --interval 60
   radonlab device alarm --off
   radonlab device beep
   radonlab device log -o live/ --duration 7d

Ohne Adresse gelten die Befehle für alle gefundenen Geräte. ``--simulate`` (mit ``--devices N``
und ``--speed 600`` für Zeitraffer) nimmt den Simulator:

.. code-block:: bash

   radonlab device --simulate --speed 600 log -o live/ --poll 1 --duration 2h

Zeitanker der Historie
----------------------

Das Gerät speichert Stundenwerte ohne Uhrzeit. Bekannt sind nur der Zeitpunkt des Auslesens und
die Laufzeit des Geräts. Der letzte Stundenwert endet bei „Auslesezeit minus angefangene Stunde
der Laufzeit“. Das ist der Zeitanker (Art „Ende“). Passt die Anzahl der Werte nicht zur
Laufzeit, bekommt die Reihe einen Hinweis. Details: :mod:`radonlab.device.service`.

Die Live-Aufzeichnung
---------------------

Das Gerät erneuert seinen Wert alle 10 Minuten. Der Logger fragt alle 2 Minuten kurz den Status
ab und schreibt jeden neuen 10-Minuten-Wert in eine Zeile. Die kurze Verbindung lässt Platz für
weitere Geräte. Aus der Datei entstehen zwei Reihen:

``… live``
   Der Wert, den das Display zeigt. Er ist geglättet; wie genau, ist nicht bekannt (siehe
   Prüfliste).
``… Impulse``
   Die Konzentration aus den Impulsen des 10-Minuten-Intervalls. Diese Werte sind unabhängig
   voneinander und zeigen schnelle Änderungen wie eine Stoßlüftung, sind aber stark verrauscht
   (bei 150 Bq/m³ etwa ±27 %).

Geht eine Abfrage schief, etwa weil das Gerät außer Reichweite ist, versucht der Logger es
weiter; fehlende Intervalle bleiben Lücken. Eine unterbrochene Aufzeichnung setzt er in derselben
Datei fort. Startet das Gerät neu, steht ein Hinweis in der Datei. Format und Ablauf:
:mod:`radonlab.device.logger`.

Der Simulator
-------------

Simulierte Geräte zählen Impulse nach der Poisson-Statistik des RD200 (0,35 Impulse/min je
pCi/L), bilden daraus Stundenwerte und den aktuellen Wert und begrenzen bei 3696 Bq/m³. Der
wahre Verlauf hat einen Tagesgang, auf Wunsch mit Stoßlüften. Damit lassen sich alle
Auswertungen der Live-Daten vorführen, etwa die Lüftungserkennung. Details:
:mod:`radonlab.device.simulator`.

Prüfliste am echten Gerät
-------------------------

Diese Punkte lassen sich nur am Gerät klären. Die Ergebnisse gehören in ``PLAN.md``.

1. **Zeitanker:** Historie laden und mit einem offiziellen Export vergleichen. Liegt das Ende
   richtig? Passt die Anzahl der Werte zur Laufzeit?
2. **Dauer des Historien-Downloads** bei Tausenden Werten. radonlab wartet bis zu 5 Minuten.
3. **Mehrere Geräte** gleichzeitig aufzeichnen; und was passiert, wenn die Handy-App dazwischen
   verbunden ist.
4. **Aktueller Wert:** Wie glättet das Gerät? Dazu eine Live-Aufzeichnung über einige Stunden
   mit den Stundenwerten der Historie vergleichen.
5. **Impulse:** Gehören ``counts_previous`` zu genau dem Intervall, das mit dem Wechsel der
   Laufzeit auf ein Vielfaches von 10 Minuten endet?
6. **Einstellungen:** Kommen Einheit und Alarm am Gerät an und bleiben sie nach einem Neustart?
7. **Version von bleak:** ``radoneye`` 3.0.0 verlangt ``bleak~=2.0.0``. Welche Version lief bei
   dir bisher? Dann schreiben wir genau die fest.
