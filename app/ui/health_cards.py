# -*- coding: utf-8 -*-
"""健康提醒卡片：从屏幕顶部滑入的「起身」与「喝水」提醒。"""
from __future__ import annotations

import math
import random
from typing import Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app.ui.body_art import BodyVessel
from app.ui.components import button
from app.ui.safe import safe_paint
from app.ui.theme import ACCENT, ACCENT_2, BORDER_STRONG, SUCCESS, TEXT, TEXT_DIM, TEXT_FAINT

STRETCH_TIPS = [
    "双手举过头顶，向上伸展 20 秒",
    "站起来走 2 分钟，顺便接杯水",
    "转转脖子与肩膀，放松斜方肌",
    "做 10 次深蹲，激活下肢循环",
    "靠墙站立 1 分钟，改善含胸",
    "远眺 20 秒，放松眼睛",
    "踮脚 30 次，促进小腿血液回流",
]


class BounceArrow(QWidget):
    """向上弹跳的箭头（提示「站起来」）。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(46, 46)

    def _tick(self) -> None:
        self._phase += 0.12
        self.update()

    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        offset = math.sin(self._phase) * 4.0

        glow = QLinearGradient(0, 0, 0, h)
        glow.setColorAt(0.0, QColor(52, 211, 153, 200))
        glow.setColorAt(1.0, QColor(34, 211, 238, 60))
        pen = QPen(QBrush(glow), 4.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        cx = w / 2.0
        top = 12 + offset
        path = QPainterPath()
        path.moveTo(cx, top + 20)
        path.lineTo(cx, top)
        path.moveTo(cx - 9, top + 9)
        path.lineTo(cx, top)
        path.lineTo(cx + 9, top + 9)
        painter.drawPath(path)

        painter.setPen(QPen(QColor(255, 255, 255, 60), 2))
        painter.drawLine(int(cx - 12), int(h - 10), int(cx + 12), int(h - 10))
        painter.end()


class HealthCard(QFrame):
    """健康提醒卡片基类（顶部滑入 + 自动收起）。"""

    closed = pyqtSignal()

    def __init__(self, auto_hide_ms: int = 20000, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("WorkOut Health")

        self._auto_hide_ms = auto_hide_ms
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide_card)

        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setDuration(420)
        self._slide.setEasingCurve(QEasingCurve.Type.OutBack)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(240)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        self.card = QFrame(self)
        self.card.setObjectName("HealthCard")
        self.card.setStyleSheet(
            f"QFrame#HealthCard {{ background: rgba(13, 20, 38, 0.94);"
            f" border: 1px solid {BORDER_STRONG}; border-radius: 22px; }}"
            f"QFrame#HealthCard QLabel {{ background: transparent; border: none; }}"
        )
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(60)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 18)
        self.setGraphicsEffect(shadow)
        outer.addWidget(self.card)
        self.body = QHBoxLayout(self.card)
        self.body.setContentsMargins(26, 20, 26, 20)
        self.body.setSpacing(22)
        self.card.setMinimumWidth(640)


    def apply_skin(self, skin_key: Optional[str] = None) -> None:
        """使健康提醒卡片同步当前皮肤风格。"""
        from app.ui.skins import hard_shadow_effect
        from app.ui.skins import skin as get_skin

        s = get_skin(skin_key)
        if s.key != "glass":
            self.card.setStyleSheet(
                f"QFrame#HealthCard {{ background: {s.card_bg};"
                f" border: {s.border_width}px solid {s.border}; border-radius: {s.radius}px; }}"
                f"QFrame#HealthCard QLabel {{ background: transparent; border: none; color: {s.text}; }}"
            )
            self.setGraphicsEffect(hard_shadow_effect(self, s.shadow_offset, s.border))
        else:
            self.card.setStyleSheet(
                f"QFrame#HealthCard {{ background: rgba(13, 20, 38, 0.94);"
                f" border: 1px solid {BORDER_STRONG}; border-radius: 22px; }}"
                f"QFrame#HealthCard QLabel {{ background: transparent; border: none; }}"
            )
            shadow = QGraphicsDropShadowEffect(self)
            shadow.setBlurRadius(60)
            shadow.setColor(QColor(0, 0, 0, 180))
            shadow.setOffset(0, 18)
            self.setGraphicsEffect(shadow)

    # ---- 展示 ------------------------------------------------------------ #
    def show_card(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.adjustSize()
        x = area.center().x() - self.width() // 2
        y_final = area.top() + 26
        y_start = area.top() - self.height()
        self.move(x, y_start)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._slide.stop()
        self._slide.setStartValue(self.pos())
        self._slide.setEndValue(self.pos().__class__(x, y_final))
        self._slide.start()
        self._fade.stop()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()
        self._hide_timer.start(self._auto_hide_ms)
        self.start_animations()

    def hide_card(self) -> None:
        self._hide_timer.stop()
        self.stop_animations()
        self.hide()
        self.closed.emit()

    def start_animations(self) -> None:
        pass

    def stop_animations(self) -> None:
        pass

    def _title(self, text: str, color: str = ACCENT) -> QLabel:
        label = QLabel(text, self.card)
        label.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 700; letter-spacing: 1px;")
        return label

    def _headline(self, text: str) -> QLabel:
        label = QLabel(text, self.card)
        label.setStyleSheet(f"color: {TEXT}; font-size: 19px; font-weight: 700;")
        return label

    def _desc(self, text: str) -> QLabel:
        label = QLabel(text, self.card)
        label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 13px;")
        label.setWordWrap(True)
        return label


class SitCard(HealthCard):
    """久坐提醒。"""

    stand_requested = pyqtSignal()
    snooze_requested = pyqtSignal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent=parent)
        self.arrow = BounceArrow(self.card)
        self.body.addWidget(self.arrow, 0, Qt.AlignmentFlag.AlignVCenter)

        text_box = QVBoxLayout()
        text_box.setSpacing(6)
        text_box.addWidget(self._title("久坐提醒", SUCCESS))
        self.headline = self._headline("该起身活动一下了")
        text_box.addWidget(self.headline)
        self.detail = self._desc("")
        text_box.addWidget(self.detail)
        self.tip = self._desc("")
        self.tip.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
        text_box.addWidget(self.tip)
        self.body.addLayout(text_box, 1)

        buttons = QVBoxLayout()
        buttons.setSpacing(8)
        stand_btn = button("已起身", "primary", "check", self.card)
        stand_btn.setFixedWidth(132)
        stand_btn.clicked.connect(self._on_stand)
        buttons.addWidget(stand_btn)
        snooze_btn = button("再坐 10 分钟", "ghost", "timer", self.card)
        snooze_btn.setFixedWidth(132)
        snooze_btn.clicked.connect(self._on_snooze)
        buttons.addWidget(snooze_btn)
        self.body.addLayout(buttons)

    def set_minutes(self, minutes: float) -> None:
        self.detail.setText(f"已经连续坐了 {minutes:.0f} 分钟，起来走走吧。")
        self.tip.setText("拉伸建议：" + random.choice(STRETCH_TIPS))

    def start_animations(self) -> None:
        self.arrow.start()

    def stop_animations(self) -> None:
        self.arrow.stop()

    def _on_stand(self) -> None:
        self.stand_requested.emit()
        self.hide_card()

    def _on_snooze(self) -> None:
        self.snooze_requested.emit(10)
        self.hide_card()


class WaterCard(HealthCard):
    """喝水提醒。"""

    drink_requested = pyqtSignal(int)
    snooze_requested = pyqtSignal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent=parent)
        self.glass = BodyVessel("glass", self.card)
        self.glass.setFixedSize(84, 112)
        self.body.addWidget(self.glass, 0, Qt.AlignmentFlag.AlignVCenter)

        text_box = QVBoxLayout()
        text_box.setSpacing(6)
        text_box.addWidget(self._title("喝水提醒", ACCENT_2))
        self.headline = self._headline("该喝水了")
        text_box.addWidget(self.headline)
        self.detail = self._desc("")
        text_box.addWidget(self.detail)
        self.body.addLayout(text_box, 1)

        buttons = QVBoxLayout()
        buttons.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        for ml in (150, 250, 500):
            btn = button(f"+{ml} ml", "primary" if ml == 250 else "ghost", "check", self.card)
            btn.setFixedWidth(92)
            btn.clicked.connect(lambda _c=False, value=ml: self._on_drink(value))
            row.addWidget(btn)
        buttons.addLayout(row)
        snooze_btn = button("稍后提醒", "ghost", "timer", self.card)
        snooze_btn.clicked.connect(self._on_snooze)
        buttons.addWidget(snooze_btn)
        self.body.addLayout(buttons)

    def set_suggestion(self, ml: int, progress: float = 0.35) -> None:
        self.detail.setText(f"建议现在喝 {ml} ml，帮你回到最佳水分状态。")
        self.glass.set_level(max(0.12, min(0.95, progress)), animate=False)
        self.glass.set_color(ACCENT_2)

    def start_animations(self) -> None:
        self.glass.start()

    def stop_animations(self) -> None:
        self.glass.stop()

    def _on_drink(self, ml: int) -> None:
        self.drink_requested.emit(ml)
        self.hide_card()

    def _on_snooze(self) -> None:
        self.snooze_requested.emit(15)
        self.hide_card()
