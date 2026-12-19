"""Bericht als HTML oder PDF.

Ein Bericht fasst eine Auswertung zum Weitergeben zusammen: Überblick über die Messreihen mit
Notizen und Kommentaren, Kennzahlen im Vergleich, Verlauf mit Tagebuch und Notizen, Wochen- und
Tagesverlauf mit Rotationstest, Monatsmittel, das Tagebuch und auf Wunsch weitere Abschnitte
(etwa einen Abklingversuch aus der Oberfläche).

* **HTML:** eine einzige Datei; die Plots sind als Bilder eingebettet. Zum Lesen, Mailen und
  Drucken aus dem Browser.
* **PDF:** eine Seite für Überblick und Kennzahlen, danach je Plot eine Seite.

Abschnitte, für die Daten fehlen, entfallen: Ohne Zeitanker gibt es zum Beispiel keinen
Wochenverlauf.
"""

from __future__ import annotations

import base64
import html
import io
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

from radonlab import __version__
from radonlab.analysis.fold import FoldSpec, fold
from radonlab.analysis.periods import period_means
from radonlab.analysis.stats import summarize
from radonlab.cli.patterns import daily_line_note, describe_fold
from radonlab.cli.report import format_duration, summary_rows
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.series import DEFAULT_TZ, Series
from radonlab.core.units import BQ_M3
from radonlab.io.session import Annotation, Event
from radonlab.physics import nuclides
from radonlab.plotting import mpl
from radonlab.plotting.spec import (
    MAX_SERIES,
    AnySpec,
    PanelSpec,
    means_spec,
    profile_spec,
    stacked_timeseries_spec,
)


@dataclass
class ReportInput:
    """Alles, was in einen Bericht einfließt.

    Attributes:
        colors: Eigene Farben je Reihenname, wie in der Oberfläche eingestellt.
        extra: Zusätzliche Abschnitte als ``(überschrift, plot, textzeilen)``.
    """

    series: list[Series]
    title: str = ""
    notes: str = ""
    comments: dict[str, str] = field(default_factory=dict)
    events: list[Event] = field(default_factory=list)
    annotations: list[Annotation] = field(default_factory=list)
    gaps: list = field(default_factory=list)
    unit: str = BQ_M3
    tz: str = DEFAULT_TZ
    lang: str = "de"
    thresholds: tuple[float, ...] = (100.0, 300.0)
    colors: dict[str, str] = field(default_factory=dict)
    extra: list[tuple[str, AnySpec, list[str]]] = field(default_factory=list)


@dataclass
class Section:
    """Ein Abschnitt: Überschrift, Absätze, Tabelle und Plot sind jeweils optional."""

    heading: str
    paragraphs: list[str] = field(default_factory=list)
    table: tuple[list[str], list[list[str]]] | None = None
    spec: AnySpec | None = None
    lines: list[str] = field(default_factory=list)


def _period(series: Series, tz: str, lang: str) -> str:
    if series.anchor is None:
        return f"{format_duration(series.duration_h)}, {tr('no_clock', lang)}"
    start = series.start_time.tz_convert(tz).strftime("%d.%m.%Y")
    end = series.end_time.tz_convert(tz).strftime("%d.%m.%Y")
    return f"{start} – {end} ({format_duration(series.duration_h)})"


def nucdb_paragraph(lang: str) -> str:
    """Quellennennung der Nukliddaten samt Datenstand, für den Überblick."""
    text = nuclides.attribution(lang)
    try:
        version = nuclides.database().data_version
    except RadonlabError:
        return text
    return text + (f" Data version {version}." if lang == "en" else f" Datenstand {version}.")


