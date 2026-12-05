# -*- coding: utf-8 -*-
"""外观页：主题、动效、字体、颜色、背景来源与实时预览。"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.i18n import tr
from app.ui.components import Card, Row, SegmentedControl, Slider, Switch, button
from app.ui.effects import AnimatedBackground
from app.ui.icons import icon_pixmap
from app.ui.pages import BasePage
from app.ui.safe import safe_paint
from app.ui.theme import (
    ACCENT,
    BORDER_STRONG,
    POPUP_THEMES,
    RADIUS_MD,
    TEXT_DIM,
    popup_theme,
)

FONTS = [
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "Segoe UI",
    "Segoe UI Variable Display",
    "PingFang SC",
    "Noto Sans SC",
    "Source Han Sans SC",
    "SimHei",
    "Consolas",
]


class SkinCard(QPushButton):
    """皮肤卡片：左边画一个迷你面板预览（配色 + 描边 + 投影），右边写名称。"""

    def __init__(self, key: str, skin_obj, parent: Optional[QWidget] = None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.key = key
        self.skin = skin_obj
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(184, 96)

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.skin
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        # 卡片底
        painter.setBrush(QColor(s.bg))
        painter.setPen(QPen(QColor(s.border), max(1, s.border_width)))
        painter.drawRoundedRect(rect, 12, 12)

        # 迷你插画/面板缩略图
        panel = QRectF(10, 18, 72, 54)
        if s.hard_shadow:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(s.border))
            painter.drawRoundedRect(panel.translated(4, 4), 8, 8)
        from PyQt6.QtGui import QPainterPath

        from app.ui.assets import skin_bg_pixmap

        bg_pix = skin_bg_pixmap(s.key)
        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(panel, 8, 8)
        painter.setClipPath(clip)
        if not bg_pix.isNull():
            scaled = bg_pix.scaled(
                int(panel.width()), int(panel.height()),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = max(0, (scaled.width() - int(panel.width())) // 2)
            sy = max(0, (scaled.height() - int(panel.height())) // 2)
            painter.drawPixmap(int(panel.left()), int(panel.top()), scaled, sx, sy,
                               int(panel.width()), int(panel.height()))
            # 中心迷你卡片示意
            mini = QRectF(panel.center().x() - 18, panel.center().y() - 12, 36, 24)
            painter.setPen(QPen(QColor(s.border), 1.5))
            painter.setBrush(QColor(s.surface))
            painter.drawRoundedRect(mini, 3, 3)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(s.accent))
            painter.drawRoundedRect(QRectF(mini.left() + 5, mini.bottom() - 8, 26, 4), 2, 2)
        else:
            painter.setBrush(QColor(s.surface))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRect(panel)
            painter.setBrush(QColor(s.accent))
            painter.drawRoundedRect(QRectF(panel.left() + 10, panel.top() + 12, 32, 9), 3, 3)
            painter.setBrush(QColor(s.accent_2))
            painter.drawRoundedRect(QRectF(panel.left() + 10, panel.top() + 28, 48, 9), 3, 3)
        painter.restore()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(s.border), max(1, min(3, s.border_width))))
        painter.drawRoundedRect(panel, 8, 8)

        # 名称
        font = QFont("Microsoft YaHei UI", 9 if len(s.name) >= 5 else 10, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor(s.text))
        painter.drawText(QRectF(90, 22, self.width() - 96, 22),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, s.name)
        font_small = QFont("Microsoft YaHei UI", 8)
        painter.setFont(font_small)
        painter.setPen(QColor(s.text_dim))
        painter.drawText(QRectF(90, 46, self.width() - 96, 18),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, s.key)

        if self.isChecked():
            painter.setPen(QPen(QColor(s.accent), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 10, 10)
        painter.end()


class ThemeCard(QPushButton):
    """主题卡片：渐变色块 + 名称。"""

    def __init__(self, key: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.key = key
        self.theme = POPUP_THEMES[key]
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(150, 96)

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        for index, stop in enumerate(self.theme.stops):
            gradient.setColorAt(index / 2.0, QColor(stop))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(ACCENT if self.isChecked() else QColor(255, 255, 255, 26)),
                            2 if self.isChecked() else 1))
        painter.drawRoundedRect(rect, RADIUS_MD, RADIUS_MD)

        # 光斑
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 26))
        painter.drawEllipse(QRectF(self.width() - 56, 10, 44, 44))

        if self.isChecked():
            painter.setBrush(QColor(ACCENT))
            painter.drawEllipse(QRectF(self.width() - 30, 12, 18, 18))
            pixmap = icon_pixmap("check", "#FFFFFF", 12)
            painter.drawPixmap(QRectF(self.width() - 27, 15, 12, 12), pixmap,
                               QRectF(0, 0, pixmap.width(), pixmap.height()))

        font = QFont("Microsoft YaHei UI", 9, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(QRectF(12, self.height() - 30, self.width() - 24, 20),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.theme.name)
        painter.end()


class PopupPreview(QWidget):
    """全屏提醒的迷你预览。"""

    def __init__(self, config, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg = config
        self.setFixedSize(460, 268)
        self.background = AnimatedBackground(popup_theme(config.get("appearance.theme", "aurora")),
                                             config.get("appearance.animation", "aurora"), self)
        self.background.setGeometry(self.rect())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card = QFrame(self)
        self.card.setObjectName("PreviewCard")
        self.card.setStyleSheet(
            "QFrame#PreviewCard { background: rgba(13, 20, 38, 0.78); border: 1px solid rgba(255,255,255,0.16);"
            " border-radius: 16px; }"
            "QFrame#PreviewCard QLabel { background: transparent; border: none; }"
        )
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(22, 16, 22, 16)
        card_layout.setSpacing(8)
        self.clock = QLabel("18:00", self.card)
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.clock.setStyleSheet("color: #FFFFFF; font-size: 26px; font-weight: 700; background: transparent; border: none;")
        card_layout.addWidget(self.clock)
        self.title = QLabel("", self.card)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setWordWrap(True)
        card_layout.addWidget(self.title)
        self.subtitle = QLabel("", self.card)
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle.setWordWrap(True)
        card_layout.addWidget(self.subtitle)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.btn_ok = QPushButton(tr("reminder_confirm"), self.card)
        self.btn_ok.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #5B8CFF, stop:1 #22D3EE);"
            " border: none; border-radius: 8px; padding: 6px 12px; color: #FFFFFF; font-weight: 600; }"
        )
        self.btn_later = QPushButton(tr("reminder_snooze"), self.card)
        self.btn_later.setStyleSheet(
            "QPushButton { background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.2);"
            " border-radius: 8px; padding: 6px 12px; color: #F1F5F9; }"
        )
        btn_row.addWidget(self.btn_ok)
        btn_row.addWidget(self.btn_later)
        card_layout.addLayout(btn_row)
        layout.addWidget(self.card)
        self.refresh()

    def refresh(self) -> None:
        appearance = self._cfg.get("appearance", {}) or {}
        reminder = self._cfg.get("reminder", {}) or {}
        from app.ui.skins import skin as get_skin

        skin_obj = get_skin(appearance.get("skin"))
        comic = skin_obj.key != "glass"
        theme = popup_theme(str(appearance.get("theme") or "aurora"))
        self.background.set_theme(theme)
        self.background.set_skin(skin_obj.key, skin_obj.accent_2, skin_obj.dot_color)
        if not comic:
            self.background.set_mode(str(appearance.get("animation") or "aurora"))

        if comic:
            self.card.setStyleSheet(
                f"QFrame#PreviewCard {{ background: {skin_obj.card_bg};"
                f" border: {skin_obj.border_width}px solid {skin_obj.border};"
                f" border-radius: {skin_obj.radius}px; }}"
                f"QFrame#PreviewCard QLabel {{ background: transparent; border: none; }}"
            )
            self.btn_ok.setStyleSheet(
                f"QPushButton {{ background: {skin_obj.accent}; color: {skin_obj.on_accent};"
                f" border: 3px solid {skin_obj.border}; border-radius: 8px;"
                f" padding: 6px 12px; font-weight: 800; }}"
            )
            self.btn_later.setStyleSheet(
                f"QPushButton {{ background: #FFFFFF; color: {skin_obj.text};"
                f" border: 3px solid {skin_obj.border}; border-radius: 8px; padding: 6px 12px; }}"
            )
        else:
            self.card.setStyleSheet(
                "QFrame#PreviewCard { background: rgba(13, 20, 38, 0.78);"
                " border: 1px solid rgba(255,255,255,0.16); border-radius: 16px; }"
                "QFrame#PreviewCard QLabel { background: transparent; border: none; }"
            )
            self.btn_ok.setStyleSheet(
                "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #5B8CFF, stop:1 #22D3EE);"
                " border: none; border-radius: 8px; padding: 6px 12px; color: #FFFFFF; font-weight: 600; }"
            )
            self.btn_later.setStyleSheet(
                "QPushButton { background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.2);"
                " border-radius: 8px; padding: 6px 12px; color: #F1F5F9; }"
            )
        bg_type = str(appearance.get("background_type") or "theme")
        if bg_type == "image":
            from PyQt6.QtGui import QPixmap

            path = str(appearance.get("background_image") or "")
            pixmap = QPixmap(path) if path else None
            self.background.set_image(pixmap if pixmap and not pixmap.isNull() else None)
            self.background.set_overlay(float(appearance.get("overlay", 0.55)))
        elif bg_type == "color":
            self.background.set_image(None)
            self.background.set_solid_color(str(appearance.get("background_color") or "#0F172A"))
            self.background.set_overlay(float(appearance.get("overlay", 0.55)))
        else:
            self.background.set_image(None)
            self.background.set_solid_color(None)

        family = str(appearance.get("font_family") or "Microsoft YaHei UI")
        self.title.setText(str(reminder.get("title") or ""))
        title_font = QFont(family, max(8, int(int(appearance.get("title_size", 44)) * 0.34)))
        title_font.setBold(True)
        self.title.setFont(title_font)
        if comic and skin_obj.bubble:
            self.title.setStyleSheet(
                f"color: {skin_obj.bubble_text}; background: {skin_obj.bubble_bg};"
                f" border: 2px solid {skin_obj.border}; border-radius: 8px; padding: 4px 10px;"
            )
        elif comic:
            self.title.setStyleSheet(f"color: {skin_obj.text}; background: transparent;")
        else:
            self.title.setStyleSheet(
                f"color: {appearance.get('title_color', '#FFFFFF')}; background: transparent;"
            )
        self.subtitle.setText(str(reminder.get("subtitle") or ""))
        sub_font = QFont(family, max(7, int(int(appearance.get("subtitle_size", 18)) * 0.42)))
        self.subtitle.setFont(sub_font)
        sub_color = skin_obj.text_dim if comic else str(appearance.get("subtitle_color", "#CBD5E1"))
        self.subtitle.setStyleSheet(f"color: {sub_color}; background: transparent;")
        self.clock.setStyleSheet(
            (f"color: {skin_obj.text}; font-size: 26px; font-weight: 900;"
             f" background: transparent; border: none;")
            if comic else
            "color: #FFFFFF; font-size: 26px; font-weight: 700; background: transparent; border: none;"
        )
        self.clock.setVisible(bool(reminder.get("show_clock", True)))
        self.btn_later.setText(tr("reminder_later", minutes=int(reminder.get("snooze_minutes", 5) or 5)))

    def resizeEvent(self, event) -> None:  # noqa: ANN001
        super().resizeEvent(event)
        self.background.setGeometry(self.rect())


class AppearancePage(BasePage):
    def __init__(self, ctx) -> None:  # noqa: ANN001
        super().__init__(ctx)
        self._build_preview()
        self._build_skins()
        self._build_themes()
        self._build_motion()
        self._build_font()
        self._build_colors()
        self._build_background()
        self.add_stretch()
        self.refresh()

    # ------------------------------------------------------------------ #
    def _build_preview(self) -> None:
        card = Card(tr("appear_preview"), "", "eye")
        row = QHBoxLayout()
        row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview = PopupPreview(self.cfg, card)
        row.addWidget(self.preview)
        card.add_layout(row)
        self.add(card)

    def _build_skins(self) -> None:
        """皮肤画廊（玻璃拟态 / 美漫 / 日漫 / 波普 / 像素 / 角色与场景皮肤）。"""
        from app.ui.skins import SKINS

        card = Card("皮肤", "一键切换整套视觉风格：描边、圆角、投影、背景与装饰", "sparkles")
        grid = QGridLayout()
        grid.setSpacing(12)
        self.skin_cards = {}
        for index, (key, skin_obj) in enumerate(SKINS.items()):
            widget = SkinCard(key, skin_obj, card)
            widget.clicked.connect(lambda _c=False, k=key: self._set_skin(k))
            grid.addWidget(widget, index // 4, index % 4)
            self.skin_cards[key] = widget
        card.add_layout(grid)
        self.add(card)

    def _build_themes(self) -> None:
        card = Card(tr("appear_theme"), tr("appear_theme_sub"), "palette")
        grid = QGridLayout()
        grid.setSpacing(12)
        self.theme_cards = {}
        for index, key in enumerate(POPUP_THEMES):
            widget = ThemeCard(key, card)
            widget.clicked.connect(lambda _c=False, k=key: self._set_theme(k))
            grid.addWidget(widget, index // 4, index % 4)
            self.theme_cards[key] = widget
        card.add_layout(grid)
        self.add(card)

    def _build_motion(self) -> None:
        card = Card(tr("appear_animation"), "", "sparkles")
        self.anim_segmented = SegmentedControl(
            [tr("anim_aurora"), tr("anim_particles"), tr("anim_stars"), tr("anim_ink"), tr("anim_minimal")],
            0, card,
        )
        self.anim_segmented.currentChanged.connect(self._on_animation)
        row = Row(tr("appear_animation"))
        row.add(self.anim_segmented)
        card.add(row)

        self.switch_confetti = Switch(bool(self.cfg.get("appearance.confetti", True)))
        self.switch_confetti.toggled.connect(lambda v: self.write("appearance.confetti", bool(v)))
        row = Row(tr("appear_confetti"))
        row.add(self.switch_confetti)
        card.add(row)
        self.add(card)

    def _build_font(self) -> None:
        card = Card(tr("appear_font"), "", "file")
        self.combo_font = QComboBox(card)
        self.combo_font.addItems(FONTS)
        self.combo_font.currentTextChanged.connect(lambda t: self.write("appearance.font_family", t))
        row = Row(tr("appear_font"))
        row.add(self.combo_font)
        card.add(row)

        self.spin_title = QSpinBox(card)
        self.spin_title.setRange(20, 96)
        self.spin_title.valueChanged.connect(lambda v: self.write("appearance.title_size", int(v)))
        row = Row(tr("sched_title"))
        row.add(self.spin_title)
        card.add(row)

        self.spin_subtitle = QSpinBox(card)
        self.spin_subtitle.setRange(12, 40)
        self.spin_subtitle.valueChanged.connect(lambda v: self.write("appearance.subtitle_size", int(v)))
        row = Row(tr("sched_subtitle"))
        row.add(self.spin_subtitle)
        card.add(row)
        self.add(card)

    def _build_colors(self) -> None:
        card = Card(tr("appear_colors"), "", "palette")
        self.color_buttons = {}
        for key, label in (
            ("title_color", tr("sched_title")),
            ("subtitle_color", tr("sched_subtitle")),
            ("accent_color", tr("appear_colors")),
        ):
            btn = button("", "ghost", "", card)
            btn.setFixedWidth(120)
            btn.clicked.connect(lambda _c=False, k=key: self._pick_color(k))
            row = Row(label)
            row.add(btn)
            card.add(row)
            self.color_buttons[key] = btn
        self.add(card)

    def _build_background(self) -> None:
        card = Card(tr("appear_background"), "", "image")
        self.bg_segmented = SegmentedControl(
            [tr("bg_theme"), tr("bg_color"), tr("bg_image")], 0, card
        )
        self.bg_segmented.currentChanged.connect(self._on_bg_type)
        row = Row(tr("appear_background"))
        row.add(self.bg_segmented)
        card.add(row)

        self.btn_bg_color = button("", "ghost", "", card)
        self.btn_bg_color.setFixedWidth(120)
        self.btn_bg_color.clicked.connect(self._pick_bg_color)
        self.row_bg_color = Row(tr("bg_color"))
        self.row_bg_color.add(self.btn_bg_color)
        card.add(self.row_bg_color)

        self.image_label = QLabel("", card)
        self.image_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        self.image_label.setWordWrap(True)
        browse = button(tr("browse"), "ghost", "folder", card)
        browse.clicked.connect(self._pick_image)
        clear = button(tr("clear"), "ghost", "x", card)
        clear.clicked.connect(lambda: self.write("appearance.background_image", ""))
        self.row_image = Row(tr("bg_image"))
        self.row_image.add(self.image_label, 1)
        self.row_image.add(browse)
        self.row_image.add(clear)
        card.add(self.row_image)

        self.slider_overlay = Slider(10, 100, 55, card)
        self.slider_overlay.valueChanged.connect(
            lambda v: self.write("appearance.overlay", round(v / 100.0, 2))
        )
        self.overlay_value = QLabel("55%", card)
        self.overlay_value.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        self.overlay_value.setFixedWidth(44)
        self.row_overlay = Row(tr("appear_background") + " · " + tr("widget_opacity"))
        self.row_overlay.add(self.slider_overlay)
        self.row_overlay.add(self.overlay_value)
        card.add(self.row_overlay)
        self.add(card)

    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        skin_key = str(self.cfg.get("appearance.skin") or "glass")
        for key, widget in getattr(self, "skin_cards", {}).items():
            widget.setChecked(key == skin_key)
        theme = str(self.cfg.get("appearance.theme") or "aurora")
        for key, widget in self.theme_cards.items():
            widget.setChecked(key == theme)

        animation = str(self.cfg.get("appearance.animation") or "aurora")
        self.anim_segmented.set_current(
            {"aurora": 0, "particles": 1, "stars": 2, "ink": 3, "minimal": 4}.get(animation, 0)
        )
        self.switch_confetti.setChecked(bool(self.cfg.get("appearance.confetti", True)))

        font = str(self.cfg.get("appearance.font_family") or FONTS[0])
        if self.combo_font.findText(font) < 0:
            self.combo_font.addItem(font)
        self.combo_font.blockSignals(True)
        self.combo_font.setCurrentText(font)
        self.combo_font.blockSignals(False)

        self.spin_title.blockSignals(True)
        self.spin_title.setValue(int(self.cfg.get("appearance.title_size", 44) or 44))
        self.spin_title.blockSignals(False)
        self.spin_subtitle.blockSignals(True)
        self.spin_subtitle.setValue(int(self.cfg.get("appearance.subtitle_size", 18) or 18))
        self.spin_subtitle.blockSignals(False)

        for key, btn in self.color_buttons.items():
            color = str(self.cfg.get(f"appearance.{key}", "#FFFFFF"))
            btn.setText(color.upper())
            btn.setStyleSheet(
                f"QPushButton {{ background: {color}; border: 1px solid {BORDER_STRONG};"
                f" border-radius: 10px; color: #0B1020; font-weight: 600; }}"
                f"QPushButton:hover {{ border-color: {ACCENT}; }}"
            )

        bg_type = str(self.cfg.get("appearance.background_type") or "theme")
        self.bg_segmented.set_current({"theme": 0, "color": 1, "image": 2}.get(bg_type, 0))
        self.row_bg_color.setVisible(bg_type == "color")
        self.row_image.setVisible(bg_type == "image")
        self.row_overlay.setVisible(bg_type in ("color", "image"))
        bg_color = str(self.cfg.get("appearance.background_color") or "#0F172A")
        self.btn_bg_color.setText(bg_color.upper())
        self.btn_bg_color.setStyleSheet(
            f"QPushButton {{ background: {bg_color}; border: 1px solid {BORDER_STRONG};"
            f" border-radius: 10px; color: #FFFFFF; font-weight: 600; }}"
        )
        path = str(self.cfg.get("appearance.background_image") or "")
        self.image_label.setText(path or tr("none"))
        overlay = float(self.cfg.get("appearance.overlay", 0.55) or 0.55)
        self.slider_overlay.blockSignals(True)
        self.slider_overlay.setValue(int(overlay * 100))
        self.slider_overlay.blockSignals(False)
        self.overlay_value.setText(f"{int(overlay * 100)}%")
        self.preview.refresh()

    def on_config_changed(self) -> None:
        self.preview.refresh()

    # ------------------------------------------------------------------ #
    def _set_theme(self, key: str) -> None:
        self.write("appearance.theme", key)
        self.refresh()

    def _set_skin(self, key: str) -> None:
        self.write("appearance.skin", key)
        self.refresh()

    def _on_animation(self, index: int) -> None:
        modes = ("aurora", "particles", "stars", "ink", "minimal")
        self.write("appearance.animation", modes[index] if 0 <= index < len(modes) else "aurora")

    def _on_bg_type(self, index: int) -> None:
        self.write("appearance.background_type", ("theme", "color", "image")[index])
        self.refresh()

    def _pick_color(self, key: str) -> None:
        current = QColor(str(self.cfg.get(f"appearance.{key}", "#FFFFFF")))
        color = QColorDialog.getColor(current, self, tr("appear_colors"))
        if color.isValid():
            self.write(f"appearance.{key}", color.name())
            self.refresh()

    def _pick_bg_color(self) -> None:
        current = QColor(str(self.cfg.get("appearance.background_color", "#0F172A")))
        color = QColorDialog.getColor(current, self, tr("bg_color"))
        if color.isValid():
            self.write("appearance.background_color", color.name())
            self.refresh()

    def _pick_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("bg_image"), "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp);;All files (*)",
        )
        if path:
            self.write("appearance.background_image", path)
            self.refresh()
