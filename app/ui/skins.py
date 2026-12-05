# -*- coding: utf-8 -*-
"""皮肤系统 + 漫画风绘制原语（全新重写版）。

皮肤（Skin）将「配色 / 描边 / 圆角 / 硬投影 / 插画背景 / 漫画组件」统一为一个可切换的主题包：
* ``glass`` —— 默认深色玻璃拟态；
* ``comic`` —— 美漫风：黄蓝撞色波普插画、粗黑墨线、硬投影、对话气泡、按压下沉按钮；
* ``manga`` —— 黑白日漫：纯黑白网点分镜、G 笔集中线、高对比日漫质感；
* ``pop``   —— 波普糖果：高饱和原宿糖果插画、深紫墨线、大圆角波普贴纸感。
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

from app.ui.assets import skin_bg_pixmap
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
    bubble_bg: str = "#FFE042"
    bubble_text: str = "#111111"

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
    bg="#FFFBEB", surface="#FFFFFF", surface_2="#FEF3C7", surface_3="#FDE68A",
    text="#141414", text_dim="#4B5563", text_faint="#6B7280",
    accent="#EF3340", accent_2="#FFE042", border="#141414",
    border_width=4, radius=12, hard_shadow=True, shadow_offset=(8, 8),
    background="speedlines", halftone=True, speed_lines=True, bubble=True,
    outline_text=True, card_bg="#FFFDF5", on_accent="#FFFFFF", dot_color="#141414",
    bubble_bg="#FFE042", bubble_text="#141414",
)

MANGA = Skin(
    key="manga", name_zh="黑白日漫", name_en="Manga",
    bg="#FAFAFA", surface="#FFFFFF", surface_2="#F3F4F6", surface_3="#E5E7EB",
    text="#0D0D0D", text_dim="#3F3F46", text_faint="#71717A",
    accent="#111111", accent_2="#F4F4F5", border="#0D0D0D",
    border_width=3, radius=4, hard_shadow=True, shadow_offset=(7, 7),
    background="screentone", halftone=True, speed_lines=True, bubble=True,
    outline_text=True, card_bg="#FFFFFF", on_accent="#FFFFFF", dot_color="#0D0D0D",
    bubble_bg="#FFFFFF", bubble_text="#0D0D0D",
)

POP = Skin(
    key="pop", name_zh="波普糖果", name_en="Pop",
    bg="#FFF5FA", surface="#FFFFFF", surface_2="#FFE4F1", surface_3="#FFD1E8",
    text="#2E114D", text_dim="#633D8B", text_faint="#8E6DB3",
    accent="#FF4D94", accent_2="#2DD4E8", border="#2E114D",
    border_width=3, radius=18, hard_shadow=True, shadow_offset=(7, 7),
    background="pop", halftone=True, speed_lines=False, bubble=True,
    outline_text=True, card_bg="#FFFFFF", on_accent="#FFFFFF", dot_color="#FF4D94",
    bubble_bg="#FFE66D", bubble_text="#2E114D",
)


PIXEL = Skin(
    key="pixel", name_zh="像素风", name_en="Pixel",
    bg="#F2ECE0", surface="#FFFDF7", surface_2="#E9DFCC", surface_3="#DDD0B8",
    text="#1D1A2F", text_dim="#504A6E", text_faint="#7B7499",
    accent="#E63946", accent_2="#29ADFF", border="#1D1A2F",
    border_width=4, radius=0, hard_shadow=True, shadow_offset=(8, 8),
    background="pixel", halftone=False, speed_lines=False, bubble=True,
    outline_text=True, card_bg="#FFFDF7", on_accent="#FFFFFF", dot_color="#1D1A2F",
    bubble_bg="#FFE066", bubble_text="#1D1A2F",
)


REIMU = Skin(
    key="reimu", name_zh="博丽灵梦", name_en="Reimu",
    bg="#F6F1EB", surface="#FCF9F5", surface_2="#EFE7DF", surface_3="#E5D9CE",
    text="#38292A", text_dim="#755D5F", text_faint="#A08B8D",
    accent="#B8444E", accent_2="#C89352", border="#DDD0C8",
    border_width=1, radius=18, hard_shadow=False, shadow_offset=(0, 18),
    background="reimu", halftone=False, speed_lines=False, bubble=False,
    outline_text=False, card_bg="rgba(252, 249, 245, 0.90)", on_accent="#FFFFFF", dot_color="#B8444E",
    bubble_bg="transparent", bubble_text="#38292A",
)

MARISA = Skin(
    key="marisa", name_zh="雾雨魔理沙", name_en="Marisa",
    bg="#141724", surface="#1B1F30", surface_2="#23283D", surface_3="#2C324B",
    text="#ECEFF7", text_dim="#A3ACC4", text_faint="#727C96",
    accent="#D4A843", accent_2="#8B9DC3", border="rgba(212, 168, 67, 0.25)",
    border_width=1, radius=18, hard_shadow=False, shadow_offset=(0, 18),
    background="marisa", halftone=False, speed_lines=False, bubble=False,
    outline_text=False, card_bg="rgba(22, 26, 40, 0.84)", on_accent="#141724", dot_color="#D4A843",
    bubble_bg="transparent", bubble_text="#ECEFF7",
)

REIMARI = Skin(
    key="reimari", name_zh="灵梦&魔理沙", name_en="Reimu & Marisa",
    bg="#F3EFF2", surface="#FBF9FA", surface_2="#EAE3E8", surface_3="#DFD5DC",
    text="#2F293A", text_dim="#6A5F78", text_faint="#978CA5",
    accent="#B54C63", accent_2="#C79A52", border="#DBD2DA",
    border_width=1, radius=18, hard_shadow=False, shadow_offset=(0, 18),
    background="reimari", halftone=False, speed_lines=False, bubble=False,
    outline_text=False, card_bg="rgba(251, 249, 250, 0.88)", on_accent="#FFFFFF", dot_color="#B54C63",
    bubble_bg="transparent", bubble_text="#2F293A",
)


REMILIA = Skin(
    key="remilia", name_zh="蕾米莉亚", name_en="Remilia",
    bg="#19131C", surface="#221926", surface_2="#2C2031", surface_3="#37293D",
    text="#F2EAF2", text_dim="#B7A3B8", text_faint="#857188",
    accent="#C84B61", accent_2="#D8B68A", border="rgba(200, 75, 97, 0.28)",
    border_width=1, radius=18, hard_shadow=False, shadow_offset=(0, 18),
    background="remilia", halftone=False, speed_lines=False, bubble=False,
    outline_text=False, card_bg="rgba(26, 19, 30, 0.86)", on_accent="#FFFFFF", dot_color="#C84B61",
    bubble_bg="transparent", bubble_text="#F2EAF2",
)

SAKUYA = Skin(
    key="sakuya", name_zh="十六夜咲夜", name_en="Sakuya",
    bg="#EEF2F6", surface="#F9FBFD", surface_2="#E2E8F0", surface_3="#D4DDE8",
    text="#232F42", text_dim="#55657D", text_faint="#8595AC",
    accent="#3B5482", accent_2="#7C96B8", border="#CBD5E1",
    border_width=1, radius=16, hard_shadow=False, shadow_offset=(0, 18),
    background="sakuya", halftone=False, speed_lines=False, bubble=False,
    outline_text=False, card_bg="rgba(249, 251, 253, 0.90)", on_accent="#FFFFFF", dot_color="#3B5482",
    bubble_bg="transparent", bubble_text="#232F42",
)

LOFI = Skin(
    key="lofi", name_zh="深夜咖啡馆", name_en="Lo-Fi Café",
    bg="#1A1614", surface="#231D1A", surface_2="#2E2622", surface_3="#3A302B",
    text="#F3EAE0", text_dim="#BCA997", text_faint="#8B7968",
    accent="#D49556", accent_2="#A47551", border="rgba(212, 149, 86, 0.25)",
    border_width=1, radius=18, hard_shadow=False, shadow_offset=(0, 18),
    background="lofi", halftone=False, speed_lines=False, bubble=False,
    outline_text=False, card_bg="rgba(28, 23, 20, 0.86)", on_accent="#1A1614", dot_color="#D49556",
    bubble_bg="transparent", bubble_text="#F3EAE0",
)

GHIBLI = Skin(
    key="ghibli", name_zh="夏日云野", name_en="Summer Meadow",
    bg="#F1F6F3", surface="#F9FCFA", surface_2="#E4EFE8", surface_3="#D4E5DB",
    text="#25382E", text_dim="#556E60", text_faint="#849B8E",
    accent="#3B8768", accent_2="#7BB395", border="#CDE0D5",
    border_width=1, radius=18, hard_shadow=False, shadow_offset=(0, 18),
    background="ghibli", halftone=False, speed_lines=False, bubble=False,
    outline_text=False, card_bg="rgba(249, 252, 250, 0.88)", on_accent="#FFFFFF", dot_color="#3B8768",
    bubble_bg="transparent", bubble_text="#25382E",
)

SKINS: Dict[str, Skin] = {s.key: s for s in (GLASS, COMIC, MANGA, POP, PIXEL, REIMU, MARISA, REIMARI, REMILIA, SAKUYA, LOFI, GHIBLI)}
DEFAULT_SKIN = "glass"

_MODE_TO_SKIN = {
    "speedlines": "comic",
    "screentone": "manga",
    "pop": "pop",
    "pixel": "pixel",
    "reimu": "reimu",
    "marisa": "marisa",
    "reimari": "reimari",
    "remilia": "remilia",
    "sakuya": "sakuya",
    "lofi": "lofi",
    "ghibli": "ghibli",
}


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
    bw_sub = max(1, bw - 1) if s.key == "glass" else max(2, bw - 1)
    radius = s.radius
    radius_sm = 0 if radius == 0 else max(3, radius - 6)
    border = s.border
    accent_grad = (
        f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {s.accent}, stop:1 {s.accent_2})"
        if s.key == "glass" else s.accent
    )
    primary_text = s.on_accent
    primary_hover = s.accent_2 if s.key == "glass" else QColor(s.accent).lighter(112).name()
    input_bg = s.surface if s.is_light else "#070B16"
    return f"""
    QWidget {{
        color: {s.text};
        font-family: "Microsoft YaHei UI", "Segoe UI", "Noto Sans CJK SC";
    }}
    QWidget#Root {{ background: {s.bg}; }}
    QLabel {{ background: transparent; }}
    QLabel[cls="h1"] {{ font-size: 26px; font-weight: 800; color: {s.text}; }}
    QLabel[cls="h2"] {{ font-size: 17px; font-weight: 700; color: {s.text}; }}
    QLabel[cls="sub"] {{ font-size: 12px; color: {s.text_dim}; }}
    QLabel[cls="dim"] {{ color: {s.text_dim}; }}
    QLabel[cls="mono"] {{ font-family: "Consolas", "DejaVu Sans Mono"; }}

    QFrame[cls="card"] {{
        background: {s.surface};
        border: {bw_sub}px solid {border};
        border-radius: {radius}px;
    }}
    QFrame[cls="card-2"] {{
        background: {s.surface_2};
        border: {bw_sub}px solid {border};
        border-radius: {radius_sm}px;
    }}

    QPushButton {{
        background: {s.surface_2};
        border: {bw_sub}px solid {border};
        border-radius: {radius_sm}px;
        padding: 8px 16px;
        color: {s.text};
        font-weight: 700;
    }}
    QPushButton:hover {{ background: {s.surface_3}; }}
    QPushButton:pressed {{ background: {s.surface_2}; }}
    QPushButton:disabled {{ color: {s.text_faint}; background: {s.surface}; }}
    QPushButton[cls="primary"] {{
        background: {accent_grad};
        border: {bw_sub}px solid {border};
        color: {primary_text};
        font-weight: 800;
    }}
    QPushButton[cls="primary"]:hover {{ background: {primary_hover}; }}
    QPushButton[cls="ghost"] {{ background: transparent; border: {bw_sub}px solid {border}; }}
    QPushButton[cls="ghost"]:hover {{ background: {s.surface_3}; }}
    QPushButton[cls="danger"] {{ background: rgba(248,113,113,0.16); border: {bw_sub}px solid #F87171; color: #DC2626; }}
    QPushButton[cls="icon"] {{ padding: 6px; border-radius: {radius_sm}px; background: transparent; border: none; }}
    QPushButton[cls="icon"]:hover {{ background: {s.surface_3}; }}

    QLineEdit, QPlainTextEdit, QTextEdit {{
        background: {input_bg};
        border: {bw_sub}px solid {border};
        border-radius: {radius_sm}px;
        padding: 8px 12px;
        selection-background-color: {s.accent};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {s.accent}; }}

    QComboBox {{
        background: {input_bg};
        border: {bw_sub}px solid {border};
        border-radius: {radius_sm}px;
        padding: 7px 12px;
        min-height: 20px;
    }}
    QComboBox QAbstractItemView {{
        background: {s.surface};
        border: {bw_sub}px solid {border};
        border-radius: {radius_sm}px;
        selection-background-color: {s.accent};
        outline: none;
        padding: 4px;
    }}

    QSpinBox, QDoubleSpinBox {{
        background: {input_bg};
        border: {bw_sub}px solid {border};
        border-radius: {radius_sm}px;
        padding: 6px 10px;
        min-width: 72px;
    }}

    QListWidget {{
        background: {input_bg};
        border: {bw_sub}px solid {border};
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
        border: {bw_sub}px solid {border};
        border-radius: {radius_sm}px;
        padding: 6px 10px;
    }}

    QMenu {{
        background: {s.surface};
        border: {bw_sub}px solid {border};
        border-radius: {radius_sm}px;
        padding: 6px;
    }}
    QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: {max(2, radius_sm - 4)}px; }}
    QMenu::item:selected {{ background: {s.accent}; color: {primary_text}; }}
    QMenu::separator {{ height: 1px; background: {border}; margin: 5px 8px; }}

    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator {{
        width: 18px; height: 18px; border-radius: {4 if s.is_light else 5}px;
        border: {bw_sub}px solid {border};
        background: {input_bg};
    }}
    QCheckBox::indicator:checked {{ background: {s.accent}; border-color: {border}; }}
    """


# --------------------------------------------------------------------------- #
# 漫画绘制原语
# --------------------------------------------------------------------------- #
def draw_halftone(painter: QPainter, rect: QRectF, color: str = "#000000",
                  spacing: float = 14.0, max_radius: float = 4.5,
                  angle: float = 0.0, alpha: int = 50,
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
    steps = int(diag / max(2.0, spacing)) + 2
    for row in range(-steps, steps):
        for col in range(-steps, steps):
            gx = col * spacing + (spacing / 2.0 if row % 2 else 0.0)
            gy = row * spacing * 0.866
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
                     count: int = 64, inner: float = 0.48, width: float = 4.5,
                     phase: float = 0.0, alpha: int = 36, seed: int = 7) -> None:
    """集中线：从四周指向中心的放射线。"""
    painter.save()
    base = QColor(color)
    base.setAlpha(alpha)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(base))
    cx, cy = rect.center().x(), rect.center().y()
    radius = max(1.0, math.hypot(rect.width(), rect.height()) / 2.0)
    rng = random.Random(seed)
    for index in range(count):
        angle = (index / count) * math.tau + phase
        jitter = rng.uniform(0.85, 1.22)
        inner_r = radius * inner * jitter
        half = width * rng.uniform(0.3, 0.95)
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
               points: int = 12, fill: str = "#FFE042", border: str = "#141414",
               border_width: float = 4.0, rotation: float = 0.0) -> None:
    """爆炸框（漫画风多角星徽章）。"""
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
                       fill: str = "#FFFFFF", stroke: str = "#141414",
                       stroke_width: float = 5.0,
                       flags=Qt.AlignmentFlag.AlignCenter) -> None:
    """带描边的文字（漫画标题/倒计时常用）。"""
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
                       color: str = "#141414"):  # noqa: ANN201
    """漫画风硬投影（无模糊的实心偏移阴影）。"""
    from PyQt6.QtWidgets import QGraphicsDropShadowEffect

    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(0)
    effect.setOffset(offset[0], offset[1])
    effect.setColor(QColor(color))
    return effect


# --------------------------------------------------------------------------- #
# 组件：漫画对话气泡 / 按压下沉漫画按钮
# --------------------------------------------------------------------------- #
class SpeechBubble(QWidget):
    """漫画对话气泡（带硬投影与干净小尾巴），内部承载一个 QLabel。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._fill = "#FFE042"
        self._border = "#141414"
        self._border_width = 4
        self._radius = 16
        self._shadow = 5
        self.label = QLabel(self)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setWordWrap(True)
        self.label.setStyleSheet("background: transparent; border: none;")
        self.setMinimumHeight(82)

    def set_text(self, text: str) -> None:
        self.label.setText(text)
        self._layout_label()

    def set_style(self, fill: str, border: str, border_width: int = 4, radius: int = 16) -> None:
        self._fill = fill
        self._border = border
        self._border_width = border_width
        self._radius = radius
        self._shadow = 5 if border_width > 0 else 0
        self._layout_label()
        self.update()

    def set_font(self, font: QFont) -> None:
        self.label.setFont(font)
        self._layout_label()

    def set_color(self, color: str) -> None:
        self.label.setStyleSheet(f"background: transparent; border: none; color: {color};")

    def _layout_label(self) -> None:
        if self._border_width <= 0:
            self.label.setGeometry(8, 4, max(10, self.width() - 16), max(10, self.height() - 8))
            return
        tail_h = 16
        pad_x = 22
        pad_y = 10
        body_w = max(10, self.width() - self._shadow - pad_x * 2)
        body_h = max(10, self.height() - tail_h - self._shadow - pad_y * 2)
        self.label.setGeometry(pad_x, pad_y, body_w, body_h)

    def resizeEvent(self, event) -> None:  # noqa: ANN001
        super().resizeEvent(event)
        self._layout_label()

    def _bubble_path(self, dx: float = 0.0, dy: float = 0.0) -> QPainterPath:
        bw = self._border_width
        tail_h = 16.0
        w = max(40.0, self.width() - self._shadow)
        h = max(40.0, self.height() - self._shadow)
        body = QRectF(bw / 2.0 + dx, bw / 2.0 + dy, w - bw, h - tail_h - bw / 2.0)
        path = QPainterPath()
        if self._radius <= 0:
            path.addRect(body)
        else:
            path.addRoundedRect(body, self._radius, self._radius)
        tail = QPainterPath()
        tx = body.left() + body.width() * 0.24
        tail.moveTo(tx, body.bottom() - 2)
        tail.lineTo(tx - 10, h - bw / 2.0 + dy)
        tail.lineTo(tx + 22, body.bottom() - 2)
        tail.closeSubpath()
        return path.united(tail)

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        if self._border_width <= 0 or self._fill == "transparent":
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 硬投影
        if self._shadow > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(self._border)))
            painter.drawPath(self._bubble_path(self._shadow, self._shadow))

        # 气泡主体
        main_path = self._bubble_path(0.0, 0.0)
        painter.setBrush(QBrush(QColor(self._fill)))
        pen = QPen(QColor(self._border), self._border_width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(main_path)

        # 顶部轻微漫画高光条
        bw = self._border_width
        hi_rect = QRectF(bw + 10, bw + 4, max(0.0, self.width() - self._shadow - bw * 2 - 20), 4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 110))
        painter.drawRoundedRect(hi_rect, 2, 2)
        painter.end()