def build_sections(report: ReportInput) -> list[Section]:
    """Stellt die Abschnitte zusammen. Rechnet Kennzahlen und Muster neu."""
    lang, unit, tz = report.lang, report.unit, report.tz
    series = report.series[:MAX_SERIES]
    anchored = [item for item in series if item.anchor is not None]
    radon_anchored = [item for item in anchored if item.quantity == "radon"]
    sections = []

    overview_rows = []
    for item in series:
        device = " ".join(str(item.metadata.get(key, "")) for key in ("model", "serial")).strip()
        source = Path(item.source).name if item.source else ""
        overview_rows.append([item.name, source, device, _period(item, tz, lang),
                              report.comments.get(item.name, "")])
    header = [tr(key, lang) for key in ("col_series", "col_source", "col_device", "col_period",
                                        "col_comment")]
    paragraphs = [part.strip() for part in report.notes.split("\n\n") if part.strip()]
    stations = sorted({str(item.metadata.get("station_name", "")) for item in series
                       if item.metadata.get("format") == "dwd"})
    if stations:
        paragraphs.append(tr("dwd_attribution", lang, stations=", ".join(stations)))
    paragraphs.append(nucdb_paragraph(lang))
    sections.append(Section(tr("sec_overview", lang), paragraphs, (header, overview_rows)))

    summaries = [summarize(item, thresholds=report.thresholds, tz=tz) for item in series]
    columns = [summary_rows(summary, unit, tz, lang) for summary in summaries]
    rows = [[label] + [column[index][1] for column in columns]
            for index, (label, _) in enumerate(columns[0])]
    sections.append(Section(tr("sec_metrics", lang),
                            table=([tr("key", lang)] + [item.name for item in series], rows)))

    # Mit Uhrzeit: Datumsachse samt Tagebuch; sonst Messdauer ab Start.
    plotted = anchored if anchored else series
    spec = stacked_timeseries_spec(plotted, unit, tz, "time" if anchored else "auto",
                                   report.thresholds, None, lang,
                                   report.events if anchored else (),
                                   report.annotations if anchored else (),
                                   report.gaps if anchored else ())
    for panel in spec.panels if isinstance(spec, PanelSpec) else [spec]:
        for line in panel.lines:
            line.color = report.colors.get(line.label, line.color)
    sections.append(Section(tr("sec_series", lang), spec=spec))

    for position, key, minimum_h in (("day_of_week", "sec_weekly", 14 * 24),
                                     ("hour_of_day", "sec_daily", 2 * 24)):
        usable = [item for item in radon_anchored if item.duration_h >= minimum_h]
        if not usable:
            continue
        results = [fold(item, FoldSpec(position), tz, lang) for item in usable]
        lines = [line for result in results for line in describe_fold(result, unit, lang)]
        if position == "hour_of_day":
            notes = (daily_line_note(item, unit, lang) for item in usable)
            lines += [part for note in notes if note for part in textwrap.wrap(note, 110)]
        sections.append(Section(tr(key, lang), spec=profile_spec(results, unit=unit, lang=lang),
                                lines=lines))

    long_enough = [item for item in radon_anchored if item.duration_h >= 45 * 24]
    if long_enough:
        tables = [period_means(item, "month", tz, lang) for item in long_enough]
        sections.append(Section(tr("sec_months", lang),
                                spec=means_spec(tables, unit, report.thresholds, lang, tz)))

    for heading, extra_spec, lines in report.extra:
        sections.append(Section(heading, spec=extra_spec, lines=list(lines)))

    if report.events:
        def local(stamp: pd.Timestamp | None) -> str:
            return "" if stamp is None else stamp.tz_convert(tz).strftime("%d.%m.%Y %H:%M")

        rows = [[local(event.start), local(event.end), event.category, event.text]
                for event in sorted(report.events, key=lambda event: event.start)]
        header = [tr(key, lang) for key in ("col_start", "col_end", "col_category", "col_text")]
        sections.append(Section(tr("sec_diary", lang), table=(header, rows)))
    return sections


def _png(spec: AnySpec) -> str:
    figure = Figure(figsize=mpl.figure_size(spec), layout="constrained")
    mpl.draw(spec, figure)
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=110)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


_STYLE = """
body { font-family: system-ui, sans-serif; color: #0b0b0b; background: #ffffff;
       max-width: 1050px; margin: 2rem auto; padding: 0 1rem; line-height: 1.45; }
h1 { font-size: 1.6rem; margin-bottom: .2rem; }
h2 { font-size: 1.2rem; margin-top: 2rem; border-bottom: 1px solid #e4e3df; padding-bottom: .2rem; }
.meta { color: #52514e; font-size: .9rem; }
table { border-collapse: collapse; font-size: .85rem; margin: .5rem 0; }
th, td { border-bottom: 1px solid #e4e3df; padding: .25rem .6rem; text-align: left;
         vertical-align: top; }
td.number { text-align: right; font-variant-numeric: tabular-nums; }
img { max-width: 100%; height: auto; }
pre { font-size: .85rem; white-space: pre-wrap; color: #333; }
@media print { h2 { break-after: avoid; } img { break-inside: avoid; } }
"""


