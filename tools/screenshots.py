# -*- coding: utf-8 -*-
"""生成文档用的界面截图（离屏渲染，无需真实桌面）。

用法::

    python tools/screenshots.py [输出目录]

默认输出到 ``docs/assets``。
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QObject, pyqtSignal  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.config import ConfigStore  # noqa: E402
from app.i18n import set_language  # noqa: E402
from app.link.clipboard import FakeClipboard  # noqa: E402
from app.link.hooks import FakeInputBackend  # noqa: E402
from app.link.manager import LinkManager  # noqa: E402
from app.scheduler import ReminderScheduler  # noqa: E402
from app.ui.popup import FullscreenPopup  # noqa: E402
from app.ui.settings_window import SettingsWindow  # noqa: E402
from app.ui.widget import DesktopWidget  # noqa: E402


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


def pump(app: QApplication, times: int = 6, delay: float = 0.0) -> None:
    for _ in range(times):
        app.processEvents()
        if delay:
            time.sleep(delay)


def load_fonts(app: QApplication) -> None:
    """离屏平台没有任何系统字体，这里手动注册常用中文字体，保证截图可读。"""
    from PyQt6.QtGui import QFont, QFontDatabase

    loaded_families = []
    for path in (
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\consola.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if os.path.exists(path):
            fid = QFontDatabase.addApplicationFont(path)
            if fid >= 0:
                loaded_families.extend(QFontDatabase.applicationFontFamilies(fid))
    default_family = "Microsoft YaHei UI"
    if default_family not in QFontDatabase.families():
        for cand in ("Noto Sans CJK SC", "Noto Sans SC", "WenQuanYi Micro Hei", "DejaVu Sans"):
            if cand in loaded_families or cand in QFontDatabase.families():
                default_family = cand
                break
    app.setFont(QFont(default_family, 10))


def main(out_dir: str) -> int:
    os.makedirs(out_dir, exist_ok=True)
    app = QApplication(sys.argv)
    load_fonts(app)
    from app.ui.theme import build_qss

    app.setStyleSheet(build_qss())
    set_language("zh_CN")

    config = ConfigStore(path=os.path.join(out_dir, "_shot_config.json"))
    config.set("reminder.times", ["17:55", "18:00"], notify=False)
    config.set("link.device_name", "我的台式机", notify=False)
    scheduler = ReminderScheduler(config)
    weather = FakeWeather()
    link = LinkManager(config, backend=FakeInputBackend(), clipboard=FakeClipboard())
    from app.health_service import HealthService

    health = HealthService(config, os.path.join(out_dir, "_shot_health.json"), weather)
    # 造一点健康数据，让截图更真实
    for ml in (250, 500, 250, 500):
        health.drink(ml)
    health.stand()

    def save(widget, name: str, size=None) -> None:
        if size:
            widget.resize(*size)
        pump(app)
        pixmap = widget.grab()
        path = os.path.join(out_dir, name)
        pixmap.save(path, "PNG")
        print(f"  saved {name} ({pixmap.width()}x{pixmap.height()})")

    # ---- 设置中心各页面 ---------------------------------------------------- #
    print("settings pages…")
    window = SettingsWindow(config, scheduler, weather, link, health=health)
    window.resize(1180, 760)
    window.show()
    pump(app, 10)
    for key in ("dashboard", "schedule", "appearance", "widget", "link", "health", "system", "about"):
        window.switch_page(key)
        if key == "health":
            pump(app, 60, 0.03)   # 等身体水位动画到位
        else:
            pump(app, 8)
        save(window, f"settings-{key}.png")

    # 健康页：滚动到时间轴
    window.switch_page("health")
    health_page = window.pages["health"]
    health_page.verticalScrollBar().setValue(health_page.verticalScrollBar().maximum())
    pump(app, 8)
    save(window, "settings-health-timeline.png")

    # 跨屏页：制造一个进行中的传输，让截图更真实
    window.switch_page("link")
    from app.link.files import Transfer

    transfer = Transfer(id=7, name="季度报表.xlsx", size=4_200_000, direction="send", status="active")
    page = window.pages["link"]
    page._on_transfer_started(transfer)
    transfer.done = 2_600_000
    page._on_transfer_progress(transfer)
    pump(app, 6)
    page.verticalScrollBar().setValue(page.verticalScrollBar().maximum())
    pump(app, 6)
    save(window, "settings-link-transfer.png")

    # 挂件页：滚动到装扮网格
    window.switch_page("widget")
    widget_page = window.pages["widget"]
    widget_page.verticalScrollBar().setValue(widget_page.verticalScrollBar().maximum())
    pump(app, 6)
    save(window, "settings-widget-themes.png")

    # 漫画皮肤下的设置中心
    for skin_key in ("comic", "manga", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli"):
        config.set("appearance.skin", skin_key, notify=False)
        window.apply_changes()
        window.switch_page("appearance")
        pump(app, 8)
        save(window, f"settings-{skin_key}.png")
    config.set("appearance.skin", "glass", notify=False)
    window.apply_changes()
    window.hide()

    # ---- 全屏提醒 ---------------------------------------------------------- #
    print("popup…")
    popup = FullscreenPopup(config, scheduler)
    for theme, mode in (("aurora", "aurora"), ("sunset", "aurora"), ("midnight", "particles"),
                        ("forest", "aurora"), ("galaxy", "stars"), ("ink", "ink")):
        config.set("appearance.skin", "glass", notify=False)
        config.set("appearance.theme", theme, notify=False)
        config.set("appearance.animation", mode, notify=False)
        popup.apply_config()
        popup.trigger()
        pump(app, 20)
        popup.resize(1600, 900)   # trigger() 会按屏幕尺寸铺满，这里再改回目标尺寸
        popup.setWindowOpacity(1.0)
        pump(app, 10)
        save(popup, f"popup-{theme}.png")
        popup.close_with_animation()
        pump(app, 10)
    for skin_key in ("comic", "manga", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli"):
        config.set("appearance.skin", skin_key, notify=False)
        popup.apply_config()
        popup.trigger()
        pump(app, 20)
        popup.resize(1600, 900)
        popup.setWindowOpacity(1.0)
        pump(app, 10)
        save(popup, f"popup-{skin_key}.png")
        popup.close_with_animation()
        pump(app, 10)
    config.set("appearance.skin", "glass", notify=False)
    config.set("appearance.animation", "aurora", notify=False)

    # ---- 桌面挂件 ---------------------------------------------------------- #
    print("widget…")
    widget = DesktopWidget(config, scheduler, weather)
    for skin_key in ("comic", "manga", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli"):
        config.set("appearance.skin", skin_key, notify=False)
        widget.apply_config()
        widget.refresh()
        pump(app, 4)
        save(widget, f"widget-{skin_key}.png")
    config.set("appearance.skin", "glass", notify=False)
    widget.apply_config()
    for theme in ("afternoon", "evening", "night", "rain", "hot", "cold", "morning", "noon"):
        config.set("widget.theme", theme, notify=False)
        widget.apply_config()
        widget.refresh()
        pump(app, 4)
        save(widget, f"widget-{theme}.png")
    config.set("widget.theme", "auto", notify=False)
    config.set("widget.compact", True, notify=False)
    widget.apply_config()
    widget.refresh()
    pump(app, 4)
    save(widget, "widget-compact.png")
    config.set("widget.compact", False, notify=False)
    widget.apply_config()

    # ---- 浮层 -------------------------------------------------------------- #
    print("overlay…")
    from app.ui.link_overlay import EdgePortal, ModeHud

    portal = EdgePortal()
    portal.setGeometry(1500, 0, 100, 900)
    portal.show()
    portal._hover_drag = True
    portal._peer_name = "MacBook Pro"
    pump(app, 4)
    save(portal, "link-portal.png")
    portal.hide()

    hud = ModeHud()
    hud.flash("已切换到 MacBook Pro", "移回边缘即可返回", "#5B8CFF")
    pump(app, 4)
    save(hud, "link-hud.png")
    hud.hide()

    # ---- 健康提醒卡片 ------------------------------------------------------ #
    print("health cards…")
    from app.ui.health_cards import SitCard, WaterCard

    sit_card = SitCard()
    sit_card.set_minutes(52)
    sit_card.show_card()
    pump(app, 10)
    sit_card.setWindowOpacity(1.0)
    pump(app, 4)
    save(sit_card, "health-sit-card.png")
    sit_card.hide_card()

    water_card = WaterCard()
    water_card.set_suggestion(250, 0.35)
    water_card.show_card()
    pump(app, 10)
    water_card.setWindowOpacity(1.0)
    pump(app, 4)
    save(water_card, "health-water-card.png")
    water_card.hide_card()

    try:
        os.remove(os.path.join(out_dir, "_shot_config.json"))
        os.remove(os.path.join(out_dir, "_shot_health.json"))
    except OSError:
        pass
    print("done →", out_dir)
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "assets")
    sys.exit(main(target))
