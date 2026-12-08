# -*- coding: utf-8 -*-
"""WorkOut —— 准时下班提醒 + 跨设备协作（Windows 桌面应用）。

入口职责：单实例守护、组件装配、信号编排、优雅退出。
"""
from __future__ import annotations

import argparse
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from PyQt6.QtCore import QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from app.config import ConfigStore  # noqa: E402
from app.health_service import HealthService  # noqa: E402
from app.i18n import set_language, tr  # noqa: E402
from app.link.manager import LinkManager  # noqa: E402
from app.scheduler import ReminderScheduler  # noqa: E402
from app.single_instance import SingleInstance  # noqa: E402
from app.ui import theme as theme_mod  # noqa: E402
from app.ui.assets import create_app_icon  # noqa: E402
from app.ui.components import ToastManager  # noqa: E402
from app.ui.health_cards import SitCard, WaterCard  # noqa: E402
from app.ui.link_overlay import LinkOverlayController  # noqa: E402
from app.ui.popup import FullscreenPopup  # noqa: E402
from app.ui.settings_window import SettingsWindow  # noqa: E402
from app.ui.theme import app_font, build_qss  # noqa: E402
from app.ui.tray import TrayManager  # noqa: E402
from app.ui.widget import DesktopWidget  # noqa: E402
from app.version import __version__  # noqa: E402
from app.weather import WeatherService  # noqa: E402


