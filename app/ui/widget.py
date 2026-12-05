# -*- coding: utf-8 -*-
"""桌面下班倒计时挂件。

* 8 套猫咪插画装扮（随时间/天气自动切换，也可手动指定）；
* 铭牌区域显示实时倒计时、今日工时进度、天气与目标时间；
* 悬停时轻微上浮并展示贴心提示；
* 支持拖拽记忆位置、锁定、置顶、紧凑模式、缩放与不透明度；
* 跨屏协作状态以小圆点提示。
"""
from __future__ import annotations

import datetime
import math
from typing import Optional

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QActionGroup,
    QBrush,
    QColor,
    QCursor,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QApplication, QMenu, QWidget

from app.config import ConfigStore
from app.i18n import tr
from app.ui.assets import PET_THEMES, pet_pixmap
from app.ui.safe import safe_paint
from app.ui.skins import draw_halftone, draw_outlined_text
from app.ui.skins import skin as get_skin
from app.ui.theme import ACCENT, ACCENT_2, SUCCESS

BASE_W = 260
BASE_H = 212
COMPACT_W = 188
COMPACT_H = 64

COMIC_FUR = {
    "morning": "#FF9F43",
    "noon": "#F6C177",
    "afternoon": "#FF8A3D",
    "evening": "#FF6B6B",
    "night": "#6C7BD9",
    "rain": "#5BB5A2",
    "cold": "#9AA7BD",
    "hot": "#FF7A45",
}

# 各装扮在 260×212 基准尺寸下的铭牌安全区（避开插画中的挂钟/咖啡杯/围巾等元素）
THEME_BOUNDS = {
    "morning": QRectF(36, 122, 126, 64),
    "afternoon": QRectF(36, 122, 126, 64),
    "hot": QRectF(102, 122, 124, 64),
    "cold": QRectF(34, 122, 78, 64),
    "evening": QRectF(48, 126, 164, 60),
    "noon": QRectF(48, 122, 164, 64),
    "night": QRectF(48, 122, 164, 64),
    "rain": QRectF(48, 122, 164, 64),
}

THEME_NAMES = {
    "morning": ("晨间咖啡", "06:00 - 11:00"),
    "noon": ("午间打盹", "11:00 - 14:00"),
    "afternoon": ("午后期待", "14:00 - 18:00"),
    "evening": ("晚间庆祝", "18:00 - 23:00"),
    "night": ("深夜睡帽", "23:00 - 06:00"),
    "rain": ("荷叶雨伞", "雨天 / 雷雨"),
    "cold": ("围巾积雪", "降雪 / 寒冷"),
    "hot": ("切块西瓜", "高温酷暑"),
}

THEME_TIPS = {
    "morning": "早安！元气满满",
    "noon": "午休片刻，精神饱满",
    "afternoon": "午后冲刺，坚持到底",
    "evening": "下班啦！享受美好夜晚",
    "night": "夜深了，早点休息",
    "rain": "外面下雨，记得带伞",
    "cold": "天气寒冷，注意添衣",
    "hot": "天气炎热，多喝温水",
}


