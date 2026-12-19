r"""Wetterdaten des Deutschen Wetterdienstes (DWD) laden.

Der DWD stellt Stundenwerte seiner Stationen frei zur Verfügung (Climate Data Center, Open Data):
``https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/``.
radonlab lädt daraus Temperatur, Feuchte, Luftdruck, Wind und Niederschlag als gewöhnliche
Messreihen, die sich wie Sensordaten mit Radon vergleichen lassen.

Ablauf
------

1. **Station wählen:** nach Kennung, Name oder als nächstgelegene Station zu einer Position, die
   im gesuchten Zeitraum gemessen hat (:func:`find_stations`, :func:`nearest_stations`).
2. **Dateien finden:** Je Messgröße gibt es eine Datei „recent“ (etwa die letzten 18 Monate,
   täglich ergänzt, noch nicht vollständig geprüft) und Dateien „historical“ (bis Ende des
   Vorjahres, vom DWD geprüft und korrigiert). Beide überschneiden sich. Bei Überschneidung gilt
   der Wert aus „historical“; „recent“ füllt nur auf, was dort fehlt.
3. **Lesen:** Spalte ``MESS_DATUM`` ist die Stunde in UTC (``JJJJMMTTHH``), ``-999`` steht für
   fehlende Werte. Temperatur, Feuchte und Luftdruck sind Werte zur vollen Stunde
   (``stamp_at="point"``). Der Niederschlag ist die Stundensumme („stdl. Niederschlagshoehe“, 1 h
   Bezugszeitraum), der Wind das Stundenmittel aus 10-Minutenmitteln; beide gelten für die Stunde,
   die mit ``MESS_DATUM`` endet (``stamp_at="interval_end"``), siehe :data:`STAMPS`. Ältere Daten
   in „historical“ sind laut den Metadaten der Stationen teils in MEZ angegeben (Wind bis etwa
   2003, Temperatur und Feuchte bis 1991); radonlab liest alles als UTC. Für Messungen ab 2004
   spielt das keine Rolle.

Downloads werden im Zwischenspeicher abgelegt (siehe :func:`default_cache`); „recent“-
Dateien werden nach einem Tag erneuert.

Messgrößen
----------

* ``temperature``: Lufttemperatur in °C (Produkt air_temperature, Spalte TT_TU)
* ``humidity``: relative Feuchte in % (air_temperature, RF_TU)
* ``pressure``: Luftdruck auf Stationshöhe in hPa (pressure, P0)
* ``pressure_msl``: Luftdruck auf Meereshöhe reduziert in hPa (pressure, P)
* ``wind_speed``: Windgeschwindigkeit in m/s (wind, F)
* ``precipitation``: Niederschlag je Stunde in mm (precipitation, R1)

Für den Einfluss auf ein Gebäude zählt der Druck auf Stationshöhe (``pressure``), nicht der auf
Meereshöhe umgerechnete.

Nutzungsbedingungen
-------------------

Die Daten sind frei nutzbar (Verordnung zur Festlegung der Nutzungsbestimmungen für die
Bereitstellung von Geodaten des Bundes, GeoNutzV). Verlangt ist nur die Quellenangabe
„Deutscher Wetterdienst“; der Bericht fügt sie automatisch ein.

Wartung
-------

Es gibt keine Programmierschnittstelle mit Schlüssel oder Version, sondern einen Dateiserver.
radonlab hängt von dessen Aufbau ab, der seit Jahren unverändert ist. Ändert der DWD ihn, meldet
radonlab einen Hinweis auf diesen Abschnitt statt eines unverständlichen Fehlers. Alles, was
dann anzupassen wäre, steht oben in diesem Modul:

* :data:`BASE_URL`: Wurzel der Stundenwerte.
* :data:`PARAMETERS`: Verzeichnis, Kürzel im Dateinamen und Spaltenname je Messgröße.
* ``_STATION_LINE``: Aufbau einer Zeile der Stationsliste.
* Dateinamen ``stundenwerte_<KÜRZEL>_<STATION>_…zip`` und ``produkt_*.txt`` im ZIP,
  Zeitspalte ``MESS_DATUM`` (``JJJJMMTTHH``, UTC), fehlende Werte ``-999``.

Prüfen lässt sich der Aufbau mit dem Online-Test (lädt wenige kleine Dateien):

.. code-block:: bash

   RADONLAB_ONLINE=1 pytest tests/test_dwd_online.py

Die Beschreibung des DWD steht in den Ordnern selbst (``DESCRIPTION_*.pdf``) und unter
https://opendata.dwd.de/climate_environment/CDC/Readme_intro_CDC_ftp.pdf.
"""