def write_html(report: ReportInput, path: str | Path) -> Path:
    """Schreibt den Bericht als eine HTML-Datei mit eingebetteten Bildern."""
    lang = report.lang
    title = report.title or tr("report_title", lang)
    created = tr("report_created", lang, date=pd.Timestamp.now(tz=report.tz)
                 .strftime("%d.%m.%Y %H:%M"), version=__version__)
    parts = [f"<!doctype html><html lang='{lang}'><head><meta charset='utf-8'>",
             "<meta name='viewport' content='width=device-width, initial-scale=1'>",
             f"<title>{html.escape(title)}</title><style>{_STYLE}</style></head><body>",
             f"<h1>{html.escape(title)}</h1><p class='meta'>{html.escape(created)}</p>"]
    for section in build_sections(report):
        parts.append(f"<h2>{html.escape(section.heading)}</h2>")
        parts.extend(f"<p>{html.escape(text)}</p>" for text in section.paragraphs)
        if section.table is not None:
            header, rows = section.table
            parts.append("<table><thead><tr>"
                         + "".join(f"<th>{html.escape(cell)}</th>" for cell in header)
                         + "</tr></thead><tbody>")
            for row in rows:
                cells = [f"<th>{html.escape(row[0])}</th>"]
                cells += [f"<td class='number'>{html.escape(cell)}</td>" for cell in row[1:]]
                parts.append("<tr>" + "".join(cells) + "</tr>")
            parts.append("</tbody></table>")
        if section.spec is not None:
            parts.append(f"<img alt='{html.escape(section.heading)}' "
                         f"src='data:image/png;base64,{_png(section.spec)}'>")
        if section.lines:
            parts.append(f"<pre>{html.escape(chr(10).join(section.lines))}</pre>")
    parts.append("</body></html>")
    path = Path(path)
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


def _text_page(pdf: PdfPages, title: str, created: str, sections: list[Section]) -> None:
    """Erste PDF-Seite(n): Titel, Notizen und Tabellen."""
    figure = Figure(figsize=(8.27, 11.69))
    y = 0.95
    figure.text(0.07, y, title, fontsize=16, weight="bold")
    y -= 0.025
    figure.text(0.07, y, created, fontsize=8, color="#52514e")
    y -= 0.035
    for section in sections:
        needed = 0.03 + 0.016 * (len(section.paragraphs) + (len(section.table[1]) + 1
                                                            if section.table else 0))
        if y - needed < 0.04:
            pdf.savefig(figure)
            figure, y = Figure(figsize=(8.27, 11.69)), 0.95
        figure.text(0.07, y, section.heading, fontsize=11, weight="bold")
        y -= 0.022
        for text in section.paragraphs:
            figure.text(0.07, y, text[:140], fontsize=8)
            y -= 0.016
        if section.table is not None:
            header, rows = section.table
            height = 0.0155 * (len(rows) + 1)
            axes = figure.add_axes((0.07, y - height, 0.86, height))
            axes.axis("off")
            table = axes.table(cellText=[[cell[:40] for cell in row] for row in rows],
                               colLabels=[cell[:24] for cell in header], loc="upper left",
                               cellLoc="left", edges="horizontal")
            table.auto_set_font_size(False)
            table.set_fontsize(6.5)
            table.auto_set_column_width(list(range(len(header))))
            y -= height + 0.02
    pdf.savefig(figure)


def write_pdf(report: ReportInput, path: str | Path) -> Path:
    """Schreibt den Bericht als PDF: Textseite(n), dann je Plot eine Seite."""
    lang = report.lang
    title = report.title or tr("report_title", lang)
    created = tr("report_created", lang, date=pd.Timestamp.now(tz=report.tz)
                 .strftime("%d.%m.%Y %H:%M"), version=__version__)
    sections = build_sections(report)
    path = Path(path)
    with PdfPages(path) as pdf:
        _text_page(pdf, title, created,
                   [section for section in sections if section.table or section.paragraphs])
        for section in sections:
            if section.spec is None:
                continue
            width, height = mpl.figure_size(section.spec)
            figure = Figure(figsize=(width, height + 0.25 * len(section.lines)),
                            layout="constrained")
            mpl.draw(section.spec, figure)
            if section.lines:
                figure.get_layout_engine().set(rect=(0, 0.04 * len(section.lines), 1,
                                                     1 - 0.04 * len(section.lines)))
                figure.text(0.01, 0.01, "\n".join(section.lines), fontsize=7, va="bottom")
            pdf.savefig(figure)
    return path


def write_report(report: ReportInput, path: str | Path) -> Path:
    """Schreibt HTML oder PDF, je nach Dateiendung (Standard: HTML)."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return write_pdf(report, path)
    if path.suffix.lower() not in (".html", ".htm"):
        path = path.with_suffix(".html")
    return write_html(report, path)
