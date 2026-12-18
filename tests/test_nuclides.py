"""Nukliddaten aus NucDB: Werte, Fehler, Quellennennung, keine fest eingetragenen Zahlen."""

import ast
import math
from pathlib import Path

import pytest

from radonlab.cli.main import main
from radonlab.core.errors import RadonlabError
from radonlab.physics import constants, nuclides

SRC = Path(__file__).parent.parent / "src" / "radonlab"

#: Halbwertszeiten (und daraus abgeleitete Zahlen), die früher fest im Code standen oder die
#: NucDB heute liefert. Keine davon darf als Zahl im Quelltext stehen.
FORBIDDEN = (3.8235, 3.8232, 91.76, 91.764, 91.757, 91.8, 10.64, 10.63, 0.00755, 0.0652)


@pytest.fixture
def restore():
    yield
    nuclides.configure(None)


def test_values_come_from_nucdb():
    from nucdb import NucDB

    db = NucDB(overlay=False)
    assert constants.RN222_HALF_LIFE_H == db.nuclide("Rn-222").half_life("h")
    assert constants.PB212_HALF_LIFE_H == db.nuclide("Pb-212").half_life("h")
    assert constants.RN222_LAMBDA == pytest.approx(math.log(2) / constants.RN222_HALF_LIFE_H)
    assert constants.PB212_LAMBDA == pytest.approx(math.log(2) / constants.PB212_HALF_LIFE_H)
    # Grobe Plausibilität, nicht der Wert selbst: Rn-222 rund 3,8 d, Pb-212 gut 10 h.
    assert 3.7 * 24 < constants.RN222_HALF_LIFE_H < 3.9 * 24
    assert 10 < constants.PB212_HALF_LIFE_H < 11


def test_unknown_constant_is_attribute_error():
    with pytest.raises(AttributeError):
        constants.XE133_LAMBDA  # noqa: B018


def test_half_life_text_names_source():
    value = nuclides.half_life("Pb-212")
    assert value.source
    assert value.text.endswith(" h")
    assert "," in value.text
    assert "." in nuclides.half_life("Rn-222", "en").text


def test_describe_and_attribution():
    text = nuclides.describe()
    assert str(nuclides.database().location) in text
    assert nuclides.database().data_version in text
    assert "CC BY 4.0" in text and "DDEP" in text
    assert "Rn-222" in text and "Pb-212" in text
    assert "found automatically" in nuclides.describe("en")


def test_missing_database_is_clear_error(tmp_path, restore):
    nuclides.configure(tmp_path)
    with pytest.raises(RadonlabError, match="Keine Nukliddatenbank"):
        constants.RN222_LAMBDA  # noqa: B018
    with pytest.raises(RadonlabError):
        nuclides.check(tmp_path)


def test_check_does_not_change_configured_database(tmp_path, restore):
    before = nuclides.database()
    with pytest.raises(RadonlabError):
        nuclides.check(tmp_path)
    assert nuclides.database() is before
    assert nuclides.check(before.location).location == before.location


def test_configured_path_is_used(restore):
    location = nuclides.database().location
    nuclides.configure(location)
    assert nuclides.configured_path() == str(location)
    assert "automatisch" not in nuclides.describe()


def test_cli_nucdb_command(capsys, tmp_path, restore):
    assert main(["nucdb"]) == 0
    out = capsys.readouterr().out
    assert "Nukliddatenbank:" in out and "CC BY 4.0" in out
    assert main(["nucdb", "--nucdb", str(tmp_path)]) == 1
    assert "Keine Nukliddatenbank" in capsys.readouterr().err


def test_cli_decay_with_wrong_database_fails(data_dir, tmp_path, capsys, restore):
    source = str(data_dir / "HWZ-hermetisch-Fass.txt")
    assert main(["--nucdb", str(tmp_path), "decay", source, "-o", str(tmp_path / "a.png")]) == 1
    assert "Keine Nukliddatenbank" in capsys.readouterr().err


def test_report_names_nuclear_data(data_dir, tmp_path):
    target = tmp_path / "bericht.html"
    assert main(["report", str(data_dir / "example-urlaub-gl.txt"), "-o", str(target)]) == 0
    assert "NucDB (CC BY 4.0)" in target.read_text(encoding="utf-8")


def _numbers(path: Path) -> list[tuple[int, float]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [(node.lineno, node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, float)]


def test_no_half_life_is_hardcoded():
    found = []
    for path in SRC.rglob("*.py"):
        for line, value in _numbers(path):
            if any(math.isclose(value, bad, rel_tol=2e-3) for bad in FORBIDDEN):
                found.append(f"{path.relative_to(SRC)}:{line}: {value}")
    assert not found, "Halbwertszeit fest im Code, bitte aus NucDB nehmen:\n" + "\n".join(found)