from __future__ import annotations

import dataclasses
import io
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from radonlab import __version__
from radonlab.core.errors import RadonlabError
from radonlab.core.series import Series, TimeAnchor

BASE_URL = ("https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/"
            "hourly/")
USER_AGENT = f"radonlab/{__version__}"
RECENT_MAX_AGE_S = 86400
#: Hinweis, wenn der DWD seine Ablage offenbar umgestellt hat.
CHANGED = ("Vermutlich hat der DWD seine Ablage umgestellt; siehe Doku, Abschnitt "
           "„Wartung“ bei radonlab.io.dwd.")

#: Schlüssel → (Verzeichnis, Kürzel im Dateinamen, Spalte, Größe, Einheit, Anzeigename)
PARAMETERS = {
    "temperature": ("air_temperature", "TU", "TT_TU", "temperature", "°C", "Temperatur"),
    "humidity": ("air_temperature", "TU", "RF_TU", "humidity", "%", "Feuchte"),
    "pressure": ("pressure", "P0", "P0", "pressure", "hPa", "Luftdruck"),
    "pressure_msl": ("pressure", "P0", "P", "pressure", "hPa", "Luftdruck NN"),
    "wind_speed": ("wind", "FF", "F", "wind_speed", "m/s", "Wind"),
    "precipitation": ("precipitation", "RR", "R1", "precipitation", "mm", "Niederschlag"),
}

#: Lage des Zeitstempels je Messgröße (siehe Modulbeschreibung); fehlt eine, gilt ``"point"``.
STAMPS = {"wind_speed": "interval_end", "precipitation": "interval_end"}

Fetch = Callable[[str], bytes]


@dataclass
class Station:
    """Eine DWD-Station mit Messzeitraum (Tage, Ortszeit egal)."""

    id: str
    name: str
    state: str
    lat: float
    lon: float
    height: float
    start: pd.Timestamp
    end: pd.Timestamp
    #: Messgröße → (Beginn, Ende) laut Stationsliste; gefüllt von :meth:`Client.stations`
    offers: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = field(default_factory=dict)

    def _periods(self, parameters: list[str] | None) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
        if not parameters or not self.offers:
            return [(self.start, self.end)]
        return [self.offers[name] for name in parameters if name in self.offers]

    def covers(self, start: pd.Timestamp, end: pd.Timestamp,
               parameters: list[str] | None = None) -> bool:
        """Liefert die Station alle Messgrößen für den ganzen Zeitraum?

        Die Stationsliste nennt als Ende den letzten Tag mit Daten; ein Tag Spielraum am Ende
        fängt ab, dass die Daten des laufenden Tages erst am nächsten Tag erscheinen.
        """
        if parameters and any(name not in self.offers for name in parameters):
            return False
        return all(_covers(first, last, start, end) for first, last in self._periods(parameters))

    def overlaps(self, start: pd.Timestamp, end: pd.Timestamp,
                 parameters: list[str] | None = None) -> bool:
        """Liefert die Station wenigstens eine Messgröße für einen Teil des Zeitraums?"""
        return any(first <= end.tz_convert("UTC") and last >= start.tz_convert("UTC").normalize()
                   for first, last in self._periods(parameters))

    def rank(self, start: pd.Timestamp, end: pd.Timestamp,
             parameters: list[str] | None = None) -> tuple[int, int, int]:
        """Sortierschlüssel, beste Station zuerst: vollständige Größen, dann vorhandene."""
        names = parameters or list(self.offers) or [""]
        full = sum(self.covers(start, end, [name] if name else None) for name in names)
        partial = sum(self.overlaps(start, end, [name] if name else None) for name in names)
        return (-full, -partial, -self.end.value)

    def offer_text(self, parameters: list[str], start: pd.Timestamp, end: pd.Timestamp,
                   lang: str = "de") -> str:
        """Was die Station für den Zeitraum liefert, etwa „Temperatur ✓, Luftdruck –“."""
        marks = []
        for name in parameters:
            label = PARAMETERS[name][5] if lang == "de" else name.replace("_", " ")
            if self.covers(start, end, [name]):
                marks.append(f"{label} ✓")
            elif name in self.offers and self.overlaps(start, end, [name]):
                marks.append(f"{label} ({'teilweise' if lang == 'de' else 'partly'})")
            else:
                marks.append(f"{label} –")
        return ", ".join(marks)

    def period_text(self, lang: str = "de") -> str:
        """Messzeitraum wie „1951–heute“ oder „1969–2011“."""
        recent = self.end >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=30)
        today = "heute" if lang == "de" else "today"
        return f"{self.start:%Y}–{today if recent else f'{self.end:%Y}'}"

    def distance_km(self, lat: float, lon: float) -> float:
        """Entfernung über die Erdoberfläche (Haversine, Erdradius 6371 km)."""
        phi1, phi2 = math.radians(lat), math.radians(self.lat)
        dphi, dlambda = phi2 - phi1, math.radians(self.lon - lon)
        h = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
        return 2 * 6371 * math.asin(math.sqrt(h))


