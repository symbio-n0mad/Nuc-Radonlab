"""Eigene Fehlerklassen, damit CLI und Oberfläche sie gezielt abfangen können."""


class RadonlabError(Exception):
    """Basisklasse aller erwarteten Fehler. Der Text ist für Anwender gedacht."""


class FormatError(RadonlabError):
    """Eine Datei hat ein unbekanntes oder fehlerhaftes Format."""


class EmptyMeasurementError(FormatError):
    """Eine Datei wurde erkannt, enthält aber keine Messwerte."""


class NotAMeasurementError(FormatError):
    """Eine Datei ist gültig, enthält aber etwas anderes als eine Messreihe."""
