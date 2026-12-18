import os

# Die Oberflächentests laufen ohne Bildschirm.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import pytest

from radonlab.physics import nuclides

# Tests lesen nie die gemeinsame Ergänzungsdatenbank der NucOffice-Tools (und schreiben nie hinein).
nuclides.configure(None, overlay=False)

DATA = Path(__file__).parent / "data"



@pytest.fixture
def data_dir() -> Path:
    return DATA