def _covers(first: pd.Timestamp, last: pd.Timestamp, start: pd.Timestamp,
            end: pd.Timestamp) -> bool:
    return (first <= start.tz_convert("UTC")
            and last >= end.tz_convert("UTC").normalize() - pd.Timedelta(days=1))


@dataclass
class WeatherResult:
    """Ergebnis eines Abrufs: geladene Reihen und Hinweise auf Fehlendes."""

    series: list[Series]
    notes: list[str]


def default_cache() -> Path:
    """Zwischenspeicher: ``%LOCALAPPDATA%\\radonlab\\dwd`` unter Windows, sonst
    ``$XDG_CACHE_HOME/radonlab/dwd`` (Standard ``~/.cache/radonlab/dwd``)."""
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "radonlab" / "dwd"
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "radonlab" / "dwd"


def http_fetch(url: str) -> bytes:
    """Lädt eine Adresse. Gesendet wird nur die Anfrage mit dem Programmnamen."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - feste Quelle
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise RadonlabError(f"Beim DWD nicht gefunden: {url}. {CHANGED}") from None
        raise RadonlabError(f"DWD nicht erreichbar ({error}).") from None
    except OSError as error:
        raise RadonlabError(f"DWD nicht erreichbar ({error}).") from None


class Client:
    """Zugang zu den DWD-Daten mit Zwischenspeicher.

    Args:
        cache: Ordner für Downloads.
        fetch: Funktion Adresse → Bytes; austauschbar für Tests.
    """

    def __init__(self, cache: Path | None = None, fetch: Fetch = http_fetch) -> None:
        self.cache = cache or default_cache()
        self.fetch = fetch

    def _cached(self, url: str, max_age_s: float | None = None) -> bytes:
        path = self.cache / url.removeprefix(BASE_URL).replace("/", "_")
        if path.exists() and (max_age_s is None or time.time() - path.stat().st_mtime < max_age_s):
            return path.read_bytes()
        data = self.fetch(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return data

    def stations(self, parameters: str | list[str] = "temperature") -> list[Station]:
        """Alle Stationen, die wenigstens eine der Messgrößen liefern oder geliefert haben.

        Jede Messgröße hat beim DWD eine eigene Stationsliste, und viele Stationen messen etwa
        Temperatur, aber keinen Luftdruck. In :attr:`Station.offers` steht darum je Station,
        welche der Größen sie von wann bis wann liefert; ``start``/``end`` umfassen alle.
        """
        if isinstance(parameters, str):
            parameters = [parameters]
        for name in parameters:
            if name not in PARAMETERS:
                raise RadonlabError(f"Unbekannte Messgröße: {name}")
        merged: dict[str, Station] = {}
        lists: dict[tuple[str, str], dict[str, Station]] = {}
        for name in parameters:
            folder, code = PARAMETERS[name][:2]
            if (folder, code) not in lists:
                url = (f"{BASE_URL}{folder}/recent/{code}_Stundenwerte_Beschreibung_"
                       f"Stationen.txt")
                listed = parse_stations(self._cached(url, RECENT_MAX_AGE_S).decode("latin-1"))
                if not listed:
                    raise RadonlabError(f"Die Stationsliste des DWD ist leer oder unlesbar. "
                                        f"{CHANGED}")
                lists[(folder, code)] = {station.id: station for station in listed}
            for key, station in lists[(folder, code)].items():
                known = merged.setdefault(key, dataclasses.replace(station, offers={}))
                known.offers[name] = (station.start, station.end)
                known.start, known.end = min(known.start, station.start), max(known.end,
                                                                              station.end)
        return sorted(merged.values(), key=lambda station: station.id)

    def _files(self, folder: str, period: str) -> list[str]:
        listing = self._cached(f"{BASE_URL}{folder}/{period}/", RECENT_MAX_AGE_S)
        return re.findall(r'href="([^"]+\.zip)"', listing.decode("latin-1"))

    def _product(self, parameter: str, station: str) -> pd.DataFrame:
        folder, code = PARAMETERS[parameter][:2]
        frames = []
        # „recent“ zuerst, „historical“ danach: Bei Überschneidung gewinnt so der geprüfte
        # Wert aus „historical“; „recent“ füllt nur auf, was dort fehlt.
        for period in ("recent", "historical"):
            names = self._files(folder, period)
            if not names:
                raise RadonlabError(f"Im DWD-Ordner {folder}/{period} liegen keine ZIP-Dateien. "
                                    f"{CHANGED}")
            for name in names:
                if f"_{code}_{station}_" in name:
                    max_age = RECENT_MAX_AGE_S if period == "recent" else None
                    data = self._cached(f"{BASE_URL}{folder}/{period}/{name}", max_age)
                    frames.append(parse_product(data))
        if not frames:
            raise _NoFiles(f"Station {station} misst keine {PARAMETERS[parameter][5]}-Werte.")
        return pd.concat(frames).groupby(level=0).last()

    def series(self, station: Station, parameters: list[str], start: pd.Timestamp,
               end: pd.Timestamp) -> list[Series]:
        """Wie :meth:`load`, aber nur die Reihen; Fehler, wenn gar nichts da ist."""
        return self.load(station, parameters, start, end).series

    def load(self, station: Station, parameters: list[str], start: pd.Timestamp,
             end: pd.Timestamp) -> WeatherResult:
        """Stundenreihen einer Station für einen Zeitraum (mit einem Tag Rand).

        Geladen wird, was da ist: Misst die Station eine Größe nicht oder nicht im ganzen
        Zeitraum, steht das in den Hinweisen; Lücken bleiben als fehlende Werte stehen.

        Raises:
            RadonlabError: Unbekannte Messgröße, gar keine Daten oder DWD nicht erreichbar.
        """
        result, notes = [], []
        low = start.tz_convert("UTC") - pd.Timedelta(days=1)
        high = end.tz_convert("UTC") + pd.Timedelta(days=1)
        products: dict[tuple[str, str], pd.DataFrame | None] = {}
        for parameter in parameters:
            if parameter not in PARAMETERS:
                raise RadonlabError(f"Unbekannte Messgröße: {parameter}")
        for parameter in parameters:
            folder, _, column, kind, unit, label = PARAMETERS[parameter]
            key = (folder, station.id)
            if key not in products:
                try:
                    products[key] = self._product(parameter, station.id)
                except _NoFiles:
                    products[key] = None
            frame = products[key]
            if frame is None:
                notes.append(f"{station.name} misst keine {label}-Werte.")
                continue
            if column not in frame:
                raise RadonlabError(f"DWD-Datei ohne Spalte {column}. {CHANGED}")
            values = frame.loc[(frame.index >= low) & (frame.index <= high), column]
            present = values.dropna().index
            if present.empty:
                available = frame[column].dropna().index
                where = (f" (vorhanden von {available[0]:%d.%m.%Y} bis "
                         f"{available[-1]:%d.%m.%Y})" if len(available) else "")
                notes.append(f"{station.name}: keine {label}-Werte von {start:%d.%m.%Y} bis "
                             f"{end:%d.%m.%Y}{where}.")
                continue
            if (present[0] > start.tz_convert("UTC") + pd.Timedelta(hours=1)
                    or present[-1] < end.tz_convert("UTC").floor("h") - pd.Timedelta(days=1)):
                first = max(present[0], start.tz_convert("UTC"))
                last = min(present[-1], end.tz_convert("UTC"))
                notes.append(f"{station.name}: {label} nur von {first:%d.%m.%Y} bis "
                             f"{last:%d.%m.%Y}.")
            grid = pd.date_range(values.index[0], values.index[-1], freq="h")
            values = values.reindex(grid)
            result.append(Series(
                f"DWD {station.name} {label}", values.to_numpy(dtype=float), 3600.0,
                quantity=kind, unit=unit, anchor=TimeAnchor("start", grid[0] - _offset(parameter)),
                stamp_at=STAMPS.get(parameter, "point"),
                metadata={"format": "dwd", "station": station.id, "station_name": station.name,
                          "lat": station.lat, "lon": station.lon, "height": station.height,
                          "parameter": parameter, "source": "DWD Climate Data Center"},
            ))
        if not result:
            raise RadonlabError(" ".join(notes) + " Bitte eine andere Station wählen.")
        return WeatherResult(result, notes)


def _offset(parameter: str) -> pd.Timedelta:
    """Abstand vom Intervallbeginn zum ersten Stempel: eine Stunde bei Stempel am Intervallende."""
    return pd.Timedelta(hours=1) if STAMPS.get(parameter) == "interval_end" else pd.Timedelta(0)


class _NoFiles(RadonlabError):
    """Die Station hat für diese Messgröße keine Dateien."""


_STATION_LINE = re.compile(
    r"^(\d{5})\s+(\d{8})\s+(\d{8})\s+(-?\d+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(.+?)\s{2,}(\S.*?)\s{2,}"
)


def parse_stations(text: str) -> list[Station]:
    """Liest die Stationsbeschreibung des DWD (feste Spalten, Latin-1)."""
    stations = []
    for line in text.splitlines():
        match = _STATION_LINE.match(line)
        if match:
            stations.append(Station(
                id=match[1], name=match[7].strip(), state=match[8].strip(),
                lat=float(match[5]), lon=float(match[6]), height=float(match[4]),
                start=pd.Timestamp(match[2], tz="UTC"), end=pd.Timestamp(match[3], tz="UTC"),
            ))
    return stations


def parse_product(data: bytes) -> pd.DataFrame:
    """Liest die ``produkt_*.txt`` aus einem DWD-ZIP: Zeitindex UTC, -999 als NaN."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            name = next(item for item in archive.namelist() if item.startswith("produkt"))
            text = archive.read(name).decode("latin-1")
    except (zipfile.BadZipFile, StopIteration):
        raise RadonlabError("DWD-Datei nicht lesbar.") from None
    frame = pd.read_csv(io.StringIO(text), sep=";", skipinitialspace=True)
    frame.columns = [column.strip() for column in frame.columns]
    frame.index = pd.to_datetime(frame["MESS_DATUM"].astype(str), format="%Y%m%d%H", utc=True)
    frame = frame.drop(columns=[column for column in ("STATIONS_ID", "MESS_DATUM", "eor")
                                if column in frame])
    return frame.apply(pd.to_numeric, errors="coerce").replace(-999, np.nan)


