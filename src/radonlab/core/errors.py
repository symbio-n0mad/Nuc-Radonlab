"""Eigene Fehlerklassen, damit CLI und Oberfläche sie gezielt abfangen können."""


class RadonlabError(Exception):
    """Basisklasse aller erwarteten Fehler. Der Text ist für Anwender gedacht."""


class FormatError(RadonlabError):
    """Eine Datei hat ein unbekanntes oder fehlerhaftes Format."""


class EmptyMeasurementError(FormatError):
    """Eine Datei wurde erkannt, enthält aber keine Messwerte.

    Attributes:
        start, end: In der Datei gefundene Zeitangaben (mit Zeitzone) oder ``None``. Eine solche
            Datei kann als Zeitraum-Notiz ins Tagebuch übernommen werden.
    """

    def __init__(self, message: str, start=None, end=None) -> None:
        super().__init__(message)
        self.start, self.end = start, end


class NotAMeasurementError(FormatError):
    """Eine Datei ist gültig, enthält aber etwas anderes als eine Messreihe."""