class ComicButton(QPushButton):
    """漫画风按钮：粗描边 + 实心硬投影，按下时向右下沉入阴影。

    ``set_soft(True)`` 时切换为玻璃拟态渐变外观。
    """

    def __init__(self, text: str = "", primary: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self._primary = primary
        self._fill = "#FFE042"
        self._text_color = "#141414"
        self._border = "#141414"
        self._border_width = 3
        self._offset = 5
        self._soft = False
        self._grad = ("#5B8CFF", "#22D3EE")
        self._radius = 10
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(46)

    def set_colors(self, fill: str, text_color: str, border: str = "#141414",
                   border_width: int = 3, offset: int = 5, radius: int = 10) -> None:
        self._fill = fill
        self._text_color = text_color
        self._border = border
        self._border_width = border_width
        self._offset = offset
        self._radius = radius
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

        bw = float(self._border_width)
        off = float(self._offset)
        pressed = self.isDown()
        bw_half = bw / 2.0
        box_w = max(8.0, w - off - bw)
        box_h = max(8.0, h - off - bw)

        # 实心硬投影始终固定在右下方
        shadow_rect = QRectF(bw_half + off, bw_half + off, box_w, box_h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(self._border)))
        painter.drawRoundedRect(shadow_rect, self._radius, self._radius)

        # 按钮本体：未按下在左上，按下时向右下沉入投影
        shift = (off - 1.5) if pressed else 0.0
        body = QRectF(bw_half + shift, bw_half + shift, box_w, box_h)
        fill = QColor(self._fill)
        if self.underMouse() and not pressed:
            fill = fill.lighter(108)
        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(QColor(self._border), bw))
        painter.drawRoundedRect(body, self._radius, self._radius)

        # 顶部高光条
        if not pressed and body.width() > 28:
            hi = QRectF(body.left() + 10, body.top() + 4, body.width() - 20, 3.5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 85))
            painter.drawRoundedRect(hi, 2, 2)

        # 文字
        font.setWeight(QFont.Weight.ExtraBold)
        if font.pointSize() <= 0:
            font.setPointSize(11)
        painter.setFont(font)
        painter.setPen(QColor(self._text_color))
        painter.drawText(body, Qt.AlignmentFlag.AlignCenter, self.text())
        painter.end()


