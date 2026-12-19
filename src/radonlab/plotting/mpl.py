"""Ausgabe einer Plotbeschreibung (:mod:`radonlab.plotting.spec`) mit matplotlib."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import matplotlib.dates as mdates
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, Locator, NullLocator

from radonlab.core.i18n import month_names
from radonlab.plotting.gaps import AxisGaps
from radonlab.plotting.spec import (
    SERIES_COLORS,
    SERIES_COLORS_DARK,
    AnySpec,
    HeatmapSpec,
    MatrixSpec,
    PanelSpec,
    PlotSpec,
)

_FULL_CIRCLE = 2 * np.pi


@dataclass(frozen=True)
class Theme:
    """Farben einer Darstellung. :data:`LIGHT` für Druck und helle, :data:`DARK` für dunkle
    Oberflächen. Die Reihenfarben sind dieselben acht Farbtöne, je Modus abgestimmt."""

    surface: str
    text: str
    muted: str
    grid: str
    band: str
    missing: str
    series: tuple[str, ...]
    heat: tuple[str, ...]


LIGHT = Theme(
    surface="#ffffff", text="#0b0b0b", muted="#52514e", grid="#e4e3df", band="#d8d7d2",
    missing="#f1f0ec", series=SERIES_COLORS,
    heat=("#f3f7fc", "#c6dbf3", "#86b3e8", "#2a78d6", "#1a4f99", "#0c2c5c"),
)
DARK = Theme(
    surface="#1a1a19", text="#f0efec", muted="#c3c2b7", grid="#3a3936", band="#4a4945",
    missing="#262624", series=SERIES_COLORS_DARK,
    heat=("#14243a", "#1a3d6b", "#2a63ad", "#3987e5", "#86b8f0", "#dcebfb"),
)


def _heat_map(theme: Theme) -> LinearSegmentedColormap:
    """Einfarbige Skala für Konzentrationen: je höher, desto kräftiger."""
    return LinearSegmentedColormap.from_list("radonlab_heat", theme.heat).with_extremes(
        bad=theme.missing
    )


def _theta(spec: PlotSpec, x) -> np.ndarray:
    return _FULL_CIRCLE * (np.asarray(x, dtype=float) - spec.polar_start) / spec.polar_period


def _close(theta: np.ndarray, *arrays: np.ndarray) -> list[np.ndarray]:
    """Schließt eine Kurve im Polardiagramm, wenn sie den ganzen Kreis abdeckt."""
    if theta.size < 2 or theta[-1] - theta[0] < _FULL_CIRCLE * 0.8:
        return [theta, *arrays]
    return [np.append(theta, theta[0] + _FULL_CIRCLE)] + [np.append(a, a[0]) for a in arrays]


def _draw_lines(spec: PlotSpec, axes, theme: Theme) -> None:
    for line in spec.lines:
        color = line.color or theme.series[line.slot]
        x, y = line.x, line.y
        low = high = None
        if line.band is not None:
            low, high = line.band
        if spec.polar:
            arrays = [y] if low is None else [y, low, high]
            x, *arrays = _close(_theta(spec, x), *arrays)
            y = arrays[0]
            if low is not None:
                low, high = arrays[1], arrays[2]
        if low is not None:
            axes.fill_between(x, low, high, color=color, alpha=0.16, linewidth=0, zorder=1)
        if line.emphasis == "raw":
            axes.plot(x, y, color=color, linewidth=0.6, alpha=0.35, zorder=2)
            continue
        dense = np.size(x) > 500
        width = 1.5 if line.emphasis == "smooth" else (0.9 if dense else 1.8)
        axes.plot(
            x, y, color=color, linewidth=width if line.width is None else line.width,
            label=line.label or None, zorder=3,
            linestyle=(0, (4, 2)) if line.dashed else (0, (1, 2)) if line.dotted else "-",
            marker="o" if line.markers else None,
            markersize=4 if np.size(x) < 200 else 2,
        )
        if not spec.polar and (line.errors is not None or line.x_errors is not None):
            axes.errorbar(x, y, yerr=line.errors, xerr=line.x_errors, fmt="none", ecolor=color,
                          elinewidth=1.0, capsize=2, zorder=3)


def _draw_bars(spec: PlotSpec, axes, theme: Theme) -> None:
    for bars in spec.bars:
        x = mdates.date2num(bars.x) if spec.x_kind == "time" else np.asarray(bars.x)
        color = bars.color or theme.series[bars.slot]
        faded = bars.faded if bars.faded is not None else np.zeros(len(x), dtype=bool)
        axes.bar(x[~faded], bars.y[~faded], bars.width[~faded], color=color, label=bars.label,
                 zorder=3, linewidth=0)
        if faded.any():
            axes.bar(x[faded], bars.y[faded], bars.width[faded], color=color, alpha=0.35,
                     label=bars.faded_label, zorder=3, linewidth=0)


def _draw_references(spec: PlotSpec, axes, theme: Theme) -> None:
    highest = max(
        [np.nanmax(line.y) for line in spec.lines if np.isfinite(line.y).any()]
        + [np.nanmax(bars.y) for bars in spec.bars if np.isfinite(bars.y).any()],
        default=0.0,
    )
    last_label_y = None
    for reference in sorted(spec.references, key=lambda item: item.y, reverse=True):
        # Eine Bezugslinie weit über den Daten würde die Kurve nur stauchen.
        if reference.y > 0 and reference.y > 1.25 * highest:
            continue
        if spec.polar:
            circle = np.linspace(0, _FULL_CIRCLE, 200)
            axes.plot(circle, np.full(circle.size, reference.y), color=theme.muted,
                      linewidth=0.8, linestyle=(0, (4, 3)), zorder=2)
            axes.text(np.deg2rad(20), reference.y, reference.label, color=theme.muted, fontsize=8)
            continue
        axes.axhline(reference.y, color=theme.muted, linewidth=0.8, linestyle=(0, (4, 3)),
                     zorder=2)
        # Liegen zwei Linien dicht beieinander, bekommt nur die obere eine Beschriftung.
        if last_label_y is not None and last_label_y - reference.y < 0.04 * highest:
            continue
        last_label_y = reference.y
        axes.text(
            0.995, reference.y, reference.label, transform=axes.get_yaxis_transform(),
            ha="right", va="bottom", color=theme.muted, fontsize=8, zorder=4,
            bbox={"facecolor": theme.surface, "edgecolor": "none", "pad": 1.0, "alpha": 0.85},
        )


_SECONDS_PER_DAY = 86400.0
_EN_MONTHS = month_names("en")


class _LocalDateFormatter(mdates.ConciseDateFormatter):
    """Knappe Datumsbeschriftung mit Monatsnamen in der gewählten Sprache.

    matplotlib schreibt Monatsnamen mit ``strftime`` und damit englisch; hier werden sie ersetzt.
    """

    def __init__(self, locator, tz: str, lang: str) -> None:
        super().__init__(locator, tz=tz)
        self._names = dict(zip(_EN_MONTHS, month_names(lang), strict=True))

    def _local(self, text: str) -> str:
        for english, local in self._names.items():
            text = text.replace(english, local)
        return text

    def format_ticks(self, values):  # noqa: D102 - wie in matplotlib
        return [self._local(text) for text in super().format_ticks(values)]

    def get_offset(self) -> str:  # noqa: D102 - wie in matplotlib
        return self._local(super().get_offset())



def _seconds(x) -> np.ndarray:
    """UTC-Zeit ohne Zeitzone (datetime64) → Sekunden seit 1970."""
    return (np.asarray(x, dtype="datetime64[ns]").astype("int64") / 1e9).astype(float)


def _compress(spec: PlotSpec, gaps: AxisGaps) -> PlotSpec:
    """Rechnet eine Zeitachse mit Aussparungen in gestauchte Tage seit 1970 um."""
    def days(x):
        return gaps.compress(_seconds(x)) / _SECONDS_PER_DAY

    lines = []
    for line in spec.lines:
        hidden = gaps.hidden(_seconds(line.x))
        band = None if line.band is None else tuple(np.where(hidden, np.nan, b) for b in line.band)
        lines.append(replace(line, x=days(line.x), y=np.where(hidden, np.nan, line.y), band=band))
    return replace(
        spec, lines=lines, x_kind="number", x_limits=None,
        bars=[replace(bars, x=days(bars.x)) for bars in spec.bars],
        bands=[replace(band, x0=float(days([band.x0])[0]), x1=float(days([band.x1])[0]))
               for band in spec.bands],
        events=[replace(mark, x0=float(days([mark.x0])[0]),
                        x1=None if mark.x1 is None else float(days([mark.x1])[0]))
                for mark in spec.events],
        notes=[replace(note, x=float(days([note.x])[0])) for note in spec.notes],
    )


class _GapDateLocator(Locator):
    """Datums-Ticks auf einer gestauchten Achse: in echter Zeit wählen, dann stauchen."""

    def __init__(self, gaps: AxisGaps, tz: str) -> None:
        self.gaps, self.tz = gaps, tz

    def __call__(self):
        low, high = self.axis.get_view_interval()
        real = self.gaps.expand(np.array([low, high]) * _SECONDS_PER_DAY) / _SECONDS_PER_DAY
        inner = mdates.AutoDateLocator(tz=self.tz)
        ticks = np.asarray(inner.tick_values(mdates.num2date(real[0]),
                                             mdates.num2date(real[1])))
        seconds = ticks * _SECONDS_PER_DAY
        seconds = seconds[~self.gaps.hidden(seconds)]
        return self.gaps.compress(seconds) / _SECONDS_PER_DAY


def _gap_formatter(axes, gaps: AxisGaps, tz: str) -> FuncFormatter:
    def label(value, _position) -> str:
        low, high = gaps.expand(np.array(axes.get_xlim()) * _SECONDS_PER_DAY)
        span_days = (high - low) / _SECONDS_PER_DAY
        moment = mdates.num2date(gaps.expand([value * _SECONDS_PER_DAY])[0] / _SECONDS_PER_DAY,
                                 tz=tz)
        if span_days > 400:
            return moment.strftime("%m.%Y")
        if span_days > 4:
            return moment.strftime("%d.%m.")
        return moment.strftime("%d.%m. %H:%M")

    return FuncFormatter(label)


def _draw_marks(spec: PlotSpec, axes, theme: Theme) -> None:
    """Tagebuch-Einträge und angeheftete Notizen."""
    color = theme.series[6]
    transform = axes.get_xaxis_transform()
    for mark in spec.events:
        if mark.x1 is None:
            axes.axvline(mark.x0, color=color, linewidth=0.9, linestyle=(0, (3, 2)), zorder=2)
            axes.text(mark.x0, 0.99, f" {mark.label}", transform=transform, rotation=90,
                      va="top", ha="left", color=color, fontsize=7.5)
        else:
            axes.axvspan(mark.x0, mark.x1, color=color, alpha=0.09, zorder=1, linewidth=0)
            axes.text(mark.x0, 0.99, f" {mark.label}", transform=transform, va="top",
                      ha="left", color=color, fontsize=7.5)
    for note in spec.notes:
        axes.annotate(
            note.text, xy=(note.x, note.y), xytext=(10, 16), textcoords="offset points",
            fontsize=8, color=theme.text, zorder=6,
            arrowprops={"arrowstyle": "-", "color": theme.muted, "linewidth": 0.8},
            bbox={"facecolor": theme.surface, "edgecolor": theme.grid, "pad": 2.0},
        )


def _draw_axes(spec: PlotSpec, axes, theme: Theme) -> None:
    """Zeichnet ein einzelnes Diagramm in vorhandene Achsen."""
    axes.set_facecolor(theme.surface)
    gaps = AxisGaps(spec.gaps) if spec.x_kind == "time" else AxisGaps()
    time_with_gaps = bool(gaps)
    if time_with_gaps:
        spec = _compress(spec, gaps)
    _draw_lines(spec, axes, theme)
    _draw_bars(spec, axes, theme)

    shown = set()
    for band in spec.bands:
        label = None if band.label in shown else band.label
        shown.add(band.label)
        if band.slot is None:
            axes.axvspan(band.x0, band.x1, color=theme.band, alpha=0.8, label=label, zorder=1,
                         linewidth=0)
        else:
            axes.axvspan(band.x0, band.x1, color=theme.series[band.slot], alpha=0.08,
                         label=label, zorder=1, linewidth=0)

    _draw_references(spec, axes, theme)

    for marker in spec.vertical_lines:
        axes.axvline(marker.x, color=theme.muted, linewidth=0.8, linestyle=(0, (2, 3)), zorder=2)
        axes.text(marker.x, 1.0, marker.label, transform=axes.get_xaxis_transform(),
                  ha="center", va="bottom", color=theme.muted, fontsize=8)

    if spec.x_scale == "log":
        axes.set_xscale("log")
    if spec.y_scale == "log":
        axes.set_yscale("log")
    if spec.x_ticks:
        positions = [position for position, _ in spec.x_ticks]
        labels = [text for _, text in spec.x_ticks]
        axes.set_xticks(_theta(spec, positions) if spec.polar else positions, labels)
        if spec.x_scale == "log":
            axes.xaxis.set_minor_locator(NullLocator())

    axes.tick_params(colors=theme.muted, length=3, labelsize=8)
    if spec.polar:
        axes.set_theta_zero_location("N")
        axes.set_theta_direction(-1)
        axes.grid(color=theme.grid, linewidth=0.7)
        axes.spines["polar"].set_color(theme.grid)
        if spec.y_from_zero:
            axes.set_ylim(bottom=0)
        else:
            lows = [np.nanmin(line.band[0] if line.band else line.y) for line in spec.lines]
            axes.set_ylim(bottom=0.95 * min(lows))
        axes.set_rlabel_position(100)
        axes.set_title(spec.ylabel, color=theme.muted, fontsize=8, loc="right")
        return

    if spec.x_limits and spec.x_kind == "number":
        axes.set_xlim(*spec.x_limits)
    elif any(line.markers for line in spec.lines):
        axes.margins(x=0.02)  # Randpunkte nicht abschneiden
    elif not spec.bars:
        axes.margins(x=0)
    if spec.y_from_zero and spec.y_scale == "linear":
        axes.set_ylim(bottom=0)
    axes.set_xlabel(spec.xlabel, color=theme.muted, fontsize=9)
    axes.set_ylabel(spec.ylabel, color=theme.muted, fontsize=9)
    axes.grid(axis="y", color=theme.grid, linewidth=0.7)
    axes.set_axisbelow(True)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(theme.muted)
    _draw_marks(spec, axes, theme)
    if spec.x_kind == "time":
        axes.xaxis_date(tz=spec.tz)
        locator = mdates.AutoDateLocator(tz=spec.tz)
        axes.xaxis.set_major_locator(locator)
        axes.xaxis.set_major_formatter(_LocalDateFormatter(locator, spec.tz, spec.lang))
    elif time_with_gaps:
        axes.xaxis.set_major_locator(_GapDateLocator(gaps, spec.tz))
        axes.xaxis.set_major_formatter(_gap_formatter(axes, gaps, spec.tz))
        for cut in gaps.cuts() / _SECONDS_PER_DAY:
            axes.axvline(cut, color=theme.muted, linewidth=1.4, linestyle=(0, (1, 2)), zorder=4)


def _needs_legend(spec: PlotSpec) -> bool:
    labeled = [line for line in spec.lines if line.emphasis != "raw"]
    faded = any(bars.faded is not None and bars.faded.any() for bars in spec.bars)
    smoothed = any(line.emphasis == "smooth" for line in spec.lines)
    return len(labeled) + len(spec.bars) > 1 or bool(spec.bands) or faded or smoothed


def _finish(figure: Figure, title: str, note: str, theme: Theme) -> None:
    figure.set_facecolor(theme.surface)
    figure.suptitle(title, color=theme.text, x=0.01, ha="left", fontsize=12)
    if note:
        figure.get_layout_engine().set(rect=(0, 0.045, 1, 0.955))
        figure.text(0.01, 0.012, note, color=theme.muted, fontsize=8, ha="left", va="bottom")


def _draw_single(spec: PlotSpec, figure: Figure, theme: Theme) -> None:
    axes = figure.add_subplot(projection="polar" if spec.polar else None)
    _draw_axes(spec, axes, theme)
    if _needs_legend(spec):
        if spec.polar:
            axes.legend(loc="upper center", bbox_to_anchor=(0.5, -0.06), ncols=2,
                        frameon=False, fontsize=8, labelcolor=theme.muted)
        else:
            axes.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncols=4, frameon=False,
                        fontsize=8, labelcolor=theme.muted, borderaxespad=0.2)
    _finish(figure, spec.title, spec.note, theme)


def _draw_panels(spec: PanelSpec, figure: Figure, theme: Theme) -> None:
    rows = int(np.ceil(len(spec.panels) / spec.columns))
    polar = spec.panels[0].polar
    grid = figure.subplots(
        rows, spec.columns, squeeze=False, sharex=spec.share_x and not polar,
        sharey=spec.share_y, subplot_kw={"projection": "polar"} if polar else None,
        gridspec_kw={"height_ratios": spec.heights} if spec.heights else None,
    )
    for axes, panel in zip(grid.flat, spec.panels, strict=False):
        _draw_axes(panel, axes, theme)
        axes.set_title(panel.title, color=theme.text, fontsize=9, loc="left")
        if panel.legend:
            axes.legend(loc="upper right", frameon=False, fontsize=8, labelcolor=theme.muted)
        if not polar:
            # Nur gemeinsame Achsen zusammenfassen; getrennte Achsen behalten ihre Beschriftung.
            position = axes.get_subplotspec()
            if spec.share_x and not position.is_last_row():
                axes.tick_params(labelbottom=False)
                axes.set_xlabel("")
            if spec.share_y and not position.is_first_col():
                axes.tick_params(labelleft=False)
                axes.set_ylabel("")
    for axes in list(grid.flat)[len(spec.panels):]:
        axes.set_visible(False)
    _finish(figure, spec.title, spec.note, theme)


def _draw_heatmap(spec: HeatmapSpec, figure: Figure, theme: Theme) -> None:
    axes = figure.add_subplot()
    # Die Datumsachse muss vor dem Zeichnen stehen, sonst gehen die Grenzen verloren.
    axes.yaxis_date(tz=spec.tz)
    days = mdates.date2num(spec.days)
    mesh = axes.pcolormesh(
        spec.column_edges, days, np.ma.masked_invalid(spec.values),
        cmap=_heat_map(theme), shading="flat",
    )
    locator = mdates.AutoDateLocator(tz=spec.tz)
    axes.yaxis.set_major_locator(locator)
    axes.yaxis.set_major_formatter(_LocalDateFormatter(locator, spec.tz, spec.lang))
    axes.set_ylim(days[-1], days[0])
    axes.set_xticks(range(0, 25, 3))
    axes.set_xlim(0, 24)
    axes.set_xlabel(spec.xlabel, color=theme.muted, fontsize=9)
    axes.tick_params(colors=theme.muted, length=3, labelsize=8)
    for side in axes.spines.values():
        side.set_visible(False)
    colorbar = figure.colorbar(mesh, ax=axes, pad=0.02, fraction=0.04)
    colorbar.set_label(spec.colorbar_label, color=theme.muted, fontsize=9)
    colorbar.outline.set_visible(False)
    colorbar.ax.tick_params(colors=theme.muted, labelsize=8)
    _finish(figure, spec.title, "", theme)


def _diverging(theme: Theme) -> LinearSegmentedColormap:
    """Zwei Farbtöne mit neutralem Grau in der Mitte: negativ blau, positiv orange."""
    return LinearSegmentedColormap.from_list(
        "radonlab_diverging", [theme.series[0], theme.missing, theme.series[1]])


def _draw_matrix(spec: MatrixSpec, figure: Figure, theme: Theme) -> None:
    axes = figure.add_subplot()
    count = len(spec.names)
    shown = np.array(spec.values, dtype=float)
    shown[np.eye(count, dtype=bool)] = np.nan  # Diagonale neutral: jede Reihe mit sich selbst
    image = axes.imshow(np.ma.masked_invalid(shown),
                        cmap=_diverging(theme).with_extremes(bad=theme.grid), vmin=-1, vmax=1)
    axes.set_xticks(range(count), spec.names, rotation=30, ha="right")
    axes.set_yticks(range(count), spec.names)
    for row in range(count):
        for column in range(count):
            value = spec.values[row, column]
            if row == column or not np.isfinite(value):
                continue
            star = "*" if row != column and spec.p_values[row, column] < 0.05 else ""
            color = theme.surface if abs(value) > 0.6 else theme.text
            axes.text(column, row, f"{value:+.2f}{star}", ha="center", va="center",
                      color=color, fontsize=9)
    axes.tick_params(colors=theme.muted, length=0, labelsize=8)
    for side in axes.spines.values():
        side.set_visible(False)
    colorbar = figure.colorbar(image, ax=axes, fraction=0.04, pad=0.02)
    colorbar.set_label(spec.colorbar_label, color=theme.muted)
    colorbar.outline.set_visible(False)
    colorbar.ax.tick_params(colors=theme.muted, labelsize=8)
    _finish(figure, spec.title, "* p < 0,05", theme)


def figure_size(spec: AnySpec) -> tuple[float, float]:
    """Passende Bildgröße in Zoll."""
    if isinstance(spec, MatrixSpec):
        side = float(np.clip(2.5 + 0.9 * len(spec.names), 5, 11))
        return side + 1.5, side
    if isinstance(spec, HeatmapSpec):
        return 10.0, float(np.clip(3 + len(spec.values) / 30, 5, 12))
    if isinstance(spec, PanelSpec):
        rows = int(np.ceil(len(spec.panels) / spec.columns))
        if spec.columns == 2 and not spec.panels[0].polar:
            return 11.0, 1.2 + 4.2 * rows
        per_row = 3.4 if spec.panels[0].polar else 2.3
        return (12.0 if spec.columns > 2 else 10.0), 1.0 + per_row * rows
    if spec.polar:
        return 8.0, 8.5
    return 10.0, 5.0


def draw(spec: AnySpec, figure: Figure, theme: Theme = LIGHT) -> None:
    """Zeichnet eine beliebige Plotbeschreibung in eine Figure."""
    engine = figure.get_layout_engine()
    if engine is not None and hasattr(engine, "set"):
        engine.set(rect=(0, 0, 1, 1))  # Platz für eine Fußnote vom letzten Mal freigeben
    if isinstance(spec, MatrixSpec):
        _draw_matrix(spec, figure, theme)
    elif isinstance(spec, HeatmapSpec):
        _draw_heatmap(spec, figure, theme)
    elif isinstance(spec, PanelSpec):
        _draw_panels(spec, figure, theme)
    else:
        _draw_single(spec, figure, theme)


def save(spec: AnySpec, path: str | Path, dpi: int = 200, theme: Theme = LIGHT) -> None:
    """Schreibt den Plot in eine Datei; das Format folgt aus der Endung."""
    figure = Figure(figsize=figure_size(spec), layout="constrained")
    draw(spec, figure, theme)
    figure.savefig(path, dpi=dpi, facecolor=theme.surface)


def show(spec: AnySpec) -> None:
    """Zeigt den Plot in einem interaktiven Fenster."""
    import matplotlib.pyplot as plt

    figure = plt.figure(figsize=figure_size(spec), layout="constrained")
    draw(spec, figure)
    plt.show()
