# -*- coding: utf-8 -*-
"""挂件页：开关、装扮、不透明度、缩放、交互与预览。"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QWidget

from app.i18n import tr
from app.ui.assets import PET_THEMES, pet_pixmap
from app.ui.components import Card, Row, Slider, Switch, button
from app.ui.pages import BasePage
from app.ui.safe import safe_paint
from app.ui.theme import ACCENT, RADIUS_MD, TEXT, TEXT_DIM, TEXT_FAINT
from app.ui.widget import THEME_NAMES, DesktopWidget


class ThemeThumb(QPushButton):
    """挂件装扮缩略图。"""

    def __init__(self, key: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.key = key
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(132, 118)

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        painter.setBrush(QColor(17, 26, 46, 200))
        painter.setPen(QPen(QColor(ACCENT if self.isChecked() else QColor(255, 255, 255, 26)),
                            2 if self.isChecked() else 1))
        painter.drawRoundedRect(rect, RADIUS_MD, RADIUS_MD)
        pixmap = pet_pixmap(self.key)
        if not pixmap.isNull():
            target = QRectF(10, 8, self.width() - 20, self.height() - 40)
            scaled = pixmap.scaled(int(target.width()), int(target.height()),
                                   Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
            x = target.x() + (target.width() - scaled.width()) / 2
            y = target.y() + (target.height() - scaled.height()) / 2
            painter.drawPixmap(QRectF(x, y, scaled.width(), scaled.height()), scaled,
                               QRectF(0, 0, scaled.width(), scaled.height()))
        name, span = THEME_NAMES.get(self.key, (self.key, ""))
        font = QFont("Microsoft YaHei UI", 8, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor(TEXT if self.isChecked() else TEXT_DIM))
        painter.drawText(QRectF(8, self.height() - 28, self.width() - 16, 16),
                         Qt.AlignmentFlag.AlignCenter, name)
        font_small = QFont("Microsoft YaHei UI", 7)
        painter.setFont(font_small)
        painter.setPen(QColor(TEXT_FAINT))
        painter.drawText(QRectF(8, self.height() - 14, self.width() - 16, 12),
                         Qt.AlignmentFlag.AlignCenter, span)
        painter.end()


class WidgetPage(BasePage):
    def __init__(self, ctx) -> None:  # noqa: ANN001
        super().__init__(ctx)
        self._preview_widget: Optional[DesktopWidget] = None
        self._build_preview()
        self._build_basic()
        self._build_themes()
        self.add_stretch()
        self.refresh()

    # ------------------------------------------------------------------ #
    def _build_preview(self) -> None:
        card = Card(tr("widget_preview"), "", "eye")
        row = QHBoxLayout()
        row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label = QLabel(card)
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumHeight(220)
        row.addWidget(self.preview_label)
        card.add_layout(row)
        self.add(card)

    def _build_basic(self) -> None:
        card = Card(tr("widget_enable"), "", "paw")
        self.switch_enable = Switch(bool(self.cfg.get("widget.enabled", True)))
        self.switch_enable.toggled.connect(lambda v: self.write("widget.enabled", bool(v)))
        row = Row(tr("widget_enable"))
        row.add(self.switch_enable)
        card.add(row)

        self.slider_opacity = Slider(30, 100, 96, card)
        self.slider_opacity.valueChanged.connect(
            lambda v: self.write("widget.opacity", round(v / 100.0, 2))
        )
        self.opacity_value = QLabel("96%", card)
        self.opacity_value.setFixedWidth(44)
        self.opacity_value.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        row = Row(tr("widget_opacity"))
        row.add(self.slider_opacity)
        row.add(self.opacity_value)
        card.add(row)

        self.slider_scale = Slider(70, 160, 100, card)
        self.slider_scale.valueChanged.connect(
            lambda v: self.write("widget.scale", round(v / 100.0, 2))
        )
        self.scale_value = QLabel("100%", card)
        self.scale_value.setFixedWidth(44)
        self.scale_value.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
        row = Row(tr("widget_scale"))
        row.add(self.slider_scale)
        row.add(self.scale_value)
        card.add(row)

        self.switch_lock = Switch(bool(self.cfg.get("widget.locked", False)))
        self.switch_lock.toggled.connect(lambda v: self.write("widget.locked", bool(v)))
        row = Row(tr("widget_lock"))
        row.add(self.switch_lock)
        card.add(row)

        self.switch_top = Switch(bool(self.cfg.get("widget.always_on_top", True)))
        self.switch_top.toggled.connect(lambda v: self.write("widget.always_on_top", bool(v)))
        row = Row(tr("widget_top"))
        row.add(self.switch_top)
        card.add(row)

        self.switch_compact = Switch(bool(self.cfg.get("widget.compact", False)))
        self.switch_compact.toggled.connect(lambda v: self.write("widget.compact", bool(v)))
        row = Row(tr("widget_compact"))
        row.add(self.switch_compact)
        card.add(row)

        self.switch_weather = Switch(bool(self.cfg.get("widget.show_weather", True)))
        self.switch_weather.toggled.connect(lambda v: self.write("widget.show_weather", bool(v)))
        row = Row(tr("widget_weather"))
        row.add(self.switch_weather)
        card.add(row)

        reset_btn = button(tr("widget_reset_pos"), "ghost", "refresh", card)
        reset_btn.clicked.connect(self._reset_position)
        row = Row(tr("widget_reset_pos"))
        row.add(reset_btn)
        card.add(row)
        self.add(card)

    def _build_themes(self) -> None:
        card = Card(tr("widget_theme"), "", "palette")
        grid = QGridLayout()
        grid.setSpacing(12)
        self.thumbs = {}
        for index, key in enumerate(PET_THEMES):
            thumb = ThemeThumb(key, card)
            thumb.clicked.connect(lambda _c=False, k=key: self._set_theme(k))
            grid.addWidget(thumb, index // 4, index % 4)
            self.thumbs[key] = thumb
        auto_btn = button(tr("widget_theme_auto"), "ghost", "sparkles", card)
        auto_btn.clicked.connect(lambda: self._set_theme("auto"))
        card.header_extra.addWidget(auto_btn)
        card.add_layout(grid)
        self.add(card)

    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        self.switch_enable.setChecked(bool(self.cfg.get("widget.enabled", True)))
        opacity = float(self.cfg.get("widget.opacity", 0.96) or 0.96)
        self.slider_opacity.blockSignals(True)
        self.slider_opacity.setValue(int(opacity * 100))
        self.slider_opacity.blockSignals(False)
        self.opacity_value.setText(f"{int(opacity * 100)}%")
        scale = float(self.cfg.get("widget.scale", 1.0) or 1.0)
        self.slider_scale.blockSignals(True)
        self.slider_scale.setValue(int(scale * 100))
        self.slider_scale.blockSignals(False)
        self.scale_value.setText(f"{int(scale * 100)}%")
        self.switch_lock.setChecked(bool(self.cfg.get("widget.locked", False)))
        self.switch_top.setChecked(bool(self.cfg.get("widget.always_on_top", True)))
        self.switch_compact.setChecked(bool(self.cfg.get("widget.compact", False)))
        self.switch_weather.setChecked(bool(self.cfg.get("widget.show_weather", True)))
        theme = str(self.cfg.get("widget.theme") or "auto")
        for key, thumb in self.thumbs.items():
            thumb.setChecked(key == theme)
        self._refresh_preview()

    def on_config_changed(self) -> None:
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        try:
            if self._preview_widget is None:
                self._preview_widget = DesktopWidget(self.cfg, self.ctx.scheduler, self.ctx.weather)
            widget = self._preview_widget
            widget.apply_config()
            widget.refresh()
            pixmap = widget.grab()
            self.preview_label.setPixmap(pixmap)
        except Exception as exc:  # noqa: BLE001
            self.preview_label.setText(tr("unknown"))
            print(f"[widget-page] 预览失败: {exc}")

    # ------------------------------------------------------------------ #
    def _set_theme(self, key: str) -> None:
        self.write("widget.theme", key)
        self.refresh()

    def _reset_position(self) -> None:
        self.write_many({"widget": {"x": -1, "y": -1}})
        self.ctx.notify(tr("app_name"), tr("widget_reset_pos"), "paw")
