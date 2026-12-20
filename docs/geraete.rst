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
  Ein Mittel, das das Gerät noch nicht hat (Laufzeit unter 24 h bzw. 30 Tagen), steht als „–“.
  Ist ein gemerkter Stand da, erscheint er sofort mit seinem Alter. Ist er älter als eine
  Minute, liest radonlab nach und zeigt darunter nur, was sich geändert hat.
* **Historie laden:** alle Stundenwerte des Geräts als neue Reihe, mit Zeitanker (siehe unten).
  Eine Kopie im FTLAB-Format landet im Aufzeichnungsordner, damit die Rohdaten erhalten bleiben.
* **Piepen:** lässt das Gerät piepen, etwa um es unter mehreren zu finden.
* **Einstellungen:** Anzeigeeinheit und Alarm (Schwelle, Wiederholung 10 min, 1 h oder 6 h).
  radonlab liest zuerst die jetzigen Werte aus und zeigt nach dem Übertragen, was im Gerät steht.
  Ein gemerkter Stand genügt dafür nicht: Die Handy-App kann die Werte inzwischen geändert haben.
* **Aufzeichnung starten/beenden:** schreibt die 10-Minuten-Werte fortlaufend in eine CSV-Datei
  und zeigt sie als zwei Reihen im Verlauf, die mit jedem neuen Wert wachsen. Mehrere Geräte
  lassen sich gleichzeitig aufzeichnen.

Im Menü **Werkzeuge** stehen zwei Schalter, beide voreingestellt an:

* **Geräteverbindung offen halten:** Nach dem ersten Zugriff bleibt die Verbindung bestehen.
  Dann kommt der Status in etwa 2 s, und ein Befehl wirkt nach etwa 1 s; ohne offene Verbindung
  kommen 6 bis 16 s für das Verbinden dazu. **Solange radonlab verbunden ist, kommt die
  Handy-App nicht an das Gerät.** Ausschalten trennt sofort, ebenso das Beenden von radonlab.
  Endet radonlab ohne zu trennen (Absturz), hält BlueZ die Verbindung weiter, und das Gerät ist
  bei einer Suche nicht mehr zu sehen. radonlab übernimmt eine solche Verbindung beim nächsten
  Zugriff; ohne radonlab trennt ``bluetoothctl disconnect <Adresse>``.
* **Gerätestatus alle 10 min abfragen:** liest den Status aller gefundenen Geräte gleich nach
  der Suche und dann alle 10 Minuten, ohne Ausgabe. „Status“ zeigt ihn dann sofort. Schlägt eine
  Abfrage fehl, steht das einmal im Fenster, nicht alle 10 Minuten wieder.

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

Ohne Adresse gelten die Befehle für alle gefundenen Geräte. ``history -o`` nimmt einen Ordner,
wenn es ihn gibt, wenn die Angabe auf ``/`` endet oder keine Endung hat (``messungen/`` und
``messungen`` legen den Ordner an); sonst ist es eine Datei wie ``buero.txt``. Bei mehreren
Geräten muss es ein Ordner sein. ``--simulate`` (mit ``--devices N``
und ``--speed 600`` für Zeitraffer) nimmt den Simulator:

.. code-block:: bash

   radonlab device --simulate --speed 600 log -o live/ --poll 1 --duration 2h

Zeitanker der Historie
----------------------

Das Gerät speichert Stundenwerte ohne Uhrzeit. Bekannt sind nur der Zeitpunkt des Auslesens und
die Laufzeit des Geräts. Der letzte Stundenwert endet bei „Auslesezeit minus angefangene Stunde
der Laufzeit“. Das ist der Zeitanker (Art „Ende“).

