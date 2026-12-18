Installation
============

radonlab braucht Python 3.11 oder neuer. Es läuft unter Linux und Windows. macOS dürfte gehen,
ist aber nicht getestet.

Welche Teile?
-------------

Der Kern (Kommandozeile, Auswertung, Plots als Datei) braucht nur numpy, pandas, scipy,
matplotlib und die Nukliddatenbank ``nucdb``. Diese holt pip direkt aus ihrem Git-Repository
(Version 1.2.0); dafür muss ``git`` installiert sein (unter Windows „Git for Windows“). Ohne Git
lädt man das NucDB-Wheel vorher herunter und installiert es mit, etwa
``pip install nucdb-1.2.0-py3-none-any.whl "radonlab-….whl[all]"``. Alles Weitere sind Extras, die man in eckigen Klammern dazunimmt:

=================  ==========================================================================
Extra              Wofür
=================  ==========================================================================
``gui``            Die Oberfläche (PySide6, pyqtgraph)
``device``         Echte Geräte über Bluetooth (``radoneye`` 3.0.0, bringt ``bleak`` mit)
``all``            ``gui`` und ``device`` zusammen
``docs``           Doku bauen (Sphinx)
``dev``            Tests und Prüfung des Codes (pytest, ruff)
=================  ==========================================================================

Für die normale Nutzung ist ``all`` richtig. Der Simulator braucht kein Extra.

Linux
-----

Eine eigene Umgebung hält radonlab vom System-Python getrennt:

.. code-block:: bash

   python3 -m venv ~/radonlab-env
   ~/radonlab-env/bin/pip install "radonlab-0.1.0-py3-none-any.whl[all]"
   ~/radonlab-env/bin/radonlab shortcut

Der letzte Befehl legt einen Eintrag im Startmenü an. Die Befehle ``radonlab`` und
``radonlab-gui`` liegen in ``~/radonlab-env/bin``. Wer sie ohne Pfad aufrufen will, nimmt
diesen Ordner in ``PATH`` auf oder installiert mit ``pipx`` (das legt sie nach ``~/.local/bin``):

.. code-block:: bash

   pipx install "radonlab-0.1.0-py3-none-any.whl[all]"

Fehlt ``venv``, hilft unter Debian/Ubuntu ``sudo apt install python3-venv``.

**Startet die Oberfläche nicht** und meldet etwas mit „xcb“, fehlt eine Systembibliothek von Qt.
Unter Debian/Ubuntu: ``sudo apt install libxcb-cursor0``. Unter Fedora: ``sudo dnf install
xcb-util-cursor``.

**Bluetooth** läuft über BlueZ, das bei jeder Desktop-Installation dabei ist. Der Benutzer
braucht keine besonderen Rechte. Mehr unter :doc:`geraete`.

Windows
-------

#. Python von https://www.python.org installieren. Im Installer **„Add python.exe to PATH“**
   ankreuzen.
#. Eingabeaufforderung (``cmd``) öffnen und dort:

   .. code-block:: bat

      py -m venv %USERPROFILE%\radonlab-env
      %USERPROFILE%\radonlab-env\Scripts\pip install "radonlab-0.1.0-py3-none-any.whl[all]"
      %USERPROFILE%\radonlab-env\Scripts\radonlab shortcut

Danach steht radonlab im Startmenü. Die Befehle liegen in ``%USERPROFILE%\radonlab-env\Scripts``.

Hinweise für Windows:

* Bluetooth braucht Windows 10 (Version 1709) oder neuer und einen eingebauten oder per USB
  angeschlossenen Adapter. Mit einem Gerät ist das noch nicht getestet, siehe :doc:`geraete`.
* In der Eingabeaufforderung kann die Ausgabe Zeichen wie ``→`` als ``?`` zeigen. Das ist nur
  die Darstellung; die geschriebenen Dateien sind korrekt (UTF-8).
* Einstellungen liegen in der Registry unter ``HKEY_CURRENT_USER\Software\radonlab``, die
  automatische Sicherung und Importprofile unter ``%APPDATA%\radonlab``, der Zwischenspeicher
  der Wetterdaten unter ``%LOCALAPPDATA%\radonlab``. Live-Aufzeichnungen landen wie unter Linux
  im Benutzerordner unter ``radonlab\live``.

Aus dem Quellcode
-----------------

Wer am Code arbeitet, installiert „editierbar“: Änderungen wirken dann sofort.

.. code-block:: bash

   git clone <adresse> radonEYE
   cd radonEYE
   python3 -m venv .venv
   .venv/bin/pip install -e ".[all,dev,docs]"

Unter Windows heißt der Pfad ``.venv\Scripts\pip``. Die Oberfläche baut die Doku bei Bedarf
selbst (Hilfe → Dokumentation).

Paket bauen
-----------

Das Wheel (``.whl``) ist das fertige Paket für beide Systeme. Es enthält die gebaute Doku, damit
die Hilfe auch ohne Projektordner funktioniert:

.. code-block:: bash

   .venv/bin/sphinx-build -W docs docs/_build/html
   .venv/bin/pip wheel --no-deps -w dist .

Das Ergebnis liegt in ``dist/``. Wie die Doku ins Paket kommt, steht in ``hatch_build.py``.
Ohne gebaute Doku entsteht das Wheel trotzdem, nur ohne Hilfe.

Aktualisieren und entfernen
---------------------------

Ein neueres Wheel installiert man mit demselben Befehl wie oben, ergänzt um ``--upgrade``.
Zum Entfernen erst den Startmenü-Eintrag löschen, dann die Umgebung:

.. code-block:: bash

   ~/radonlab-env/bin/radonlab shortcut --remove

Danach den Ordner ``~/radonlab-env`` löschen. Messdaten, Sitzungen und Aufzeichnungen liegen
woanders und bleiben erhalten.
