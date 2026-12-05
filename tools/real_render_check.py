"""真实平台渲染自检：使用 Windows 平台插件（真实字体）离屏抓取关键界面。

不显示任何窗口（不打扰用户），只验证在真实平台插件下：
1. QApplication / 平台插件正常初始化；
2. 中文字体可用；
3. 弹窗、挂件、设置中心都能正常绘制。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyQt6.QtGui import QFontDatabase  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.config import ConfigStore  # noqa: E402
from app.link.clipboard import FakeClipboard  # noqa: E402
from app.link.hooks import FakeInputBackend  # noqa: E402
from app.link.manager import LinkManager  # noqa: E402
from app.scheduler import ReminderScheduler  # noqa: E402
from app.ui.popup import FullscreenPopup  # noqa: E402
from app.ui.settings_window import SettingsWindow  # noqa: E402
from app.ui.theme import app_font, build_qss  # noqa: E402
from app.ui.widget import DesktopWidget  # noqa: E402

OUT = os.path.join(ROOT, "out")
os.makedirs(OUT, exist_ok=True)


def main() -> int:
    app = QApplication(sys.argv)
    app.setFont(app_font(10))
    app.setStyleSheet(build_qss())

    families = QFontDatabase.families()
    has_cjk = any("YaHei" in f or "SimSun" in f or "SimHei" in f or "Noto Sans" in f for f in families)
    print(f"平台插件: {app.platformName()}, 字体族数量: {len(families)}, 中文字体可用: {has_cjk}")
    if not has_cjk:
        print("警告：未检测到中文字体，界面可能显示方块")

    config = ConfigStore(path=os.path.join(OUT, "render-config.json"))
    scheduler = ReminderScheduler(config)
    link = LinkManager(config, backend=FakeInputBackend(), clipboard=FakeClipboard())

    popup = FullscreenPopup(config, scheduler)
    popup.apply_config()
    popup.resize(1600, 900)
    app.processEvents()
    popup.grab().save(os.path.join(OUT, "real-popup.png"), "PNG")
    print("弹窗渲染:", popup.grab().size())

    widget = DesktopWidget(config, scheduler, None)
    widget.refresh()
    widget.grab().save(os.path.join(OUT, "real-widget.png"), "PNG")
    print("挂件渲染:", widget.grab().size())

    window = SettingsWindow(config, scheduler, None, link)
    window.resize(1180, 760)
    window.switch_page("dashboard")
    app.processEvents()
    window.grab().save(os.path.join(OUT, "real-settings.png"), "PNG")
    print("设置中心渲染:", window.grab().size())

    print("真实平台渲染自检完成 →", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
