"""Reiter „Anstieg“ und „Lüften“ (siehe :mod:`radonlab.physics.buildup`,
:mod:`radonlab.physics.ventilation` und :mod:`radonlab.physics.room`)."""

from __future__ import annotations

import pandas as pd
from PySide6.QtWidgets import QCheckBox, QComboBox, QLabel, QLineEdit, QPushButton

from radonlab.cli.room import (
    derived_series,
    describe_buildup,
    describe_derived,
    describe_ventilation,
    parse_volume_m3,
)
from radonlab.core.errors import RadonlabError
from radonlab.core.i18n import tr
from radonlab.core.series import Series
from radonlab.core.units import BQ_M3, convert
from radonlab.gui.analysis_tabs import AnalysisTab, Job, WindowTab, _combo, _number
from radonlab.io.session import Event
from radonlab.physics.buildup import BuildupOptions, SourceResult, fit_buildup, source_from_buildup
from radonlab.physics.room import DEFAULT_FILTER_H
from radonlab.physics.ventilation import VentilationSummary, detect_ventilation
from radonlab.plotting.room_spec import buildup_spec, ventilation_spec
from radonlab.plotting.spec import AnySpec, stacked_timeseries_spec


class BuildupTab(WindowTab):
    """Anstieg der ausgewählten Reihe: Raum nach dem Lüften oder Gefäß mit Quelle.

    Das letzte Ergebnis steht in :attr:`last` bereit, damit Lüftungsrechner und Reiter „Lüften“
    Quellstärke und Luftwechsel übernehmen können.
    """

    task_key = "buildup"

    def build_controls(self) -> None:
        self.start = self.add_control("fit_start", QLineEdit())
        self.end = self.add_control("fit_end", QLineEdit())
        for edit in (self.start, self.end):
            edit.setMaximumWidth(70)
        self.auto_button = QPushButton()
        self.auto_button.clicked.connect(self.reset_window)
        self.controls.addWidget(self.auto_button)
        self.thoron = self.add_control("thoron", QComboBox())
        self.thoron_fraction = QLineEdit()
        self.thoron_fraction.setMaximumWidth(50)
        self.thoron_fraction.setPlaceholderText("0.1")
        self.thoron_fraction.editingFinished.connect(self.mark_dirty)
        self.controls.addWidget(self.thoron_fraction)
        self.log = QCheckBox()
        self.log.toggled.connect(self.mark_dirty)
        self.controls.addWidget(self.log)
        self.controls.addStretch(1)
        self.kind = self.add_control("buildup_kind", QComboBox(), second_row=True)
        self.volume = self.add_control("buildup_volume", QLineEdit(), second_row=True)
        self.ambient = self.add_control("ambient", QLineEdit(), second_row=True)
        for edit in (self.volume, self.ambient):
            edit.setMaximumWidth(70)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.controls_second.addWidget(self.hint)
        self.controls_second.addStretch(1)
        self.thoron.currentIndexChanged.connect(self._enable)
        self.kind.currentIndexChanged.connect(self._enable)
        self.last: tuple[SourceResult, str] | None = None

    def translate_controls(self, lang: str) -> None:
        _combo([("none", "thoron_none"), ("unknown", "thoron_unknown"),
                ("known", "thoron_known")], lang, self.thoron)
        _combo([("room", "kind_room"), ("vessel", "kind_vessel")], lang, self.kind)
        for edit in (self.start, self.end):
            edit.setPlaceholderText(tr("auto", lang))
        self.auto_button.setText(tr("auto_window", lang))
        self.log.setText(tr("log_axis", lang))
        self.hint.setText(tr("buildup_hint", lang))
        self.ambient.setPlaceholderText(self.settings.unit)
        self._enable()

    def _enable(self, *_args) -> None:
        self.thoron_fraction.setEnabled(self.thoron.currentData() == "known")
        self.volume.setPlaceholderText("m³" if self.kind.currentData() == "room" else "L")

    def prepare(self) -> Job:
        lang, unit = self.settings.language, self.settings.unit
        series = self.current().series
        kind = self.kind.currentData()
        ambient = _number(self.ambient.text())
        ambient = None if ambient is None else float(convert(ambient, unit, BQ_M3))
        volume = None
        if self.volume.text().strip():
            volume = parse_volume_m3(self.volume.text(), "m3" if kind == "room" else "l")
        options = BuildupOptions(
            start_h=_number(self.start.text()), end_h=_number(self.end.text()),
            thoron=self.thoron.currentData(),
            thoron_fraction=_number(self.thoron_fraction.text()) or 0.0,
        )
        log = self.log.isChecked()

        def job() -> tuple[AnySpec, str]:
            result = fit_buildup(series, options)
            source = source_from_buildup(result, ambient, volume)
            self.last = (source, kind)
            text = "\n".join(describe_buildup(result, source, kind, unit, lang))
            return buildup_spec(series, result, unit, lang, log=log), text

        return job


