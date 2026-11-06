# radonlab

Auswertung und Darstellung von RadonEYE-Messdaten. Der Projektplan steht in [PLAN.md](PLAN.md).

## Installation

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev,docs]"
```

Unter Windows heißt der Pfad `.venv\Scripts\pip`.

## Schnellstart

```bash
.venv/bin/radonlab info plotRDE/messwerte_buero.txt
.venv/bin/radonlab plot plotRDE/messwerte_buero.txt -o buero.pdf
```

## Entwicklung

```bash
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/sphinx-build -W docs docs/_build/html
```