class DesktopWidget(QWidget):
    """桌面挂件。"""

    open_settings_requested = pyqtSignal()
    preview_requested = pyqtSignal()
    exit_requested = pyqtSignal()

    def __init__(self, config: ConfigStore, scheduler, weather=None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg = config
        self._scheduler = scheduler
        self._weather = weather
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setWindowTitle(tr("app_name"))

        self._scale = 1.0
        self._theme = "afternoon"
        self._countdown = "00:00:00"
        self._sub_text = ""
        self._target_text = ""
        self._progress = 0.0
        self._weather_text = ""
        self._weather_type = ""
        self._hover = False
        self._hover_anim = 0.0
        self._dragging = False
        self._drag_offset = QPoint()
        self._link_state = "idle"
        self._link_peer = ""

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self.refresh)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(40)
        self._anim_timer.timeout.connect(self._animate_hover)

        if self._weather is not None:
            try:
                self._weather.updated.connect(self._on_weather)
                self._on_weather(self._weather.snapshot())
            except Exception:  # noqa: BLE001
                pass

        self.apply_config()
        self._restore_position()
        self.refresh()
        self._tick_timer.start()

    # ------------------------------------------------------------------ #
    # 配置 / 状态
    # ------------------------------------------------------------------ #
    def apply_config(self) -> None:
        widget_cfg = self._cfg.get("widget", {}) or {}
        self._scale = float(widget_cfg.get("scale", 1.0) or 1.0)
        self._compact = bool(widget_cfg.get("compact", False))
        self._skin = get_skin((self._cfg.get("appearance", {}) or {}).get("skin"))
        self.setWindowOpacity(float(widget_cfg.get("opacity", 0.96) or 0.96))

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if bool(widget_cfg.get("always_on_top", True)):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if flags != self.windowFlags():
            visible = self.isVisible()
            self.setWindowFlags(flags)
            if visible:
                self.show()

        if self._compact:
            self.setFixedSize(int(COMPACT_W * self._scale), int(COMPACT_H * self._scale))
        else:
            self.setFixedSize(int(BASE_W * self._scale), int(BASE_H * self._scale))
        self.update()

    def set_link_state(self, state: str, peer: str = "") -> None:
        self._link_state = state
        self._link_peer = peer
        self.update()

    def refresh(self) -> None:
        """刷新倒计时与装扮（每秒调用一次）。"""
        self._theme = self._resolve_theme()
        if self._scheduler is not None:
            try:
                status = self._scheduler.status()
                self._countdown = status.countdown_text
                self._sub_text = status.sub_text
                self._target_text = status.target_label if status.phase == "working" else ""
                self._progress = float(status.progress)
            except Exception:  # noqa: BLE001
                pass
        self.update()

    def _resolve_theme(self) -> str:
        override = str((self._cfg.get("widget", {}) or {}).get("theme") or "auto")
        if override in PET_THEMES:
            return override
        weather = self._weather.snapshot() if self._weather is not None else {}
        w_type = str(weather.get("type") or "")
        temp = weather.get("temp_num")
        try:
            temp_value = float(temp)
        except (TypeError, ValueError):
            temp_value = 20.0
        if any(k in w_type for k in ("雨", "雷")):
            return "rain"
        if any(k in w_type for k in ("雪", "冰")) or temp_value < 8:
            return "cold"
        if temp_value >= 32:
            return "hot"
        hour = datetime.datetime.now().hour
        if 6 <= hour < 11:
            return "morning"
        if 11 <= hour < 14:
            return "noon"
        if 14 <= hour < 18:
            return "afternoon"
        if 18 <= hour < 23:
            return "evening"
        return "night"

    def _on_weather(self, data: dict) -> None:
        if not data:
            return
        self._weather_type = str(data.get("type") or "")
        city = str(data.get("city") or "")
        temp = str(data.get("temp") or "")
        if bool((self._cfg.get("widget", {}) or {}).get("show_weather", True)):
            self._weather_text = f"{city}·{self._weather_type} {temp}".strip(" ·")
        else:
            self._weather_text = ""
        self.update()

    # ------------------------------------------------------------------ #
    # 绘制
    # ------------------------------------------------------------------ #
    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.translate(0, -3.0 * self._hover_anim)
        skin_obj = getattr(self, "_skin", None)
        if skin_obj is not None and skin_obj.key != "glass":
            self._paint_comic(painter, skin_obj)
        elif getattr(self, "_compact", False):
            self._paint_compact(painter)
        else:
            self._paint_full(painter)
        painter.end()

    # ------------------------------------------------------------------ #
    # 漫画皮肤：矢量卡通猫 + 分镜铭牌
    # ------------------------------------------------------------------ #
    def _paint_comic(self, painter: QPainter, skin_obj) -> None:  # noqa: ANN001
        w, h = self.width(), self.height()
        s = self._scale
        bw = max(2.0, skin_obj.border_width * s * 0.75)
        radius = 14 * s

        if getattr(self, "_compact", False):
            self._paint_comic_compact(painter, skin_obj)
            return

        # 硬投影 + 面板
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(skin_obj.border)))
        painter.drawRoundedRect(QRectF(6 * s, 6 * s, w - 6 * s, h - 6 * s), radius, radius)
        painter.setBrush(QBrush(QColor(skin_obj.surface)))
        painter.setPen(QPen(QColor(skin_obj.border), bw))
        painter.drawRoundedRect(QRectF(bw / 2, bw / 2, w - bw - 6 * s, h - bw - 6 * s), radius, radius)

        # 网点底纹
        inner = QRectF(bw, bw, w - bw - 6 * s, h - bw - 6 * s)
        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(inner, radius, radius)
        painter.setClipPath(clip, Qt.ClipOperation.IntersectClip)
        draw_halftone(
            painter, inner, skin_obj.dot_color, spacing=13 * s, max_radius=3.6 * s,
            angle=0.4, alpha=26,
            falloff=lambda x, y: 0.25 + 0.75 * min(1.0, y / max(1.0, h)),
        )
        painter.restore()

        # ---- 卡通猫 ----
        fur = QColor(COMIC_FUR.get(self._theme, "#FF9F43"))
        outline = QPen(QColor(skin_obj.border), bw)
        outline.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        cx, cy = w / 2.0, 66 * s
        rx, ry = 44 * s, 36 * s

        # 身体（面包 loaf）
        body = QPainterPath()
        body.addRoundedRect(QRectF(cx - 56 * s, cy + 12 * s, 112 * s, 44 * s), 22 * s, 22 * s)
        painter.setPen(outline)
        painter.setBrush(QBrush(fur))
        painter.drawPath(body)
        # 尾巴
        tail = QPainterPath()
        tail.moveTo(cx + 50 * s, cy + 44 * s)
        tail.quadTo(cx + 78 * s, cy + 30 * s, cx + 66 * s, cy + 4 * s)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(skin_obj.border), bw * 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(tail)
        painter.setPen(outline)

        # 耳朵
        for sign in (-1, 1):
            ear = QPainterPath()
            ear.moveTo(cx + sign * 18 * s, cy - ry * 0.72)
            ear.lineTo(cx + sign * 40 * s, cy - ry * 1.28)
            ear.lineTo(cx + sign * 42 * s, cy - ry * 0.30)
            ear.closeSubpath()
            painter.setBrush(QBrush(fur))
            painter.drawPath(ear)

        # 头
        head = QRectF(cx - rx, cy - ry, rx * 2, ry * 2)
        painter.setBrush(QBrush(fur))
        painter.drawEllipse(head)

        # 肚皮/下巴浅色
        belly = QRectF(cx - 26 * s, cy + 2 * s, 52 * s, 30 * s)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor("#FFF7EC")))
        painter.drawEllipse(belly)

        # 腮红
        painter.setBrush(QBrush(QColor(255, 107, 129, 130)))
        painter.drawEllipse(QRectF(cx - 34 * s, cy - 2 * s, 14 * s, 9 * s))
        painter.drawEllipse(QRectF(cx + 20 * s, cy - 2 * s, 14 * s, 9 * s))

        # 眼睛（眯眼笑）
        eye_pen = QPen(QColor(skin_obj.border), bw * 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(eye_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for sign in (-1, 1):
            arc = QRectF(cx + sign * 18 * s - 9 * s, cy - 14 * s, 18 * s, 14 * s)
            painter.drawArc(arc, 20 * 16, 140 * 16)

        # 鼻子 + 嘴
        nose = QPainterPath()
        nose.moveTo(cx - 5 * s, cy - 2 * s)
        nose.lineTo(cx + 5 * s, cy - 2 * s)
        nose.lineTo(cx, cy + 4 * s)
        nose.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor("#FF6B81")))
        painter.drawPath(nose)
        painter.setPen(QPen(QColor(skin_obj.border), bw * 0.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(cx, cy + 4 * s), QPointF(cx, cy + 8 * s))
        painter.drawArc(QRectF(cx - 9 * s, cy + 2 * s, 9 * s, 9 * s), 270 * 16, 90 * 16)
        painter.drawArc(QRectF(cx, cy + 2 * s, 9 * s, 9 * s), 180 * 16, 90 * 16)

        # 胡须
        whisker = QPen(QColor(skin_obj.border), max(1.0, bw * 0.5), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(whisker)
        for sign in (-1, 1):
            for dy in (-4, 0, 4):
                painter.drawLine(QPointF(cx + sign * 26 * s, cy + (2 + dy) * s),
                                 QPointF(cx + sign * 50 * s, cy + (dy * 1.6) * s))

        # ---- 分镜铭牌 ----
        plaque = QRectF(14 * s, 118 * s, w - 28 * s - 6 * s, 80 * s)
        painter.setPen(QPen(QColor(skin_obj.border), bw))
        painter.setBrush(QBrush(QColor(skin_obj.accent_2)))
        painter.drawRoundedRect(plaque, 8 * s, 8 * s)

        font_weather = QFont("Microsoft YaHei UI", max(6, int(7 * s)))
        font_weather.setBold(True)
        painter.setFont(font_weather)
        painter.setPen(QColor(skin_obj.text))
        weather = self._weather_text or ""
        painter.drawText(QRectF(plaque.left() + 8 * s, plaque.top() + 3 * s, plaque.width() - 16 * s, 14 * s),
                         Qt.AlignmentFlag.AlignCenter, weather)

        cd_font = QFont("Segoe UI", max(9, int(15 * s)), QFont.Weight.ExtraBold)
        cd_rect = QRectF(plaque.left(), plaque.top() + 18 * s, plaque.width(), 26 * s)
        draw_outlined_text(painter, cd_rect, self._countdown, cd_font,
                           fill="#FFFFFF", stroke=skin_obj.border, stroke_width=4.0 * s)

        bar_w = plaque.width() - 24 * s
        bar_h = 7 * s
        bar_x = plaque.center().x() - bar_w / 2.0
        bar_y = plaque.top() + 48 * s
        bar_rect = QRectF(bar_x, bar_y, bar_w, bar_h)
        painter.setPen(QPen(QColor(skin_obj.border), max(1.5, bw * 0.6)))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRoundedRect(bar_rect, 3 * s, 3 * s)
        if self._progress > 0.01:
            fill = QRectF(bar_x, bar_y, bar_w * max(0.0, min(1.0, self._progress)), bar_h)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(skin_obj.accent)))
            painter.drawRoundedRect(fill, 3 * s, 3 * s)

        font_sub = QFont("Microsoft YaHei UI", max(6, int(7 * s)))
        font_sub.setBold(True)
        painter.setFont(font_sub)
        painter.setPen(QColor(skin_obj.text))
        if self._hover:
            text = THEME_TIPS.get(self._theme, "保持好心情")
        elif self._target_text:
            short = self._sub_text.replace("距离下班 ", "余").replace("小时", "h").replace("分", "m")
            text = f"目标 {self._target_text} · {short}"
        else:
            text = self._sub_text or "下班倒计时"
        painter.drawText(QRectF(plaque.left() + 6 * s, plaque.top() + 58 * s, plaque.width() - 12 * s, 18 * s),
                         Qt.AlignmentFlag.AlignCenter, text)

        self._paint_link_dot(painter, QPointF(plaque.right() - 8 * s, plaque.top() + 8 * s))

    def _paint_comic_compact(self, painter: QPainter, skin_obj) -> None:  # noqa: ANN001
        w, h = self.width(), self.height()
        s = self._scale
        bw = max(2.0, skin_obj.border_width * s * 0.75)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(skin_obj.border)))
        painter.drawRoundedRect(QRectF(4 * s, 4 * s, w - 4 * s, h - 4 * s), h / 2.4, h / 2.4)
        painter.setBrush(QBrush(QColor(skin_obj.accent_2)))
        painter.setPen(QPen(QColor(skin_obj.border), bw))
        painter.drawRoundedRect(QRectF(bw / 2, bw / 2, w - bw - 4 * s, h - bw - 4 * s), h / 2.4, h / 2.4)

        cd_font = QFont("Segoe UI", max(10, int(15 * s)), QFont.Weight.ExtraBold)
        draw_outlined_text(painter, QRectF(14 * s, 4 * s, w - 28 * s, h * 0.62), self._countdown, cd_font,
                           fill="#FFFFFF", stroke=skin_obj.border, stroke_width=4.0 * s)

        bar_w = w - 44 * s
        bar_h = 6 * s
        bar_x = 22 * s
        bar_y = h - 18 * s
        painter.setPen(QPen(QColor(skin_obj.border), max(1.5, bw * 0.6)))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 3 * s, 3 * s)
        if self._progress > 0.01:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(skin_obj.accent)))
            painter.drawRoundedRect(
                QRectF(bar_x, bar_y, bar_w * max(0.0, min(1.0, self._progress)), bar_h), 3 * s, 3 * s
            )
        self._paint_link_dot(painter, QPointF(w - 14 * s, 14 * s))

    def _paint_full(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        pixmap = pet_pixmap(self._theme)
        if not pixmap.isNull():
            painter.drawPixmap(0, 0, w, h, pixmap)

        scale = self._scale
        bounds = THEME_BOUNDS.get(self._theme, THEME_BOUNDS["afternoon"])
        plaque = QRectF(bounds.x() * scale, bounds.y() * scale, bounds.width() * scale, bounds.height() * scale)
        narrow = plaque.width() < 96 * scale

        # 玻璃铭牌
        bg = QColor(18, 11, 6, 150 if not self._hover else 185)
        border = QColor(255, 236, 205, 60 if not self._hover else 120)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(QBrush(bg))
        painter.drawRoundedRect(plaque, 8 * scale, 8 * scale)

        # 天气
        font_weather = QFont("Microsoft YaHei UI", max(6, int(7 * scale)))
        font_weather.setBold(True)
        painter.setFont(font_weather)
        weather_str = self._weather_text
        if narrow:
            weather_str = weather_str.split("·")[-1]
        metrics = painter.fontMetrics()
        text_w = metrics.horizontalAdvance(weather_str)
        icon_size = 11.0 * scale
        gap = 4.0 * scale
        total = icon_size + gap + text_w
        start_x = plaque.center().x() - total / 2.0
        line_y = plaque.top() + 3.0 * scale
        if weather_str:
            self._draw_weather_icon(painter, QRectF(start_x, line_y + 1.5 * scale, icon_size, icon_size),
                                    self._weather_type)
            painter.setPen(QColor("#FEF3C7"))
            painter.drawText(
                QRectF(start_x + icon_size + gap, line_y, text_w + 6 * scale, 14 * scale),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, weather_str,
            )

        # 倒计时
        cd_font = QFont("Segoe UI", max(8, int((11 if narrow else 13) * scale)), QFont.Weight.Bold)
        cd_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, (0.8 if narrow else 1.2) * scale)
        painter.setFont(cd_font)
        cd_rect = QRectF(plaque.left(), plaque.top() + 17 * scale, plaque.width(), 20 * scale)
        painter.setPen(QColor(0, 0, 0, 150))
        painter.drawText(cd_rect.translated(0, 1.0 * scale), Qt.AlignmentFlag.AlignCenter, self._countdown)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(cd_rect, Qt.AlignmentFlag.AlignCenter, self._countdown)

        # 进度条
        bar_w = min(plaque.width() - 32 * scale, 108 * scale)
        bar_h = 3.5 * scale
        bar_x = plaque.center().x() - bar_w / 2.0
        bar_y = plaque.top() + 39.5 * scale
        bar_rect = QRectF(bar_x, bar_y, bar_w, bar_h)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 0.6))
        painter.setBrush(QBrush(QColor(0, 0, 0, 140)))
        painter.drawRoundedRect(bar_rect, bar_h / 2, bar_h / 2)
        if self._progress > 0.01:
            fill = QRectF(bar_x, bar_y, bar_w * max(0.0, min(1.0, self._progress)), bar_h)
            gradient = QLinearGradient(fill.topLeft(), fill.topRight())
            gradient.setColorAt(0.0, QColor(ACCENT))
            gradient.setColorAt(1.0, QColor(ACCENT_2))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(fill, bar_h / 2, bar_h / 2)

        # 底部文案
        font_sub = QFont("Microsoft YaHei UI", max(6, int((6 if narrow else 7) * scale)))
        font_sub.setWeight(QFont.Weight.Medium)
        painter.setFont(font_sub)
        if self._hover:
            text = THEME_TIPS.get(self._theme, "保持好心情")
            color = QColor("#FEF08A")
        elif self._target_text:
            short = self._sub_text.replace("距离下班 ", "余").replace("小时", "h").replace("分", "m")
            text = f"目标 {self._target_text} · {short}" if not narrow else f"目标 {self._target_text}"
            color = QColor("#FDE68A")
        else:
            text = self._sub_text or "下班倒计时"
            color = QColor("#FDE68A")
        painter.setPen(color)
        painter.drawText(
            QRectF(plaque.left(), plaque.top() + 46 * scale, plaque.width(), 16 * scale),
            Qt.AlignmentFlag.AlignCenter, text,
        )

        self._paint_link_dot(painter, QPointF(plaque.right() - 7 * scale, plaque.top() + 7 * scale))

    def _paint_compact(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        scale = self._scale
        rect = QRectF(0.5, 0.5, w - 1, h - 1)
        painter.setPen(QPen(QColor(255, 255, 255, 40 if not self._hover else 110), 1.0))
        painter.setBrush(QBrush(QColor(14, 20, 36, 215 if not self._hover else 235)))
        painter.drawRoundedRect(rect, h / 2.0, h / 2.0)

        cd_font = QFont("Segoe UI", max(10, int(15 * scale)), QFont.Weight.Bold)
        cd_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0 * scale)
        painter.setFont(cd_font)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(QRectF(18 * scale, 6 * scale, w - 36 * scale, h * 0.55),
                         Qt.AlignmentFlag.AlignCenter, self._countdown)

        bar_w = w - 44 * scale
        bar_h = 4 * scale
        bar_x = 22 * scale
        bar_y = h - 16 * scale
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(255, 255, 255, 30)))
        painter.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), bar_h / 2, bar_h / 2)
        if self._progress > 0.01:
            gradient = QLinearGradient(bar_x, bar_y, bar_x + bar_w, bar_y)
            gradient.setColorAt(0.0, QColor(ACCENT))
            gradient.setColorAt(1.0, QColor(ACCENT_2))
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(
                QRectF(bar_x, bar_y, bar_w * max(0.0, min(1.0, self._progress)), bar_h), bar_h / 2, bar_h / 2
            )
        self._paint_link_dot(painter, QPointF(w - 12 * scale, 12 * scale))

    def _paint_link_dot(self, painter: QPainter, center: QPointF) -> None:
        if self._link_state not in ("connected", "waiting", "connecting"):
            return
        color = {
            "connected": QColor(SUCCESS),
            "waiting": QColor("#FBBF24"),
            "connecting": QColor(ACCENT_2),
        }[self._link_state]
        painter.setPen(QPen(QColor(255, 255, 255, 180), 1.0))
        painter.setBrush(QBrush(color))
        painter.drawEllipse(center, 3.2 * self._scale, 3.2 * self._scale)

    def _draw_weather_icon(self, painter: QPainter, rect: QRectF, w_type: str) -> None:
        cx, cy = rect.center().x(), rect.center().y()
        r = rect.width() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        if "晴" in w_type and "云" not in w_type and "雨" not in w_type:
            painter.setBrush(QBrush(QColor("#F59E0B")))
            painter.drawEllipse(QRectF(cx - r * 0.45, cy - r * 0.45, r * 0.9, r * 0.9))
            pen = QPen(QColor("#F59E0B"), 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            for angle in range(0, 360, 45):
                rad = math.radians(angle)
                painter.drawLine(
                    QPointF(cx + math.cos(rad) * r * 0.62, cy + math.sin(rad) * r * 0.62),
                    QPointF(cx + math.cos(rad) * r * 0.95, cy + math.sin(rad) * r * 0.95),
                )
        elif "雨" in w_type or "雷" in w_type:
            painter.setBrush(QBrush(QColor("#94A3B8")))
            path = QPainterPath()
            path.addEllipse(QRectF(cx - r * 0.75, cy - r * 0.55, r * 0.85, r * 0.85))
            path.addEllipse(QRectF(cx - r * 0.15, cy - r * 0.8, r * 0.95, r * 0.95))
            path.addRoundedRect(QRectF(cx - r * 0.85, cy - r * 0.2, r * 1.7, r * 0.6), r * 0.2, r * 0.2)
            painter.drawPath(path)
            pen = QPen(QColor("#38BDF8"), 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            for dx in (-0.35, 0.1, 0.55):
                painter.drawLine(QPointF(cx + dx * r, cy + r * 0.45), QPointF(cx + (dx - 0.15) * r, cy + r * 0.9))
        elif "雪" in w_type:
            pen = QPen(QColor("#E2E8F0"), 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            for angle in (0, 60, 120):
                rad = math.radians(angle)
                painter.drawLine(
                    QPointF(cx - math.cos(rad) * r * 0.8, cy - math.sin(rad) * r * 0.8),
                    QPointF(cx + math.cos(rad) * r * 0.8, cy + math.sin(rad) * r * 0.8),
                )
        else:
            if "多云" in w_type:
                painter.setBrush(QBrush(QColor("#FBBF24")))
                painter.drawEllipse(QRectF(cx - r * 0.1, cy - r * 0.75, r * 0.7, r * 0.7))
            painter.setBrush(QBrush(QColor("#94A3B8") if "阴" in w_type else QColor("#E2E8F0")))
            path = QPainterPath()
            path.addEllipse(QRectF(cx - r * 0.75, cy - r * 0.35, r * 0.85, r * 0.85))
            path.addEllipse(QRectF(cx - r * 0.15, cy - r * 0.65, r * 0.95, r * 0.95))
            path.addRoundedRect(QRectF(cx - r * 0.85, cy - r * 0.1, r * 1.8, r * 0.7), r * 0.2, r * 0.2)
            painter.drawPath(path)

    # ------------------------------------------------------------------ #
    # 交互
    # ------------------------------------------------------------------ #
    def _animate_hover(self) -> None:
        target = 1.0 if self._hover else 0.0
        if abs(self._hover_anim - target) < 0.01:
            self._hover_anim = target
            self._anim_timer.stop()
        else:
            self._hover_anim += (target - self._hover_anim) * 0.28
        self.update()

    def enterEvent(self, event) -> None:  # noqa: ANN001
        self._hover = True
        self._anim_timer.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: ANN001
        self._hover = False
        self._anim_timer.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if not bool((self._cfg.get("widget", {}) or {}).get("locked", False)):
                self._dragging = True
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self._save_position()
            event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_settings_requested.emit()
            event.accept()

    def contextMenuEvent(self, event) -> None:  # noqa: ANN001
        menu = QMenu(self)
        widget_cfg = self._cfg.get("widget", {}) or {}

        theme_menu = menu.addMenu(tr("widget_theme"))
        group = QActionGroup(self)
        group.setExclusive(True)
        auto = QAction(tr("widget_theme_auto"), theme_menu)
        auto.setCheckable(True)
        auto.setChecked(str(widget_cfg.get("theme") or "auto") == "auto")
        auto.triggered.connect(lambda: self._set_theme("auto"))
        group.addAction(auto)
        theme_menu.addAction(auto)
        theme_menu.addSeparator()
        for key in PET_THEMES:
            name, span = THEME_NAMES[key]
            action = QAction(f"{name} ({span})", theme_menu)
            action.setCheckable(True)
            action.setChecked(str(widget_cfg.get("theme")) == key)
            action.triggered.connect(lambda _checked=False, k=key: self._set_theme(k))
            group.addAction(action)
            theme_menu.addAction(action)

        lock_action = QAction(tr("widget_lock"), menu)
        lock_action.setCheckable(True)
        lock_action.setChecked(bool(widget_cfg.get("locked", False)))
        lock_action.triggered.connect(self._set_locked)
        menu.addAction(lock_action)

        top_action = QAction(tr("widget_top"), menu)
        top_action.setCheckable(True)
        top_action.setChecked(bool(widget_cfg.get("always_on_top", True)))
        top_action.triggered.connect(self._set_top)
        menu.addAction(top_action)

        compact_action = QAction(tr("widget_compact"), menu)
        compact_action.setCheckable(True)
        compact_action.setChecked(bool(widget_cfg.get("compact", False)))
        compact_action.triggered.connect(self._set_compact)
        menu.addAction(compact_action)

        menu.addSeparator()
        settings_action = QAction(tr("tray_open"), menu)
        settings_action.triggered.connect(self.open_settings_requested.emit)
        menu.addAction(settings_action)
        preview_action = QAction(tr("tray_preview"), menu)
        preview_action.triggered.connect(self.preview_requested.emit)
        menu.addAction(preview_action)
        hide_action = QAction(tr("tray_widget"), menu)
        hide_action.triggered.connect(self._hide)
        menu.addAction(hide_action)
        menu.addSeparator()
        exit_action = QAction(tr("tray_exit"), menu)
        exit_action.triggered.connect(self.exit_requested.emit)
        menu.addAction(exit_action)
        menu.exec(QCursor.pos())

    # ---- 菜单动作 -------------------------------------------------------- #
    def _set_theme(self, key: str) -> None:
        self._cfg.set("widget.theme", key)
        self.refresh()

    def _set_locked(self, checked: bool) -> None:
        self._cfg.set("widget.locked", bool(checked))

    def _set_top(self, checked: bool) -> None:
        self._cfg.set("widget.always_on_top", bool(checked))
        self.apply_config()

    def _set_compact(self, checked: bool) -> None:
        self._cfg.set("widget.compact", bool(checked))
        self.apply_config()

    def _hide(self) -> None:
        self._cfg.set("widget.enabled", False)
        self.hide()

    # ---- 位置 ------------------------------------------------------------ #
    def _restore_position(self) -> None:
        widget_cfg = self._cfg.get("widget", {}) or {}
        x = int(widget_cfg.get("x", -1) or -1)
        y = int(widget_cfg.get("y", -1) or -1)
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else None
        if area is None:
            return
        if x < 0 or y < 0 or x > area.width() - 40 or y > area.height() - 40:
            self.move(area.right() - self.width() - 28, area.bottom() - self.height() - 40)
        else:
            self.move(x, y)

    def _save_position(self) -> None:
        self._cfg.set("widget.x", int(self.pos().x()))
        self._cfg.set("widget.y", int(self.pos().y()))

    def reset_position(self) -> None:
        self._cfg.set("widget.x", -1)
        self._cfg.set("widget.y", -1)
        self._restore_position()
