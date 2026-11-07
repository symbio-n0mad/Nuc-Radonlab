"""Zeitdauern als Text: ``10d``, ``6h``, ``30min``, ``1w``."""

from __future__ import annotations

import re

from radonlab.core.errors import RadonlabError

_HOURS_PER_UNIT = {
    "s": 1 / 3600,
    "sec": 1 / 3600,
    "min": 1 / 60,
    "h": 1.0,
    "d": 24.0,
    "w": 168.0,
}
_PATTERN = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(s|sec|min|h|d|w)?\s*$", re.IGNORECASE)


def parse_duration_h(text: str) -> float:
    """Liest eine Dauer und gibt sie in Stunden zurück. Ohne Einheit gelten Stunden.

    Beispiele: ``10d`` → 240, ``1w`` → 168, ``30min`` → 0,5, ``6`` → 6.

    Raises:
        RadonlabError: Der Text ist keine gültige Dauer oder nicht positiv.
    """
    match = _PATTERN.match(text)
    if not match:
        raise RadonlabError(f"Ungültige Dauer: {text!r} (Beispiele: 6h, 10d, 1w, 30min)")
    hours = float(match[1].replace(",", ".")) * _HOURS_PER_UNIT[(match[2] or "h").lower()]
    if hours <= 0:
        raise RadonlabError(f"Die Dauer muss größer als null sein: {text!r}")
    return hours


def format_hours(hours: float) -> str:
    """Schreibt eine Dauer kurz, z. B. ``24 h``, ``3,5 d``, ``1 w`` oder ``30 min``."""
    if hours < 1:
        return f"{hours * 60:g} min"
    if hours >= 168 and (hours / 168).is_integer():
        return f"{hours / 168:g} w"
    if hours >= 48:
        return f"{round(hours / 24, 1):g} d"
    return f"{round(hours, 1):g} h"
