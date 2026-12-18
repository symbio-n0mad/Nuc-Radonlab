import gc
import os

# Die Oberflächentests laufen ohne Bildschirm.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import pytest

from radonlab.physics import nuclides

# Tests lesen nie die gemeinsame Ergänzungsdatenbank der NucOffice-Tools (und schreiben nie hinein).
nuclides.configure(None, overlay=False)

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="session", autouse=True)
def _gc_in_main_thread():
    """Wie in der Oberfläche (radonlab.gui.app): keine automatische Speicherbereinigung.

    Sonst kann sie in einem Rechen-Thread Qt-Objekte früherer Fenster abräumen, und der Lauf
    hängt sich auf. Aufgeräumt wird nach jedem Test im Hauptthread (siehe unten).
    """
    gc.disable()
    yield
    gc.enable()


@pytest.fixture(autouse=True)
def _collect_after_test():
    yield
    gc.collect()


@pytest.fixture
def data_dir() -> Path:
    return DATA
