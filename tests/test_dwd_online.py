"""Prüft den Aufbau des DWD-Servers. Läuft nur mit ``RADONLAB_ONLINE=1`` (braucht Internet).

Schlägt einer dieser Tests fehl, hat der DWD vermutlich seine Ablage umgestellt; was dann
anzupassen ist, steht in :mod:`radonlab.io.dwd` unter „Wartung“.
"""

import os

import pandas as pd
import pytest

from radonlab.io.dwd import PARAMETERS, Client, find_stations

pytestmark = pytest.mark.skipif(not os.environ.get("RADONLAB_ONLINE"),
                                reason="Online-Test; mit RADONLAB_ONLINE=1 einschalten")

#: Eine langjährige Station mit allen Messgrößen (Freiburg).
STATION = "01443"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    return Client(cache=tmp_path_factory.mktemp("dwd"))


@pytest.mark.parametrize("parameter", sorted({key for key in PARAMETERS
                                              if key != "pressure_msl"}))
def test_station_list_and_files(client, parameter):
    stations = client.stations(parameter)
    assert len(stations) > 100
    found = find_stations(stations, STATION)
    assert found, f"Station {STATION} fehlt in der Liste für {parameter}"
    folder, code = PARAMETERS[parameter][:2]
    for period in ("recent", "historical"):
        names = client._files(folder, period)
        assert any(f"_{code}_{STATION}_" in name for name in names), (folder, period)


def test_recent_values_are_readable(client):
    station = find_stations(client.stations("temperature"), STATION)[0]
    end = pd.Timestamp.now(tz="UTC").normalize() - pd.Timedelta(days=60)
    start = end - pd.Timedelta(days=3)
    series = client.series(station, ["temperature", "pressure"], start, end)
    assert [item.quantity for item in series] == ["temperature", "pressure"]
    for item in series:
        assert item.valid_mask().mean() > 0.8
    assert -40 < series[0].values[series[0].valid_mask()].mean() < 45
    assert 850 < series[1].values[series[1].valid_mask()].mean() < 1050