**Nach einem Neustart** zählt die Laufzeit wieder ab null, die alten Stundenwerte bleiben aber im
Gerät, und neue kommen dahinter. Wie lange das Gerät aus war, weiß das Gerät nicht. radonlab sucht
darum im Aufzeichnungsordner nach einer früheren Auslesung desselben Geräts von vor dem Neustart,
deren Werte den Anfang der alten Werte bilden. Aus ihr stammen die Uhrzeiten der alten Werte;
Werte, die danach bis zum Ausschalten dazukamen, folgen im selben Stundentakt. Die Historie
erscheint dann als eine Reihe je Betriebsabschnitt („… bis 20.12. 00:51“, „… seit Neustart“),
denn zwischen den Abschnitten verschiebt sich der Takt um die Pause. Gab es mehrere Neustarts,
geht das über ältere Auslesungen genauso weiter. Fehlt eine passende Auslesung, liegen die
Uhrzeiten der älteren Werte um die Pause zu spät, und radonlab weist darauf hin. Wer sicher gehen
will, lädt die Historie, **bevor** das Gerät vom Strom kommt. Die gespeicherte Datei enthält
immer die ganze Historie wie gelesen; ``radonlab device history`` sucht die früheren Auslesungen im
Zielordner und nennt die Abschnitte. Details: :mod:`radonlab.device.reads`.

Wer eine Messung **zu einer beliebigen Uhrzeit beendet** und diese als Ende einträgt, liegt bis zu
einer Stunde daneben. Im Zeitanker-Dialog stellt „Messung beendet um“ das richtig (siehe
:doc:`zeitachse`).

**Nach dem Löschen der Daten** (Handy-App) läuft die Laufzeit weiter, und das Gerät speichert
weiter im Stundentakt seit dem Einschalten. Die Uhrzeiten stimmen; die Historie hat nur weniger
Werte, als die Laufzeit erwarten ließe. Wer eine neue Messung mit eigenem Takt beginnen will,
startet das Gerät neu (Strom ab und wieder an) und löscht danach die Daten.

Das Laden dauert 0,05 bis 0,1 s je Stundenwert: 5 Monate (rund 3650 Werte) brauchen 3 bis 6
Minuten, ein Jahr 7 bis 15 Minuten. Danach liest radonlab den Status noch einmal. Hat während des
Ladens eine neue Stunde Laufzeit begonnen, kann das Gerät einen Wert angehängt haben; dann steht
ein Hinweis bei der Reihe, und man lädt die Historie am besten erneut. Details:
:mod:`radonlab.device.service`.

Die Live-Aufzeichnung
---------------------

Das Gerät erneuert seinen Wert alle 10 Minuten. Der Logger fragt alle 2 Minuten kurz den Status
ab und schreibt jeden neuen 10-Minuten-Wert in eine Zeile; in den ersten 10 Minuten nach dem
Einschalten gibt es noch keinen. Auf der Kommandozeile trennt er nach jeder Abfrage, das lässt
Platz für weitere Geräte und die Handy-App. In der Oberfläche bleibt die Verbindung offen, solange
„Geräteverbindung offen halten“ an ist (Voreinstellung). Aus der Datei entstehen zwei Reihen:

``… live``
   Der Wert, den das Display zeigt: das gleitende Mittel der Impulse der letzten Stunde.
   Aufeinander folgende Werte teilen sich darum fünf Sechstel ihrer Impulse und sind nicht
   unabhängig.
``… Impulse``
   Die Konzentration aus den Impulsen des 10-Minuten-Intervalls (ein Impuls ≈ 6,4 Bq/m³, siehe
   unten). Diese Werte sind unabhängig voneinander und zeigen schnelle Änderungen wie eine
   Stoßlüftung, sind aber stark verrauscht (bei 150 Bq/m³ etwa ±21 %).

Geht eine Abfrage schief, etwa weil das Gerät außer Reichweite ist, versucht der Logger es
weiter; fehlende Intervalle bleiben Lücken. Eine unterbrochene Aufzeichnung setzt er in derselben
Datei fort. Startet das Gerät neu, steht ein Hinweis in der Datei; das Raster der 10-Minuten-Werte
liegt danach bis zu 5 Minuten versetzt, beim Einlesen bekommt jede Zeile trotzdem ihr eigenes
Intervall. Format und Ablauf:
:mod:`radonlab.device.logger`.

Der Simulator
-------------

Simulierte Geräte zählen Impulse nach der Poisson-Statistik des RD200 (Umrechnungsfaktor 0,58
Impulse/min je pCi/L, siehe unten), bilden daraus Stundenwerte und den aktuellen Wert und begrenzen bei 3696 Bq/m³. Der
wahre Verlauf hat einen Tagesgang, auf Wunsch mit Stoßlüften. Damit lassen sich alle
Auswertungen der Live-Daten vorführen, etwa die Lüftungserkennung. Details:
:mod:`radonlab.device.simulator`.

