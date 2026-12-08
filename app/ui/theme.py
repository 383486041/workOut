# -*- coding: utf-8 -*-
"""设计系统：颜色、圆角、字体、弹窗主题与全局 QSS。

所有 UI 组件都从这里取值，保证整个应用视觉一致。
"""
from __future__ import annotations

import re
import sys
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
# 皮肤色板：把 Skin 映射成全局基础色，并支持运行时切换
# --------------------------------------------------------------------------- #
PALETTE_KEYS = (
    "BG_DEEP", "BG", "SURFACE", "SURFACE_2", "SURFACE_3",
    "BORDER", "BORDER_STRONG",
    "TEXT", "TEXT_DIM", "TEXT_FAINT",
    "ACCENT", "ACCENT_2", "SUCCESS", "WARNING", "DANGER",
)


def skin_palette(skin_obj) -> Dict[str, str]:  # noqa: ANN001
    """由皮肤推导整套基础色板。"""
    light = bool(getattr(skin_obj, "is_light", False))
    border = str(skin_obj.border)
    if border.startswith("rgba"):
        strong = "rgba(0, 0, 0, 0.16)" if light else "rgba(255, 255, 255, 0.16)"
    else:
        strong = mix(border, skin_obj.text, 0.28).name()
    return {
        "BG_DEEP": QColor(skin_obj.bg).darker(140).name(),
        "BG": skin_obj.bg,
        "SURFACE": skin_obj.surface,
        "SURFACE_2": skin_obj.surface_2,
        "SURFACE_3": skin_obj.surface_3,
        "BORDER": border,
        "BORDER_STRONG": strong,
        "TEXT": skin_obj.text,
        "TEXT_DIM": skin_obj.text_dim,
        "TEXT_FAINT": skin_obj.text_faint,
        "ACCENT": skin_obj.accent,
        "ACCENT_2": skin_obj.accent_2,
        "SUCCESS": "#059669" if light else "#34D399",
        "WARNING": "#D97706" if light else "#FBBF24",
        "DANGER": "#DC2626" if light else "#F87171",
    }


def apply_skin(skin_obj) -> Dict[str, str]:  # noqa: ANN001
    """把皮肤色板写入全局常量，并同步所有已导入这些常量的模块。

    返回 ``旧色 → 新色`` 映射，可交给 :func:`restyle_widgets` 重写已生成的内联样式表。
    """
    palette = skin_palette(skin_obj)
    old = {key: globals().get(key) for key in PALETTE_KEYS}
    old_gradient = globals().get("ACCENT_GRADIENT")
    for key, value in palette.items():
        globals()[key] = value
    gradient = (palette["ACCENT"], palette["ACCENT_2"])
    globals()["ACCENT_GRADIENT"] = gradient

    for module in list(sys.modules.values()):
        name = getattr(module, "__name__", "") or ""
        if not name.startswith("app.") or module is sys.modules.get(__name__):
            continue
        for key in PALETTE_KEYS:
            if hasattr(module, key) and getattr(module, key) == old.get(key):
                try:
                    setattr(module, key, palette[key])
                except Exception:  # noqa: BLE001
                    pass
        if hasattr(module, "ACCENT_GRADIENT") and module.ACCENT_GRADIENT == old_gradient:
            try:
                module.ACCENT_GRADIENT = gradient
            except Exception:  # noqa: BLE001
                pass

    mapping: Dict[str, str] = {}
    for key in PALETTE_KEYS:
        before, after = str(old.get(key) or ""), str(palette[key])
        if before and before.lower() != after.lower():
            mapping[before] = after
    return mapping


def restyle_widgets(root, mapping: Dict[str, str]) -> None:  # noqa: ANN001
    """用色板映射重写子树中的内联样式表与图标颜色，让皮肤切换即时生效。"""
    if root is None or not mapping:
        return
    from PyQt6.QtWidgets import QWidget

    from app.ui.icons import icon, icon_pixmap

    lookup = {key.lower(): value for key, value in mapping.items()}
    pattern = re.compile(
        "|".join(re.escape(key) for key in sorted(mapping, key=len, reverse=True)),
        re.IGNORECASE,
    )
    for widget in [root, *root.findChildren(QWidget)]:
        css = widget.styleSheet()
        if css:
            new_css = pattern.sub(lambda match: lookup.get(match.group(0).lower(), match.group(0)), css)
            if new_css != css:
                widget.setStyleSheet(new_css)

        name = widget.property("icon_name")
        color = widget.property("icon_color")
        if not name or not color:
            continue
        new_color = lookup.get(str(color).lower(), str(color))
        if new_color == str(color):
            continue
        size = int(widget.property("icon_size") or 16)
        widget.setProperty("icon_color", new_color)
        if hasattr(widget, "setIcon"):
            widget.setIcon(icon(str(name), new_color, size))
        else:
            widget.setPixmap(icon_pixmap(str(name), new_color, size))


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
def build_qss(skin_obj=None) -> str:  # noqa: ANN001
    """设置中心 / 弹窗共用的基础样式表（按皮肤生成，见 :mod:`app.ui.skins`）。"""
    from app.ui.skins import build_qss as _build

    return _build(skin_obj)
