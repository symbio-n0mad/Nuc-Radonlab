"""Sphinx-Konfiguration. Bauen mit: sphinx-build -W docs docs/_build/html"""

project = "radonlab"
author = "doedu"
language = "de"
extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx.ext.mathjax",
]
html_theme = "furo"
autodoc_member_order = "bysource"
autodoc_typehints = "description"
exclude_patterns = ["_build"]