def find_stations(stations: list[Station], query: str, start: pd.Timestamp | None = None,
                  end: pd.Timestamp | None = None,
                  parameters: list[str] | None = None) -> list[Station]:
    """Stationen nach Kennung (auch ohne führende Nullen) oder Namensteil.

    Mit Zeitraum stehen vorn die Stationen, die die meisten Messgrößen für den ganzen Zeitraum
    liefern, dann die mit Teildaten. Ohne diese Sortierung käme oft eine längst geschlossene
    Station zuerst (etwa Berlin-Alexanderplatz, bis 2011).
    """
    query = query.strip()
    if query.isdigit():
        found = [station for station in stations if station.id == query.zfill(5)]
    else:
        found = [station for station in stations if query.lower() in station.name.lower()]
    if start is not None and end is not None:
        found.sort(key=lambda station: station.rank(start, end, parameters))
    return found


def nearest_stations(stations: list[Station], lat: float, lon: float, start: pd.Timestamp,
                     end: pd.Timestamp, count: int = 5,
                     parameters: list[str] | None = None) -> list[tuple[Station, float]]:
    """Die nächsten Stationen mit Daten im Zeitraum, mit Entfernung in km.

    Dabei sind auch Stationen, die nur einen Teil der Größen oder des Zeitraums liefern; was
    fehlt, sagt :meth:`Station.offer_text`.
    """
    covering = [station for station in stations if station.overlaps(start, end, parameters)]
    ranked = sorted(((station, station.distance_km(lat, lon)) for station in covering),
                    key=lambda item: item[1])
    return ranked[:count]
