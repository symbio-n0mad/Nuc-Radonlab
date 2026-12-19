"""Kommandozeile von radonlab.

Befehle: ``info`` (Kennzahlen), ``plot`` (Zeitverlauf), ``profile`` (Tages-, Wochen- oder
Zyklusverlauf), ``means`` (Mittel je Zeitraum), ``heatmap``, ``spectrum`` (Periodogramm),
``decompose`` (Zerlegung), ``decay`` (Halbwertszeit und Dichtigkeit), ``correlate``
(Zusammenhänge), ``buildup`` (Anstieg), ``ventilation`` (Lüftungen), ``airchange``
(Luftwechsel als Zeitreihe), ``building`` (Gebäudemittel), ``whatif`` (Lüftungsrechner),
``source`` (Quellstärke ohne Fit), ``calibrate`` (Kalibrierkurve), ``device`` (Geräte und
Live-Aufzeichnung), ``report`` (Bericht) und ``shortcut`` (Eintrag im Startmenü).
``radonlab BEFEHL --help`` zeigt alle Optionen.

Als Eingabe gehen Messdateien und gespeicherte Sitzungen (``.rdeproj``). Aus einer Sitzung kommen
alle Reihen mit ihren Zeitankern und Markierungen, das Tagebuch, Notizen und Aussparungen.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from radonlab import __version__
from radonlab.analysis.correlate import correlate, correlation_matrix
from radonlab.analysis.fold import DEFAULT_PERMUTATIONS, GROUPS, POSITIONS
from radonlab.analysis.periods import FREQUENCIES
from radonlab.analysis.saturation import DEFAULT_MIN_RUN, mark_saturation
from radonlab.analysis.stats import summarize
from radonlab.cli.device import add_command as add_device_command
from radonlab.cli.patterns import HANDLERS, emit, unique_path
from radonlab.cli.physics import describe_correlation, run_decay
from radonlab.cli.report import format_table
from radonlab.cli.room import HANDLERS as ROOM_HANDLERS
from radonlab.cli.room import STANDALONE, add_commands, run_standalone
from radonlab.core.durations import parse_duration_h
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.series import DEFAULT_TZ, Series, TimeAnchor, localize, range_bound
from radonlab.core.units import BQ_M3, PCI_L, normalize_unit
from radonlab.io.dwd import Client as DwdClient
from radonlab.io.dwd import find_stations
from radonlab.io.loader import load_many, looks_like_table, read_text
from radonlab.io.session import SUFFIX, Session, event_tuples, load_session, read_events_csv
from radonlab.io.table import detect_profile, load_profile
from radonlab.physics import nuclides
from radonlab.plotting.spec import (
    correlation_in_units,
    correlation_spec,
    matrix_spec,
    stacked_timeseries_spec,
)
from radonlab.report import ReportInput, write_report


def _thresholds(text: str) -> tuple[float, ...]:
    return tuple(float(part) for part in text.split(",") if part.strip())


#: Befehle, die Kalenderzeit brauchen und ohne Zeitanker nicht rechnen können.
NEEDS_ANCHOR = {"profile", "means", "heatmap", "decompose", "correlate", "building"}


def _duration(text: str) -> float:
    try:
        return parse_duration_h(text)
    except RadonlabError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


NUCDB_HELP = "Andere Nukliddatenbank verwenden (Standard: automatisch, siehe Befehl nucdb)"


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("files", nargs="+", type=Path,
                        help="Messdateien oder Sitzungen (.rdeproj)")
    common.add_argument("--nucdb", type=Path, metavar="ORDNER", default=argparse.SUPPRESS,
                        help=NUCDB_HELP)
    common.add_argument("--events", type=Path, metavar="CSV",
                        help="Ereignis-Tagebuch als CSV (start,end,category,text)")
    sensors = common.add_argument_group("Sensoren und Wetter")
    sensors.add_argument("--profile", type=Path, metavar="JSON",
                         help="Sensorprofil für Tabellen ohne RadonEYE-Format")
    sensors.add_argument("--interval", type=_duration, metavar="DAUER",
                         help="Abstand der Zeilen für Tabellen ohne Zeitspalte, z. B. 1min")
    sensors.add_argument("--dwd", metavar="STATION",
                         help="DWD-Wetterdaten dazuladen: Stationskennung oder Name")
    sensors.add_argument("--dwd-params", default="temperature,pressure", metavar="LISTE",
                         help="DWD-Messgrößen: temperature, humidity, pressure, pressure_msl, "
                              "wind_speed, precipitation (Standard: temperature,pressure)")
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

    output = argparse.ArgumentParser(add_help=False)
    output.add_argument(
        "-o", "--output", type=Path,
        help="Ausgabedatei (.pdf, .png, .svg). Ohne Angabe öffnet sich ein Fenster.",
    )

    parser = argparse.ArgumentParser(
        prog="radonlab", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--nucdb", type=Path, metavar="ORDNER", help=NUCDB_HELP)
    commands = parser.add_subparsers(dest="command", required=True)

    info = commands.add_parser("info", parents=[common], help="Kennzahlen ausgeben")
    info.add_argument(
        "--slope-window", type=float, default=3.0, metavar="H",
        help="Fenster für die steilste Steigung in Stunden (Standard: 3)",
    )
    info.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    plot = commands.add_parser("plot", parents=[common, output], help="Zeitverlauf zeichnen")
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

    profile = commands.add_parser(
        "profile", parents=[common, output],
        help="Tages-, Wochen- oder Zyklusverlauf (Faltung)",
        description="Faltet die Messwerte nach ihrer Lage im Zyklus. Beispiele: "
        "'--position day_of_week' (Wochenverlauf), '--position hour_of_day --group month' "
        "(Tagesverlauf je Monat), '--position custom --period 10d' (10-Tage-Rhythmus).",
    )
    profile.add_argument("--position", choices=POSITIONS, default="hour_of_day",
                         help="Lage im Zyklus, also die x-Achse (Standard: hour_of_day)")
    profile.add_argument("--group", choices=GROUPS, default="all",
                         help="Eine Kurve je Gruppe (Standard: all)")
    profile.add_argument("--period", type=_duration, metavar="DAUER",
                         help="Länge einer freien Periode, z. B. 10d, 36h, 2w")
    profile.add_argument("--bin", type=_duration, metavar="DAUER",
                         help="Bin-Breite für stundenbasierte Positionen, z. B. 2h oder 1d")
    profile.add_argument("--origin", metavar="ZEIT",
                         help="Beginn des ersten Zyklus einer freien Periode"
                              " (Standard: Messbeginn)")
    profile.add_argument("--stat", choices=["mean", "median"], default="mean",
                         help="Gezeigte Lage (Standard: mean)")
    profile.add_argument("--band", choices=["auto", "iqr", "std", "ci", "none"], default="auto",
                         help="Fläche um die Kurve: iqr = mittlere 50 %%, std, ci = 95-%%-"
                              "Vertrauensbereich (Standard: auto)")
    profile.add_argument("--polar", action="store_true", help="Als Polardiagramm zeichnen")
    profile.add_argument("--clock", type=int, choices=[12, 24], default=24,
                         help="12 legt im polaren Tagesverlauf beide Tageshälften übereinander")
    profile.add_argument("--zero", action=argparse.BooleanOptionalAction, default=None,
                         help="y-Achse ab null (Standard: nur polar)")
    profile.add_argument("--facet", action="store_true", help="Je Kurve ein eigenes Feld")
    profile.add_argument("--permutations", type=int, default=DEFAULT_PERMUTATIONS, metavar="N",
                         help=f"Durchläufe des Rotationstests, 0 = aus "
                              f"(Standard: {DEFAULT_PERMUTATIONS})")
    profile.add_argument("--csv", type=Path, metavar="DATEI", help="Zahlen als CSV speichern")

    means = commands.add_parser("means", parents=[common, output],
                                help="Mittelwerte je Tag, Woche, Monat oder Jahr")
    means.add_argument("--by", choices=list(FREQUENCIES), default="month",
                       help="Zeitraum (Standard: month)")
    means.add_argument("--csv", type=Path, metavar="DATEI", help="Zahlen als CSV speichern")

    commands.add_parser("heatmap", parents=[common, output],
                        help="Farbmatrix: Datum gegen Uhrzeit")

    spectrum = commands.add_parser("spectrum", parents=[common, output],
                                   help="Periodogramm: welche Perioden stecken in den Daten?")
    spectrum.add_argument("--max-period", type=_duration, metavar="DAUER",
                          help="Längste gezeigte Periode (Standard: halbe Messdauer)")

    decomposition = commands.add_parser("decompose", parents=[common, output],
                                        help="Zerlegung in Trend, periodischen Anteil und Rest")
    decomposition.add_argument("--period", type=_duration, default=24.0, metavar="DAUER",
                               help="Periode, z. B. 24h oder 1w (Standard: 24h)")

    decay = commands.add_parser(
        "decay", parents=[common, output],
        help="Halbwertszeit und Dichtigkeit aus einem Abklingversuch",
        description="Fittet C(t) = A·exp(-λt) + B an einen Abklingversuch. Gesättigte Werte "
        "werden nie verwendet. Ohne --fit-start/--fit-end wird das Fenster automatisch gewählt.",
    )
    window = decay.add_argument_group("Fitfenster (Zeit seit Messbeginn, z. B. 180 oder 7.5d)")
    window.add_argument("--fit-start", type=_duration, metavar="DAUER", help="Beginn des Fensters")
    window.add_argument("--fit-end", type=_duration, metavar="DAUER", help="Ende des Fensters")
    window.add_argument("--guard", type=_duration, default=6.0, metavar="DAUER",
                        help="Abstand nach der Sättigung (Standard: 6h)")
    window.add_argument("--snr", type=float, default=1.0, metavar="WERT",
                        help="Automatisches Ende, wenn das Signal so groß ist wie das Rauschen "
                             "mal WERT (Standard: 1)")
    model = decay.add_argument_group("Modell")
    model.add_argument("--offset", default="free", metavar="free|zero|WERT",
                       help="Offset gefittet (free), null (zero) oder fest in der Anzeigeeinheit")
    model.add_argument("--thoron", choices=["none", "unknown", "known"], default="none",
                       help="Quelle ohne Thoron, mit unbekanntem oder bekanntem Anteil")
    model.add_argument("--thoron-fraction", type=float, default=0.0, metavar="ANTEIL",
                       help="Bekannter Pb-212-Anteil am Signal zu Fensterbeginn (0 bis 1)")
    leak = decay.add_argument_group("Dichtigkeit")
    leak.add_argument("--volume", type=float, metavar="LITER",
                      help="Gasvolumen im Gefäß (Gefäß minus Gerät) in Litern")
    leak.add_argument("--wall", type=float, metavar="MM",
                      help="Wanddicke für das gleichwertige Loch in Millimetern")
    leak.add_argument("--ambient", type=float, metavar="WERT",
                      help="Radon außerhalb des Gefäßes in der Anzeigeeinheit")
    leak.add_argument("--diffusion", type=float, default=1.1e-5, metavar="D",
                      help="Diffusionskoeffizient von Radon in Luft in m²/s (Standard: 1.1e-5)")
    decay.add_argument("--log", action=argparse.BooleanOptionalAction, default=True,
                       help="Logarithmische y-Achse (Standard: an)")

    correlation = commands.add_parser(
        "correlate", parents=[common, output],
        help="Zusammenhang zweier oder mehrerer Reihen (mit Zeitversatz)",
        description="Bei zwei Reihen: Streudiagramm und Korrelation je Versatz. Bei mehr "
        "Reihen: Korrelationsmatrix. Die Textausgabe zeigt immer alle drei Ebenen.",
    )
    correlation.add_argument("--level", choices=["raw", "deseasoned", "daily"],
                             default="deseasoned",
                             help="Ebene für den Plot: Rohdaten, ohne Tagesgang (Standard) oder "
                                  "Tagesmittel")
    correlation.add_argument("--max-lag", type=_duration, default=48.0, metavar="DAUER",
                             help="Größter untersuchter Versatz (Standard: 48h)")
    correlation.add_argument("--grid", type=_duration, metavar="DAUER",
                             help="Gemeinsames Raster (Standard: gröbster Messabstand)")

    add_commands(commands, common, output)
    add_device_command(commands)
    nucdb = commands.add_parser("nucdb", help="Zeigen, welche Nukliddatenbank geladen ist")
    nucdb.add_argument("--nucdb", type=Path, metavar="ORDNER", default=argparse.SUPPRESS,
                       help=NUCDB_HELP)
    nucdb.add_argument("--lang", choices=["de", "en"], default="de", help="Sprache der Ausgabe")

    shortcut = commands.add_parser("shortcut", help="Eintrag im Startmenü für die Oberfläche")
    shortcut.add_argument("--remove", action="store_true", help="Eintrag wieder entfernen")

    report = commands.add_parser("report", parents=[common],
                                 help="Bericht als HTML oder PDF schreiben")
    report.add_argument("-o", "--output", type=Path, required=True,
                        help="Zieldatei, .html oder .pdf")
    report.add_argument("--title", default="", help="Titel des Berichts")
    report.add_argument("--notes", default="", help="Notizen am Anfang des Berichts")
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


def _prepare(path: Path, anchor: TimeAnchor | None, args: argparse.Namespace) -> list[Series]:
    """Lädt eine Datei oder Sitzung und wendet Zeitachse, Zuschnitt und Sättigung an."""
    if path.suffix == SUFFIX:
        session = load_session(path)
        args.sessions.append(session)
        return [_check(_crop(entry.series, args), args) for entry in session.entries]
    profile = load_profile(args.profile) if args.profile else None
    if profile is not None and args.interval:
        profile.interval_s = args.interval * 3600
    if profile is None and args.interval and looks_like_table(path):
        profile = detect_profile(read_text(path))
        profile.interval_s = args.interval * 3600
    result = []
    for series in load_many(path, args.tz, profile):
        if series.quantity == "radon" or series.anchor is None:
            stamp_at = f"interval_{args.stamp}" if series.quantity == "radon" else series.stamp_at
            series = series.with_anchor(anchor or series.anchor, stamp_at)
        series, _ = mark_saturation(series, args.sat_min_run, args.sat_level)
        result.append(_check(_crop(series, args), args))
    return result


def _crop(series: Series, args: argparse.Namespace) -> Series:
    if args.date_from or args.date_to:
        # Ein Ende ohne Uhrzeit meint das Ende dieses Tages (--to 2025-06-30 schließt ihn ein).
        start = range_bound(args.date_from, args.tz) if args.date_from else None
        end = range_bound(args.date_to, args.tz, end=True) if args.date_to else None
        series = series.crop(start, end)
    return series


def _check(series: Series, args: argparse.Namespace) -> Series:
    for note in series.notes:
        print(f"Hinweis: {series.name}: {note}", file=sys.stderr)
    if args.command in NEEDS_ANCHOR and series.anchor is None:
        raise RadonlabError(
            f"{series.name}: Dieser Befehl braucht die Uhrzeit der Messung."
            " Gib --end oder --start an."
        )
    return series


def _load_all(args: argparse.Namespace) -> tuple[list[Series], bool]:
    """Lädt alle Dateien. Eine fehlerhafte Datei stoppt die anderen nicht."""
    anchors = _anchors_for(args, len(args.files))
    args.sessions = []
    loaded, failed = [], False
    for path, anchor in zip(args.files, anchors, strict=True):
        try:
            loaded.extend(_prepare(path, anchor, args))
        except RadonlabError as error:
            print(f"Fehler: {error}", file=sys.stderr)
            failed = True
    if args.dwd and loaded:
        loaded.extend(_weather(args, loaded))
    args.diary = read_events_csv(args.events, args.tz) if args.events else []
    for session in args.sessions:
        args.diary.extend(session.events)
    args.event_tuples = event_tuples(args.diary)
    return loaded, failed


def _weather(args: argparse.Namespace, loaded: list[Series]) -> list[Series]:
    """Lädt DWD-Daten für den Zeitraum der geladenen Reihen."""
    anchored = [series for series in loaded if series.anchor is not None]
    if not anchored:
        raise RadonlabError("Für Wetterdaten braucht mindestens eine Reihe eine Uhrzeit.")
    start = min(series.start_time for series in anchored)
    end = max(series.end_time for series in anchored)
    parameters = [part.strip() for part in args.dwd_params.split(",") if part.strip()]
    client = DwdClient()
    found = find_stations(client.stations(parameters), args.dwd, start, end, parameters)
    found = [station for station in found if station.overlaps(start, end, parameters)]
    if not found:
        raise RadonlabError(f"Keine DWD-Station zu {args.dwd!r} hat von {start:%d.%m.%Y} bis "
                            f"{end:%d.%m.%Y} Werte für {', '.join(parameters)}.")
    station = found[0]
    print(f"DWD-Station {station.id} {station.name} ({station.state}, {station.height:.0f} m): "
          f"{station.offer_text(parameters, start, end)}", file=sys.stderr)
    loaded = client.load(station, parameters, start, end)
    for note in loaded.notes:
        print(f"Hinweis: {note}", file=sys.stderr)
    return [mark_saturation(series)[0] for series in loaded.series]


def _run_correlate(args: argparse.Namespace, series_list: list[Series]) -> None:
    if len(series_list) < 2:
        raise RadonlabError("Für einen Zusammenhang braucht es mindestens zwei Reihen.")
    grid = args.grid * 3600 if args.grid else None
    first = series_list[0]
    for other in series_list[1:]:
        for level in ("raw", "deseasoned", "daily"):
            try:
                result = correlate(first, other, level, args.max_lag, args.tz, grid)
            except RadonlabError as error:
                print(f"{first.name} ↔ {other.name} ({tr('level_' + level, args.lang)}): {error}")
                continue
            result = correlation_in_units(result, first, other, args.unit)
            print("\n".join(describe_correlation(result, args.lang)))
    if len(series_list) == 2:
        result = correlation_in_units(
            correlate(first, series_list[1], args.level, args.max_lag, args.tz, grid), first,
            series_list[1], args.unit)
        spec = correlation_spec(result, first.display_unit(args.unit),
                                series_list[1].display_unit(args.unit), first.quantity,
                                series_list[1].quantity, args.lang)
    else:
        names, values, p_values = correlation_matrix(series_list, args.level, args.tz, grid)
        spec = matrix_spec(names, values, p_values, args.level, args.lang)
    emit(spec, args)


def _merged(args: argparse.Namespace) -> Session:
    """Notizen, Anmerkungen und Aussparungen aller geladenen Sitzungen zusammen."""
    merged = Session(events=list(args.diary))
    for session in args.sessions:
        merged.annotations.extend(session.annotations)
        merged.gaps.extend(session.gaps)
        merged.notes = "\n\n".join(part for part in (merged.notes, session.notes) if part)
        merged.entries.extend(session.entries)
    return merged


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
    extras = _merged(args)
    for group in groups:
        spec = stacked_timeseries_spec(
            group, args.unit, args.tz, args.xaxis, args.thresholds, args.smooth, args.lang,
            extras.events, extras.annotations, extras.gaps,
        )
        emit(spec, args, group[0].name if len(groups) > 1 else None)


def _run_report(args: argparse.Namespace, series_list: list[Series]) -> None:
    extras = _merged(args)
    comments = {entry.series.name: entry.comment for entry in extras.entries if entry.comment}
    colors = {entry.series.name: entry.style["color"] for entry in extras.entries
              if entry.style.get("color")}
    notes = "\n\n".join(part for part in (args.notes, extras.notes) if part)
    report = ReportInput(series_list, args.title, notes, comments, extras.events,
                         extras.annotations, extras.gaps, args.unit, args.tz, args.lang,
                         args.thresholds, colors)
    target = args.output
    if target.suffix.lower() not in (".pdf", ".html", ".htm"):
        target = target.with_suffix(".html")
    print(write_report(report, unique_path(target)))


def _run_nucdb(args: argparse.Namespace) -> None:
    print(nuclides.describe(args.lang))


def _run_shortcut(args: argparse.Namespace) -> None:
    from radonlab import shortcut

    if args.remove:
        path = shortcut.remove()
        print(f"Entfernt: {path}" if path else "Es gab keinen Eintrag.")
    else:
        print(f"Angelegt: {shortcut.install()}")


def safe_console(streams=None) -> None:
    """Verhindert Abstürze an Zeichen wie → oder ³, die die Konsole nicht darstellen kann.

    Unter Windows schreibt Python in umgeleitete Ausgaben (Datei, Pipe) mit der alten Codepage,
    etwa cp1252. Solche Zeichen werden dann durch ``?`` ersetzt statt einen Fehler auszulösen.
    """
    for stream in streams or (sys.stdout, sys.stderr):
        try:
            "→τλ³µ".encode(stream.encoding or "ascii")
        except (UnicodeEncodeError, LookupError):
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure is not None:
                reconfigure(errors="replace")


def main(argv: list[str] | None = None) -> int:
    """Einstiegspunkt. Gibt den Exit-Code zurück: 0 ist Erfolg, 1 ein Fehler."""
    safe_console()
    STANDALONE.setdefault("shortcut", _run_shortcut)
    STANDALONE.setdefault("nucdb", _run_nucdb)
    args = _build_parser().parse_args(argv)
    if getattr(args, "nucdb", None):
        nuclides.configure(args.nucdb)
    if args.command in STANDALONE or args.command == "device":
        return run_standalone(args)
    try:
        series_list, failed = _load_all(args)
        handlers = {"info": _run_info, "plot": _run_plot, "decay": run_decay,
                    "report": _run_report, "correlate": _run_correlate, **HANDLERS,
                    **ROOM_HANDLERS}
        if series_list:
            handlers[args.command](args, series_list)
    except RadonlabError as error:
        print(f"Fehler: {error}", file=sys.stderr)
        return 1
    return 1 if failed or not series_list else 0


