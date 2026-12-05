# -*- coding: utf-8 -*-
"""静态资源：挂件插画、皮肤背景/宠物插画、应用图标。

资源路径同时兼容「源码运行」与「PyInstaller 打包」两种形态。
"""
from __future__ import annotations

import os
import sys
from typing import Dict

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)

PET_THEMES = ("morning", "noon", "afternoon", "evening", "night", "rain", "cold", "hot")
SKIN_ART_KEYS = ("comic", "manga", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli")

_CACHE: Dict[str, QPixmap] = {}


def resource_root() -> str:
    """资源根目录（打包后位于 ``sys._MEIPASS``）。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return os.path.join(base, "app", "resources")
    # 源码运行：app/ui/assets.py → app/resources
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources")


def resource_path(*parts: str) -> str:
    return os.path.join(resource_root(), *parts)


def pet_pixmap(theme: str) -> QPixmap:
    """按装扮名读取猫咪挂件插画（带缓存，缺失时回退到午后款）。"""
    theme = theme if theme in PET_THEMES else "afternoon"
    cache_key = f"pet:{theme}"
    if cache_key in _CACHE:
        return _CACHE[cache_key]
    path = resource_path("pets", f"pet_{theme}.png")
    pixmap = QPixmap(path)
    if pixmap.isNull():
        fallback = resource_path("pets", "pet_afternoon.png")
        pixmap = QPixmap(fallback)
    _CACHE[cache_key] = pixmap
    return pixmap


def skin_bg_pixmap(skin_key: str) -> QPixmap:
    """按皮肤名读取全屏漫画背景插画（带缓存）。"""
    if skin_key not in SKIN_ART_KEYS:
        return QPixmap()
    cache_key = f"skin_bg:{skin_key}"
    if cache_key in _CACHE:
        return _CACHE[cache_key]
    for ext in ("jpg", "png"):
        path = resource_path("skins", f"bg_{skin_key}.{ext}")
        if os.path.exists(path):
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                _CACHE[cache_key] = pixmap
                return pixmap
    return QPixmap()


def skin_pet_pixmap(skin_key: str, theme: str = "") -> QPixmap:
    """按皮肤名与时间/天气状态读取透明挂件插画（优先加载 ``pet_<skin>_<theme>.png``，否则回退基础图）。"""
    if skin_key not in SKIN_ART_KEYS:
        return QPixmap()
    theme_key = theme if theme in PET_THEMES else ""
    cache_key = f"skin_pet:{skin_key}:{theme_key}" if theme_key else f"skin_pet:{skin_key}"
    if cache_key in _CACHE:
        return _CACHE[cache_key]
    candidates = []
    if theme_key:
        candidates.append(resource_path("skins", f"pet_{skin_key}_{theme_key}.png"))
    candidates.append(resource_path("skins", f"pet_{skin_key}.png"))
    for path in candidates:
        if os.path.exists(path):
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                _CACHE[cache_key] = pixmap
                return pixmap
    return QPixmap()


def has_skin_pet_variant(skin_key: str, theme: str) -> bool:
    """判断该皮肤是否存在独立绘制的时间/天气状态立绘。"""
    if skin_key not in SKIN_ART_KEYS or theme not in PET_THEMES:
        return False
    return os.path.exists(resource_path("skins", f"pet_{skin_key}_{theme}.png"))


def clear_cache() -> None:
    _CACHE.clear()


def create_app_icon(size: int = 64) -> QIcon:
    """应用图标：渐变圆角方块 + 指向 18:00 的表盘。"""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    rect = QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor("#5B8CFF"))
    gradient.setColorAt(0.55, QColor("#3B82F6"))
    gradient.setColorAt(1.0, QColor("#22D3EE"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(gradient))
    painter.drawRoundedRect(rect, size * 0.26, size * 0.26)

    # 高光
    highlight = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    highlight.setColorAt(0.0, QColor(255, 255, 255, 70))
    highlight.setColorAt(0.5, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(highlight))
    painter.drawRoundedRect(rect, size * 0.26, size * 0.26)

    center = QPointF(size / 2.0, size / 2.0)
    radius = size * 0.27
    ring = QPen(QColor(255, 255, 255, 240))
    ring.setWidthF(max(1.6, size * 0.055))
    ring.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(ring)
    painter.setBrush(QBrush(QColor(8, 14, 32, 60)))
    painter.drawEllipse(center, radius, radius)

    # 分针指向 12，时针指向 6（18:00）
    hand = QPen(QColor(255, 255, 255, 250))
    hand.setWidthF(max(1.4, size * 0.05))
    hand.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(hand)
    painter.drawLine(center, QPointF(center.x(), center.y() - radius * 0.62))
    hour = QPen(QColor(255, 255, 255, 255))
    hour.setWidthF(max(1.8, size * 0.065))
    hour.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(hour)
    painter.drawLine(center, QPointF(center.x(), center.y() + radius * 0.5))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor("#FFFFFF")))
    painter.drawEllipse(center, max(1.2, size * 0.045), max(1.2, size * 0.045))
    painter.end()

    result = QIcon()
    result.addPixmap(pixmap)
    return result


def create_tray_icon(state: str = "idle", size: int = 32) -> QIcon:
    """托盘图标：``idle`` / ``active``（跨屏已连接）两种状态。"""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(2, 2, size - 4, size - 4)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    if state == "active":
        gradient.setColorAt(0.0, QColor("#34D399"))
        gradient.setColorAt(1.0, QColor("#22D3EE"))
    else:
        gradient.setColorAt(0.0, QColor("#5B8CFF"))
        gradient.setColorAt(1.0, QColor("#22D3EE"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(gradient))
    painter.drawRoundedRect(rect, size * 0.26, size * 0.26)

    center = QPointF(size / 2.0, size / 2.0)
    pen = QPen(QColor(255, 255, 255, 245))
    pen.setWidthF(max(1.5, size * 0.07))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    radius = size * 0.26
    painter.drawLine(center, QPointF(center.x(), center.y() - radius * 0.6))
    painter.drawLine(center, QPointF(center.x(), center.y() + radius * 0.45))
    painter.setBrush(QBrush(QColor("#FFFFFF")))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(center, max(1.0, size * 0.05), max(1.0, size * 0.05))
    painter.end()

    result = QIcon()
    result.addPixmap(pixmap)
    return result


def font_family_available(family: str) -> bool:
    from PyQt6.QtGui import QFontDatabase

    return family in QFontDatabase.families()
