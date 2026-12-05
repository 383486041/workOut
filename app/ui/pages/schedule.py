# -*- coding: utf-8 -*-
"""提醒页：时间点、工作日、提醒行为与文案。"""
from __future__ import annotations

from PyQt6.QtCore import QTime
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QSpinBox,
    QTimeEdit,
)

from app.config import normalize_times, normalize_workdays
from app.i18n import tr, weekday_name
from app.ui.components import Card, Chip, Row, Switch, button
from app.ui.pages import BasePage
from app.ui.theme import DANGER, TEXT_DIM

QUICK_TIMES = ("17:30", "17:55", "18:00", "18:30", "19:00", "20:00")


class SchedulePage(BasePage):
    def __init__(self, ctx) -> None:  # noqa: ANN001
        super().__init__(ctx)
        self._build_times()
        self._build_days()
        self._build_behavior()
        self._build_content()
        self.add_stretch()
        self.refresh()

    # ------------------------------------------------------------------ #
    def _build_times(self) -> None:
        card = Card(tr("sched_times"), tr("sched_times_sub"), "clock")

        quick = QHBoxLayout()
        quick.setSpacing(8)
        quick.addWidget(QLabel(tr("default") + "：", card))
        for value in QUICK_TIMES:
            chip = Chip(value, False, card)
            chip.clicked.connect(lambda _c=False, v=value: self._add_time(v))
            quick.addWidget(chip)
        quick.addStretch(1)
        card.add_layout(quick)

        add_row = QHBoxLayout()
        add_row.setSpacing(10)
        self.time_edit = QTimeEdit(QTime(18, 0), card)
        self.time_edit.setDisplayFormat("HH:mm")
        self.time_edit.setFixedWidth(110)
        add_row.addWidget(self.time_edit)
        add_btn = button(tr("add"), "primary", "plus", card)
        add_btn.clicked.connect(lambda: self._add_time(self.time_edit.time().toString("HH:mm")))
        add_row.addWidget(add_btn)
        remove_btn = button(tr("remove"), "ghost", "trash", card)
        remove_btn.clicked.connect(self._remove_selected)
        add_row.addWidget(remove_btn)
        add_row.addStretch(1)
        card.add_layout(add_row)

        self.time_list = QListWidget(card)
        self.time_list.setFixedHeight(160)
        card.add(self.time_list)
        self.add(card)

    def _build_days(self) -> None:
        card = Card(tr("sched_days"), tr("sched_days_sub"), "calendar")
        presets = QHBoxLayout()
        presets.setSpacing(8)
        for text, days in (
            (tr("preset_workdays"), [0, 1, 2, 3, 4]),
            (tr("preset_all"), [0, 1, 2, 3, 4, 5, 6]),
            (tr("preset_weekend"), [5, 6]),
        ):
            btn = button(text, "ghost", "", card)
            btn.clicked.connect(lambda _c=False, d=days: self._set_days(d))
            presets.addWidget(btn)
        presets.addStretch(1)
        card.add_layout(presets)

        chips_row = QHBoxLayout()
        chips_row.setSpacing(8)
        self.day_chips = []
        for index in range(7):
            chip = Chip(weekday_name(index), False, card)
            chip.toggled.connect(lambda _c=False: self._on_day_toggled())
            chips_row.addWidget(chip)
            self.day_chips.append(chip)
        chips_row.addStretch(1)
        card.add_layout(chips_row)
        self.add(card)

    def _build_behavior(self) -> None:
        card = Card(tr("sched_behavior"), "", "sliders")

        self.spin_snooze = QSpinBox(card)
        self.spin_snooze.setRange(1, 120)
        self.spin_snooze.setSuffix(" min")
        self.spin_snooze.valueChanged.connect(lambda v: self.write("reminder.snooze_minutes", int(v)))
        row = Row(tr("sched_snooze"))
        row.add(self.spin_snooze)
        card.add(row)

        self.switch_sound = Switch(bool(self.cfg.get("reminder.sound", True)))
        self.switch_sound.toggled.connect(lambda v: self.write("reminder.sound", bool(v)))
        row = Row(tr("sched_sound"))
        row.add(self.switch_sound)
        card.add(row)

        self.spin_auto_close = QSpinBox(card)
        self.spin_auto_close.setRange(0, 3600)
        self.spin_auto_close.setSuffix(" s")
        self.spin_auto_close.valueChanged.connect(lambda v: self.write("reminder.auto_close_seconds", int(v)))
        row = Row(tr("sched_auto_close"))
        row.add(self.spin_auto_close)
        card.add(row)

        self.time_start = QTimeEdit(QTime(9, 0), card)
        self.time_start.setDisplayFormat("HH:mm")
        self.time_start.setFixedWidth(110)
        self.time_start.timeChanged.connect(
            lambda t: self.write("reminder.work_start", t.toString("HH:mm"))
        )
        row = Row(tr("sched_work_start"))
        row.add(self.time_start)
        card.add(row)

        self.switch_clock = Switch(bool(self.cfg.get("reminder.show_clock", True)))
        self.switch_clock.toggled.connect(lambda v: self.write("reminder.show_clock", bool(v)))
        row = Row(tr("sched_show_clock"))
        row.add(self.switch_clock)
        card.add(row)

        self.add(card)

    def _build_content(self) -> None:
        card = Card(tr("sched_content"), "", "file")
        self.edit_title = QLineEdit(card)
        self.edit_title.textChanged.connect(lambda t: self.write("reminder.title", t))
        row = Row(tr("sched_title"))
        row.add(self.edit_title)
        card.add(row)

        self.edit_subtitle = QPlainTextEdit(card)
        self.edit_subtitle.setFixedHeight(84)
        self.edit_subtitle.textChanged.connect(
            lambda: self.write("reminder.subtitle", self.edit_subtitle.toPlainText())
        )
        label = QLabel(tr("sched_subtitle"), card)
        label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        card.add(label)
        card.add(self.edit_subtitle)
        self.add(card)

    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        self._reload_times()
        days = self.cfg.get("reminder.workdays", [])
        for index, chip in enumerate(self.day_chips):
            chip.blockSignals(True)
            chip.setChecked(index in days)
            chip.blockSignals(False)
        self.spin_snooze.blockSignals(True)
        self.spin_snooze.setValue(int(self.cfg.get("reminder.snooze_minutes", 5) or 5))
        self.spin_snooze.blockSignals(False)
        self.spin_auto_close.blockSignals(True)
        self.spin_auto_close.setValue(int(self.cfg.get("reminder.auto_close_seconds", 0) or 0))
        self.spin_auto_close.blockSignals(False)
        self.switch_sound.setChecked(bool(self.cfg.get("reminder.sound", True)))
        self.switch_clock.setChecked(bool(self.cfg.get("reminder.show_clock", True)))
        start = str(self.cfg.get("reminder.work_start", "09:00") or "09:00")
        try:
            hour, minute = start.split(":")
            self.time_start.blockSignals(True)
            self.time_start.setTime(QTime(int(hour), int(minute)))
            self.time_start.blockSignals(False)
        except Exception:  # noqa: BLE001
            pass
        self.edit_title.blockSignals(True)
        self.edit_title.setText(str(self.cfg.get("reminder.title", "")))
        self.edit_title.blockSignals(False)
        self.edit_subtitle.blockSignals(True)
        self.edit_subtitle.setPlainText(str(self.cfg.get("reminder.subtitle", "")))
        self.edit_subtitle.blockSignals(False)

    def _reload_times(self) -> None:
        self.time_list.clear()
        for value in self.cfg.get("reminder.times", []):
            item = QListWidgetItem(value)
            self.time_list.addItem(item)

    # ------------------------------------------------------------------ #
    def _add_time(self, value: str) -> None:
        times = normalize_times(list(self.cfg.get("reminder.times", [])) + [value])
        if not times:
            return
        self.write("reminder.times", times)
        self._reload_times()

    def _remove_selected(self) -> None:
        row = self.time_list.currentRow()
        times = list(self.cfg.get("reminder.times", []))
        if row < 0 or row >= len(times):
            return
        if len(times) <= 1:
            self.ctx.notify(tr("app_name"), tr("reminder_none"), "alert", DANGER)
            return
        times.pop(row)
        self.write("reminder.times", normalize_times(times))
        self._reload_times()

    def _set_days(self, days) -> None:  # noqa: ANN001
        self.write("reminder.workdays", normalize_workdays(days))
        self.refresh()

    def _on_day_toggled(self) -> None:
        days = [index for index, chip in enumerate(self.day_chips) if chip.isChecked()]
        self.write("reminder.workdays", normalize_workdays(days))
