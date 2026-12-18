import numpy as np

from radonlab.core.series import localize
from radonlab.io.loader import load
from radonlab.io.session import Annotation, Event
from radonlab.plotting import mpl
from radonlab.plotting.gaps import AxisGaps
from radonlab.plotting.spec import timeseries_spec
from radonlab.report import ReportInput, build_sections, write_report


def office(data_dir):
    return load(data_dir / "messwerte_buero.txt")


def test_sections_follow_available_data(data_dir):
    with_clock = office(data_dir)
    sections = build_sections(ReportInput([with_clock], notes="A\n\nB",
                                          events=[Event(localize("2025-05-01 08:00"))]))
    headings = [section.heading for section in sections]
    assert headings == ["Übersicht", "Kennzahlen", "Verlauf", "Wochenverlauf", "Tagesverlauf",
                        "Monatsmittel", "Ereignis-Tagebuch"]
    notes, attribution = sections[0].paragraphs[:2], sections[0].paragraphs[2:]
    assert notes == ["A", "B"]
    assert len(attribution) == 1 and attribution[0].startswith("Nukliddaten: NucDB")
    assert "Datenstand" in attribution[0]
    without_clock = load(data_dir / "HWZ-hermetisch-Fass.txt")
    headings = [section.heading for section in build_sections(ReportInput([without_clock]))]
    assert headings == ["Übersicht", "Kennzahlen", "Verlauf"]


def test_html_and_pdf(data_dir, tmp_path):
    report = ReportInput([office(data_dir)], title="Test <Bericht>", lang="en")
    html_path = write_report(report, tmp_path / "r.html")
    text = html_path.read_text()
    assert "Test &lt;Bericht&gt;" in text and text.count("data:image/png;base64") == 4
    pdf_path = write_report(report, tmp_path / "r.pdf")
    assert pdf_path.read_bytes()[:4] == b"%PDF"
    assert write_report(report, tmp_path / "r").suffix == ".html"


def test_export_with_gaps_events_and_notes(data_dir, tmp_path):
    series = office(data_dir)
    gaps = [(localize("2025-01-01 00:00"), localize("2025-03-01 00:00"))]
    spec = timeseries_spec([series], events=[Event(localize("2025-05-01"), None, "X")],
                           annotations=[Annotation(localize("2025-05-03 16:00"), 539, "Max")],
                           gaps=gaps)
    assert len(spec.events) == 1 and len(spec.notes) == 1 and len(spec.gaps) == 1
    compressed = mpl._compress(spec, AxisGaps(spec.gaps))
    hidden = AxisGaps(spec.gaps).hidden(mpl._seconds(spec.lines[0].x))
    assert np.isnan(compressed.lines[0].y[hidden]).all()
    mpl.save(spec, tmp_path / "g.png", dpi=50)
    assert (tmp_path / "g.png").stat().st_size > 1000