class VentilationTab(AnalysisTab):
    """Lüftungen erkennen, Luftwechsel (BfS-Formel 3) oder Quellstärke als Zeitreihe.

    Erkannte Lüftungen lassen sich ins Tagebuch übernehmen, abgeleitete Zeitreihen als neue
    Messreihe anlegen.
    """

    task_key = "ventilation"

    def build_controls(self) -> None:
        self.mode = self.add_control("vent_mode", QComboBox())
        self.min_drop = self.add_control("vent_min_drop", QLineEdit("25"))
        self.min_drop.setMaximumWidth(45)
        self.ambient = self.add_control("ambient", QLineEdit("0"))
        self.ambient.setMaximumWidth(60)
        self.value = self.add_control("vent_value", QLineEdit())
        self.value.setMaximumWidth(70)
        self.filter = self.add_control("vent_filter", QLineEdit(f"{DEFAULT_FILTER_H:g}"))
        self.filter.setMaximumWidth(45)
        self.diary_button = QPushButton()
        self.diary_button.clicked.connect(self.add_to_diary)
        self.series_button = QPushButton()
        self.series_button.clicked.connect(self.add_as_series)
        self.controls.addWidget(self.diary_button)
        self.controls.addWidget(self.series_button)
        self.controls.addStretch(1)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        #: Ansicht, für die der Text im Wertfeld gilt (Quellstärke oder Luftwechsel).
        self._value_mode: str | None = None
        self.value.textEdited.connect(self._value_edited)
        self.last_summary: VentilationSummary | None = None
        self.last_derived: Series | None = None
        #: Liefert ``(SourceResult, art)`` aus dem Reiter „Anstieg“ oder ``None``.
        self.suggest = lambda: None

    def translate_controls(self, lang: str) -> None:
        _combo([("events", "vent_mode_events"), ("exchange", "vent_mode_exchange"),
                ("source", "vent_mode_source")], lang, self.mode)
        self.diary_button.setText(tr("vent_to_diary", lang))
        self.series_button.setText(tr("vent_as_series", lang))
        self._enable()

    def _enable(self, *_args) -> None:
        lang, mode = self.settings.language, self.mode.currentData()
        self.labels["vent_value"].setText(tr("vent_value_source" if mode == "exchange"
                                             else "vent_value_exchange", lang))
        events = mode == "events"
        for widget in (self.min_drop, self.labels["vent_min_drop"], self.diary_button):
            widget.setVisible(events)
        for widget in (self.value, self.labels["vent_value"], self.filter,
                       self.labels["vent_filter"], self.series_button):
            widget.setVisible(not events)
        self.diary_button.setEnabled(self.last_summary is not None)
        self.series_button.setEnabled(self.last_derived is not None)

    def _value_edited(self, *_args) -> None:
        self._value_mode = self.mode.currentData()

    def _mode_changed(self, *_args) -> None:
        # Das Wertfeld heißt je nach Ansicht Quellstärke oder Luftwechsel. Ein Wert der anderen
        # Ansicht darf nicht stehen bleiben, sonst würde etwa Q = 16,5 Bq/(m³·h) als
        # k = 16,5 1/h gelesen.
        mode = self.mode.currentData()
        if mode != "events" and self._value_mode not in (None, mode):
            self.value.clear()
            self._value_mode = None
        self._enable()

    def _suggestion(self) -> SourceResult | None:
        suggestion = self.suggest()
        if suggestion is None or suggestion[1] != "room" or suggestion[0].exchange <= 0:
            return None
        return suggestion[0]

    def _suggested_value(self, mode: str) -> float | None:
        source = self._suggestion()
        if source is None:
            return None
        return source.source_per_volume if mode == "exchange" else source.exchange

    def prepare(self) -> Job:
        lang, unit, tz = self.settings.language, self.settings.unit, self.settings.tz
        series = self.current().series
        mode = self.mode.currentData()
        ambient = float(convert(_number(self.ambient.text()) or 0.0, unit, BQ_M3))
        self.last_summary = self.last_derived = None
        self._enable()
        if mode == "events":
            min_drop = (_number(self.min_drop.text()) or 25.0) / 100
            events = list(self.workspace.events)

            def events_job() -> tuple[AnySpec, str]:
                summary = detect_ventilation(series, min_drop, ambient=ambient, tz=tz)
                self.last_summary = summary
                lines = describe_ventilation(summary, unit, lang, tz)
                return ventilation_spec(series, summary, unit, tz, lang, events), "\n".join(lines)

            return events_job
        value = _number(self.value.text())
        if value is None:
            value = self._suggested_value(mode)
            if value is None:
                raise RadonlabError(tr("vent_value_needed", lang))
            self.value.setText(f"{value:.4g}")
            # Die übernommene Quellstärke gilt nur mit der Außenkonzentration des Anstiegs.
            source_result = self._suggestion()
            ambient = source_result.ambient
            self.ambient.setText(f"{float(convert(ambient, BQ_M3, unit)):.4g}")
        self._value_mode = mode
        filter_h = _number(self.filter.text()) or DEFAULT_FILTER_H
        source, exchange = (value, None) if mode == "exchange" else (None, value)
        label = tr("title_airchange" if mode == "exchange" else "title_source_series", lang)

        def series_job() -> tuple[AnySpec, str]:
            derived = derived_series(series, source, exchange, ambient, filter_h)
            self.last_derived = derived
            spec = stacked_timeseries_spec([series, derived], unit, tz, lang=lang)
            return spec, describe_derived(derived, label, filter_h, lang)

        return series_job

    def _show(self, result) -> None:
        super()._show(result)
        self._enable()

    def add_to_diary(self) -> None:
        """Übernimmt erkannte Lüftungen als Tagebuch-Einträge (ohne Doppelte)."""
        summary, lang = self.last_summary, self.settings.language
        if summary is None:
            return
        category = tr("vent_category", lang)
        existing = {(event.start, event.category) for event in self.workspace.events}
        added = 0
        for event in summary.events:
            if event.time is None:
                continue
            start = pd.Timestamp(event.time)
            if (start, category) in existing:
                continue
            text = tr("vent_diary_text", lang, pre=event.pre_level, trough=event.trough)
            self.workspace.add_event(Event(start=start, category=category, text=text))
            added += 1
        self.summary.setText(self.summary.text() + "\n" + tr("vent_added", lang, n=added))

    def add_as_series(self) -> None:
        """Legt die abgeleitete Zeitreihe als neue Messreihe an."""
        if self.last_derived is not None:
            self.workspace.add_series(self.last_derived)
