"""Build-Hook: legt die gebaute HTML-Doku ins Wheel (als ``radonlab/_docs``).

Ist ``docs/_build/html`` nicht gebaut, entsteht das Wheel ohne Doku; die Oberfläche sagt dann
unter Hilfe → Dokumentation, wie man sie bekommt. Bauen mit::

    sphinx-build -W docs docs/_build/html
    pip wheel --no-deps -w dist .
"""

from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict) -> None:
        if self.target_name != "wheel" or version == "editable":
            return
        html = Path(self.root) / "docs" / "_build" / "html"
        if (html / "index.html").exists():
            build_data["force_include"][str(html)] = "radonlab/_docs"
