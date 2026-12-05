# -*- coding: utf-8 -*-
"""UI 冒烟测试：所有窗口/页面都能创建、刷新、绘制，且不抛异常。"""
from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.gui

from PyQt6.QtCore import QObject, pyqtSignal  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.config import ConfigStore  # noqa: E402
from app.link.clipboard import FakeClipboard  # noqa: E402
from app.link.hooks import FakeInputBackend  # noqa: E402
from app.link.manager import LinkManager  # noqa: E402
from app.scheduler import ReminderScheduler  # noqa: E402


class FakeWeather(QObject):
    updated = pyqtSignal(dict)

    def __init__(self) -> None:
        super().__init__()
        self._data = {"city": "南京浦口", "type": "晴", "temp": "25℃", "temp_num": 25.0,
                      "high": 28, "low": 18, "ok": True}

    def snapshot(self) -> dict:
        return dict(self._data)

    def refresh(self) -> None:
        self.updated.emit(dict(self._data))

    def start(self) -> None:
        pass


@pytest.fixture()
def ctx(tmp_path, qapp):
    """构建完整的应用上下文（不启动真实钩子/网络）。"""
    config = ConfigStore(path=str(tmp_path / "config.json"))
    scheduler = ReminderScheduler(config)
    weather = FakeWeather()
    link = LinkManager(config, backend=FakeInputBackend(), clipboard=FakeClipboard())
    return {"config": config, "scheduler": scheduler, "weather": weather, "link": link,
            "tmp": tmp_path, "app": qapp}


def test_app_icon_and_icons_render(qapp):
    """注意：QPixmap 必须在 QGuiApplication 之后创建，因此这里必须请求 qapp 夹具。"""
    from app.ui.assets import create_app_icon, create_tray_icon
    from app.ui.icons import ICONS, icon, icon_pixmap

    assert not create_app_icon(64).isNull()
    assert not create_tray_icon("active", 32).isNull()
    for name in ICONS:
        pixmap = icon_pixmap(name, "#FFFFFF", 24)
        assert not pixmap.isNull(), name
        assert not icon(name).isNull()


def test_popup_lifecycle(ctx):
    from app.ui.popup import FullscreenPopup

    popup = FullscreenPopup(ctx["config"], ctx["scheduler"])
    popup.trigger()
    QApplication.processEvents()
    assert popup.isVisible()
    popup.close_with_animation()
    QApplication.processEvents()
    popup.apply_config()
    # 切换所有主题与动效
    from app.ui.theme import POPUP_THEMES

    for key in POPUP_THEMES:
        ctx["config"].set("appearance.theme", key, notify=False)
        ctx["config"].set("appearance.animation", "particles", notify=False)
        popup.apply_config()
        popup.update()
    ctx["config"].set("appearance.animation", "minimal", notify=False)
    popup.apply_config()


def test_popup_background_types(ctx, tmp_path):
    from PyQt6.QtGui import QPixmap

    from app.ui.popup import FullscreenPopup

    image = tmp_path / "bg.png"
    pixmap = QPixmap(64, 64)
    pixmap.fill()
    pixmap.save(str(image))

    popup = FullscreenPopup(ctx["config"], ctx["scheduler"])
    ctx["config"].set("appearance.background_type", "color", notify=False)
    popup.apply_config()
    ctx["config"].set("appearance.background_type", "image", notify=False)
    ctx["config"].set("appearance.background_image", str(image), notify=False)
    popup.apply_config()
    popup.trigger()
    QApplication.processEvents()
    popup.close_with_animation()


def test_widget_lifecycle(ctx):
    from app.ui.widget import DesktopWidget

    widget = DesktopWidget(ctx["config"], ctx["scheduler"], ctx["weather"])
    widget.refresh()
    widget.show()
    QApplication.processEvents()
    assert widget.isVisible()
    pixmap = widget.grab()
    assert not pixmap.isNull()

    # 紧凑模式
    ctx["config"].set("widget.compact", True, notify=False)
    widget.apply_config()
    widget.refresh()
    assert not widget.grab().isNull()

    # 全部装扮
    ctx["config"].set("widget.compact", False, notify=False)
    from app.ui.assets import PET_THEMES

    for theme in PET_THEMES:
        ctx["config"].set("widget.theme", theme, notify=False)
        widget.apply_config()
        widget.refresh()
        assert not widget.grab().isNull()

    ctx["config"].set("widget.theme", "auto", notify=False)
    widget.set_link_state("connected", "MacBook")
    widget.refresh()
    widget.reset_position()
    widget.hide()


def test_settings_window_all_pages(ctx, tmp_path):
    from app.ui.settings_window import SettingsWindow

    window = SettingsWindow(ctx["config"], ctx["scheduler"], ctx["weather"], ctx["link"])
    window.show_window()
    QApplication.processEvents()
    assert window.isVisible()

    for key in list(window.pages.keys()):
        window.switch_page(key)
        QApplication.processEvents()
        page = window.pages[key]
        page.refresh()
        page.tick()
        page.on_config_changed()
        QApplication.processEvents()
        assert not window.grab().isNull()

    window.apply_changes()
    window.hide()


