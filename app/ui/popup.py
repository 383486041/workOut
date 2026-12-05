# -*- coding: utf-8 -*-
"""全屏下班提醒。

视觉：极光流体 / 星尘粒子 / 极简三种动效背景 + 毛玻璃卡片 + 实时时钟 + 今日工时进度环。
交互：Esc 关闭、Enter 确认、S 稍后提醒；按钮带自动关闭倒计时。
"""
from __future__ import annotations

import datetime
from typing import Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont, QKeyEvent
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.config import ConfigStore
from app.i18n import tr, weekday_name
from app.ui.components import ProgressRing, icon_button
from app.ui.effects import AnimatedBackground, ConfettiOverlay
from app.ui.icons import icon_pixmap
from app.ui.skins import ComicButton, SpeechBubble, hard_shadow_effect
from app.ui.skins import skin as get_skin
from app.ui.theme import (
    ACCENT,
    BORDER_STRONG,
    RADIUS_XL,
    TEXT,
    TEXT_DIM,
    TEXT_FAINT,
    popup_theme,
)


class FullscreenPopup(QWidget):
    """全屏提醒窗口。"""

    snooze_requested = pyqtSignal(int)
    closed = pyqtSignal()

    def __init__(self, config: ConfigStore, scheduler=None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg = config
        self._scheduler = scheduler
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(tr("app_name"))

        self._fade_in = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_in.setDuration(320)
        self._fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_out = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_out.setDuration(240)
        self._fade_out.setEasingCurve(QEasingCurve.Type.InCubic)
        self._fade_out.finished.connect(self._on_fade_out_finished)

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._update_clock)

        self._auto_close_remaining = 0
        self._auto_close_timer = QTimer(self)
        self._auto_close_timer.setInterval(1000)
        self._auto_close_timer.timeout.connect(self._tick_auto_close)

        self._build_ui()
        self.apply_config()

    # ------------------------------------------------------------------ #
    # 构建
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        self.background = AnimatedBackground(popup_theme(self._cfg.get("appearance.theme", "aurora")),
                                             self._cfg.get("appearance.animation", "aurora"), self)
        self.background.setGeometry(self.rect())

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.card_holder = QWidget(self)
        self.card_holder.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        holder_layout = QVBoxLayout(self.card_holder)
        holder_layout.setContentsMargins(40, 40, 40, 40)

        self.card = QFrame(self.card_holder)
        self.card.setObjectName("PopupCard")
        self.card.setFixedWidth(680)
        self.card.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        holder_layout.addWidget(self.card)

        shadow = QGraphicsDropShadowEffect(self.card_holder)
        shadow.setBlurRadius(70)
        shadow.setColor(QColor(0, 0, 0, 170))
        shadow.setOffset(0, 24)
        self.card_holder.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(44, 34, 44, 32)
        card_layout.setSpacing(20)

        # 顶部：徽标 + 关闭
        top = QHBoxLayout()
        top.setSpacing(10)
        self.badge_icon = QLabel(self.card)
        self.badge_icon.setPixmap(icon_pixmap("bell", ACCENT, 16))
        self.badge_text = QLabel(tr("reminder_fired"), self.card)
        self.badge_text.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px; font-weight: 600; letter-spacing: 1px;")
        top.addWidget(self.badge_icon)
        top.addWidget(self.badge_text)
        top.addStretch(1)
        self.btn_close = icon_button("x", "Esc", TEXT_DIM, 16, self.card)
        self.btn_close.clicked.connect(self.close_with_animation)
        top.addWidget(self.btn_close)
        card_layout.addLayout(top)

        # 时钟 + 进度环
        clock_row = QHBoxLayout()
        clock_row.setSpacing(24)
        clock_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ring = ProgressRing(1.0, 96, 8, ACCENT, self.card)
        clock_row.addWidget(self.ring)
        clock_box = QVBoxLayout()
        clock_box.setSpacing(2)
        time_row = QHBoxLayout()
        time_row.setSpacing(4)
        self.time_label = QLabel("18:00", self.card)
        self.time_label.setStyleSheet(f"color: {TEXT}; font-size: 54px; font-weight: 700;")
        self.sec_label = QLabel(":00", self.card)
        self.sec_label.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 22px; font-weight: 600;")
        self.sec_label.setAlignment(Qt.AlignmentFlag.AlignBottom)
        time_row.addWidget(self.time_label)
        time_row.addWidget(self.sec_label)
        time_row.addStretch(1)
        clock_box.addLayout(time_row)
        self.date_label = QLabel("", self.card)
        self.date_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 13px;")
        clock_box.addWidget(self.date_label)
        clock_row.addLayout(clock_box)
        card_layout.addLayout(clock_row)

        # 文案（漫画皮肤下会变成对话气泡）
        self.title_bubble = SpeechBubble(self.card)
        self.title_bubble.setMinimumHeight(96)
        self.title_label = self.title_bubble.label
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)
        card_layout.addWidget(self.title_bubble)

        self.subtitle_label = QLabel("", self.card)
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_label.setWordWrap(True)
        card_layout.addWidget(self.subtitle_label)

        # 工时进度条
        progress_row = QHBoxLayout()
        progress_row.setSpacing(12)
        self.progress_caption = QLabel(tr("reminder_progress"), self.card)
        self.progress_caption.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
        self.progress_bar = QFrame(self.card)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setStyleSheet("background: rgba(255,255,255,0.10); border-radius: 3px;")
        self.progress_fill = QFrame(self.progress_bar)
        self.progress_fill.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #5B8CFF, stop:1 #22D3EE); border-radius: 3px;"
        )
        self.progress_value = QLabel("100%", self.card)
        self.progress_value.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px; font-weight: 600;")
        progress_row.addWidget(self.progress_caption)
        progress_row.addWidget(self.progress_bar, 1)
        progress_row.addWidget(self.progress_value)
        card_layout.addLayout(progress_row)

        # 按钮（同一套按钮类，按皮肤切换外观）
        button_row = QHBoxLayout()
        button_row.setSpacing(16)
        self.btn_confirm = ComicButton(tr("reminder_confirm"), True, self.card)
        self.btn_confirm.setFixedHeight(56)
        self.btn_confirm.clicked.connect(self.close_with_animation)
        self.btn_snooze = ComicButton("", False, self.card)
        self.btn_snooze.setFixedHeight(56)
        self.btn_snooze.clicked.connect(self._on_snooze)
        button_row.addWidget(self.btn_confirm, 1)
        button_row.addWidget(self.btn_snooze, 1)
        card_layout.addLayout(button_row)

        self.hint_label = QLabel(tr("reminder_hint"), self.card)
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
        card_layout.addWidget(self.hint_label)

        root.addWidget(self.card_holder)

        self.confetti = ConfettiOverlay(self)
        self.confetti.setGeometry(self.rect())

    # ------------------------------------------------------------------ #
    # 配置
    # ------------------------------------------------------------------ #
    def apply_config(self) -> None:
        """根据最新配置刷新外观与文案（含皮肤）。"""
        appearance = self._cfg.get("appearance", {}) or {}
        reminder = self._cfg.get("reminder", {}) or {}
        skin_obj = get_skin(appearance.get("skin"))
        comic = skin_obj.key != "glass"

        theme = popup_theme(str(appearance.get("theme") or "aurora"))
        self.background.set_theme(theme)
        self.background.set_skin(skin_obj.key, skin_obj.accent_2, skin_obj.dot_color)
        if not comic:
            self.background.set_mode(str(appearance.get("animation") or "aurora"))
        self.confetti.set_comic_outline(comic)

        bg_type = str(appearance.get("background_type") or "theme")
        if comic:
            self.background.set_image(None)
            self.background.set_solid_color(None)
        elif bg_type == "image":
            path = str(appearance.get("background_image") or "")
            from PyQt6.QtGui import QPixmap

            pixmap = QPixmap(path) if path else None
            if pixmap is not None and not pixmap.isNull():
                self.background.set_image(pixmap)
                self.background.set_overlay(float(appearance.get("overlay", 0.55)))
            else:
                self.background.set_image(None)
        elif bg_type == "color":
            self.background.set_image(None)
            self.background.set_solid_color(str(appearance.get("background_color") or "#0F172A"))
            self.background.set_overlay(float(appearance.get("overlay", 0.55)))
        else:
            self.background.set_image(None)
            self.background.set_solid_color(None)

        accent = str(appearance.get("accent_color") or theme.accent)
        family = str(appearance.get("font_family") or "Microsoft YaHei UI")

        # ---- 卡片 ----
        if comic:
            self.card.setStyleSheet(
                f"QFrame#PopupCard {{ background: {skin_obj.card_bg};"
                f" border: {skin_obj.border_width}px solid {skin_obj.border};"
                f" border-radius: {skin_obj.radius}px; }}"
                f"QFrame#PopupCard QLabel {{ background: transparent; border: none; }}"
            )
            if skin_obj.hard_shadow:
                self.card_holder.setGraphicsEffect(
                    hard_shadow_effect(self.card_holder, skin_obj.shadow_offset, skin_obj.border)
                )
            else:
                from PyQt6.QtWidgets import QGraphicsDropShadowEffect
                soft = QGraphicsDropShadowEffect(self.card_holder)
                soft.setBlurRadius(48)
                soft.setColor(QColor(0, 0, 0, 95 if skin_obj.is_light else 155))
                soft.setOffset(0, 16)
                self.card_holder.setGraphicsEffect(soft)
        else:
            self.card.setStyleSheet(
                f"QFrame#PopupCard {{ background: rgba(13, 20, 38, 0.72);"
                f" border: 1px solid {BORDER_STRONG}; border-radius: {RADIUS_XL}px; }}"
                f"QFrame#PopupCard QLabel {{ background: transparent; border: none; }}"
            )
            from PyQt6.QtWidgets import QGraphicsDropShadowEffect

            shadow = QGraphicsDropShadowEffect(self.card_holder)
            shadow.setBlurRadius(70)
            shadow.setColor(QColor(0, 0, 0, 170))
            shadow.setOffset(0, 24)
            self.card_holder.setGraphicsEffect(shadow)

        # ---- 文案 ----
        self.title_bubble.set_text(str(reminder.get("title") or ""))
        raw_title_size = int(appearance.get("title_size", 44) or 44)
        # 漫画气泡内适当收敛字号，避免撑破或紧贴描边
        eff_title_size = min(raw_title_size, 32) if skin_obj.bubble else raw_title_size
        title_font = QFont(family, eff_title_size, QFont.Weight.ExtraBold if comic else QFont.Weight.Bold)
        self.title_bubble.set_font(title_font)
        if skin_obj.bubble:
            self.title_bubble.setMinimumHeight(104)
            self.title_bubble.set_style(
                skin_obj.bubble_bg, skin_obj.border, skin_obj.border_width, (0 if skin_obj.radius == 0 else max(6, skin_obj.radius))
            )
            self.title_bubble.set_color(skin_obj.bubble_text)
        else:
            self.title_bubble.setMinimumHeight(88)
            self.title_bubble.set_style("transparent", "transparent", 0, 0)
            self.title_bubble.set_color(skin_obj.text if comic else str(appearance.get("title_color", "#FFFFFF")))

        self.subtitle_label.setText(str(reminder.get("subtitle") or ""))
        sub_font = QFont(family, int(appearance.get("subtitle_size", 18) or 18))
        if comic:
            sub_font.setWeight(QFont.Weight.DemiBold)
        self.subtitle_label.setFont(sub_font)
        sub_color = skin_obj.text_dim if comic else str(appearance.get("subtitle_color", "#CBD5E1"))
        self.subtitle_label.setStyleSheet(f"color: {sub_color}; background: transparent;")

        # ---- 时钟 ----
        if comic:
            self.time_label.setStyleSheet(
                f"color: {skin_obj.text}; font-size: 56px; font-weight: 900;"
                f" background: transparent; border: none; padding: 0;"
            )
            self.sec_label.setStyleSheet(
                f"color: {skin_obj.accent}; font-size: 24px; font-weight: 800;"
                f" background: transparent; border: none; padding-bottom: 6px;"
            )
            ring_secondary = skin_obj.accent_2 if skin_obj.key != "manga" else "#52525B"
            self.ring.set_colors(skin_obj.accent, ring_secondary)
            self.ring.set_text_color(skin_obj.text)
            self.ring.set_track_color("rgba(0, 0, 0, 0.12)")
        else:
            self.time_label.setStyleSheet(f"color: {TEXT}; font-size: 54px; font-weight: 700;")
            self.sec_label.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 22px; font-weight: 600;")
            self.ring.set_colors("#5B8CFF", "#22D3EE")
            self.ring.set_text_color(TEXT)
            self.ring.set_track_color("rgba(255, 255, 255, 26)")

        dim_color = skin_obj.text_dim if comic else TEXT_DIM
        faint_color = skin_obj.text_faint if comic else TEXT_FAINT
        self.date_label.setStyleSheet(f"color: {dim_color}; font-size: 13px; font-weight: {'700' if comic else '500'};")
        if comic and skin_obj.hard_shadow:
            self.badge_text.setStyleSheet(
                f"color: {skin_obj.on_accent}; background: {skin_obj.accent};"
                f" border: 2px solid {skin_obj.border}; border-radius: 6px;"
                f" padding: 2px 10px; font-size: 11px; font-weight: 800; letter-spacing: 1px;"
            )
        else:
            self.badge_text.setStyleSheet(
                f"color: {dim_color}; font-size: 12px; font-weight: 700; letter-spacing: 1px;"
            )
        self.progress_caption.setStyleSheet(f"color: {dim_color if comic else faint_color}; font-size: 12px; font-weight: 700;")
        self.progress_value.setStyleSheet(f"color: {skin_obj.text if comic else dim_color}; font-size: 12px; font-weight: 800;")
        self.hint_label.setStyleSheet(f"color: {faint_color}; font-size: 12px;")
        self.badge_icon.setPixmap(icon_pixmap("bell", accent if not comic else skin_obj.accent, 16))

        # ---- 按钮 ----
        snooze = int(reminder.get("snooze_minutes", 5) or 5)
        self.btn_snooze.setText(tr("reminder_later", minutes=snooze))
        self._snooze_minutes = snooze
        if comic and skin_obj.hard_shadow:
            btn_r = 0 if skin_obj.radius == 0 else max(4, skin_obj.radius - 4)
            self.btn_confirm.set_colors(skin_obj.accent, skin_obj.on_accent,
                                        skin_obj.border, 3, 5, btn_r)
            self.btn_snooze.set_colors(skin_obj.surface, skin_obj.text,
                                       skin_obj.border, 3, 5, btn_r)
        elif comic:
            self.btn_confirm.set_soft(skin_obj.accent, skin_obj.accent, skin_obj.on_accent, 12)
            self.btn_snooze.set_soft(skin_obj.surface_2, skin_obj.surface_2, skin_obj.text, 12)
        else:
            self.btn_confirm.set_soft("#5B8CFF", "#22D3EE", "#FFFFFF", 12)
            self.btn_snooze.set_soft("#1D2947", "#1D2947", "#E8EEF9", 12)

        show_clock = bool(reminder.get("show_clock", True))
        self.time_label.setVisible(show_clock)
        self.sec_label.setVisible(show_clock)
        self.date_label.setVisible(show_clock)
        self.ring.setVisible(show_clock)

        # ---- 进度条 ----
        if comic and skin_obj.hard_shadow:
            self.progress_bar.setFixedHeight(14)
            self.progress_bar.setStyleSheet(
                f"background: #FFFFFF; border: 2px solid {skin_obj.border}; border-radius: 7px;"
            )
        elif comic:
            self.progress_bar.setFixedHeight(8)
            self.progress_bar.setStyleSheet(
                f"background: {skin_obj.surface_2}; border: none; border-radius: 4px;"
            )
            self.progress_fill.setStyleSheet(
                f"background: {skin_obj.accent}; border-radius: 5px;"
            )
        else:
            self.progress_bar.setFixedHeight(6)
            self.progress_bar.setStyleSheet("background: rgba(255,255,255,0.10); border-radius: 3px;")
            self.progress_fill.setStyleSheet(
                "background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #5B8CFF, stop:1 #22D3EE);"
                " border-radius: 3px;"
            )

        self._update_progress()
        self._update_clock()

    def _update_progress(self) -> None:
        progress = 1.0
        if self._scheduler is not None:
            try:
                status = self._scheduler.status()
                progress = float(status.progress)
            except Exception:  # noqa: BLE001
                progress = 1.0
        self.ring.setValue(progress)
        self.ring.setText(f"{int(round(progress * 100))}%")
        self.progress_value.setText(f"{int(round(progress * 100))}%")
        inner_w = max(1, self.progress_bar.width() - 4)
        inner_h = max(1, self.progress_bar.height() - 4)
        self.progress_fill.setGeometry(2, 2, max(1, int(inner_w * progress)), inner_h)

    # ------------------------------------------------------------------ #
    # 展示 / 关闭
    # ------------------------------------------------------------------ #
    def trigger(self) -> None:
        """显示全屏提醒（带淡入动画、提示音与彩带）。"""
        self.apply_config()
        self._fade_out.stop()
        self._fade_in.stop()

        screen = QApplication.screenAt(self.cursor().pos()) or QApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())

        reminder = self._cfg.get("reminder", {}) or {}
        if bool(reminder.get("sound", True)):
            self._play_sound()

        self._clock_timer.start()
        auto_close = int(reminder.get("auto_close_seconds", 0) or 0)
        if auto_close > 0:
            self._auto_close_remaining = auto_close
            self._auto_close_timer.start()
            self._update_confirm_text()
        else:
            self._auto_close_timer.stop()
            self.btn_confirm.setText(tr("reminder_confirm"))

        self.setWindowOpacity(0.0)
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.background.setGeometry(self.rect())
        self.confetti.setGeometry(self.rect())
        self._update_progress()

        self._fade_in.setStartValue(0.0)
        self._fade_in.setEndValue(1.0)
        self._fade_in.start()

        if bool((self._cfg.get("appearance", {}) or {}).get("confetti", True)):
            QTimer.singleShot(260, lambda: self.confetti.burst(150))

    def close_with_animation(self) -> None:
        self._clock_timer.stop()
        self._auto_close_timer.stop()
        self.confetti.clear()
        self._fade_in.stop()
        self._fade_out.stop()
        self._fade_out.setStartValue(self.windowOpacity())
        self._fade_out.setEndValue(0.0)
        self._fade_out.start()

    def _on_fade_out_finished(self) -> None:
        self.hide()
        self.closed.emit()

    def _on_snooze(self) -> None:
        self.snooze_requested.emit(int(getattr(self, "_snooze_minutes", 5)))
        self.close_with_animation()

    def _update_confirm_text(self) -> None:
        if self._auto_close_remaining > 0:
            self.btn_confirm.setText(f"{tr('reminder_confirm')} ({self._auto_close_remaining}s)")
        else:
            self.btn_confirm.setText(tr("reminder_confirm"))

    def _tick_auto_close(self) -> None:
        self._auto_close_remaining -= 1
        if self._auto_close_remaining <= 0:
            self._auto_close_timer.stop()
            self.close_with_animation()
        else:
            self._update_confirm_text()

    def _update_clock(self) -> None:
        now = datetime.datetime.now()
        self.time_label.setText(now.strftime("%H:%M"))
        self.sec_label.setText(now.strftime(":%S"))
        self.date_label.setText(f"{now.month}月{now.day}日 · {weekday_name(now.weekday())}")

    @staticmethod
    def _play_sound() -> None:
        try:
            import winsound

            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ #
    # 事件
    # ------------------------------------------------------------------ #
    def showEvent(self, event) -> None:  # noqa: ANN001
        super().showEvent(event)
        self._update_progress()
        QTimer.singleShot(0, self._update_progress)

    def resizeEvent(self, event) -> None:  # noqa: ANN001
        super().resizeEvent(event)
        self.background.setGeometry(self.rect())
        self.confetti.setGeometry(self.rect())
        self._update_progress()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.close_with_animation()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.close_with_animation()
        elif key == Qt.Key.Key_S:
            self._on_snooze()
        else:
            super().keyPressEvent(event)
