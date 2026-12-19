r"""Parser für gespeicherte Ausgaben des Python-Moduls ``radoneye``.

``await client.history()`` liefert ein Wörterbuch mit ``values_bq_m3`` und ``values_pci_l``.
Gelesen werden beide Speicherformen: die direkte ``print``-Ausgabe (Python-Schreibweise) und
``json.dumps``. Text vor der ersten geschweiften Klammer wird ignoriert.

Die Daten enthalten keine Zeitstempel. Das Modul liefert Stundenwerte.

Rundung: Das Gerät speichert jeden Stundenwert als ganze Zahl :math:`r` in pCi/L × 100. Die
Handy-App exportiert :math:`\lfloor 0{,}37\,r \rfloor` Bq/m³, ``radoneye`` 3.0.0 dagegen
:math:`\operatorname{round}(r / 2{,}7)` in ``values_bq_m3``; das liegt bei etwa der Hälfte der Werte
1 Bq/m³ höher. Enthält die Ausgabe ``values_pci_l`` (:math:`r / 100`), rechnet radonlab daraus wie
die App und wie :func:`radonlab.device.bluetooth.parse_history_v1`. Bei den Urlaubsdaten stimmen
so alle 143 Werte mit dem Export überein, mit ``values_bq_m3`` nur 68.

Die Ausgaben stammen von einem RadonEYE RD200; das Modell steht darum in den Metadaten, damit die
Sättigungsgrenze des RD200 (3696 Bq/m³) gilt.
"""

from __future__ import annotations

import ast
import json

from radonlab.core.errors import EmptyMeasurementError, FormatError, NotAMeasurementError
from radonlab.core.series import Series

HISTORY_STEP_S = 3600.0


def parse_module_dump(text: str, name: str) -> Series:
    """Liest eine gespeicherte Historie.

    Args:
        text: Dateiinhalt.
        name: Name der Messreihe.

    Returns:
        Messreihe in Bq/m³ ohne Zeitanker.

    Raises:
        NotAMeasurementError: Es ist eine Statusausgabe statt einer Historie.
        EmptyMeasurementError: Die Historie ist leer.
        FormatError: Der Inhalt ist nicht lesbar.
    """
    position = text.find("{")
    if position < 0:
        raise FormatError(f"{name}: Keine Modul-Ausgabe gefunden.")
    body = text[position:].strip()
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        try:
            data = ast.literal_eval(body)
        except (ValueError, SyntaxError) as error:
            raise FormatError(f"{name}: Modul-Ausgabe ist nicht lesbar: {error}") from None

    if not isinstance(data, dict) or "values_bq_m3" not in data:
        if isinstance(data, dict) and "serial" in data:
            raise NotAMeasurementError(
                f"{name}: Das ist eine Statusausgabe, keine Messreihe."
            )
        raise FormatError(f"{name}: Der Schlüssel values_bq_m3 fehlt.")
    if not data["values_bq_m3"]:
        raise EmptyMeasurementError(f"{name}: Die Historie enthält keine Messwerte.")
    values = data["values_bq_m3"]
    pci = data.get("values_pci_l")
    if isinstance(pci, list) and len(pci) == len(values):
        values = [round(value * 100) * 37 // 100 for value in pci]
    return Series(
        name, values, HISTORY_STEP_S, metadata={"format": "radoneye-history", "model": "RD200"}
    )