def test_settings_pages_interactions(ctx, tmp_path):
    from app.ui.settings_window import SettingsWindow

    window = SettingsWindow(ctx["config"], ctx["scheduler"], ctx["weather"], ctx["link"])
    try:
        # 提醒页：增删时间点、切换工作日
        schedule = window.pages["schedule"]
        schedule._add_time("17:55")
        assert "17:55" in ctx["config"].get("reminder.times")
        schedule._set_days([0, 1, 2])
        assert ctx["config"].get("reminder.workdays") == [0, 1, 2]
        schedule.refresh()

        # 外观页：主题切换、背景类型
        appearance = window.pages["appearance"]
        appearance._set_theme("sunset")
        assert ctx["config"].get("appearance.theme") == "sunset"
        appearance._on_animation(1)
        assert ctx["config"].get("appearance.animation") == "particles"
        appearance._on_bg_type(1)
        assert ctx["config"].get("appearance.background_type") == "color"
        appearance.refresh()

        # 挂件页
        widget_page = window.pages["widget"]
        widget_page._set_theme("night")
        assert ctx["config"].get("widget.theme") == "night"
        widget_page._reset_position()
        widget_page.refresh()

        # 跨屏页
        link_page = window.pages["link"]
        link_page._set_side("left")
        assert ctx["config"].get("link.side") == "left"
        link_page._on_role(1)
        assert ctx["config"].get("link.role") == "client"
        link_page.refresh()

        # 系统页
        system = window.pages["system"]
        system.refresh()
    finally:
        window.hide()


def test_link_page_transfers(ctx, tmp_path):
    from app.ui.settings_window import SettingsWindow

    window = SettingsWindow(ctx["config"], ctx["scheduler"], ctx["weather"], ctx["link"])
    try:
        page = window.pages["link"]
        src = tmp_path / "demo.txt"
        src.write_bytes(b"hello")
        from app.link.files import Transfer

        transfer = Transfer(id=1, name="demo.txt", size=5, direction="send")
        page._on_transfer_started(transfer)
        transfer.done = 3
        page._on_transfer_progress(transfer)
        transfer.done = 5
        transfer.status = "done"
        page._on_transfer_finished(transfer)
        assert 1 in page._transfer_rows
        page._remove_transfer_row(1)
        assert 1 not in page._transfer_rows
    finally:
        window.hide()


def test_tray_manager(ctx):
    from app.ui.tray import TrayManager

    tray = TrayManager(ctx["config"], ctx["scheduler"], ctx["link"])
    tray.update_tooltip()
    tray.sync_all()
    tray.set_link_state("connected")
    tray.notify("测试", "内容")
    assert tray.action_widget.isCheckable()


def test_overlay_controller(ctx):
    from app.ui.components import ToastManager
    from app.ui.link_overlay import LinkOverlayController

    controller = LinkOverlayController(ctx["link"], ctx["config"], ToastManager())
    controller._on_edge_drag("right", 1919, 500)
    assert controller.portal.armed or not controller.portal.isVisible()
    controller._on_drag_entered()
    controller._on_mode_changed("forward", "")
    controller._on_mode_changed("inject", "")
    controller._on_files_dropped([])
    controller._on_text_dropped("hi")
    controller._on_edge_drag_end()
    controller.portal.disarm()
    assert not controller.portal.armed


def test_effects_paint(ctx):
    from app.ui.effects import AnimatedBackground, ConfettiOverlay
    from app.ui.theme import popup_theme

    background = AnimatedBackground(popup_theme("aurora"), "aurora")
    background.resize(640, 360)
    background.start()
    assert not background.grab().isNull()
    background.set_mode("particles")
    assert not background.grab().isNull()
    background.set_mode("minimal")
    background.stop()

    confetti = ConfettiOverlay()
    confetti.resize(640, 360)
    confetti.burst(40)
    assert confetti._pieces
    assert not confetti.grab().isNull()
    confetti.clear()


def test_components_render(ctx):
    from app.ui.components import (
        Card,
        Chip,
        EmptyState,
        ProgressRing,
        SegmentedControl,
        Slider,
        Switch,
        Toast,
        ToastManager,
    )

    card = Card("标题", "副标题", "clock")
    switch = Switch(True)
    card.add(switch)
    ring = ProgressRing(0.5, 80)
    ring.setText("50%")
    segmented = SegmentedControl(["A", "B", "C"], 1)
    slider = Slider(0, 100, 40)
    chip = Chip("标签", True)
    empty = EmptyState("wifi", "空", "说明")
    for widget in (card, ring, segmented, slider, chip, empty):
        widget.resize(200, 100)
        assert not widget.grab().isNull()
    assert segmented.current() == 1
    segmented.set_current(2)
    assert segmented.current() == 2

    manager = ToastManager()
    toast = manager.show("标题", "正文")
    assert toast is not None
    toast.hide()


def test_language_switch(ctx):
    from app.i18n import set_language, tr

    set_language("en_US")
    assert tr("nav_dashboard") == "Overview"
    set_language("zh_CN")
    assert tr("nav_dashboard") == "概览"


def test_widget_theme_auto_by_weather(ctx):
    from app.ui.widget import DesktopWidget

    widget = DesktopWidget(ctx["config"], ctx["scheduler"], ctx["weather"])
    ctx["weather"]._data = {"city": "南京浦口", "type": "雷阵雨", "temp": "20℃", "temp_num": 20.0}
    ctx["weather"].updated.emit(ctx["weather"].snapshot())
    widget.refresh()
    assert widget._theme == "rain"

    ctx["weather"]._data = {"city": "南京浦口", "type": "晴", "temp": "35℃", "temp_num": 35.0}
    ctx["weather"].updated.emit(ctx["weather"].snapshot())
    widget.refresh()
    assert widget._theme == "hot"

    ctx["weather"]._data = {"city": "南京浦口", "type": "晴", "temp": "2℃", "temp_num": 2.0}
    ctx["weather"].updated.emit(ctx["weather"].snapshot())
    widget.refresh()
    assert widget._theme == "cold"
