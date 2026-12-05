# -*- coding: utf-8 -*-
"""皮肤系统 + 漫画风绘制原语。

皮肤（Skin）把「配色 / 描边 / 圆角 / 投影 / 背景 / 装饰」打包成一个可切换的主题包：
* ``glass`` —— 默认的深色玻璃拟态；
* ``comic``  —— 美漫风：粗黑描边、硬投影、网点、集中线、对话气泡；
* ``manga``  —— 黑白日漫：纯黑白、网点纸、集中线、速度感；
* ``pop``    —— 波普糖果：高饱和糖果色、粗描边、波点。

同时提供漫画风绘制原语：网点（halftone）、集中线（speed lines）、爆炸框（burst）、
描边文字（outlined text）、对话气泡（SpeechBubble）、漫画按钮（ComicButton）。
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt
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
from PyQt6.QtWidgets import QLabel, QPushButton, QWidget

from app.ui.safe import safe_paint


# --------------------------------------------------------------------------- #
# 皮肤定义
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Skin:
    key: str
    name_zh: str
    name_en: str
    # 颜色
    bg: str
    surface: str
    surface_2: str
    surface_3: str
    text: str
    text_dim: str
    text_faint: str
    accent: str
    accent_2: str
    border: str
    # 形状
    border_width: int = 1
    radius: int = 16
    hard_shadow: bool = False
    shadow_offset: Tuple[int, int] = (0, 24)
    # 背景与装饰
    background: str = "aurora"
    halftone: bool = False
    speed_lines: bool = False
    bubble: bool = False
    outline_text: bool = False
    card_bg: str = "rgba(13, 20, 38, 0.72)"
    on_accent: str = "#FFFFFF"
    dot_color: str = "#000000"

    @property
    def name(self) -> str:
        from app.i18n import current_language

        return self.name_en if current_language() == "en_US" else self.name_zh

    @property
    def is_light(self) -> bool:
        return QColor(self.bg).lightness() > 128


GLASS = Skin(
    key="glass", name_zh="玻璃拟态", name_en="Glass",
    bg="#0B1020", surface="#111A2E", surface_2="#16203A", surface_3="#1D2947",
    text="#E8EEF9", text_dim="#9AA7BD", text_faint="#6B7A94",
    accent="#5B8CFF", accent_2="#22D3EE", border="rgba(255, 255, 255, 0.08)",
    border_width=1, radius=16, hard_shadow=False, shadow_offset=(0, 24),
    background="aurora", card_bg="rgba(13, 20, 38, 0.72)",
)

COMIC = Skin(
    key="comic", name_zh="美漫风", name_en="Comic",
    bg="#FFF8E1", surface="#FFFFFF", surface_2="#FFF3C4", surface_3="#FFE08A",
    text="#111111", text_dim="#444444", text_faint="#777777",
    accent="#FF3B30", accent_2="#FFD60A", border="#111111",
    border_width=4, radius=10, hard_shadow=True, shadow_offset=(8, 8),
    background="speedlines", halftone=True, speed_lines=True, bubble=True,
    outline_text=True, card_bg="#FFFFFF", on_accent="#FFFFFF", dot_color="#111111",
)

MANGA = Skin(
    key="manga", name_zh="黑白日漫", name_en="Manga",
    bg="#FFFFFF", surface="#FFFFFF", surface_2="#F4F4F4", surface_3="#E2E2E2",
    text="#000000", text_dim="#333333", text_faint="#666666",
    accent="#000000", accent_2="#FFFFFF", border="#000000",
    border_width=4, radius=3, hard_shadow=True, shadow_offset=(6, 6),
    background="screentone", halftone=True, speed_lines=True, bubble=True,
    outline_text=True, card_bg="#FFFFFF", on_accent="#FFFFFF", dot_color="#000000",
)

POP = Skin(
    key="pop", name_zh="波普糖果", name_en="Pop",
    bg="#FFE9F4", surface="#FFFFFF", surface_2="#FFD6EA", surface_3="#FFBBDD",
    text="#2B1055", text_dim="#5B3A8C", text_faint="#8A6BB5",
    accent="#FF4D8D", accent_2="#7B5CFF", border="#2B1055",
    border_width=4, radius=20, hard_shadow=True, shadow_offset=(7, 7),
    background="pop", halftone=True, speed_lines=False, bubble=True,
    outline_text=True, card_bg="#FFFFFF", on_accent="#FFFFFF", dot_color="#FF4D8D",
)

SKINS: Dict[str, Skin] = {s.key: s for s in (GLASS, COMIC, MANGA, POP)}
DEFAULT_SKIN = "glass"


def skin(key: Optional[str]) -> Skin:
    return SKINS.get(str(key or DEFAULT_SKIN), GLASS)


def skin_keys() -> List[str]:
    return list(SKINS.keys())


# --------------------------------------------------------------------------- #
# QSS
# --------------------------------------------------------------------------- #
def build_qss(skin_obj: Optional[Skin] = None) -> str:
    """按皮肤生成全局样式表。"""
    s = skin_obj or GLASS
    bw = s.border_width
    radius = s.radius
    radius_sm = max(2, radius - 6)
    border = s.border
    accent_grad = (
        f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {s.accent}, stop:1 {s.accent_2})"
        if s.key == "glass" else s.accent
    )
    primary_text = s.on_accent if s.key != "manga" else "#FFFFFF"
    return f"""
    QWidget {{
        color: {s.text};
        font-family: "Microsoft YaHei UI", "Segoe UI";
    }}
    QWidget#Root {{ background: {s.bg}; }}
    QLabel {{ background: transparent; }}
    QLabel[cls="h1"] {{ font-size: 26px; font-weight: 800; color: {s.text}; }}
    QLabel[cls="h2"] {{ font-size: 17px; font-weight: 700; color: {s.text}; }}
    QLabel[cls="sub"] {{ font-size: 12px; color: {s.text_dim}; }}
    QLabel[cls="dim"] {{ color: {s.text_dim}; }}
    QLabel[cls="mono"] {{ font-family: "Consolas"; }}

    QFrame[cls="card"] {{
        background: {s.surface};
        border: {bw}px solid {border};
        border-radius: {radius}px;
    }}
    QFrame[cls="card-2"] {{
        background: {s.surface_2};
        border: {bw}px solid {border};
        border-radius: {radius_sm}px;
    }}

    QPushButton {{
        background: {s.surface_2};
        border: {max(1, bw - 1)}px solid {border};
        border-radius: {radius_sm}px;
        padding: 8px 16px;
        color: {s.text};
        font-weight: 600;
    }}
    QPushButton:hover {{ background: {s.surface_3}; }}
    QPushButton:pressed {{ background: {s.surface_2}; }}
    QPushButton:disabled {{ color: {s.text_faint}; background: {s.surface}; }}
    QPushButton[cls="primary"] {{
        background: {accent_grad};
        border: {bw}px solid {border};
        color: {primary_text};
        font-weight: 800;
    }}
    QPushButton[cls="primary"]:hover {{ background: {s.accent_2}; }}
    QPushButton[cls="ghost"] {{ background: transparent; border: {max(1, bw - 1)}px solid {border}; }}
    QPushButton[cls="ghost"]:hover {{ background: {s.surface_3}; }}
    QPushButton[cls="danger"] {{ background: rgba(248,113,113,0.16); border: {max(1, bw - 1)}px solid #F87171; color: #DC2626; }}
    QPushButton[cls="icon"] {{ padding: 6px; border-radius: {radius_sm}px; background: transparent; border: none; }}
    QPushButton[cls="icon"]:hover {{ background: {s.surface_3}; }}

    QLineEdit, QPlainTextEdit, QTextEdit {{
        background: {s.surface if s.is_light else '#070B16'};
        border: {max(1, bw - 1)}px solid {border};
        border-radius: {radius_sm}px;
        padding: 8px 12px;
        selection-background-color: {s.accent};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {s.accent}; }}

    QComboBox {{
        background: {s.surface if s.is_light else '#070B16'};
        border: {max(1, bw - 1)}px solid {border};
        border-radius: {radius_sm}px;
        padding: 7px 12px;
        min-height: 20px;
    }}
    QComboBox QAbstractItemView {{
        background: {s.surface};
        border: {bw}px solid {border};
        border-radius: {radius_sm}px;
        selection-background-color: {s.accent};
        outline: none;
        padding: 4px;
    }}

    QSpinBox, QDoubleSpinBox {{
        background: {s.surface if s.is_light else '#070B16'};
        border: {max(1, bw - 1)}px solid {border};
        border-radius: {radius_sm}px;
        padding: 6px 10px;
        min-width: 72px;
    }}

    QListWidget {{
        background: {s.surface if s.is_light else '#070B16'};
        border: {max(1, bw - 1)}px solid {border};
        border-radius: {radius_sm}px;
        padding: 6px;
        outline: none;
    }}
    QListWidget::item {{ padding: 8px 10px; border-radius: {max(2, radius_sm - 4)}px; }}
    QListWidget::item:selected {{ background: {s.accent}; color: {primary_text}; }}

    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{
        background: {'rgba(0,0,0,0.22)' if s.is_light else 'rgba(255,255,255,0.14)'};
        border-radius: 5px; min-height: 32px;
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

    QToolTip {{
        background: {s.surface};
        color: {s.text};
        border: {max(1, bw - 1)}px solid {border};
        border-radius: {radius_sm}px;
        padding: 6px 10px;
    }}

    QMenu {{
        background: {s.surface};
        border: {bw}px solid {border};
        border-radius: {radius_sm}px;
        padding: 6px;
    }}
    QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: {max(2, radius_sm - 4)}px; }}
    QMenu::item:selected {{ background: {s.accent}; color: {primary_text}; }}
    QMenu::separator {{ height: 1px; background: {border}; margin: 5px 8px; }}

    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator {{
        width: 18px; height: 18px; border-radius: {4 if s.is_light else 5}px;
        border: {max(1, bw - 1)}px solid {border};
        background: {s.surface if s.is_light else '#070B16'};
    }}
    QCheckBox::indicator:checked {{ background: {s.accent}; border-color: {border}; }}
    """


# --------------------------------------------------------------------------- #
# 漫画绘制原语
# --------------------------------------------------------------------------- #
def draw_halftone(painter: QPainter, rect: QRectF, color: str = "#000000",
                  spacing: float = 14.0, max_radius: float = 5.0,
                  angle: float = 0.0, alpha: int = 60,
                  falloff: Optional[Callable[[float, float], float]] = None) -> None:
    """网点（Ben-Day dots）。``falloff(x, y)`` 返回 0-1 的点大小系数。"""
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    base = QColor(color)
    base.setAlpha(alpha)
    painter.setBrush(QBrush(base))
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    diag = math.hypot(rect.width(), rect.height())
    cx, cy = rect.center().x(), rect.center().y()
    steps = int(diag / spacing) + 2
    for row in range(-steps, steps):
        for col in range(-steps, steps):
            gx = col * spacing + (spacing / 2.0 if row % 2 else 0.0)
            gy = row * spacing * 0.86
            x = cx + gx * cos_a - gy * sin_a
            y = cy + gx * sin_a + gy * cos_a
            if not rect.contains(QPointF(x, y)):
                continue
            factor = falloff(x, y) if falloff else 1.0
            radius = max_radius * max(0.0, min(1.0, factor))
            if radius < 0.4:
                continue
            painter.drawEllipse(QPointF(x, y), radius, radius)
    painter.restore()


def draw_speed_lines(painter: QPainter, rect: QRectF, color: str = "#000000",
                     count: int = 72, inner: float = 0.42, width: float = 5.0,
                     phase: float = 0.0, alpha: int = 46, seed: int = 7) -> None:
    """集中线：从四周指向中心的放射线（漫画的速度感/冲击感）。"""
    painter.save()
    base = QColor(color)
    base.setAlpha(alpha)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(base))
    cx, cy = rect.center().x(), rect.center().y()
    radius = math.hypot(rect.width(), rect.height()) / 2.0
    rng = random.Random(seed)
    for index in range(count):
        angle = (index / count) * math.tau + phase
        jitter = rng.uniform(0.82, 1.25)
        inner_r = radius * inner * jitter
        half = width * rng.uniform(0.35, 1.0)
        path = QPainterPath()
        tip = QPointF(cx + math.cos(angle) * inner_r, cy + math.sin(angle) * inner_r)
        left = QPointF(cx + math.cos(angle - half / radius) * radius * 1.4,
                       cy + math.sin(angle - half / radius) * radius * 1.4)
        right = QPointF(cx + math.cos(angle + half / radius) * radius * 1.4,
                        cy + math.sin(angle + half / radius) * radius * 1.4)
        path.moveTo(tip)
        path.lineTo(left)
        path.lineTo(right)
        path.closeSubpath()
        painter.drawPath(path)
    painter.restore()


def draw_burst(painter: QPainter, center: QPointF, outer: float, inner: float,
               points: int = 12, fill: str = "#FFD60A", border: str = "#111111",
               border_width: float = 4.0, rotation: float = 0.0) -> None:
    """爆炸框（漫画里的「POW!」底板）。"""
    painter.save()
    path = QPainterPath()
    for index in range(points * 2):
        radius = outer if index % 2 == 0 else inner
        angle = rotation + index * math.pi / points
        point = QPointF(center.x() + math.cos(angle) * radius, center.y() + math.sin(angle) * radius)
        if index == 0:
            path.moveTo(point)
        else:
            path.lineTo(point)
    path.closeSubpath()
    painter.setBrush(QBrush(QColor(fill)))
    pen = QPen(QColor(border), border_width)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    painter.setPen(pen)
    painter.drawPath(path)
    painter.restore()


def draw_outlined_text(painter: QPainter, rect: QRectF, text: str, font: QFont,
                       fill: str = "#FFFFFF", stroke: str = "#111111",
                       stroke_width: float = 6.0,
                       flags=Qt.AlignmentFlag.AlignCenter) -> None:
    """带描边的文字（漫画标题常用）。"""
    painter.save()
    painter.setFont(font)
    metrics = painter.fontMetrics()
    text_rect = metrics.boundingRect(rect.toRect(), int(flags), text)
    path = QPainterPath()
    path.addText(text_rect.x(), text_rect.y() + metrics.ascent(), font, text)
    pen = QPen(QColor(stroke), stroke_width)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor(fill)))
    painter.drawPath(path)
    painter.restore()


def hard_shadow_effect(widget: QWidget, offset: Tuple[int, int] = (8, 8),
                       color: str = "#000000"):  # noqa: ANN201
    """漫画风硬投影（无模糊的偏移黑影）。"""
    from PyQt6.QtWidgets import QGraphicsDropShadowEffect

    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(0)
    effect.setOffset(offset[0], offset[1])
    effect.setColor(QColor(color))
    return effect


# --------------------------------------------------------------------------- #
# 组件：对话气泡 / 漫画按钮
# --------------------------------------------------------------------------- #
class SpeechBubble(QWidget):
    """漫画对话气泡（带小尾巴），内部承载一个 QLabel。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._fill = "#FFD60A"
        self._border = "#111111"
        self._border_width = 4
        self._radius = 18
        self.label = QLabel(self)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setWordWrap(True)
        self.label.setStyleSheet("background: transparent; border: none;")
        self.setMinimumHeight(64)

    def set_text(self, text: str) -> None:
        self.label.setText(text)
        self._layout_label()

    def set_style(self, fill: str, border: str, border_width: int = 4, radius: int = 18) -> None:
        self._fill, self._border, self._border_width, self._radius = fill, border, border_width, radius
        self.update()

    def set_font(self, font: QFont) -> None:
        self.label.setFont(font)
        self._layout_label()

    def set_color(self, color: str) -> None:
        self.label.setStyleSheet(f"background: transparent; border: none; color: {color};")

    def _layout_label(self) -> None:
        self.label.setGeometry(20, 12, max(10, self.width() - 40), max(10, self.height() - 30))

    def resizeEvent(self, event) -> None:  # noqa: ANN001
        super().resizeEvent(event)
        self._layout_label()

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        body = QRectF(self._border_width / 2.0, self._border_width / 2.0,
                      w - self._border_width, h - 22)
        path = QPainterPath()
        path.addRoundedRect(body, self._radius, self._radius)
        # 尾巴
        tail = QPainterPath()
        tail.moveTo(w * 0.30, body.bottom() - 2)
        tail.lineTo(w * 0.24, h - 3)
        tail.lineTo(w * 0.42, body.bottom() - 2)
        tail.closeSubpath()
        path = path.united(tail)
        painter.setBrush(QBrush(QColor(self._fill)))
        pen = QPen(QColor(self._border), self._border_width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(path)
        painter.end()


class ComicButton(QPushButton):
    """漫画风按钮：粗描边 + 硬投影，按下时整体下沉。

    ``set_soft(True)`` 时切换为玻璃拟态外观（渐变 + 细边框 + 无投影），
    这样同一个按钮类可以同时服务两套皮肤。
    """

    def __init__(self, text: str = "", primary: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self._primary = primary
        self._fill = "#FFD60A"
        self._text_color = "#111111"
        self._border = "#111111"
        self._border_width = 3
        self._offset = 5
        self._soft = False
        self._grad = ("#5B8CFF", "#22D3EE")
        self._radius = 8
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(44)

    def set_colors(self, fill: str, text_color: str, border: str = "#111111",
                   border_width: int = 3, offset: int = 5, radius: int = 8) -> None:
        self._fill, self._text_color = fill, text_color
        self._border, self._border_width, self._offset, self._radius = border, border_width, offset, radius
        self._soft = False
        self.update()

    def set_soft(self, grad_start: str = "#5B8CFF", grad_end: str = "#22D3EE",
                 text_color: str = "#FFFFFF", radius: int = 12) -> None:
        """玻璃拟态外观。"""
        self._soft = True
        self._grad = (grad_start, grad_end)
        self._text_color = text_color
        self._radius = radius
        self.update()

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        font = self.font()

        if self._soft:
            rect = QRectF(0.5, 0.5, w - 1, h - 1)
            gradient = QLinearGradient(rect.topLeft(), rect.topRight())
            start, end = self._grad
            if self.isDown():
                gradient.setColorAt(0.0, QColor(start).darker(115))
                gradient.setColorAt(1.0, QColor(end).darker(115))
            elif self.underMouse():
                gradient.setColorAt(0.0, QColor(start).lighter(112))
                gradient.setColorAt(1.0, QColor(end).lighter(112))
            else:
                gradient.setColorAt(0.0, QColor(start))
                gradient.setColorAt(1.0, QColor(end))
            painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
            painter.setBrush(QBrush(gradient))
            painter.drawRoundedRect(rect, self._radius, self._radius)
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(QColor(self._text_color))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
            painter.end()
            return

        pressed = self.isDown()
        offset = 1 if pressed else self._offset
        body = QRectF(offset, offset, w - self._offset - 2, h - self._offset - 2)

        # 硬投影
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(self._border)))
        painter.drawRoundedRect(
            QRectF(self._offset, self._offset, w - self._offset - 2, h - self._offset - 2),
            self._radius, self._radius,
        )
        # 本体
        fill = QColor(self._fill)
        if self.underMouse() and not pressed:
            fill = fill.lighter(108)
        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(QColor(self._border), self._border_width))
        painter.drawRoundedRect(body, self._radius, self._radius)

        # 文字
        font.setWeight(QFont.Weight.ExtraBold)
        painter.setFont(font)
        painter.setPen(QColor(self._text_color))
        painter.drawText(body, Qt.AlignmentFlag.AlignCenter, self.text())
        painter.end()


