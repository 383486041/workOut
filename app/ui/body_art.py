# -*- coding: utf-8 -*-
"""健康相关的艺术化可视化（全部自绘矢量 + 动效）。

* :class:`BodyVessel` —— 人形/玻璃剪影 + 流动水面 + 上升气泡（身体水分可视化）
* :class:`DrinkTimeline` —— 今日饮水时间轴（柱状 + 起身标记）
* :class:`MiniSparkline` —— 迷你趋势线
"""
from __future__ import annotations

import math
import random
from typing import List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import QWidget

from app.ui.safe import safe_paint
from app.ui.theme import ACCENT, ACCENT_2, TEXT_DIM, TEXT_FAINT

FPS = 33


def _body_path(w: float, h: float) -> QPainterPath:
    """人形剪影（头 + 躯干），按控件尺寸等比缩放。设计空间 220×380。"""
    sx = w / 220.0
    sy = h / 380.0
    path = QPainterPath()
    # 头
    path.addEllipse(QRectF(68 * sx, 14 * sy, 84 * sx, 84 * sy))
    # 躯干（肩 → 腰 → 底）
    body = QPainterPath()
    body.moveTo(110 * sx, 96 * sy)
    body.cubicTo(152 * sx, 96 * sy, 182 * sx, 122 * sy, 186 * sx, 172 * sy)
    body.lineTo(178 * sx, 340 * sy)
    body.quadTo(177 * sx, 364 * sy, 154 * sx, 364 * sy)
    body.lineTo(66 * sx, 364 * sy)
    body.quadTo(43 * sx, 364 * sy, 42 * sx, 340 * sy)
    body.lineTo(34 * sx, 172 * sy)
    body.cubicTo(38 * sx, 122 * sy, 68 * sx, 96 * sy, 110 * sx, 96 * sy)
    body.closeSubpath()
    return path.united(body)


def _glass_path(w: float, h: float) -> QPainterPath:
    """玻璃杯剪影。设计空间 120×160。"""
    sx = w / 120.0
    sy = h / 160.0
    path = QPainterPath()
    path.moveTo(18 * sx, 10 * sy)
    path.lineTo(102 * sx, 10 * sy)
    path.lineTo(92 * sx, 138 * sy)
    path.quadTo(90 * sx, 152 * sy, 76 * sx, 152 * sy)
    path.lineTo(44 * sx, 152 * sy)
    path.quadTo(30 * sx, 152 * sy, 28 * sx, 138 * sy)
    path.closeSubpath()
    return path