class WorkOutApp:
    """应用装配器。"""

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.app = QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setApplicationName("WorkOut")
        self.app.setApplicationVersion(__version__)
        self.app.setWindowIcon(create_app_icon(64))
        self.app.setFont(app_font(10))
        self.app.setStyleSheet(build_qss())

        self.single = SingleInstance()
        if not self.single.try_acquire():
            print("WorkOut 已在运行，已唤醒现有实例。")
            sys.exit(0)

        self.config = ConfigStore()
        set_language(str(self.config.get("system.language") or "zh_CN"))
        from app.ui.skins import skin as get_skin

        self._skin = get_skin(self.config.get("appearance.skin"))
        theme_mod.apply_skin(self._skin)
        self.app.setStyleSheet(build_qss(self._skin))

        self.toasts = ToastManager()
        self.scheduler = ReminderScheduler(self.config)
        cache_path = os.path.join(os.path.dirname(self.config.path) or BASE_DIR, "weather.json")
        self.weather = WeatherService(
            city=str(self.config.get("widget.weather_city") or "南京浦口"),
            city_code=str(self.config.get("widget.weather_code") or ""),
            cache_path=cache_path,
        )
        self.link = LinkManager(self.config)
        self.health = HealthService(
            self.config,
            os.path.join(os.path.dirname(self.config.path) or BASE_DIR, "health.json"),
            self.weather,
        )
        self.popup = FullscreenPopup(self.config, self.scheduler)
        self.widget = DesktopWidget(self.config, self.scheduler, self.weather)
        self.tray = TrayManager(self.config, self.scheduler, self.link, self.health)
        self.window = SettingsWindow(
            self.config, self.scheduler, self.weather, self.link, self.tray, self.health
        )
        self.overlay = LinkOverlayController(self.link, self.config, self.toasts)
        self.sit_card = SitCard()
        self.water_card = WaterCard()
        self.sit_card.apply_skin(self.config.get("appearance.skin"))
        self.water_card.apply_skin(self.config.get("appearance.skin"))

        self._bind()
        self.single.listen(self._show_settings)
        self._unsubscribe = self.config.subscribe(self._on_config_changed)

    # ------------------------------------------------------------------ #
    def _bind(self) -> None:
        self.scheduler.triggered.connect(self._on_reminder)
        self.popup.snooze_requested.connect(self._on_snooze)
        self.popup.closed.connect(self.tray.update_tooltip)

        self.tray.open_settings_requested.connect(self._show_settings)
        self.tray.preview_requested.connect(self._preview)
        self.tray.widget_toggled.connect(self._on_widget_toggled)
        self.tray.pause_toggled.connect(self._on_pause_toggled)
        self.tray.link_toggled.connect(self._on_link_toggled)
        self.tray.exit_requested.connect(self._exit)

        self.widget.open_settings_requested.connect(self._show_settings)
        self.widget.preview_requested.connect(self._preview)
        self.widget.exit_requested.connect(self._exit)

        self.window.preview_requested.connect(self._preview)
        self.window.closed.connect(self.tray.update_tooltip)

        self.link.state_changed.connect(self._on_link_state)
        self.link.peer_changed.connect(lambda _p: self.tray.update_tooltip())
        self.link.notification.connect(self.tray.notify)

        # 健康：久坐 / 喝水提醒
        self.health.sit_reminder.connect(self._on_sit_reminder)
        self.health.water_reminder.connect(self._on_water_reminder)
        self.health.updated.connect(self._on_health_updated)
        self.sit_card.stand_requested.connect(self.health.stand)
        self.sit_card.snooze_requested.connect(self.health.snooze_sit)
        self.water_card.drink_requested.connect(self.health.drink)
        self.water_card.snooze_requested.connect(self.health.snooze_water)

    # ------------------------------------------------------------------ #
    def _on_reminder(self, reason: str) -> None:
        self.popup.trigger()
        self.tray.update_tooltip()
        self.tray.notify(tr("reminder_fired"), reason)

    def _on_snooze(self, minutes: int) -> None:
        target = self.scheduler.add_snooze(minutes)
        self.tray.update_tooltip()
        self.tray.notify(tr("reminder_snooze"), tr("reminder_snoozed", minutes=minutes))
        self.toasts.show(tr("reminder_snooze"), target.strftime("%H:%M:%S"), "timer")

    def _show_settings(self) -> None:
        self.window.show_window()

    def _preview(self) -> None:
        self.popup.trigger()

    def _on_widget_toggled(self, enabled: bool) -> None:
        if enabled:
            self.widget.apply_config()
            self.widget.show()
        else:
            self.widget.hide()

    def _on_pause_toggled(self, paused: bool) -> None:
        self.scheduler.set_paused(paused)

    def _on_link_toggled(self, enabled: bool) -> None:
        if enabled:
            self.link.start()
        else:
            self.link.stop()

    def _on_link_state(self, state: str) -> None:
        self.tray.set_link_state(state)
        self.widget.set_link_state(state, (self.link.peer or {}).get("name", ""))

    def _on_sit_reminder(self, minutes: float) -> None:
        self.sit_card.set_minutes(minutes)
        self.sit_card.show_card()
        self.tray.notify(tr("health_sit"), f"已连续久坐 {minutes:.0f} 分钟")

    def _on_water_reminder(self, ml: int) -> None:
        snapshot = self.health.snapshot()
        hydration = snapshot.get("hydration", {}) or {}
        self.water_card.set_suggestion(ml, float(hydration.get("progress", 0.3) or 0.3))
        self.water_card.show_card()
        self.tray.notify(tr("health_water"), f"建议喝 {ml} ml")

    def _on_health_updated(self, snapshot: dict) -> None:
        hydration = (snapshot or {}).get("hydration", {}) or {}
        if not hydration:
            return
        label = f"{hydration.get('label', '')} · 缺水 {hydration.get('dehydration_pct', 0)}%"
        self.tray.set_health_label(label)

    def _on_config_changed(self, key: str, _value) -> None:  # noqa: ANN001
        if key.startswith("widget.") or key == "*":
            self.widget.apply_config()
            if bool(self.config.get("widget.enabled", True)):
                if not self.widget.isVisible():
                    self.widget.show()
            else:
                self.widget.hide()
        if key.startswith("appearance.") or key.startswith("reminder.") or key == "*":
            self.popup.apply_config()
        if key.startswith("appearance.skin") or key == "*":
            from app.ui.skins import skin as get_skin

            skin_key = self.config.get("appearance.skin")
            skin_obj = get_skin(skin_key)
            mapping = theme_mod.apply_skin(skin_obj)
            self._skin = skin_obj
            self.app.setStyleSheet(build_qss(skin_obj))
            for root in (self.window, *self.app.topLevelWidgets()):
                theme_mod.restyle_widgets(root, mapping)
            self.widget.apply_config()
            self.widget.refresh()
            self.sit_card.apply_skin(skin_key)
            self.water_card.apply_skin(skin_key)
        if key.startswith("system.language") or key == "*":
            set_language(str(self.config.get("system.language") or "zh_CN"))
        if key.startswith("link.") or key == "*":
            self.link.apply_config()
        self.tray.sync_all()

    # ------------------------------------------------------------------ #
    def run(self) -> int:
        self.tray.show()
        self.scheduler.start()
        self.weather.start()
        self.health.start()

        if bool(self.config.get("widget.enabled", True)):
            self.widget.show()
        if bool(self.config.get("link.enabled", False)):
            self.link.start()

        if self.args.preview:
            QTimer.singleShot(400, self._preview)
        elif not self.args.minimized:
            QTimer.singleShot(200, self._show_settings)

        self.tray.notify(tr("reminder_start_title"), tr("reminder_start_body"))
        return self.app.exec()

    def _exit(self) -> None:
        try:
            self.scheduler.stop()
            self.health.stop()
            self.link.stop()
            self.single.close()
            if self._unsubscribe:
                self._unsubscribe()
        except Exception:  # noqa: BLE001
            pass
        self.app.quit()


def parse_args(argv) -> argparse.Namespace:  # noqa: ANN001
    parser = argparse.ArgumentParser(prog="workout", description="WorkOut — 准时下班 + 跨屏协作")
    parser.add_argument("--minimized", action="store_true", help="启动时不显示设置窗口")
    parser.add_argument("--preview", action="store_true", help="启动后立即预览全屏提醒")
    parser.add_argument("--version", action="version", version=f"WorkOut {__version__}")
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv[1:])
    try:
        app = WorkOutApp(args)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"[workout] 启动失败: {exc}")
        try:
            QMessageBox.critical(None, "WorkOut", f"启动失败：{exc}")
        except Exception:  # noqa: BLE001
            pass
        return 1
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