# --------------------------------------------------------------------------- #
# 背景：插画优先 + 轻量动态漫画叠层
# --------------------------------------------------------------------------- #
def paint_comic_background(painter: QPainter, w: int, h: int, mode: str,
                           accent: str, dot_color: str, phase: float = 0.0) -> None:
    """绘制漫画风全屏背景（优先使用高精皮肤插画，缺失时退回矢量绘制）。"""
    rect = QRectF(0, 0, w, h)
    skin_key = _MODE_TO_SKIN.get(mode, "")
    pixmap = skin_bg_pixmap(skin_key) if skin_key else None

    if pixmap is not None and not pixmap.isNull():
        scaled = pixmap.scaled(
            w, h,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        sx = max(0, (scaled.width() - w) // 2)
        sy = max(0, (scaled.height() - h) // 2)
        painter.drawPixmap(0, 0, scaled, sx, sy, w, h)

        # 轻量动态点缀：不破坏插画明度，只增加呼吸感
        if mode == "speedlines":
            draw_speed_lines(
                painter, rect, "#141414", count=36, inner=0.58, width=3.0,
                phase=phase * 0.12, alpha=16, seed=19,
            )
        elif mode == "screentone":
            draw_speed_lines(
                painter, rect, "#0D0D0D", count=40, inner=0.56, width=2.8,
                phase=phase * 0.14, alpha=20, seed=23,
            )
        elif mode == "pixel":
            # 轻量像素闪烁星点（位于顶部夜空，保持复古 RPG 呼吸感）
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            rng = random.Random(16)
            for idx in range(18):
                sx_p = rng.uniform(0.05, 0.95) * w
                sy_p = rng.uniform(0.04, 0.28) * h
                pulse = 0.4 + 0.6 * math.sin(phase * 2.2 + idx * 1.1)
                a = int(170 * max(0.0, pulse))
                painter.setBrush(QColor(255, 248, 200, a))
                px = int(sx_p // 4) * 4
                py = int(sy_p // 4) * 4
                painter.drawRect(px, py, 4, 4)
            painter.restore()
        return

    # 兜底矢量背景（资源缺失时依然保持明快干净）
    if mode == "speedlines":
        gradient = QRadialGradient(QPointF(w / 2.0, h / 2.0), max(w, h) * 0.72)
        gradient.setColorAt(0.0, QColor("#FFFDF5"))
        gradient.setColorAt(0.55, QColor(accent or "#FFE042"))
        gradient.setColorAt(1.0, QColor("#00B4D8"))
        painter.fillRect(rect, QBrush(gradient))
        draw_halftone(
            painter, rect, dot_color, spacing=18, max_radius=4.5, angle=0.5, alpha=32,
            falloff=lambda x, y: min(1.0, math.hypot(x - w / 2.0, y - h / 2.0) / (max(w, h) * 0.6)),
        )
        draw_speed_lines(painter, rect, dot_color, count=64, inner=0.48, width=5.0,
                         phase=phase * 0.15, alpha=36)
    elif mode == "screentone":
        painter.fillRect(rect, QColor("#FFFFFF"))
        draw_halftone(
            painter, rect, "#0D0D0D", spacing=12, max_radius=3.8, angle=0.35, alpha=52,
            falloff=lambda x, y: max(0.0, (math.hypot(x - w / 2.0, y - h / 2.0) / (max(w, h) * 0.58)) - 0.35),
        )
        draw_speed_lines(painter, rect, "#0D0D0D", count=64, inner=0.46, width=4.5,
                         phase=phase * 0.15, alpha=42, seed=11)
    elif mode == "pop":
        gradient = QLinearGradient(0, 0, w, h)
        gradient.setColorAt(0.0, QColor("#FFF0F7"))
        gradient.setColorAt(0.5, QColor("#FFFDF5"))
        gradient.setColorAt(1.0, QColor("#E0F9FF"))
        painter.fillRect(rect, QBrush(gradient))
        draw_halftone(
            painter, rect, accent or "#FF4D94", spacing=40, max_radius=12, angle=0.3, alpha=48,
            falloff=lambda x, y: 0.45 + 0.55 * math.sin((x + y) / 90.0 + phase),
        )
        draw_halftone(painter, rect, "#2DD4E8", spacing=46, max_radius=9, angle=1.1, alpha=36)

    elif mode == "pixel":
        gradient = QLinearGradient(0, 0, 0, h)
        gradient.setColorAt(0.0, QColor("#1D1A3B"))
        gradient.setColorAt(0.55, QColor("#7B4B94"))
        gradient.setColorAt(1.0, QColor("#F4A261"))
        painter.fillRect(rect, QBrush(gradient))

    elif mode in ("reimu", "marisa", "reimari"):
        gradient = QLinearGradient(0, 0, w, h)
        if mode == "reimu":
            gradient.setColorAt(0.0, QColor("#FFE4E6"))
            gradient.setColorAt(0.5, QColor("#FFFDFB"))
            gradient.setColorAt(1.0, QColor("#FDE68A"))
        elif mode == "marisa":
            gradient.setColorAt(0.0, QColor("#1E1B4B"))
            gradient.setColorAt(0.5, QColor("#FEF9C3"))
            gradient.setColorAt(1.0, QColor("#312E81"))
        else:
            gradient.setColorAt(0.0, QColor("#FFE4E6"))
            gradient.setColorAt(0.5, QColor("#FFFDF5"))
            gradient.setColorAt(1.0, QColor("#FEF08A"))
        painter.fillRect(rect, QBrush(gradient))