class BodyVessel(QWidget):
    """身体水分可视化。

    * ``shape="body"``  人形剪影（用于「身体状态」）
    * ``shape="glass"`` 玻璃杯（用于喝水提醒卡片）
    """

    def __init__(self, shape: str = "body", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._shape = shape
        self._level = 0.0          # 当前水位（动画值）
        self._target = 0.0         # 目标水位
        self._color = QColor(ACCENT_2)
        self._target_color = QColor(ACCENT_2)
        self._phase = 0.0
        self._caption = ""
        self._center_text = ""
        self._bubbles: List[Tuple[float, float, float, float]] = []
        rng = random.Random(20261205)
        for _ in range(18):
            self._bubbles.append((
                rng.uniform(0.12, 0.88),   # x 比例
                rng.uniform(0.0, 1.0),     # y 进度
                rng.uniform(1.4, 4.2),     # 半径
                rng.uniform(0.06, 0.22),   # 速度
            ))
        self._timer = QTimer(self)
        self._timer.setInterval(int(1000 / FPS))
        self._timer.timeout.connect(self._tick)
        self.setMinimumSize(160, 260)

    # ---- 外部接口 -------------------------------------------------------- #
    def set_level(self, value: float, animate: bool = True) -> None:
        self._target = max(0.0, min(1.0, float(value)))
        if not animate:
            self._level = self._target
            self.update()

    def set_color(self, color: str) -> None:
        self._target_color = QColor(color)

    def set_caption(self, text: str) -> None:
        self._caption = text
        self.update()

    def set_center_text(self, text: str) -> None:
        self._center_text = text
        self.update()

    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def showEvent(self, event) -> None:  # noqa: ANN001
        super().showEvent(event)
        self.start()

    def hideEvent(self, event) -> None:  # noqa: ANN001
        super().hideEvent(event)
        self.stop()

    # ---- 动画 ------------------------------------------------------------ #
    def _tick(self) -> None:
        self._phase += 0.045
        self._level += (self._target - self._level) * 0.08
        r, g, b = self._color.red(), self._color.green(), self._color.blue()
        tr, tg, tb = self._target_color.red(), self._target_color.green(), self._target_color.blue()
        self._color = QColor(int(r + (tr - r) * 0.1), int(g + (tg - g) * 0.1), int(b + (tb - b) * 0.1))
        self._bubbles = [
            (x, (y + speed) % 1.0, radius, speed) for x, y, radius, speed in self._bubbles
        ]
        self.update()

    # ---- 绘制 ------------------------------------------------------------ #
    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if w < 20 or h < 20:
            painter.end()
            return

        caption_h = 26 if self._caption else 0
        body_h = h - caption_h
        path = _body_path(w, body_h) if self._shape == "body" else _glass_path(w, body_h)

        # 1) 外发光
        glow = QRadialGradient(QPointF(w / 2.0, body_h * 0.55), max(w, body_h) * 0.62)
        base = self._color
        glow.setColorAt(0.0, QColor(base.red(), base.green(), base.blue(), 46))
        glow.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawRect(0, 0, w, body_h)

        # 2) 玻璃底色
        painter.setBrush(QBrush(QColor(10, 16, 32, 200)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(path)

        # 3) 水（裁剪在剪影内）
        painter.save()
        painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
        top = body_h * (1.0 - self._level)
        water = QLinearGradient(0, top, 0, body_h)
        water.setColorAt(0.0, QColor(base.red(), base.green(), base.blue(), 235))
        water.setColorAt(1.0, QColor(int(base.red() * 0.45), int(base.green() * 0.55), int(base.blue() * 0.75), 245))
        painter.setBrush(QBrush(water))
        painter.setPen(Qt.PenStyle.NoPen)
        self._draw_wave(painter, w, body_h, top, 1.0, 0.55, 5.0, 190)
        self._draw_wave(painter, w, body_h, top + 5, 0.8, 0.9, 7.0, 120)
        # 气泡
        for x, y, radius, _speed in self._bubbles:
            by = top + (body_h - top) * (1.0 - y)
            if by < top + 4:
                continue
            alpha = int(150 * (0.35 + 0.65 * y))
            painter.setBrush(QBrush(QColor(255, 255, 255, alpha)))
            painter.drawEllipse(QPointF(w * x, by), radius, radius)
        painter.restore()

        # 4) 轮廓描边（渐变高光）
        stroke = QLinearGradient(0, 0, w, body_h)
        stroke.setColorAt(0.0, QColor(255, 255, 255, 210))
        stroke.setColorAt(0.5, QColor(base.red(), base.green(), base.blue(), 220))
        stroke.setColorAt(1.0, QColor(255, 255, 255, 120))
        pen = QPen(QBrush(stroke), 2.2)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # 5) 中心文字
        if self._center_text:
            font = QFont("Segoe UI", max(10, int(min(w, body_h) * 0.13)), QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(QColor(0, 0, 0, 140))
            painter.drawText(QRectF(0, body_h * 0.42, w, body_h * 0.2),
                             Qt.AlignmentFlag.AlignCenter, self._center_text)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(QRectF(0, body_h * 0.42 - 1, w, body_h * 0.2),
                             Qt.AlignmentFlag.AlignCenter, self._center_text)

        # 6) 说明文字
        if self._caption:
            font_small = QFont("Microsoft YaHei UI", 9)
            painter.setFont(font_small)
            painter.setPen(QColor(TEXT_DIM))
            painter.drawText(QRectF(0, body_h + 4, w, caption_h - 4),
                             Qt.AlignmentFlag.AlignCenter, self._caption)
        painter.end()

    def _draw_wave(self, painter: QPainter, w: float, h: float, top: float,
                   freq: float, speed: float, amp: float, alpha: int) -> None:
        base = self._color
        path = QPainterPath()
        path.moveTo(0, h)
        step = max(4, int(w / 48))
        x = 0
        while x <= w + step:
            y = top + math.sin(x / w * math.pi * 2 * freq + self._phase * speed) * amp
            path.lineTo(x, y)
            x += step
        path.lineTo(w, h)
        path.closeSubpath()
        painter.setBrush(QBrush(QColor(base.red(), base.green(), base.blue(), alpha)))
        painter.drawPath(path)


class DrinkTimeline(QWidget):
    """今日饮水时间轴：24 小时柱状 + 起身标记。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._hourly = dict.fromkeys(range(24), 0)
        self._stands: List[int] = []
        self._goal = 2000
        self._color = QColor(ACCENT_2)
        self.setMinimumHeight(150)

    def set_data(self, hourly: dict, stands: Optional[List[int]] = None, goal: int = 2000) -> None:
        self._hourly = {int(k): int(v) for k, v in (hourly or {}).items()}
        self._stands = list(stands or [])
        self._goal = max(1, int(goal))
        self.update()

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if w < 60 or h < 60:
            painter.end()
            return
        left, right, top, bottom = 8, 8, 12, 24
        chart_w = w - left - right
        chart_h = h - top - bottom
        max_ml = max(max(self._hourly.values()), 1)
        # 以「单小时最高」或 500ml 为基准
        scale_max = max(500, max_ml)
        slot = chart_w / 24.0
        bar_w = max(4.0, slot * 0.56)

        # 基线
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.drawLine(int(left), int(top + chart_h), int(left + chart_w), int(top + chart_h))

        for hour in range(24):
            value = self._hourly.get(hour, 0)
            x = left + hour * slot + (slot - bar_w) / 2.0
            if value <= 0:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(QColor(255, 255, 255, 14)))
                painter.drawRoundedRect(QRectF(x, top + chart_h - 3, bar_w, 3), 1.5, 1.5)
                continue
            bar_h = max(4.0, chart_h * min(1.0, value / scale_max))
            rect = QRectF(x, top + chart_h - bar_h, bar_w, bar_h)
            gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            gradient.setColorAt(0.0, self._color)
            gradient.setColorAt(1.0, QColor(self._color.red(), self._color.green(), self._color.blue(), 90))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(rect, bar_w / 2.0, bar_w / 2.0)
            # 数值
            if value >= 100:
                font = QFont("Segoe UI", 7)
                painter.setFont(font)
                painter.setPen(QColor(TEXT_DIM))
                painter.drawText(QRectF(x - 6, rect.top() - 14, bar_w + 12, 12),
                                 Qt.AlignmentFlag.AlignCenter, str(value))

        # 起身标记
        for hour in self._stands:
            x = left + hour * slot + slot / 2.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor("#34D399")))
            painter.drawEllipse(QPointF(x, top + chart_h + 8), 3.2, 3.2)

        # 小时刻度
        font_small = QFont("Segoe UI", 7)
        painter.setFont(font_small)
        painter.setPen(QColor(TEXT_FAINT))
        for hour in (0, 6, 12, 18, 23):
            x = left + hour * slot + slot / 2.0
            painter.drawText(QRectF(x - 14, h - 16, 28, 14),
                             Qt.AlignmentFlag.AlignCenter, f"{hour:02d}")
        painter.end()


class MiniSparkline(QWidget):
    """迷你趋势线（用于历史饮水）。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._values: List[float] = []
        self._color = QColor(ACCENT)
        self.setMinimumHeight(46)

    def set_values(self, values: List[float]) -> None:
        self._values = [float(v) for v in values][-30:]
        self.update()

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        values = self._values
        if len(values) < 2 or w < 40:
            painter.setPen(QColor(TEXT_FAINT))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "—")
            painter.end()
            return
        top, bottom = 6, 6
        max_v = max(max(values), 1.0)
        step = (w - 8) / (len(values) - 1)
        points = []
        for index, value in enumerate(values):
            x = 4 + index * step
            y = h - bottom - (h - top - bottom) * (value / max_v)
            points.append(QPointF(x, y))

        area = QPainterPath()
        area.moveTo(points[0].x(), h - bottom)
        for point in points:
            area.lineTo(point)
        area.lineTo(points[-1].x(), h - bottom)
        area.closeSubpath()
        gradient = QLinearGradient(0, top, 0, h - bottom)
        gradient.setColorAt(0.0, QColor(self._color.red(), self._color.green(), self._color.blue(), 110))
        gradient.setColorAt(1.0, QColor(self._color.red(), self._color.green(), self._color.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawPath(area)

        line = QPainterPath()
        line.moveTo(points[0])
        for point in points[1:]:
            line.lineTo(point)
        pen = QPen(self._color, 2.0)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(line)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawEllipse(points[-1], 3.0, 3.0)
        painter.end()