# --------------------------------------------------------------------------- #
# 背景：漫画风
# --------------------------------------------------------------------------- #
def paint_comic_background(painter: QPainter, w: int, h: int, mode: str,
                           accent: str, dot_color: str, phase: float = 0.0) -> None:
    """绘制漫画风背景（speedlines / screentone / pop）。"""
    rect = QRectF(0, 0, w, h)
    if mode == "speedlines":
        # 渐变底 + 网点 + 集中线 + 中心爆炸框
        gradient = QRadialGradient(QPointF(w / 2.0, h / 2.0), max(w, h) * 0.75)
        gradient.setColorAt(0.0, QColor("#FFFFFF"))
        gradient.setColorAt(0.55, QColor(accent))
        gradient.setColorAt(1.0, QColor("#FFFFFF"))
        painter.fillRect(rect, QBrush(gradient))
        draw_halftone(
            painter, rect, dot_color, spacing=18, max_radius=5.5, angle=0.5, alpha=40,
            falloff=lambda x, y: 1.0 - min(1.0, math.hypot(x - w / 2.0, y - h / 2.0) / (max(w, h) * 0.6)),
        )
        draw_speed_lines(painter, rect, dot_color, count=80, inner=0.46, width=6.0,
                         phase=phase * 0.2, alpha=34)
        burst_r = min(w, h) * 0.46
        draw_burst(painter, QPointF(w / 2.0, h / 2.0), burst_r, burst_r * 0.72,
                   points=14, fill="#FFD60A", border=dot_color, border_width=5,
                   rotation=phase * 0.05)
    elif mode == "screentone":
        painter.fillRect(rect, QColor("#FFFFFF"))
        draw_halftone(
            painter, rect, "#000000", spacing=13, max_radius=4.2, angle=0.35, alpha=64,
            falloff=lambda x, y: 0.35 + 0.65 * min(1.0, math.hypot(x - w / 2.0, y - h * 0.42)
                                                   / (max(w, h) * 0.62)),
        )
        draw_speed_lines(painter, rect, "#000000", count=64, inner=0.50, width=5.0,
                         phase=phase * 0.2, alpha=30, seed=11)
    elif mode == "pop":
        gradient = QLinearGradient(0, 0, w, h)
        gradient.setColorAt(0.0, QColor("#FFE9F4"))
        gradient.setColorAt(0.5, QColor("#E5DBFF"))
        gradient.setColorAt(1.0, QColor("#D7F5FF"))
        painter.fillRect(rect, QBrush(gradient))
        # 大波点
        draw_halftone(
            painter, rect, accent, spacing=44, max_radius=13, angle=0.3, alpha=46,
            falloff=lambda x, y: 0.55 + 0.45 * math.sin((x + y) / 90.0 + phase),
        )
        draw_halftone(painter, rect, "#7B5CFF", spacing=44, max_radius=9, angle=1.1, alpha=30)
