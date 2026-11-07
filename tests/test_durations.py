import pytest

from radonlab.core.durations import format_hours, parse_duration_h
from radonlab.core.errors import RadonlabError


@pytest.mark.parametrize(
    "text, hours",
    [("10d", 240), ("1w", 168), ("30min", 0.5), ("6", 6), ("1,5h", 1.5), ("3600s", 1)],
)
def test_parse(text, hours):
    assert parse_duration_h(text) == pytest.approx(hours)


@pytest.mark.parametrize("text", ["", "zehn Tage", "0h", "5y"])
def test_parse_rejects(text):
    with pytest.raises(RadonlabError):
        parse_duration_h(text)


def test_format():
    assert format_hours(24) == "24 h"
    assert format_hours(84) == "3.5 d"
    assert format_hours(168) == "1 w"
    assert format_hours(0.5) == "30 min"
