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
from app.ui.assets import PET_THEMES, has_skin_pet_variant, pet_pixmap, skin_pet_pixmap
from app.ui.safe import safe_paint
from app.ui.skins import skin as get_skin
from app.ui.theme import ACCENT, ACCENT_2, SUCCESS

BASE_W = 260
BASE_H = 212
COMPACT_W = 188
COMPACT_H = 64

# 漫画皮肤透明猫咪挂件在 260×212 基准尺寸下的铭牌安全区（避开猫爪与边框）
SKIN_PET_BOUNDS = {
    "comic": QRectF(26, 140, 208, 54),
    "manga": QRectF(24, 128, 212, 68),
    "pop": QRectF(44, 128, 172, 58),
    "pixel": QRectF(28, 138, 204, 54),
    "reimu": QRectF(46, 134, 168, 56),
    "marisa": QRectF(36, 138, 188, 54),
    "reimari": QRectF(38, 146, 184, 42),
    "remilia": QRectF(36, 134, 188, 56),
    "sakuya": QRectF(36, 132, 188, 58),
    "lofi": QRectF(40, 132, 180, 56),
    "ghibli": QRectF(44, 128, 172, 56),
}

# 各装扮在 260×212 基准尺寸下的铭牌安全区（避开插画中的挂钟/咖啡杯/围巾等元素）
THEME_BOUNDS = {
    "morning": QRectF(40, 132, 180, 56),
    "noon": QRectF(40, 134, 180, 54),
    "afternoon": QRectF(40, 134, 180, 54),
    "evening": QRectF(40, 142, 180, 46),
    "night": QRectF(40, 134, 180, 54),
    "rain": QRectF(40, 136, 180, 52),
    "cold": QRectF(40, 136, 180, 52),
    "hot": QRectF(40, 134, 180, 54),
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
    # 漫画皮肤：高精透明漫画猫插画 + 铭牌排版
    # ------------------------------------------------------------------ #
    def _paint_comic(self, painter: QPainter, skin_obj) -> None:  # noqa: ANN001
        w, h = self.width(), self.height()
        s = self._scale

        if getattr(self, "_compact", False):
            self._paint_comic_compact(painter, skin_obj)
            return

        pixmap = skin_pet_pixmap(skin_obj.key, self._theme)
        if not pixmap.isNull():
            painter.drawPixmap(0, 0, w, h, pixmap)
        else:
            # 极简兜底面板（仅在资源缺失时触发）
            bw = max(2.0, skin_obj.border_width * s * 0.75)
            radius = 14 * s
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(skin_obj.border)))
            painter.drawRoundedRect(QRectF(5 * s, 5 * s, w - 5 * s, h - 5 * s), radius, radius)
            painter.setBrush(QBrush(QColor(skin_obj.surface)))
            painter.setPen(QPen(QColor(skin_obj.border), bw))
            painter.drawRoundedRect(QRectF(bw / 2, bw / 2, w - bw - 5 * s, h - bw - 5 * s), radius, radius)

        bounds = SKIN_PET_BOUNDS.get(skin_obj.key, QRectF(28, 132, 204, 60))
        plaque = QRectF(bounds.x() * s, bounds.y() * s, bounds.width() * s, bounds.height() * s)
        narrow = plaque.width() < 180 * s

        tight = plaque.height() <= 46 * s

        # 1. 天气图标 + 天气状态（所有 12 套皮肤均实时响应天气状态）
        weather = self._weather_text or ""
        if weather:
            font_weather = QFont("Microsoft YaHei UI", max(6, int((6.0 if tight else (6.5 if narrow else 7.2)) * s)))
            font_weather.setBold(True)
            painter.setFont(font_weather)
            metrics = painter.fontMetrics()
            text_w = metrics.horizontalAdvance(weather)
            icon_sz = (8.5 if tight else 10.5) * s
            gap = 3.5 * s
            total_w = icon_sz + gap + text_w
            start_x = plaque.center().x() - total_w / 2.0
            line_y = plaque.top() + (0.0 if tight else 1.0) * s
            line_h = (10.5 if tight else 13.0) * s
            self._draw_weather_icon(
                painter,
                QRectF(start_x, line_y + (line_h - icon_sz) / 2.0, icon_sz, icon_sz),
                self._weather_type,
            )
            plaque_dim = "#5C4D46" if not skin_obj.is_light else skin_obj.text_dim
            painter.setPen(QColor(plaque_dim))
            painter.drawText(
                QRectF(start_x + icon_sz + gap, line_y, text_w + 6 * s, line_h),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, weather,
            )

        # 2. 主倒计时（高对比粗体，清晰易读）
        cd_pt = (12.5 if tight else (13.5 if narrow else 15.5)) * s
        cd_font = QFont("Segoe UI", max(9, int(cd_pt)), QFont.Weight.Black)
        cd_rect = QRectF(plaque.left() + 2 * s, plaque.top() + (9.5 if tight else 12.5) * s, plaque.width() - 4 * s, (18.0 if tight else 22.0) * s)
        painter.setFont(cd_font)
        # 轻硬投影提升立体感
        if skin_obj.key == "comic":
            painter.setPen(QColor("#FFE042"))
            painter.drawText(cd_rect.translated(1.5 * s, 1.5 * s), Qt.AlignmentFlag.AlignCenter, self._countdown)
            painter.setPen(QColor("#141414"))
            painter.drawText(cd_rect, Qt.AlignmentFlag.AlignCenter, self._countdown)
        elif skin_obj.key == "pop":
            painter.setPen(QColor("#FFD1E8"))
            painter.drawText(cd_rect.translated(1.5 * s, 1.5 * s), Qt.AlignmentFlag.AlignCenter, self._countdown)
            painter.setPen(QColor("#2E114D"))
            painter.drawText(cd_rect, Qt.AlignmentFlag.AlignCenter, self._countdown)
        elif skin_obj.key in ("pixel", "marisa", "reimari"):
            painter.setPen(QColor("#FFE066"))
            painter.drawText(cd_rect.translated(1.5 * s, 1.5 * s), Qt.AlignmentFlag.AlignCenter, self._countdown)
            painter.setPen(QColor("#1D1A2F"))
            painter.drawText(cd_rect, Qt.AlignmentFlag.AlignCenter, self._countdown)
        elif skin_obj.key in ("remilia", "sakuya", "lofi", "ghibli"):
            cd_ink = {"remilia": "#3B1824", "sakuya": "#232F42", "lofi": "#2D211A", "ghibli": "#25382E"}[skin_obj.key]
            painter.setPen(QColor(cd_ink))
            painter.drawText(cd_rect, Qt.AlignmentFlag.AlignCenter, self._countdown)
        elif skin_obj.key == "reimu":
            painter.setPen(QColor("#FECDD3"))
            painter.drawText(cd_rect.translated(1.5 * s, 1.5 * s), Qt.AlignmentFlag.AlignCenter, self._countdown)
            painter.setPen(QColor("#2D0E14"))
            painter.drawText(cd_rect, Qt.AlignmentFlag.AlignCenter, self._countdown)
        else:
            painter.setPen(QColor("#0D0D0D"))
            painter.drawText(cd_rect, Qt.AlignmentFlag.AlignCenter, self._countdown)

        # 3. 漫画进度条
        bar_w = plaque.width() - (22 if narrow else 28) * s
        bar_h = (5.0 if tight else 6.5) * s
        bar_x = plaque.center().x() - bar_w / 2.0
        bar_y = plaque.top() + (27.5 if tight else 35.5) * s
        bar_rect = QRectF(bar_x, bar_y, bar_w, bar_h)
        bar_border = "#3B2F2F" if not skin_obj.is_light else skin_obj.border
        painter.setPen(QPen(QColor(bar_border), max(1.3, 1.8 * s)))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        bar_r = 0.0 if skin_obj.radius == 0 else bar_h / 2.0
        painter.drawRoundedRect(bar_rect, bar_r, bar_r)
        if self._progress > 0.01:
            inner_pad = 1.0 * s
            fill_w = max(bar_h, (bar_w - inner_pad * 2) * max(0.0, min(1.0, self._progress)))
            fill = QRectF(bar_x + inner_pad, bar_y + inner_pad, min(bar_w - inner_pad * 2, fill_w), bar_h - inner_pad * 2)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(skin_obj.accent)))
            painter.drawRoundedRect(fill, bar_r, bar_r)

        # 4. 底部目标/提示文案
        font_sub = QFont("Microsoft YaHei UI", max(6, int((6.5 if narrow else 7.0) * s)))
        font_sub.setBold(True)
        painter.setFont(font_sub)
        plaque_dim = "#5C4D46" if not skin_obj.is_light else skin_obj.text_dim
        painter.setPen(QColor(plaque_dim))
        if self._hover:
            text = THEME_TIPS.get(self._theme, "保持好心情")
        elif self._target_text:
            short = self._sub_text.replace("距离下班 ", "余").replace("小时", "h").replace("分", "m")
            text = f"目标 {self._target_text} · {short}"
        else:
            text = self._sub_text or "下班倒计时"
        painter.drawText(
            QRectF(plaque.left() + 4 * s, plaque.top() + (33.0 if tight else 43.0) * s, plaque.width() - 8 * s, (10.5 if tight else 13.0) * s),
            Qt.AlignmentFlag.AlignCenter, text,
        )

        if not has_skin_pet_variant(skin_obj.key, self._theme):
            self._paint_theme_props(painter, skin_obj, plaque, w, h, s)
        self._paint_link_dot(painter, QPointF(plaque.right() - 6 * s, plaque.top() + 6 * s))

    def _paint_comic_compact(self, painter: QPainter, skin_obj) -> None:  # noqa: ANN001
        w, h = self.width(), self.height()
        s = self._scale
        hard = bool(skin_obj.hard_shadow)
        bw = max(2.0, skin_obj.border_width * s * 0.75) if hard else max(1.2, 1.5 * s)
        off = 4.0 * s if hard else 0.0
        rad = 0.0 if skin_obj.radius == 0 else (h - off) / 2.2

        if hard:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(skin_obj.border)))
            painter.drawRoundedRect(QRectF(off + bw / 2, off + bw / 2, w - off - bw, h - off - bw), rad, rad)
            fill_col = QColor(skin_obj.bubble_bg if skin_obj.bubble_bg != "transparent" else skin_obj.surface)
            border_col = QColor(skin_obj.border)
        else:
            fill_col = QColor(skin_obj.surface)
            border_col = QColor(skin_obj.border)
            if not border_col.isValid():
                border_col = QColor(skin_obj.accent)
                border_col.setAlpha(90)

        painter.setBrush(QBrush(fill_col))
        painter.setPen(QPen(border_col, bw))
        painter.drawRoundedRect(QRectF(bw / 2, bw / 2, w - off - bw, h - off - bw), rad, rad)

        # 天气图标 + 倒计时居中并排
        cd_font = QFont("Segoe UI", max(10, int(13.5 * s)), QFont.Weight.Black)
        painter.setFont(cd_font)
        metrics = painter.fontMetrics()
        tw = metrics.horizontalAdvance(self._countdown)
        icon_sz = 12.0 * s
        gap = 5.0 * s
        has_w = bool(self._weather_type)
        total = (icon_sz + gap if has_w else 0.0) + tw
        sx = (w - off) / 2.0 - total / 2.0
        top_y = 6.0 * s
        row_h = h * 0.50
        if has_w:
            self._draw_weather_icon(painter, QRectF(sx, top_y + (row_h - icon_sz) / 2.0, icon_sz, icon_sz), self._weather_type)
            sx += icon_sz + gap
        text_col = QColor(skin_obj.bubble_text if hard and skin_obj.bubble_bg != "transparent" else skin_obj.text)
        painter.setPen(text_col)
        painter.drawText(QRectF(sx, top_y, tw + 8 * s, row_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._countdown)

        bar_w = w - off - 40 * s
        bar_h = 5.5 * s
        bar_x = 20 * s
        bar_y = h - off - 14.5 * s
        bar_r = 0.0 if skin_obj.radius == 0 else bar_h / 2.0
        if hard:
            painter.setPen(QPen(QColor(skin_obj.border), max(1.3, bw * 0.55)))
            painter.setBrush(QBrush(QColor("#FFFFFF")))
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(skin_obj.surface_2)))
        painter.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), bar_r, bar_r)
        if self._progress > 0.01:
            pad = 1.0 if hard else 0.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(skin_obj.accent)))
            painter.drawRoundedRect(
                QRectF(bar_x + pad, bar_y + pad, max(4.0, (bar_w - pad * 2) * max(0.0, min(1.0, self._progress))), bar_h - pad * 2),
                bar_r, bar_r,
            )
        self._paint_link_dot(painter, QPointF(w - off - 12 * s, 12 * s))

    def _paint_full(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        pixmap = pet_pixmap(self._theme)
        if not pixmap.isNull():
            painter.drawPixmap(0, 0, w, h, pixmap)

        scale = self._scale
        bounds = THEME_BOUNDS.get(self._theme, THEME_BOUNDS["afternoon"])
        plaque = QRectF(bounds.x() * scale, bounds.y() * scale, bounds.width() * scale, bounds.height() * scale)
        tight = plaque.height() <= 48 * scale

        # 天气图标 + 文本（直接印在奶油木牌上，清爽无黑框）
        font_weather = QFont("Microsoft YaHei UI", max(6, int((6.2 if tight else 7.2) * scale)))
        font_weather.setBold(True)
        painter.setFont(font_weather)
        weather_str = self._weather_text
        if weather_str:
            metrics = painter.fontMetrics()
            text_w = metrics.horizontalAdvance(weather_str)
            icon_size = (8.5 if tight else 10.5) * scale
            gap = 3.5 * scale
            total = icon_size + gap + text_w
            start_x = plaque.center().x() - total / 2.0
            line_y = plaque.top() + (0.0 if tight else 1.0) * scale
            line_h = (11.0 if tight else 13.0) * scale
            self._draw_weather_icon(
                painter,
                QRectF(start_x, line_y + (line_h - icon_size) / 2.0, icon_size, icon_size),
                self._weather_type,
            )
            painter.setPen(QColor("#5C483A"))
            painter.drawText(
                QRectF(start_x + icon_size + gap, line_y, text_w + 6 * scale, line_h),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, weather_str,
            )

        # 倒计时（深咖啡粗体）
        cd_font = QFont("Segoe UI", max(9, int((13.5 if tight else 15.0) * scale)), QFont.Weight.Black)
        painter.setFont(cd_font)
        cd_rect = QRectF(plaque.left(), plaque.top() + (10.0 if tight else 13.0) * scale, plaque.width(), (19.0 if tight else 22.0) * scale)
        painter.setPen(QColor("#2D211A"))
        painter.drawText(cd_rect, Qt.AlignmentFlag.AlignCenter, self._countdown)

        # 进度条
        bar_w = plaque.width() - 26 * scale
        bar_h = (5.0 if tight else 6.0) * scale
        bar_x = plaque.center().x() - bar_w / 2.0
        bar_y = plaque.top() + (30.0 if tight else 36.0) * scale
        bar_rect = QRectF(bar_x, bar_y, bar_w, bar_h)
        painter.setPen(QPen(QColor("#4A3528"), max(1.2, 1.5 * scale)))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRoundedRect(bar_rect, bar_h / 2, bar_h / 2)
        if self._progress > 0.01:
            pad = 0.8 * scale
            fill = QRectF(bar_x + pad, bar_y + pad, max(bar_h, (bar_w - pad * 2) * max(0.0, min(1.0, self._progress))), bar_h - pad * 2)
            gradient = QLinearGradient(fill.topLeft(), fill.topRight())
            gradient.setColorAt(0.0, QColor("#D98A46"))
            gradient.setColorAt(1.0, QColor("#E6A85C"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(fill, bar_h / 2, bar_h / 2)

        # 底部文案
        font_sub = QFont("Microsoft YaHei UI", max(6, int((6.2 if tight else 7.0) * scale)))
        font_sub.setBold(True)
        painter.setFont(font_sub)
        if self._hover:
            text = THEME_TIPS.get(self._theme, "保持好心情")
            color = QColor("#B45309")
        elif self._target_text:
            short = self._sub_text.replace("距离下班 ", "余").replace("小时", "h").replace("分", "m")
            text = f"目标 {self._target_text} · {short}"
            color = QColor("#6B5444")
        else:
            text = self._sub_text or "下班倒计时"
            color = QColor("#6B5444")
        painter.setPen(color)
        painter.drawText(
            QRectF(plaque.left(), plaque.top() + (36.0 if tight else 43.5) * scale, plaque.width(), (11.0 if tight else 13.0) * scale),
            Qt.AlignmentFlag.AlignCenter, text,
        )

        self._paint_link_dot(painter, QPointF(plaque.right() - 7 * scale, plaque.top() + 7 * scale))

    def _paint_theme_props(self, painter: QPainter, skin_obj, plaque: QRectF, w: int, h: int, s: float) -> None:  # noqa: ANN001
        """为全部皮肤叠加 8 种时间/天气状态专属贴纸挂件（咖啡/打盹/时钟/彩旗/月夜/雨伞/积雪/西瓜）。"""
        theme = self._theme or "afternoon"
        mono = skin_obj.key == "manga"
        ink = QColor("#111111" if mono else ("#2D211A" if not skin_obj.is_light else skin_obj.border))
        if not ink.isValid() or ink.alpha() < 180:
            ink = QColor("#2D211A")
        outline = QPen(ink, max(1.4, 1.8 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

        painter.save()

        if theme == "morning":
            # 晨间咖啡：木牌左上角冒热气的小咖啡杯
            cx, cy = plaque.left() + 14 * s, plaque.top() - 4 * s
            # 蒸汽波浪
            steam_pen = QPen(QColor("#78716C" if mono else "#B08968"), max(1.2, 1.5 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(steam_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for dx in (-3.5, 2.5):
                sp = QPainterPath()
                sp.moveTo(cx + dx * s, cy - 11 * s)
                sp.quadTo(cx + (dx - 3) * s, cy - 16 * s, cx + dx * s, cy - 21 * s)
                painter.drawPath(sp)
            # 杯耳
            painter.setPen(outline)
            painter.drawArc(QRectF(cx + 6 * s, cy - 6 * s, 7 * s, 8 * s), -90 * 16, 180 * 16)
            # 杯身
            cup = QPainterPath()
            cup.addRoundedRect(QRectF(cx - 8 * s, cy - 8 * s, 16 * s, 12 * s), 3.5 * s, 3.5 * s)
            painter.setBrush(QBrush(QColor("#FFFFFF" if mono else "#FFF7ED")))
            painter.drawPath(cup)
            # 咖啡液面
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor("#333333" if mono else "#7C4A2D")))
            painter.drawEllipse(QRectF(cx - 6 * s, cy - 7 * s, 12 * s, 3.2 * s))

        elif theme == "noon":
            # 午间打盹：左侧漂浮 Zzz 泡泡
            painter.setPen(outline)
            font_z = QFont("Segoe UI", max(7, int(9 * s)), QFont.Weight.Black)
            painter.setFont(font_z)
            for bx, by, r, ch in ((0.16, 0.34, 8.5, "z"), (0.11, 0.22, 10.5, "Z")):
                cx, cy = bx * w, by * h
                painter.setBrush(QBrush(QColor("#FFFFFF" if mono else "#FFFBEB")))
                painter.setPen(outline)
                painter.drawEllipse(QPointF(cx, cy), r * s, r * s)
                painter.setPen(ink)
                painter.drawText(QRectF(cx - r * s, cy - r * s, r * 2 * s, r * 2 * s), Qt.AlignmentFlag.AlignCenter, ch)

        elif theme == "afternoon":
            # 午后期待：木牌右上角圆时钟 + 左侧小星星
            cx, cy, r = plaque.right() - 12 * s, plaque.top() - 2 * s, 11.5 * s
            painter.setPen(outline)
            painter.setBrush(QBrush(QColor("#FFFFFF" if mono else "#FEF3C7")))
            painter.drawEllipse(QPointF(cx, cy), r, r)
            painter.setBrush(QBrush(QColor("#FFFFFF")))
            painter.drawEllipse(QPointF(cx, cy), r * 0.78, r * 0.78)
            # 指针（指向 16:00 -> 期待下班）
            hand_pen = QPen(ink, max(1.4, 1.8 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(hand_pen)
            painter.drawLine(QPointF(cx, cy), QPointF(cx, cy - r * 0.52))
            painter.drawLine(QPointF(cx, cy), QPointF(cx + r * 0.42, cy + r * 0.24))
            # 左侧两颗小闪星
            self._draw_star4(painter, QPointF(0.15 * w, 0.26 * h), 7 * s, "#FFFFFF" if mono else "#FACC15", outline)
            self._draw_star4(painter, QPointF(0.11 * w, 0.38 * h), 4.5 * s, "#FFFFFF" if mono else "#FDE047", outline)

        elif theme == "evening":
            # 晚间庆祝：两侧彩带与闪星 + 铭牌顶部两侧小彩旗
            colors = ("#D4D4D8", "#A1A1AA", "#FFFFFF", "#71717A") if mono else ("#FB7185", "#FBBF24", "#34D399", "#60A5FA")
            # 顶部左右各 2 面小三角旗
            for idx, fx in enumerate((plaque.left() + 8 * s, plaque.left() + 22 * s, plaque.right() - 34 * s, plaque.right() - 20 * s)):
                flag = QPainterPath()
                flag.moveTo(fx, plaque.top() - 2 * s)
                flag.lineTo(fx + 12 * s, plaque.top() - 2 * s)
                flag.lineTo(fx + 6 * s, plaque.top() + 8 * s)
                flag.closeSubpath()
                painter.setPen(QPen(ink, max(1.1, 1.3 * s)))
                painter.setBrush(QBrush(QColor(colors[idx % len(colors)])))
                painter.drawPath(flag)
            # 两侧闪星
            self._draw_star4(painter, QPointF(0.13 * w, 0.22 * h), 6.5 * s, colors[1], outline)
            self._draw_star4(painter, QPointF(0.87 * w, 0.20 * h), 7.0 * s, colors[0], outline)
            self._draw_star4(painter, QPointF(0.84 * w, 0.36 * h), 4.5 * s, colors[2], outline)

        elif theme == "night":
            # 深夜月夜：左上角弯月 + 闪烁小星星
            mx, my, mr = 0.16 * w, 0.23 * h, 10.5 * s
            moon = QPainterPath()
            moon.addEllipse(QPointF(mx, my), mr, mr)
            cut = QPainterPath()
            cut.addEllipse(QPointF(mx + mr * 0.45, my - mr * 0.25), mr * 0.85, mr * 0.85)
            crescent = moon.subtracted(cut)
            painter.setPen(outline)
            painter.setBrush(QBrush(QColor("#FFFFFF" if mono else "#FDE047")))
            painter.drawPath(crescent)
            self._draw_star4(painter, QPointF(0.85 * w, 0.20 * h), 6.5 * s, "#FFFFFF" if mono else "#FEF08A", outline)
            self._draw_star4(painter, QPointF(0.89 * w, 0.34 * h), 4.5 * s, "#FFFFFF" if mono else "#FDE68A", outline)

        elif theme == "rain":
            # 雨天：右上角小绿荷叶伞 + 两侧细雨滴
            ux, uy = 0.80 * w, 0.22 * h
            # 伞柄
            painter.setPen(QPen(ink, max(1.6, 2.2 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(ux, uy), QPointF(ux - 6 * s, uy + 24 * s))
            # 荷叶伞面
            leaf = QPainterPath()
            leaf.addEllipse(QRectF(ux - 22 * s, uy - 9 * s, 44 * s, 18 * s))
            painter.setPen(outline)
            painter.setBrush(QBrush(QColor("#E4E4E7" if mono else "#4ADE80")))
            painter.drawPath(leaf)
            # 雨滴
            drop_fill = QColor("#D4D4D8" if mono else "#7DD3FC")
            for rx, ry in ((0.13, 0.20), (0.18, 0.34), (0.88, 0.34), (0.11, 0.44)):
                dx, dy = rx * w, ry * h
                drop = QPainterPath()
                drop.moveTo(dx, dy - 5 * s)
                drop.quadTo(dx + 4.2 * s, dy + 2 * s, dx, dy + 5 * s)
                drop.quadTo(dx - 4.2 * s, dy + 2 * s, dx, dy - 5 * s)
                painter.setPen(QPen(ink, max(1.0, 1.3 * s)))
                painter.setBrush(QBrush(drop_fill))
                painter.drawPath(drop)

        elif theme == "cold":
            # 寒冷：铭牌顶部左右积雪堆 + 两侧小雪花
            snow_fill = QColor("#FFFFFF")
            for sx in (plaque.left() + 4 * s, plaque.right() - 34 * s):
                snow = QPainterPath()
                snow.moveTo(sx, plaque.top() + 2 * s)
                snow.quadTo(sx + 8 * s, plaque.top() - 9 * s, sx + 16 * s, plaque.top() - 4 * s)
                snow.quadTo(sx + 24 * s, plaque.top() - 10 * s, sx + 30 * s, plaque.top() + 2 * s)
                snow.closeSubpath()
                painter.setPen(outline)
                painter.setBrush(QBrush(snow_fill))
                painter.drawPath(snow)
            flake_pen = QPen(QColor("#52525B" if mono else "#60A5FA"), max(1.3, 1.6 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(flake_pen)
            for fx, fy in ((0.14, 0.22), (0.18, 0.38), (0.85, 0.20), (0.88, 0.36)):
                cx, cy, r = fx * w, fy * h, 5.2 * s
                for deg in (0, 60, 120):
                    rad = math.radians(deg)
                    painter.drawLine(QPointF(cx - math.cos(rad) * r, cy - math.sin(rad) * r),
                                     QPointF(cx + math.cos(rad) * r, cy + math.sin(rad) * r))

        elif theme == "hot":
            # 酷暑：木牌左上角红西瓜角 + 右上角暖阳闪星
            wx, wy = plaque.left() + 18 * s, plaque.top() + 2 * s
            # 绿色瓜皮弧
            rind = QPainterPath()
            rind.moveTo(wx, wy - 18 * s)
            rind.lineTo(wx - 12 * s, wy)
            rind.quadTo(wx, wy + 5 * s, wx + 12 * s, wy)
            rind.closeSubpath()
            painter.setPen(outline)
            painter.setBrush(QBrush(QColor("#D4D4D8" if mono else "#22C55E")))
            painter.drawPath(rind)
            # 红色瓜瓤
            flesh = QPainterPath()
            flesh.moveTo(wx, wy - 16 * s)
            flesh.lineTo(wx - 9.5 * s, wy - 2.5 * s)
            flesh.quadTo(wx, wy + 1.5 * s, wx + 9.5 * s, wy - 2.5 * s)
            flesh.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor("#52525B" if mono else "#F43F5E")))
            painter.drawPath(flesh)
            # 西瓜籽
            painter.setBrush(QBrush(ink))
            for sx, sy in ((-3, -5), (0, -9), (3, -5)):
                painter.drawEllipse(QPointF(wx + sx * s, wy + sy * s), 1.1 * s, 1.5 * s)
            # 右上角暖阳小星
            self._draw_star4(painter, QPointF(0.86 * w, 0.22 * h), 7.5 * s, "#FFFFFF" if mono else "#FACC15", outline)

        painter.restore()

    @staticmethod
    def _draw_star4(painter: QPainter, center: QPointF, r: float, fill: str, pen: QPen) -> None:
        path = QPainterPath()
        pts = [
            QPointF(center.x(), center.y() - r),
            QPointF(center.x() + r * 0.32, center.y() - r * 0.32),
            QPointF(center.x() + r, center.y()),
            QPointF(center.x() + r * 0.32, center.y() + r * 0.32),
            QPointF(center.x(), center.y() + r),
            QPointF(center.x() - r * 0.32, center.y() + r * 0.32),
            QPointF(center.x() - r, center.y()),
            QPointF(center.x() - r * 0.32, center.y() - r * 0.32),
        ]
        path.moveTo(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        path.closeSubpath()
        painter.setPen(pen)
        painter.setBrush(QBrush(QColor(fill)))
        painter.drawPath(path)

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