Werte, die für ein bestimmtes Gerät gelten
------------------------------------------

Einige Zahlen in radonlab sind am RD200 **SN0489** (Firmware V1.2.4, Bluetooth-Protokoll V1)
gemessen und nicht vom Hersteller angegeben. Für dieses Gerät sind sie gut belegt. Ein anderes
Gerät, auch ein anderes RD200, kann anders kalibriert sein oder eine andere Firmware haben.
**Kommt ein neues Gerät dazu, diese Werte prüfen** (wie, steht jeweils dabei).

.. list-table::
   :header-rows: 1
   :widths: 28 22 50

   * - Größe
     - Wert
     - Herkunft und Prüfung
   * - Umrechnungsfaktor der Impulse
       (:data:`~radonlab.analysis.stats.COUNTS_CPM_PER_PCI_L`)
     - 0,58 Impulse/min je pCi/L, also 6,4 Bq/m³ je Impuls in 10 min
     - Nacht 17./18.12.2026: Jeder Stundenwert geteilt durch das Mittel der sechs Impulszahlen
       dieser Stunde ergab 6,1 bis 6,7 Bq/m³. Prüfen: eine Nacht mit ``radonlab device log``
       aufzeichnen, danach die Historie laden und genauso vergleichen. Wirkt nur auf die Reihe
       „Impulse“ der Live-Aufzeichnung und auf den Simulator.
   * - Wirksame Empfindlichkeit
       (:data:`~radonlab.analysis.stats.DEFAULT_SENSITIVITY_CPM_PER_PCI_L`)
     - 0,35 Impulse/min je pCi/L
     - Aus dem Rauschen der Stundenwerte einer Fass-Messung (0,29 bis 0,42), die alte Historie
       ergab 0,40. Bestimmt die Messunsicherheit, die Fitgewichte und die Lüftungserkennung (siehe
       :doc:`kennzahlen`). Prüfen: Rauschen einer längeren Messung bei gleichbleibender
       Konzentration.
   * - Glättung des angezeigten Werts
     - gleitendes Mittel über 1 h, alle 10 min neu
     - In der ersten Stunde nach dem Einschalten: Mittel seit dem Start. Der Stundenwert der
       Historie ist der angezeigte Wert bei voller Stunde Laufzeit.
   * - Dauer des Historien-Downloads
     - 0,05 bis 0,1 s je Stundenwert
     - 3764 Werte in 3:46 min, manchmal doppelt so lange. Das Gerät sendet 1 bis 2 Nachrichten
       zu je 10 Werten pro Sekunde (:func:`radonlab.device.bluetooth.history_v1`). Die Handy-App
       ist schneller, vermutlich durch ein kürzeres Bluetooth-Verbindungsintervall; das lässt sich
       unter Linux nur mit Administratorrechten einstellen.
   * - Dauer von Verbindung und Befehlen
     - Verbinden 6 bis 16 s, jeder Befehl etwa 1 s, Status 2 s
     - Gemessen am 18.12.2026 (:mod:`radonlab.device.bluetooth`). Das Gerät bestätigt einen
       Befehl erst im nächsten Verbindungsereignis; mehrere Befehle ohne Bestätigung beantwortet
       es nur einmal. Der Status braucht nur Befehl 0x10, Firmware und Baureihe merkt sich
       radonlab (:func:`radonlab.device.bluetooth.status_v1`).
   * - Abgebrochener Download
     - alte Nachrichten kommen beim nächsten Mal zuerst
     - Die Nachrichten tragen keine Nummer. radonlab wartet bis zum Ende der Übertragung und
       verwirft überzählige Nachrichten am Anfang. Als Ende gelten 2,5 s Ruhe, wenn radonlab
       weiß, dass keine (oder wie viele) alte Nachrichten vorn stehen, sonst 10 s; so mischt eine
       kurze Pause mitten in der Übertragung keine alten Werte hinein. Das kostet beim ersten
       Download nach dem Start von radonlab bis zu 7,5 s. Andere Programme mit ``radoneye``
       bekommen nach einem Abbruch verschobene Werte; ein vollständiger Download räumt das Gerät
       auf.
   * - Neustart
     - Historie bleibt, Einstellungen bleiben
     - Neue Stundenwerte werden angehängt, die Laufzeit beginnt bei null (siehe Zeitanker).
       Einheit und Alarm überstanden einige Minuten ohne Strom.
   * - Umrechnung der Historie
     - Rohwert r in pCi/L × 100, ⌊0,37 · r⌋ Bq/m³
     - Wie die Handy-App, am Export vom 18.12.2026 geprüft (alle 3762 Werte gleich). Gilt für das
       Protokoll V1 (:func:`radonlab.device.bluetooth.parse_history_v1`). Aktueller Wert, Mittel
       und Spitze im Status werden genauso gerechnet
       (:func:`radonlab.device.bluetooth.bq_like_history`), damit Live-Aufzeichnung und Historie
       übereinstimmen; ``radoneye`` rundet dort und läge bei etwa jedem zweiten Wert 1 Bq/m³
       höher.
   * - Piepen
     - nur bei Befehlen
     - Mit radonlab piepen Verbinden und Status lesen nicht, ebenso das Laden der Historie und
       die Live-Aufzeichnung. Es piepen der Piep-Befehl und Einstellungen. Mit der Handy-App
       (Android, 20.12.2026): Verbinden piept, Historie abrufen nicht, Daten löschen piept. Am
       18.12. piepte die App beim Verbinden nicht; warum, ist offen.
   * - Daten löschen (Handy-App)
     - Historie leer, Laufzeit und Stundentakt bleiben
     - Am 19.12.2026 um 22:20 gelöscht: Werte um 22:50, 23:50 und 0:50 Uhr, also im Takt seit dem
       Einschalten, nicht seit dem Löschen. Der erste Wert ist das Mittel der vollen Stunde und
       enthält noch Impulse von vor dem Löschen. Die Historie hat danach weniger Werte, als die
       Laufzeit erwarten ließe; radonlab weist darauf hin, der Anker stimmt aber.
   * - Sättigung
     - 3696 Bq/m³
     - Höchster Wert in den eigenen Messungen (:mod:`radonlab.analysis.saturation`).

