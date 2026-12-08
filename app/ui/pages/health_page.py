# -*- coding: utf-8 -*-
"""健康页：身体水分状态、久坐与喝水。"""
from __future__ import annotations

import datetime as dt
from typing import Dict

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app.health import (
    ACTIVITY_LABELS,
    SEX_LABELS,
    format_ml,
)
from app.ui.body_art import BodyVessel, DrinkTimeline, MiniSparkline
from app.ui.components import (
    Card,
    ProgressRing,
    Row,
    Slider,
    Switch,
    button,
    icon_pixmap,
    remember_icon,
)
from app.ui.pages import BasePage
from app.ui.theme import ACCENT, ACCENT_2, SUCCESS, TEXT, TEXT_DIM, TEXT_FAINT, WARNING

SCORE_ITEMS = [
    ("hydration", "水分", "cloud-rain"),
    ("sedentary", "久坐", "timer"),
    ("focus", "专注力", "zap"),
    ("metabolism", "代谢", "sparkles"),
]


class HealthPage(BasePage):
    def __init__(self, ctx) -> None:  # noqa: ANN001
        super().__init__(ctx)
        self._health = getattr(ctx, "health", None)
        self._snapshot: Dict[str, object] = {}
        self._build_hero()
        self._build_scores()
        self._build_timeline()
        self._build_sit()
        self._build_water()
        self._build_profile()
        self._build_advice()
        self.add_stretch()
        if self._health is not None:
            try:
                self._health.updated.connect(self._on_updated)
            except Exception:  # noqa: BLE001
                pass
        self.refresh()

    # ------------------------------------------------------------------ #
    # 构建
    # ------------------------------------------------------------------ #
    def _build_hero(self) -> None:
        card = Card("身体状态", "基于体重、活动量、环境温度与今日摄入的水分评估", "paw")
        row = QHBoxLayout()
        row.setSpacing(28)

        self.vessel = BodyVessel("body", card)
        self.vessel.setFixedSize(230, 380)
        row.addWidget(self.vessel, 0, Qt.AlignmentFlag.AlignVCenter)

        right = QVBoxLayout()
        right.setSpacing(10)

        self.level_label = QLabel("评估中…", card)
        self.level_label.setStyleSheet(f"color: {ACCENT_2}; font-size: 13px; font-weight: 700; letter-spacing: 2px;")
        right.addWidget(self.level_label)

        self.pct_label = QLabel("0.0%", card)
        self.pct_label.setStyleSheet(f"color: {TEXT}; font-size: 46px; font-weight: 800;")
        right.addWidget(self.pct_label)
        self.pct_caption = QLabel("身体缺水比例", card)
        self.pct_caption.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
        right.addWidget(self.pct_caption)

        stats = QHBoxLayout()
        stats.setSpacing(22)
        self.stat_intake = self._stat_widget(card, "今日摄入")
        self.stat_goal = self._stat_widget(card, "每日目标")
        self.stat_left = self._stat_widget(card, "还需")
        self.stat_last = self._stat_widget(card, "上次喝水")
        for widget in (self.stat_intake, self.stat_goal, self.stat_left, self.stat_last):
            stats.addWidget(widget)
        stats.addStretch(1)
        right.addLayout(stats)

        self.advice_label = QLabel("", card)
        self.advice_label.setWordWrap(True)
        self.advice_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 13px;")
        right.addWidget(self.advice_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        drink_btn = button("+250 ml", "primary", "check", card)
        drink_btn.clicked.connect(lambda: self._drink(250))
        buttons.addWidget(drink_btn)
        for ml in (150, 500):
            chip = button(f"+{ml} ml", "ghost", "", card)
            chip.clicked.connect(lambda _c=False, value=ml: self._drink(value))
            buttons.addWidget(chip)
        custom_btn = button("自定义…", "ghost", "plus", card)
        custom_btn.clicked.connect(self._custom_drink)
        buttons.addWidget(custom_btn)
        stand_btn = button("已起身", "ghost", "arrow-up", card)
        stand_btn.clicked.connect(self._stand)
        buttons.addWidget(stand_btn)
        buttons.addStretch(1)
        right.addLayout(buttons)
        right.addStretch(1)

        row.addLayout(right, 1)
        card.add_layout(row)
        self.add(card)

    def _stat_widget(self, parent, title: str):  # noqa: ANN001
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        value = QLabel("—", widget)
        value.setStyleSheet(f"color: {TEXT}; font-size: 17px; font-weight: 700;")
        caption = QLabel(title, widget)
        caption.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 11px;")
        layout.addWidget(value)
        layout.addWidget(caption)
        widget.value_label = value  # type: ignore[attr-defined]
        return widget

    def _build_scores(self) -> None:
        card = Card("状态评分", "水分、久坐、专注力与代谢的综合估算", "sparkles")
        grid = QGridLayout()
        grid.setSpacing(16)
        self.score_rings: Dict[str, ProgressRing] = {}
        for index, (key, label, icon_name) in enumerate(SCORE_ITEMS):
            box = QWidget(card)
            layout = QHBoxLayout(box)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(12)
            ring = ProgressRing(0.0, 62, 6, ACCENT, box)
            layout.addWidget(ring)
            text_box = QVBoxLayout()
            text_box.setSpacing(2)
            title = QLabel(label, box)
            title.setStyleSheet(f"color: {TEXT}; font-size: 13px; font-weight: 600;")
            icon_label = QLabel(box)
            icon_label.setPixmap(icon_pixmap(icon_name, TEXT_FAINT, 14))
            remember_icon(icon_label, icon_name, TEXT_FAINT, 14)
            head = QHBoxLayout()
            head.setSpacing(6)
            head.addWidget(title)
            head.addWidget(icon_label)
            head.addStretch(1)
            text_box.addLayout(head)
            self.score_rings[key] = ring
            score_label = QLabel("—", box)
            score_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
            text_box.addWidget(score_label)
            ring.setProperty("score_label", score_label)
            layout.addLayout(text_box, 1)
            grid.addWidget(box, index // 2, index % 2)
        card.add_layout(grid)
        self.add(card)

    def _build_timeline(self) -> None:
        card = Card("今日时间轴", "柱状为每小时饮水，绿色圆点为起身记录", "calendar")
        self.timeline = DrinkTimeline(card)
        card.add(self.timeline)

        row = QHBoxLayout()
        row.setSpacing(22)
        self.stat_rate = self._stat_widget(card, "目标完成率")
        self.stat_stands = self._stat_widget(card, "起身次数")
        self.stat_streak = self._stat_widget(card, "连续达标")
        for widget in (self.stat_rate, self.stat_stands, self.stat_streak):
            row.addWidget(widget)
        row.addStretch(1)
        spark_box = QVBoxLayout()
        spark_box.setSpacing(2)
        spark_title = QLabel("近 30 天饮水趋势", card)
        spark_title.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 11px;")
        self.sparkline = MiniSparkline(card)
        self.sparkline.setFixedWidth(200)
        spark_box.addWidget(spark_title)
        spark_box.addWidget(self.sparkline)
        row.addLayout(spark_box)
        card.add_layout(row)
        self.add(card)

    def _build_sit(self) -> None:
        card = Card("久坐提醒", "连续久坐达到设定时长后提醒起身；长时间无操作会自动判定为已起身", "timer")
        self.switch_sit = Switch(bool(self.cfg.get("health.sit_reminder", True)))
        self.switch_sit.toggled.connect(lambda v: self.write("health.sit_reminder", bool(v)))
        row = Row("启用久坐提醒")
        row.add(self.switch_sit)
        card.add(row)

        self.slider_sit = Slider(5, 120, 45, card)
        self.slider_sit.valueChanged.connect(lambda v: self.write("health.sit_interval_min", int(v)))
        self.sit_value = QLabel("45 分钟", card)
        self.sit_value.setFixedWidth(72)
        self.sit_value.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        row = Row("提醒间隔")
        row.add(self.slider_sit)
        row.add(self.sit_value)
        card.add(row)

        self.switch_away = Switch(bool(self.cfg.get("health.auto_away_reset", True)))
        self.switch_away.toggled.connect(lambda v: self.write("health.auto_away_reset", bool(v)))
        row = Row("离开座位自动重置", "3 分钟无键鼠输入视为已起身")
        row.add(self.switch_away)
        card.add(row)

        status = QHBoxLayout()
        status.setSpacing(14)
        self.sit_now = QLabel("已久坐 0 分钟", card)
        self.sit_now.setStyleSheet(f"color: {TEXT}; font-size: 15px; font-weight: 700;")
        status.addWidget(self.sit_now)
        self.sit_next = QLabel("", card)
        self.sit_next.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        status.addWidget(self.sit_next)
        status.addStretch(1)
        stand_btn = button("已起身", "primary", "arrow-up", card)
        stand_btn.clicked.connect(self._stand)
        status.addWidget(stand_btn)
        snooze_btn = button("再坐 10 分钟", "ghost", "timer", card)
        snooze_btn.clicked.connect(lambda: self._snooze_sit(10))
        status.addWidget(snooze_btn)
        card.add_layout(status)
        self.add(card)

    def _build_water(self) -> None:
        card = Card("喝水提醒", "按间隔提醒，达标后自动停止打扰", "cloud-rain")
        self.switch_water = Switch(bool(self.cfg.get("health.water_reminder", True)))
        self.switch_water.toggled.connect(lambda v: self.write("health.water_reminder", bool(v)))
        row = Row("启用喝水提醒")
        row.add(self.switch_water)
        card.add(row)

        self.slider_water = Slider(10, 180, 60, card)
        self.slider_water.valueChanged.connect(lambda v: self.write("health.water_interval_min", int(v)))
        self.water_value = QLabel("60 分钟", card)
        self.water_value.setFixedWidth(72)
        self.water_value.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        row = Row("提醒间隔")
        row.add(self.slider_water)
        row.add(self.water_value)
        card.add(row)

        quick = QHBoxLayout()
        quick.setSpacing(10)
        for ml in (150, 250, 500):
            chip = button(f"喝 {ml} ml", "ghost", "check", card)
            chip.clicked.connect(lambda _c=False, value=ml: self._drink(value))
            quick.addWidget(chip)
        quick.addStretch(1)
        card.add_layout(quick)
        self.add(card)

    def _build_profile(self) -> None:
        card = Card("身体档案", "用于估算每日需水量与总体液量", "paw")
        self.spin_weight = QDoubleSpinBox(card)
        self.spin_weight.setRange(25.0, 250.0)
        self.spin_weight.setSuffix(" kg")
        self.spin_weight.setDecimals(1)
        self.spin_weight.valueChanged.connect(lambda v: self.write("health.weight_kg", round(float(v), 1)))
        row = Row("体重")
        row.add(self.spin_weight)
        card.add(row)

        self.combo_sex = QComboBox(card)
        for key, label in SEX_LABELS.items():
            self.combo_sex.addItem(label, key)
        self.combo_sex.currentIndexChanged.connect(
            lambda _i: self.write("health.sex", str(self.combo_sex.currentData()))
        )
        row = Row("性别", "影响总体液量估算（男 60% / 女 55%）")
        row.add(self.combo_sex)
        card.add(row)

        self.combo_activity = QComboBox(card)
        for key, label in ACTIVITY_LABELS.items():
            self.combo_activity.addItem(label, key)
        self.combo_activity.currentIndexChanged.connect(
            lambda _i: self.write("health.activity", str(self.combo_activity.currentData()))
        )
        row = Row("活动量", "运动越多，需水量越高")
        row.add(self.combo_activity)
        card.add(row)

        self.need_label = QLabel("", card)
        self.need_label.setStyleSheet(f"color: {ACCENT_2}; font-size: 13px; font-weight: 600;")
        card.add(self.need_label)
        self.add(card)

    def _build_advice(self) -> None:
        card = Card("给你的建议", "", "info")
        self.advice_box = QVBoxLayout()
        self.advice_box.setSpacing(8)
        card.add_layout(self.advice_box)
        self.add(card)

    # ------------------------------------------------------------------ #
    # 刷新
    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        health = self.cfg.get("health", {}) or {}
        self.switch_sit.setChecked(bool(health.get("sit_reminder", True)))
        self.switch_water.setChecked(bool(health.get("water_reminder", True)))
        self.switch_away.setChecked(bool(health.get("auto_away_reset", True)))

        sit_interval = int(health.get("sit_interval_min", 45) or 45)
        self.slider_sit.blockSignals(True)
        self.slider_sit.setValue(sit_interval)
        self.slider_sit.blockSignals(False)
        self.sit_value.setText(f"{sit_interval} 分钟")

        water_interval = int(health.get("water_interval_min", 60) or 60)
        self.slider_water.blockSignals(True)
        self.slider_water.setValue(water_interval)
        self.slider_water.blockSignals(False)
        self.water_value.setText(f"{water_interval} 分钟")

        self.spin_weight.blockSignals(True)
        self.spin_weight.setValue(float(health.get("weight_kg", 62.0) or 62.0))
        self.spin_weight.blockSignals(False)

        sex_index = self.combo_sex.findData(str(health.get("sex") or "female"))
        if sex_index >= 0:
            self.combo_sex.blockSignals(True)
            self.combo_sex.setCurrentIndex(sex_index)
            self.combo_sex.blockSignals(False)
        activity_index = self.combo_activity.findData(str(health.get("activity") or "light"))
        if activity_index >= 0:
            self.combo_activity.blockSignals(True)
            self.combo_activity.setCurrentIndex(activity_index)
            self.combo_activity.blockSignals(False)

        if self._health is not None:
            self._on_updated(self._health.snapshot())

    def tick(self) -> None:
        if self._health is not None:
            self._on_updated(self._health.snapshot())

    def on_config_changed(self) -> None:
        if self._health is not None:
            self._on_updated(self._health.snapshot())

    def _on_updated(self, snapshot: Dict[str, object]) -> None:
        self._snapshot = snapshot or {}
        hydration = self._snapshot.get("hydration", {}) or {}
        scores = self._snapshot.get("scores", {}) or {}
        profile = self._snapshot.get("profile", {}) or {}

        color = str(hydration.get("color") or ACCENT_2)
        self.level_label.setText(str(hydration.get("label") or ""))
        self.level_label.setStyleSheet(
            f"color: {color}; font-size: 13px; font-weight: 700; letter-spacing: 2px;"
        )
        pct = float(hydration.get("dehydration_pct", 0.0) or 0.0)
        self.pct_label.setText(f"{pct:.1f}%")
        self.pct_label.setStyleSheet(f"color: {color}; font-size: 46px; font-weight: 800;")
        self.advice_label.setText(str(hydration.get("label") or "") + "：" + self._advice_text(hydration))

        progress = float(hydration.get("progress", 0.0) or 0.0)
        self.vessel.set_level(max(0.06, min(1.0, progress)))
        self.vessel.set_color(color)
        self.vessel.set_center_text(f"{int(progress * 100)}%")
        self.vessel.set_caption("体内水分充盈度")

        self.stat_intake.value_label.setText(format_ml(float(hydration.get("intake_ml", 0) or 0)))
        self.stat_goal.value_label.setText(format_ml(float(hydration.get("need_ml", 0) or 0)))
        self.stat_left.value_label.setText(format_ml(float(hydration.get("remaining_ml", 0) or 0)))
        hours_raw = hydration.get("hours_since_drink", -1)
        hours = float(hours_raw) if hours_raw is not None else -1.0
        self.stat_last.value_label.setText("今天还没喝" if hours < 0 else f"{hours:.1f} 小时前")

        for key, ring in self.score_rings.items():
            value = int(scores.get(key, 0) or 0)
            ring.setValue(value / 100.0)
            ring.setText(str(value))
            label = ring.property("score_label")
            if label is not None:
                label.setText(self._score_comment(key, value))

        hourly = self._snapshot.get("hourly", {}) or {}
        stands_log = self._snapshot.get("stands_log", []) or []
        stand_hours = []
        for entry in stands_log:
            try:
                stand_hours.append(dt.datetime.fromtimestamp(float(entry.get("ts", 0))).hour)
            except (TypeError, ValueError, OSError):
                continue
        self.timeline.set_data(hourly, stand_hours, int(hydration.get("need_ml", 2000) or 2000))
        self.timeline.set_color(color)

        self.stat_rate.value_label.setText(f"{int(progress * 100)}%")
        self.stat_stands.value_label.setText(str(self._snapshot.get("stands", 0)))
        self.stat_streak.value_label.setText(f"{self._snapshot.get('streak', 0)} 天")

        history = self._snapshot.get("history", {}) or {}
        values = [float(record.get("intake_ml", 0) or 0) for _, record in sorted(history.items())]
        values.append(float(hydration.get("intake_ml", 0) or 0))
        self.sparkline.set_values(values)

        sit_minutes = float(self._snapshot.get("sit_minutes", 0.0) or 0.0)
        sit_interval = int(self._snapshot.get("sit_interval_min", 45) or 45)
        self.sit_now.setText(f"已久坐 {sit_minutes:.0f} 分钟")
        left = max(0.0, sit_interval - sit_minutes)
        self.sit_next.setText(
            f"再过 {left:.0f} 分钟提醒" if left > 0 else "已到提醒时间，起来活动一下"
        )
        self.sit_now.setStyleSheet(
            f"color: {WARNING if sit_minutes >= sit_interval else TEXT}; font-size: 15px; font-weight: 700;"
        )

        need = float(hydration.get("need_ml", 0) or 0)
        bonus = []
        if hydration.get("activity_bonus_ml"):
            bonus.append(f"活动 +{hydration['activity_bonus_ml']} ml")
        if hydration.get("heat_bonus_ml"):
            bonus.append(f"高温 +{hydration['heat_bonus_ml']} ml")
        weight = float(profile.get("weight_kg", 62.0) or 62.0)
        self.need_label.setText(
            f"每日需水量 ≈ {format_ml(need)}（体重 {weight:.0f} kg × 35 ml"
            + ("，" + "，".join(bonus) if bonus else "")
            + "）"
        )

        self._render_advice(self._snapshot.get("advice", []) or [])

    # ------------------------------------------------------------------ #
    def _advice_text(self, hydration: Dict[str, object]) -> str:
        level = str(hydration.get("level") or "good")
        return {
            "optimal": "保持当前节奏即可，无需额外补水。",
            "good": "状态不错，再喝一小杯就能回到最佳区间。",
            "mild": "身体已经发出缺水信号，注意力与代谢会轻微下降。",
            "moderate": "缺水较明显，建议立刻分次补水并起身活动。",
            "severe": "严重缺水！请尽快补充水分，如伴随头晕请及时就医。",
        }.get(level, "")

    @staticmethod
    def _score_comment(key: str, value: int) -> str:
        if key == "hydration":
            return "水分充足" if value >= 80 else ("略缺水" if value >= 55 else "明显缺水")
        if key == "sedentary":
            return "活动良好" if value >= 75 else ("该起来了" if value >= 45 else "久坐过久")
        if key == "focus":
            return "头脑清醒" if value >= 80 else ("略有下降" if value >= 55 else "容易分神")
        return "代谢活跃" if value >= 80 else ("偏慢" if value >= 55 else "明显迟缓")

    def _render_advice(self, tips) -> None:  # noqa: ANN001
        while self.advice_box.count():
            item = self.advice_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for tip in tips:
            row = QHBoxLayout()
            row.setSpacing(10)
            dot = QLabel("•", self)
            dot.setStyleSheet(f"color: {ACCENT_2}; font-size: 14px;")
            row.addWidget(dot)
            label = QLabel(str(tip), self)
            label.setWordWrap(True)
            label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 13px;")
            row.addWidget(label, 1)
            container = QWidget(self)
            container.setLayout(row)
            self.advice_box.addWidget(container)

    # ------------------------------------------------------------------ #
    # 行为
    # ------------------------------------------------------------------ #
    def _drink(self, ml: int) -> None:
        if self._health is None:
            return
        self._health.drink(ml)
        self.ctx.notify("喝水记录", f"+{ml} ml", "cloud-rain", ACCENT_2)

    def _custom_drink(self) -> None:
        value, ok = QInputDialog.getInt(self, "自定义饮水", "毫升", 250, 10, 3000, 10)
        if ok:
            self._drink(int(value))

    def _stand(self) -> None:
        if self._health is None:
            return
        entry = self._health.stand()
        self.ctx.notify("起身记录", f"已久坐 {entry.get('minutes', 0):.0f} 分钟后起身", "arrow-up", SUCCESS)

    def _snooze_sit(self, minutes: int) -> None:
        if self._health is not None:
            self._health.snooze_sit(minutes)
