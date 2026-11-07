"""Künstliche Messreihen mit bekannten Mustern für die Tests."""

import numpy as np

from radonlab.core.series import Series, TimeAnchor, localize


def hourly(values, start="2025-01-06 00:00", stamp_at="interval_end", name="synth"):
    """Stundenwerte ab ``start`` (Ortszeit Berlin); der erste Wert endet eine Stunde später."""
    return Series(name, np.asarray(values, dtype=float), 3600.0,
                  anchor=TimeAnchor("start", localize(start)), stamp_at=stamp_at)


def weekend_pattern(weeks=8, lift=20.0, noise=5.0, seed=1):
    """Montag 0 Uhr beginnend: Werktags 100, am Wochenende 100 + ``lift``, plus Rauschen."""
    hours = np.arange(weeks * 168)
    weekend = (hours // 24) % 7 >= 5
    rng = np.random.default_rng(seed)
    return hourly(100 + lift * weekend + rng.normal(0, noise, hours.size))