Warum zwei Empfindlichkeiten? Der Umrechnungsfaktor sagt, wie viele Bq/m³ ein Impuls bedeutet.
Die wirksame Empfindlichkeit sagt, wie stark die Werte tatsächlich streuen. Sie streuen mehr, als
die reine Zählung erklärt, etwa durch echte kurze Schwankungen und weil ein Radon-Atom über Po-218
und Po-214 mehrere Impulse auslösen kann. Mit dem Umrechnungsfaktor würde radonlab die
Unsicherheit unterschätzen.

Prüfliste am echten Gerät
-------------------------

Diese Punkte lassen sich nur am Gerät klären. Die Ergebnisse stehen in ``PLAN.md``, Abschnitt 8.
Geprüft am 17. und 18.12.2026 mit dem RD200 SN0489.

1. **Zeitanker:** erledigt. Das Ende stimmt für die Werte seit dem letzten Neustart; Anzahl und
   Zeitpunkt passen zu einem App-Export (der selbst keine Endzeit enthält).
2. **Dauer des Historien-Downloads:** erledigt, siehe oben. radonlab wartet bis zu 30 Minuten.
3. **Mehrere Geräte** gleichzeitig aufzeichnen: offen (nur ein Gerät vorhanden). Die Handy-App
   kommt ans Gerät, sobald radonlab getrennt hat.
4. **Aktueller Wert:** erledigt, gleitendes Mittel über eine Stunde (siehe oben).
5. **Impulse:** erledigt. ``counts_previous`` gehört zu dem Intervall, das beim Wechsel der
   Laufzeit auf ein Vielfaches von 10 Minuten endet.
6. **Einstellungen:** erledigt. Einheit und Alarm kommen an und überstehen einen Neustart.
7. **Version von bleak:** erledigt, ``bleak`` 2.0.0 mit BlueZ 5.82 (Debian 13).
