# -*- coding: utf-8 -*-
"""概览页：下班倒计时、快捷开关、今日安排、天气与跨屏状态。"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.autostart import is_autostart_enabled, set_autostart
from app.i18n import tr, weekday_name
from app.ui.components import (
    Card,
    ProgressRing,
    Row,
    Switch,
    button,
    status_color,
)
from app.ui.pages import BasePage
from app.ui.theme import ACCENT, TEXT, TEXT_DIM, TEXT_FAINT


class DashboardPage(BasePage):
    def __init__(self, ctx) -> None:  # noqa: ANN001
        super().__init__(ctx)
        self._build_hero()
        self._build_quick()
        self._build_row()
        self._build_link()
        self.add_stretch()
        self.refresh()

    # ------------------------------------------------------------------ #
    def _build_hero(self) -> None:
        card = Card(tr("dash_hero_title"), "", "timer")
        body = QHBoxLayout()
        body.setSpacing(24)

        left = QVBoxLayout()
        left.setSpacing(6)
        self.countdown = QLabel("00:00:00", self)
        self.countdown.setStyleSheet(f"color: {TEXT}; font-size: 44px; font-weight: 700;")
        left.addWidget(self.countdown)
        self.sub_label = QLabel("", self)
        self.sub_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 13px;")
        left.addWidget(self.sub_label)
        self.next_label = QLabel("", self)
        self.next_label.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
        left.addWidget(self.next_label)
        body.addLayout(left, 1)

        self.ring = ProgressRing(0.0, 116, 10, ACCENT, self)
        body.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignVCenter)
        card.add_layout(body)
        self.add(card)

    def _build_quick(self) -> None:
        card = Card(tr("dash_quick"), "", "zap")
        grid = QGridLayout()
        grid.setSpacing(12)
        self.switch_reminder = Switch(bool(self.cfg.get("reminder.paused", False)) is False)
        self.switch_reminder.toggled.connect(self._on_reminder_toggled)
        self.switch_widget = Switch(bool(self.cfg.get("widget.enabled", True)))
        self.switch_widget.toggled.connect(lambda v: self.write("widget.enabled", bool(v)))
        self.switch_link = Switch(bool(self.cfg.get("link.enabled", False)))
        self.switch_link.toggled.connect(self._on_link_toggled)
        self.switch_autostart = Switch(is_autostart_enabled())
        self.switch_autostart.toggled.connect(self._on_autostart_toggled)

        items = [
            (tr("reminder_working"), "bell", self.switch_reminder),
            (tr("tray_widget"), "paw", self.switch_widget),
            (tr("tray_link"), "link", self.switch_link),
            (tr("sys_autostart"), "power", self.switch_autostart),
        ]
        for index, (title, icon_name, switch) in enumerate(items):
            row = Row(title, icon_name=icon_name)
            row.add(switch)
            grid.addWidget(row, index // 2, index % 2)
        card.add_layout(grid)
        self.add(card)

    def _build_row(self) -> None:
        container = QHBoxLayout()
        container.setSpacing(16)

        schedule_card = Card(tr("dash_schedule"), "", "calendar")
        self.schedule_summary = QLabel("", schedule_card)
        self.schedule_summary.setWordWrap(True)
        self.schedule_summary.setStyleSheet(f"color: {TEXT_DIM}; font-size: 13px;")
        schedule_card.add(self.schedule_summary)
        self.days_label = QLabel("", schedule_card)
        self.days_label.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
        schedule_card.add(self.days_label)
        container.addWidget(schedule_card, 1)

        weather_card = Card(tr("dash_weather"), "", "cloud-rain")
        self.weather_label = QLabel("", weather_card)
        self.weather_label.setWordWrap(True)
        self.weather_label.setStyleSheet(f"color: {TEXT}; font-size: 15px; font-weight: 600;")
        weather_card.add(self.weather_label)
        self.weather_sub = QLabel("", weather_card)
        self.weather_sub.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
        weather_card.add(self.weather_sub)
        refresh_btn = button(tr("refresh"), "ghost", "refresh", weather_card)
        refresh_btn.clicked.connect(self._refresh_weather)
        weather_card.header_extra.addWidget(refresh_btn)
        container.addWidget(weather_card, 1)

        wrapper = QWidget(self)
        wrapper.setLayout(container)
        self.add(wrapper)

    def _build_link(self) -> None:
        card = Card(tr("dash_link_card"), tr("link_sub"), "link")
        row = QHBoxLayout()
        row.setSpacing(16)
        self.link_state = QLabel(tr("link_status_idle"), card)
        self.link_state.setStyleSheet(f"color: {TEXT}; font-size: 15px; font-weight: 600;")
        row.addWidget(self.link_state)
        self.link_detail = QLabel("", card)
        self.link_detail.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        row.addWidget(self.link_detail)
        row.addStretch(1)
        open_btn = button(tr("nav_link"), "ghost", "chevron-right", card)
        open_btn.clicked.connect(lambda: self.ctx.window.switch_page("link"))
        row.addWidget(open_btn)
        card.add_layout(row)
        self.add(card)

    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        self.switch_reminder.setChecked(not bool(self.cfg.get("reminder.paused", False)))
        self.switch_widget.setChecked(bool(self.cfg.get("widget.enabled", True)))
        self.switch_link.setChecked(bool(self.cfg.get("link.enabled", False)))
        self.switch_autostart.setChecked(is_autostart_enabled())

        times = self.cfg.get("reminder.times", [])
        days = self.cfg.get("reminder.workdays", [])
        self.schedule_summary.setText(" · ".join(times) if times else tr("reminder_none"))
        self.days_label.setText("、".join(weekday_name(d) for d in days) if days else tr("none"))
        self._refresh_weather_label()
        self._refresh_link()
        self.tick()

    def tick(self) -> None:
        if self.ctx.scheduler is None:
            return
        try:
            status = self.ctx.scheduler.status()
            self.countdown.setText(status.countdown_text)
            self.sub_label.setText(status.sub_text)
            self.ring.setValue(float(status.progress))
            self.ring.setText(f"{int(round(status.progress * 100))}%")
            self.next_label.setText(f"{tr('reminder_next')}：{self.ctx.scheduler.next_description()}")
        except Exception:  # noqa: BLE001
            pass

    def on_config_changed(self) -> None:
        self.switch_widget.setChecked(bool(self.cfg.get("widget.enabled", True)))
        self.switch_link.setChecked(bool(self.cfg.get("link.enabled", False)))
        self._refresh_link()

    # ------------------------------------------------------------------ #
    def _refresh_weather(self) -> None:
        if self.ctx.weather is not None:
            try:
                self.ctx.weather.refresh()
            except Exception:  # noqa: BLE001
                pass
        self._refresh_weather_label()

    def _refresh_weather_label(self) -> None:
        data = self.ctx.weather.snapshot() if self.ctx.weather is not None else {}
        if not data:
            self.weather_label.setText(tr("unknown"))
            self.weather_sub.setText("")
            return
        self.weather_label.setText(f"{data.get('city', '')} {data.get('type', '')} {data.get('temp', '')}".strip())
        high, low = data.get("high"), data.get("low")
        if high is not None and low is not None:
            self.weather_sub.setText(f"{low}℃ ~ {high}℃")
        else:
            self.weather_sub.setText("")

    def _refresh_link(self) -> None:
        link = self.ctx.link
        if link is None:
            self.link_state.setText(tr("link_status_idle"))
            return
        state = link.state
        self.link_state.setText({
            "idle": tr("link_status_idle"),
            "waiting": tr("link_status_waiting"),
            "connecting": tr("link_status_connecting"),
            "connected": tr("link_status_connected"),
            "error": tr("link_status_error"),
        }.get(state, state))
        self.link_state.setStyleSheet(
            f"color: {status_color(state)}; font-size: 15px; font-weight: 600;"
        )
        peer = link.peer or {}
        parts = []
        if peer:
            parts.append(peer.get("name", ""))
        if link.mode != "local":
            parts.append(f"mode={link.mode}")
        self.link_detail.setText(" · ".join(p for p in parts if p))

    # ------------------------------------------------------------------ #
    def _on_reminder_toggled(self, enabled: bool) -> None:
        self.write("reminder.paused", not bool(enabled))

    def _on_link_toggled(self, enabled: bool) -> None:
        self.write("link.enabled", bool(enabled))
        if self.ctx.link is not None:
            if enabled:
                self.ctx.link.start()
            else:
                self.ctx.link.stop()

    def _on_autostart_toggled(self, enabled: bool) -> None:
        if set_autostart(bool(enabled)):
            self.write("system.autostart", bool(enabled))
        else:
            self.switch_autostart.setChecked(not enabled)
