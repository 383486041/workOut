# -*- coding: utf-8 -*-
"""皮肤系统测试：皮肤定义、QSS、漫画绘制原语与组件。"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.gui

from PyQt6.QtCore import QRectF  # noqa: E402
from PyQt6.QtGui import QFont, QPainter, QPixmap  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.ui.skins import (  # noqa: E402
    COMIC,
    GHIBLI,
    GLASS,
    LOFI,
    MANGA,
    MARISA,
    PIXEL,
    POP,
    REIMARI,
    REIMU,
    REMILIA,
    SAKUYA,
    SKINS,
    ComicButton,
    SpeechBubble,
    build_qss,
    draw_burst,
    draw_halftone,
    draw_outlined_text,
    draw_speed_lines,
    hard_shadow_effect,
    paint_comic_background,
    skin,
)


@pytest.fixture()
def ctx(tmp_path, qapp):
    """与 test_ui_smoke 相同的应用上下文（不启动真实钩子/网络）。"""
    from PyQt6.QtCore import QObject, pyqtSignal

    from app.config import ConfigStore
    from app.link.clipboard import FakeClipboard
    from app.link.hooks import FakeInputBackend
    from app.link.manager import LinkManager
    from app.scheduler import ReminderScheduler

    class FakeWeather(QObject):
        updated = pyqtSignal(dict)

        def __init__(self):
            super().__init__()
            self._data = {"city": "南京浦口", "type": "晴", "temp": "25℃", "temp_num": 25.0}

        def snapshot(self):
            return dict(self._data)

        def refresh(self):
            self.updated.emit(dict(self._data))

    config = ConfigStore(path=str(tmp_path / "config.json"))
    scheduler = ReminderScheduler(config)
    link = LinkManager(config, backend=FakeInputBackend(), clipboard=FakeClipboard())
    return {"config": config, "scheduler": scheduler, "link": link, "weather": FakeWeather(),
            "tmp": tmp_path, "app": qapp}


def test_skin_registry():
    assert set(SKINS) == {"glass", "comic", "manga", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli"}
    assert skin("remilia") is REMILIA
    assert skin("sakuya") is SAKUYA
    assert skin("lofi") is LOFI
    assert skin("ghibli") is GHIBLI
    assert skin("reimu") is REIMU
    assert skin("marisa") is MARISA
    assert skin("reimari") is REIMARI
    assert skin("pixel") is PIXEL
    assert PIXEL.radius == 0
    assert skin(None) is GLASS
    assert skin("nope") is GLASS
    assert skin("comic") is COMIC
    assert COMIC.is_light is True
    assert GLASS.is_light is False
    assert COMIC.hard_shadow and not GLASS.hard_shadow
    assert COMIC.border_width >= 3


def test_build_qss_for_every_skin():
    for _key, skin_obj in SKINS.items():
        qss = build_qss(skin_obj)
        assert qss.strip()
        assert skin_obj.accent in qss
        assert f"border-radius: {skin_obj.radius}px" in qss
    assert build_qss() == build_qss(GLASS)


def test_drawing_primitives(qapp):
    """注意：QPixmap 必须在 QGuiApplication 之后创建，因此这里必须请求 qapp 夹具。"""
    pixmap = QPixmap(400, 300)
    pixmap.fill()
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(0, 0, 400, 300)
    draw_halftone(painter, rect, "#000000", spacing=14, max_radius=4, alpha=80)
    draw_speed_lines(painter, rect, "#000000", count=48, inner=0.4)
    draw_burst(painter, rect.center(), 80, 50, points=12, fill="#FFD60A")
    draw_outlined_text(painter, rect, "下班啦!", QFont("Microsoft YaHei UI", 20), "#FFFFFF", "#111111", 5)
    paint_comic_background(painter, 400, 300, "speedlines", "#FFD60A", "#111111")
    paint_comic_background(painter, 400, 300, "screentone", "#FFFFFF", "#000000")
    paint_comic_background(painter, 400, 300, "pop", "#FF4D8D", "#FF4D8D")
    paint_comic_background(painter, 400, 300, "pixel", "#29ADFF", "#1D1A2F")
    painter.end()
    assert not pixmap.isNull()


def test_speech_bubble_and_comic_button(qapp):
    bubble = SpeechBubble()
    bubble.resize(320, 96)
    bubble.set_text("今日下班时间到啦！")
    bubble.set_style("#FFD60A", "#111111", 4, 18)
    bubble.set_font(QFont("Microsoft YaHei UI", 16, QFont.Weight.Bold))
    bubble.set_color("#111111")
    assert not bubble.grab().isNull()

    button = ComicButton("收到，下班！", True)
    button.resize(200, 52)
    button.set_colors("#FF3B30", "#FFFFFF", "#111111", 3, 5)
    assert not button.grab().isNull()
    button.set_soft("#5B8CFF", "#22D3EE", "#FFFFFF", 12)
    assert not button.grab().isNull()

    effect = hard_shadow_effect(button, (8, 8), "#111111")
    assert effect.blurRadius() == 0


def test_popup_with_every_skin(ctx):
    from app.ui.popup import FullscreenPopup

    popup = FullscreenPopup(ctx["config"], ctx["scheduler"])
    try:
        for key in SKINS:
            ctx["config"].set("appearance.skin", key, notify=False)
            popup.apply_config()
            popup.resize(1200, 700)
            QApplication.processEvents()
            assert not popup.grab().isNull()
    finally:
        ctx["config"].set("appearance.skin", "glass", notify=False)


def test_widget_with_every_skin(ctx):
    from app.ui.widget import DesktopWidget

    widget = DesktopWidget(ctx["config"], ctx["scheduler"], ctx["weather"])
    try:
        for key in SKINS:
            ctx["config"].set("appearance.skin", key, notify=False)
            widget.apply_config()
            widget.refresh()
            assert not widget.grab().isNull()
        # 紧凑模式
        ctx["config"].set("widget.compact", True, notify=False)
        for key in ("comic", "manga", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli"):
            ctx["config"].set("appearance.skin", key, notify=False)
            widget.apply_config()
            widget.refresh()
            assert not widget.grab().isNull()
    finally:
        ctx["config"].set("appearance.skin", "glass", notify=False)
        ctx["config"].set("widget.compact", False, notify=False)


def test_settings_window_skin_switch(ctx):
    from app.ui.settings_window import SettingsWindow

    window = SettingsWindow(ctx["config"], ctx["scheduler"], ctx["weather"], ctx["link"])
    try:
        for key in SKINS:
            ctx["config"].set("appearance.skin", key, notify=False)
            window.apply_changes()
            window.switch_page("appearance")
            QApplication.processEvents()
            assert not window.grab().isNull()
    finally:
        ctx["config"].set("appearance.skin", "glass", notify=False)
        window.hide()


def test_appearance_page_skin_gallery(ctx):
    from app.ui.settings_window import SettingsWindow

    window = SettingsWindow(ctx["config"], ctx["scheduler"], ctx["weather"], ctx["link"])
    try:
        page = window.pages["appearance"]
        page._set_skin("comic")
        assert ctx["config"].get("appearance.skin") == "comic"
        assert page.skin_cards["comic"].isChecked()
        page._set_skin("manga")
        assert page.skin_cards["manga"].isChecked()
        page._set_skin("glass")
    finally:
        window.hide()


def test_comic_background_modes(ctx):
    from app.ui.effects import AnimatedBackground
    from app.ui.theme import popup_theme

    background = AnimatedBackground(popup_theme("aurora"), "aurora")
    background.resize(640, 360)
    background.set_skin("comic", "#FFD60A", "#111111")
    assert background._mode == "speedlines"
    assert not background.grab().isNull()
    background.set_skin("manga", "#FFFFFF", "#000000")
    assert background._mode == "screentone"
    assert not background.grab().isNull()
    background.set_skin("pop", "#FF4D8D", "#FF4D8D")
    assert background._mode == "pop"
    assert not background.grab().isNull()
    background.set_skin("pixel", "#29ADFF", "#1D1A2F")
    assert background._mode == "pixel"
    assert not background.grab().isNull()
    background.set_skin("glass")
    assert background._mode == "aurora"


def test_confetti_outline(ctx):
    from app.ui.effects import ConfettiOverlay

    overlay = ConfettiOverlay()
    overlay.resize(400, 300)
    overlay.set_comic_outline(True)
    overlay.burst(30)
    assert overlay._pieces
    assert not overlay.grab().isNull()
    overlay.clear()


def test_apply_skin_rebinds_imported_constants():
    """皮肤切换后，已导入到各模块的色板常量也要同步更新。"""
    from app.ui import theme as theme_mod
    from app.ui.pages import dashboard

    try:
        theme_mod.apply_skin(REIMU)
        assert dashboard.TEXT == REIMU.text
        assert dashboard.TEXT_DIM == REIMU.text_dim
        assert theme_mod.ACCENT == REIMU.accent
    finally:
        theme_mod.apply_skin(GLASS)
    assert dashboard.TEXT == GLASS.text


def test_restyle_widgets_rewrites_stylesheet_and_icon(ctx):
    """内联样式表与图标颜色应随皮肤即时重写。"""
    from PyQt6.QtWidgets import QLabel

    from app.ui import theme as theme_mod
    from app.ui.components import remember_icon

    try:
        theme_mod.apply_skin(GLASS)
        label = QLabel("下班啦")
        label.setStyleSheet(f"color: {theme_mod.TEXT_DIM}; font-size: 13px;")
        remember_icon(label, "bell", theme_mod.TEXT_DIM, 16)

        mapping = theme_mod.apply_skin(REIMU)
        theme_mod.restyle_widgets(label, mapping)
        assert REIMU.text_dim in label.styleSheet()
        assert label.property("icon_color") == REIMU.text_dim
    finally:
        theme_mod.apply_skin(GLASS)
