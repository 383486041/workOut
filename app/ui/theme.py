# -*- coding: utf-8 -*-
"""设计系统：颜色、圆角、字体、弹窗主题与全局 QSS。

所有 UI 组件都从这里取值，保证整个应用视觉一致。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from PyQt6.QtGui import QColor, QFont

# --------------------------------------------------------------------------- #
# 基础色板（深色玻璃拟态）
# --------------------------------------------------------------------------- #
BG_DEEP = "#070B16"
BG = "#0B1020"
SURFACE = "#111A2E"
SURFACE_2 = "#16203A"
SURFACE_3 = "#1D2947"
BORDER = "rgba(255, 255, 255, 0.08)"
BORDER_STRONG = "rgba(255, 255, 255, 0.16)"

TEXT = "#E8EEF9"
TEXT_DIM = "#9AA7BD"
TEXT_FAINT = "#6B7A94"

ACCENT = "#5B8CFF"
ACCENT_2 = "#22D3EE"
ACCENT_GRADIENT = ("#5B8CFF", "#22D3EE")
SUCCESS = "#34D399"
WARNING = "#FBBF24"
DANGER = "#F87171"

RADIUS_SM = 8
RADIUS_MD = 12
RADIUS_LG = 16
RADIUS_XL = 22

FONT_FAMILY = "Microsoft YaHei UI"
FONT_FALLBACK = "Segoe UI"
FONT_MONO = "Consolas"


def qcolor(value: str, alpha: float = 1.0) -> QColor:
    """``"#RRGGBB"`` / ``"rgba(...)"`` → :class:`QColor`。"""
    color = QColor(value)
    if alpha < 1.0:
        color.setAlpha(int(max(0.0, min(1.0, alpha)) * 255))
    return color


def mix(first: str, second: str, ratio: float) -> QColor:
    """两个颜色按比例混合（``ratio=0`` 得到 first）。"""
    a, b = QColor(first), QColor(second)
    ratio = max(0.0, min(1.0, ratio))
    return QColor(
        int(a.red() + (b.red() - a.red()) * ratio),
        int(a.green() + (b.green() - a.green()) * ratio),
        int(a.blue() + (b.blue() - a.blue()) * ratio),
        int(a.alpha() + (b.alpha() - a.alpha()) * ratio),
    )


def with_alpha(value: str, alpha: float) -> str:
    color = qcolor(value, alpha)
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()})"


def app_font(size: int = 13, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont(FONT_FAMILY, size)
    font.setWeight(weight)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    return font


# --------------------------------------------------------------------------- #
# 全屏提醒主题
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PopupTheme:
    key: str
    name_zh: str
    name_en: str
    stops: Tuple[str, str, str]
    accent: str
    glow: str

    @property
    def name(self) -> str:
        from app.i18n import current_language

        return self.name_en if current_language() == "en_US" else self.name_zh


POPUP_THEMES: Dict[str, PopupTheme] = {
    "aurora": PopupTheme("aurora", "极光", "Aurora", ("#070B1A", "#152A6E", "#0E7490"), "#38BDF8", "#22D3EE"),
    "sunset": PopupTheme("sunset", "落日", "Sunset", ("#1B0B2E", "#6D2A7E", "#EA580C"), "#FDBA74", "#FB7185"),
    "midnight": PopupTheme("midnight", "午夜", "Midnight", ("#04060D", "#0D1730", "#1E293B"), "#818CF8", "#6366F1"),
    "ocean": PopupTheme("ocean", "深海", "Ocean", ("#021420", "#0A4A66", "#0284C7"), "#67E8F9", "#38BDF8"),
    "forest": PopupTheme("forest", "森林", "Forest", ("#041F17", "#0C4A2F", "#059669"), "#A7F3D0", "#34D399"),
    "rose": PopupTheme("rose", "玫瑰", "Rose", ("#1F0716", "#6B1B3D", "#E11D48"), "#FDA4AF", "#FB7185"),
    "galaxy": PopupTheme("galaxy", "星河", "Galaxy", ("#04030F", "#1B1147", "#4C1D95"), "#C4B5FD", "#818CF8"),
    "ink": PopupTheme("ink", "水墨", "Ink", ("#0A0A0A", "#1A1A1A", "#2E2E2E"), "#F5F5F4", "#A8A29E"),
    "mono": PopupTheme("mono", "极简", "Mono", ("#070707", "#131313", "#232323"), "#E5E7EB", "#9CA3AF"),
}

DEFAULT_THEME = "aurora"


def popup_theme(key: str) -> PopupTheme:
    return POPUP_THEMES.get(key, POPUP_THEMES[DEFAULT_THEME])


def theme_keys() -> List[str]:
    return list(POPUP_THEMES.keys())


# --------------------------------------------------------------------------- #
# 全局样式表
# --------------------------------------------------------------------------- #
def build_qss() -> str:
    """设置中心 / 弹窗共用的基础样式表。"""
    return f"""
    QWidget {{
        color: {TEXT};
        font-family: "{FONT_FAMILY}", "{FONT_FALLBACK}";
    }}
    QWidget#Root {{
        background: {BG};
    }}
    QLabel {{ background: transparent; }}
    QLabel[cls="h1"] {{ font-size: 26px; font-weight: 700; color: {TEXT}; }}
    QLabel[cls="h2"] {{ font-size: 17px; font-weight: 600; color: {TEXT}; }}
    QLabel[cls="sub"] {{ font-size: 12px; color: {TEXT_DIM}; }}
    QLabel[cls="dim"] {{ color: {TEXT_DIM}; }}
    QLabel[cls="mono"] {{ font-family: "{FONT_MONO}"; }}

    QFrame[cls="card"] {{
        background: {SURFACE};
        border: 1px solid {BORDER};
        border-radius: {RADIUS_LG}px;
    }}
    QFrame[cls="card-2"] {{
        background: {SURFACE_2};
        border: 1px solid {BORDER};
        border-radius: {RADIUS_MD}px;
    }}

    QPushButton {{
        background: {SURFACE_2};
        border: 1px solid {BORDER};
        border-radius: {RADIUS_MD}px;
        padding: 8px 16px;
        color: {TEXT};
        font-weight: 500;
    }}
    QPushButton:hover {{ background: {SURFACE_3}; border-color: {BORDER_STRONG}; }}
    QPushButton:pressed {{ background: {SURFACE}; }}
    QPushButton:disabled {{ color: {TEXT_FAINT}; background: {SURFACE}; }}
    QPushButton[cls="primary"] {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {ACCENT_GRADIENT[0]}, stop:1 {ACCENT_GRADIENT[1]});
        border: none;
        color: #FFFFFF;
        font-weight: 600;
    }}
    QPushButton[cls="primary"]:hover {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #7AA2FF, stop:1 #4FE0F5);
    }}
    QPushButton[cls="primary"]:pressed {{ background: {ACCENT}; }}
    QPushButton[cls="ghost"] {{ background: transparent; border: 1px solid {BORDER}; }}
    QPushButton[cls="ghost"]:hover {{ background: rgba(255,255,255,0.05); }}
    QPushButton[cls="danger"] {{ background: rgba(248,113,113,0.14); border: 1px solid rgba(248,113,113,0.4); color: #FCA5A5; }}
    QPushButton[cls="danger"]:hover {{ background: rgba(248,113,113,0.24); }}
    QPushButton[cls="icon"] {{ padding: 6px; border-radius: {RADIUS_SM}px; background: transparent; border: none; }}
    QPushButton[cls="icon"]:hover {{ background: rgba(255,255,255,0.07); }}

    QLineEdit, QPlainTextEdit, QTextEdit {{
        background: {BG_DEEP};
        border: 1px solid {BORDER};
        border-radius: {RADIUS_MD}px;
        padding: 8px 12px;
        selection-background-color: {ACCENT};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {ACCENT}; }}

    QComboBox {{
        background: {BG_DEEP};
        border: 1px solid {BORDER};
        border-radius: {RADIUS_MD}px;
        padding: 7px 12px;
        min-height: 20px;
    }}
    QComboBox:hover {{ border-color: {BORDER_STRONG}; }}
    QComboBox::drop-down {{ border: none; width: 24px; }}
    QComboBox QAbstractItemView {{
        background: {SURFACE};
        border: 1px solid {BORDER_STRONG};
        border-radius: {RADIUS_MD}px;
        selection-background-color: {ACCENT};
        outline: none;
        padding: 4px;
    }}

    QSpinBox {{
        background: {BG_DEEP};
        border: 1px solid {BORDER};
        border-radius: {RADIUS_MD}px;
        padding: 6px 10px;
        min-width: 72px;
    }}
    QSpinBox:focus {{ border-color: {ACCENT}; }}

    QListWidget {{
        background: {BG_DEEP};
        border: 1px solid {BORDER};
        border-radius: {RADIUS_MD}px;
        padding: 6px;
        outline: none;
    }}
    QListWidget::item {{ padding: 8px 10px; border-radius: {RADIUS_SM}px; }}
    QListWidget::item:selected {{ background: rgba(91,140,255,0.22); color: {TEXT}; }}
    QListWidget::item:hover {{ background: rgba(255,255,255,0.05); }}

    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.14); border-radius: 5px; min-height: 32px; }}
    QScrollBar::handle:vertical:hover {{ background: rgba(255,255,255,0.26); }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: rgba(255,255,255,0.14); border-radius: 5px; min-width: 32px; }}

    QToolTip {{
        background: {SURFACE_3};
        color: {TEXT};
        border: 1px solid {BORDER_STRONG};
        border-radius: {RADIUS_SM}px;
        padding: 6px 10px;
    }}

    QMenu {{
        background: {SURFACE};
        border: 1px solid {BORDER_STRONG};
        border-radius: {RADIUS_MD}px;
        padding: 6px;
    }}
    QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: {RADIUS_SM}px; }}
    QMenu::item:selected {{ background: rgba(91,140,255,0.22); }}
    QMenu::separator {{ height: 1px; background: {BORDER}; margin: 5px 8px; }}

    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {BORDER_STRONG}; background: {BG_DEEP}; }}
    QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
    """
