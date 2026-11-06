"""Kommandozeile: ``radonlab info`` und ``radonlab plot``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from radonlab import __version__
from radonlab.analysis.saturation import DEFAULT_MIN_RUN, mark_saturation
from radonlab.analysis.stats import summarize
from radonlab.cli.report import format_table
from radonlab.core.errors import RadonlabError
from radonlab.core.series import DEFAULT_TZ, Series, TimeAnchor, localize
from radonlab.core.units import BQ_M3, PCI_L, normalize_unit
from radonlab.io.loader import load
from radonlab.plotting import mpl
from radonlab.plotting.spec import timeseries_spec


def _thresholds(text: str) -> tuple[float, ...]:
    return tuple(float(part) for part in text.split(",") if part.strip())


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("files", nargs="+", type=Path, help="Eine oder mehrere Messdateien")
    time = common.add_argument_group("Zeitachse")
    time.add_argument(
        "-b", "--start", action="append", metavar="ZEIT",
        help="Messbeginn als 'JJJJ-MM-TT HH:MM' oder 'now'. Einmal für alle Dateien"
             " oder einmal je Datei. Vorrang vor Angaben in der Datei; --end geht vor.",
    )
    time.add_argument(
        "-e", "--end", action="append", metavar="ZEIT",
        help="Messende, Format wie --start. Es gilt für den letzten Wert.",
    )
    time.add_argument("--tz", default=DEFAULT_TZ, help=f"Zeitzone (Standard: {DEFAULT_TZ})")
    time.add_argument(
        "--stamp", choices=["end", "start"], default="end",
        help="Zeitstempel am Ende (Standard) oder Anfang des Messintervalls",
    )
    time.add_argument("--from", dest="date_from", metavar="ZEIT", help="Nur Werte ab ZEIT")
    time.add_argument("--to", dest="date_to", metavar="ZEIT", help="Nur Werte bis ZEIT")
    display = common.add_argument_group("Darstellung und Auswertung")
    display.add_argument(
        "-u", "--unit", default=BQ_M3, type=normalize_unit,
        help=f"Anzeigeeinheit: {BQ_M3} (auch Bq/m3) oder {PCI_L}",
    )
    display.add_argument("--lang", choices=["de", "en"], default="de", help="Sprache der Ausgabe")
    display.add_argument(
        "--thresholds", type=_thresholds, default=(100.0, 300.0), metavar="LISTE",
        help="Schwellen in Bq/m³, durch Kommas getrennt (Standard: 100,300)",
    )
    display.add_argument(
        "--sat-level", type=float, metavar="WERT",
        help="Sättigungswert des Geräts in Bq/m³ (RD200: automatisch 3696)",
    )
    display.add_argument(
        "--sat-min-run", type=int, default=DEFAULT_MIN_RUN, metavar="N",
        help=f"Gleiche Werte in Folge, ab denen Sättigung gilt (Standard: {DEFAULT_MIN_RUN})",
    )

    parser = argparse.ArgumentParser(prog="radonlab", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    info = commands.add_parser("info", parents=[common], help="Kennzahlen ausgeben")
    info.add_argument(
        "--slope-window", type=float, default=3.0, metavar="H",
        help="Fenster für die steilste Steigung in Stunden (Standard: 3)",
    )
    info.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    plot = commands.add_parser("plot", parents=[common], help="Zeitverlauf zeichnen")
    plot.add_argument(
        "-o", "--output", type=Path,
        help="Ausgabedatei (.pdf, .png, .svg). Ohne Angabe öffnet sich ein Fenster.",
    )
    plot.add_argument(
        "--xaxis", choices=["auto", "time", "hours", "days"], default="auto",
        help="x-Achse: Datum oder relative Messdauer",
    )
    plot.add_argument(
        "--smooth", type=float, metavar="H", help="Gleitendes Mittel über H Stunden zeigen",
    )
    plot.add_argument(
        "--separate", action="store_true", help="Je Datei ein eigener Plot statt Überlagerung",
    )
    return parser


def _anchor(text: str, kind: str, tz: str) -> TimeAnchor:
    try:
        when = pd.Timestamp.now(tz=tz).floor("min") if text == "now" else localize(text, tz)
    except ValueError:
        raise RadonlabError(f"Ungültige Zeitangabe: {text!r}") from None
    return TimeAnchor(kind, when)


def _anchors_for(args: argparse.Namespace, count: int) -> list[TimeAnchor | None]:
    """Ordnet --start oder --end den Dateien zu. Das Ende hat Vorrang."""
    kind, texts = ("end", args.end) if args.end else ("start", args.start)
    if not texts:
        return [None] * count
    if len(texts) == 1:
        texts = texts * count
    if len(texts) != count:
        raise RadonlabError(f"--{kind} einmal oder genau {count}-mal angeben.")
    return [_anchor(text, kind, args.tz) for text in texts]


def _prepare(path: Path, anchor: TimeAnchor | None, args: argparse.Namespace) -> Series:
    """Lädt eine Datei und wendet Zeitachse, Zuschnitt und Sättigungserkennung an."""
    series = load(path, args.tz)
    stamp_at = f"interval_{args.stamp}"
    series = series.with_anchor(anchor or series.anchor, stamp_at)
    series, _ = mark_saturation(series, args.sat_min_run, args.sat_level)
    if args.date_from or args.date_to:
        start = localize(args.date_from, args.tz) if args.date_from else None
        end = localize(args.date_to, args.tz) if args.date_to else None
        series = series.crop(start, end)
    for note in series.notes:
        print(f"Hinweis: {series.name}: {note}", file=sys.stderr)
    return series


def _load_all(args: argparse.Namespace) -> tuple[list[Series], bool]:
    """Lädt alle Dateien. Eine fehlerhafte Datei stoppt die anderen nicht."""
    anchors = _anchors_for(args, len(args.files))
    loaded, failed = [], False
    for path, anchor in zip(args.files, anchors, strict=True):
        try:
            loaded.append(_prepare(path, anchor, args))
        except RadonlabError as error:
            print(f"Fehler: {error}", file=sys.stderr)
            failed = True
    return loaded, failed


def _unique_path(path: Path) -> Path:
    """Hängt eine Nummer an, damit nichts überschrieben wird."""
    candidate, number = path, 1
    while candidate.exists():
        candidate = path.with_stem(f"{path.stem}_{number}")
        number += 1
    return candidate


def _run_info(args: argparse.Namespace, series_list: list[Series]) -> None:
    summaries = [
        summarize(series, args.slope_window, args.thresholds, tz=args.tz)
        for series in series_list
    ]
    if args.json:
        print(json.dumps([summary.to_dict() for summary in summaries], indent=2))
    else:
        print(format_table(summaries, args.unit, args.tz, args.lang))


def _run_plot(args: argparse.Namespace, series_list: list[Series]) -> None:
    groups = [[series] for series in series_list] if args.separate else [series_list]
    for group in groups:
        spec = timeseries_spec(
            group, args.unit, args.tz, args.xaxis, args.thresholds, args.smooth, args.lang
        )
        if args.output is None:
            mpl.show(spec)
            continue
        path = args.output
        if len(groups) > 1:
            path = path.with_stem(f"{path.stem}_{group[0].name}")
        path = _unique_path(path)
        mpl.save(spec, path)
        print(path)


def main(argv: list[str] | None = None) -> int:
    """Einstiegspunkt. Gibt den Exit-Code zurück: 0 ist Erfolg, 1 ein Fehler."""
    args = _build_parser().parse_args(argv)
    try:
        series_list, failed = _load_all(args)
        if series_list:
            (_run_info if args.command == "info" else _run_plot)(args, series_list)
    except RadonlabError as error:
        print(f"Fehler: {error}", file=sys.stderr)
        return 1
    return 1 if failed or not series_list else 0


