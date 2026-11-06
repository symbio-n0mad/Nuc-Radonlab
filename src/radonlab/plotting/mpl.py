"""Ausgabe einer :class:`~radonlab.plotting.spec.PlotSpec` mit matplotlib."""

from __future__ import annotations

from pathlib import Path

import matplotlib.dates as mdates
import numpy as np
from matplotlib.figure import Figure

from radonlab.plotting.spec import SERIES_COLORS, PlotSpec

_TEXT = "#0b0b0b"
_MUTED = "#52514e"
_GRID = "#e4e3df"
_BAND = "#d8d7d2"


def draw(spec: PlotSpec, figure: Figure) -> None:
    """Zeichnet ``spec`` in eine vorhandene Figure."""
    axes = figure.add_subplot()
    series_slots = {line.slot for line in spec.lines}

    for line in spec.lines:
        color = SERIES_COLORS[line.slot]
        if line.emphasis == "raw":
            axes.plot(line.x, line.y, color=color, linewidth=0.6, alpha=0.35, zorder=2)
        else:
            width = 1.5 if line.emphasis == "smooth" else 0.9
            axes.plot(line.x, line.y, color=color, linewidth=width, label=line.label, zorder=3)

    shown = set()
    for band in spec.bands:
        label = None if band.label in shown else band.label
        shown.add(band.label)
        axes.axvspan(band.x0, band.x1, color=_BAND, alpha=0.8, label=label, zorder=1, linewidth=0)

    highest = max((np.nanmax(line.y) for line in spec.lines), default=0.0)
    transform = axes.get_yaxis_transform()
    last_label_y = None
    for reference in sorted(spec.references, key=lambda item: item.y, reverse=True):
        # Eine Bezugslinie weit über den Daten würde die Kurve nur stauchen.
        if reference.y > 1.25 * highest:
            continue
        axes.axhline(reference.y, color=_MUTED, linewidth=0.8, linestyle=(0, (4, 3)), zorder=2)
        # Liegen zwei Linien dicht beieinander, bekommt nur die obere eine Beschriftung.
        if last_label_y is not None and last_label_y - reference.y < 0.04 * highest:
            continue
        last_label_y = reference.y
        axes.text(
            0.995, reference.y, reference.label, transform=transform, ha="right", va="bottom",
            color=_MUTED, fontsize=8, zorder=4,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.0, "alpha": 0.85},
        )

    figure.suptitle(spec.title, color=_TEXT, x=0.01, ha="left", fontsize=12)
    axes.set_xlabel(spec.xlabel, color=_MUTED)
    axes.set_ylabel(spec.ylabel, color=_MUTED)
    axes.set_ylim(bottom=0)
    axes.margins(x=0)
    axes.grid(axis="y", color=_GRID, linewidth=0.7)
    axes.set_axisbelow(True)
    axes.tick_params(colors=_MUTED, length=3)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(_MUTED)

    if spec.x_kind == "time":
        axes.xaxis_date(tz=spec.tz)
        locator = mdates.AutoDateLocator(tz=spec.tz)
        axes.xaxis.set_major_locator(locator)
        axes.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator, tz=spec.tz))

    smoothed = any(line.emphasis == "smooth" for line in spec.lines)
    if len(series_slots) > 1 or spec.bands or smoothed:
        axes.legend(
            loc="lower left", bbox_to_anchor=(0, 1.0), ncols=4, frameon=False, fontsize=8,
            labelcolor=_MUTED, borderaxespad=0.2,
        )


def save(spec: PlotSpec, path: str | Path, dpi: int = 300) -> None:
    """Schreibt den Plot in eine Datei; das Format folgt aus der Endung."""
    figure = Figure(figsize=(10, 5), layout="constrained")
    draw(spec, figure)
    figure.savefig(path, dpi=dpi)


def show(spec: PlotSpec) -> None:
    """Zeigt den Plot in einem interaktiven Fenster."""
    import matplotlib.pyplot as plt

    figure = plt.figure(figsize=(10, 5), layout="constrained")
    draw(spec, figure)
    plt.show()
