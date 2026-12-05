# -*- coding: utf-8 -*-
"""系统托盘：图标、右键菜单、动态 Tooltip 与气泡通知。"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from app.autostart import is_autostart_enabled, set_autostart
from app.config import ConfigStore
from app.i18n import tr
from app.ui.assets import create_tray_icon
from app.version import __version__


class TrayManager(QObject):
    """托盘图标与菜单。"""

    open_settings_requested = pyqtSignal()
    preview_requested = pyqtSignal()
    widget_toggled = pyqtSignal(bool)
    pause_toggled = pyqtSignal(bool)
    link_toggled = pyqtSignal(bool)
    exit_requested = pyqtSignal()

    def __init__(self, config: ConfigStore, scheduler, link_manager=None, health=None,
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._cfg = config
        self._scheduler = scheduler
        self._link = link_manager
        self._health = health
        self._health_label = ""

        self.icon = QSystemTrayIcon(parent)
        self.icon.setIcon(create_tray_icon("idle"))
        self.icon.activated.connect(self._on_activated)

        self._timer = QTimer(self)
        self._timer.setInterval(20000)
        self._timer.timeout.connect(self.update_tooltip)
        self._timer.start()

        self._build_menu()
        self.update_tooltip()

    # ------------------------------------------------------------------ #
    def _build_menu(self) -> None:
        menu = QMenu()

        self.action_settings = QAction(tr("tray_open"), menu)
        self.action_settings.triggered.connect(self.open_settings_requested.emit)
        menu.addAction(self.action_settings)

        self.action_preview = QAction(tr("tray_preview"), menu)
        self.action_preview.triggered.connect(self.preview_requested.emit)
        menu.addAction(self.action_preview)

        menu.addSeparator()

        self.action_widget = QAction(tr("tray_widget"), menu)
        self.action_widget.setCheckable(True)
        self.action_widget.setChecked(bool(self._cfg.get("widget.enabled", True)))
        self.action_widget.triggered.connect(self._on_widget_toggled)
        menu.addAction(self.action_widget)

        self.action_pause = QAction(tr("tray_pause"), menu)
        self.action_pause.setCheckable(True)
        self.action_pause.setChecked(bool(self._cfg.get("reminder.paused", False)))
        self.action_pause.triggered.connect(self._on_pause_toggled)
        menu.addAction(self.action_pause)

        self.action_link = QAction(tr("tray_link"), menu)
        self.action_link.setCheckable(True)
        self.action_link.setChecked(bool(self._cfg.get("link.enabled", False)))
        self.action_link.triggered.connect(self._on_link_toggled)
        menu.addAction(self.action_link)

        if self._health is not None:
            menu.addSeparator()
            self.action_drink = QAction(tr("health_drink"), menu)
            self.action_drink.triggered.connect(lambda: self._health.drink(250))
            menu.addAction(self.action_drink)
            self.action_stand = QAction(tr("health_stand"), menu)
            self.action_stand.triggered.connect(lambda: self._health.stand())
            menu.addAction(self.action_stand)

        self.action_autostart = QAction(tr("tray_autostart"), menu)
        self.action_autostart.setCheckable(True)
        self.action_autostart.setChecked(is_autostart_enabled())
        self.action_autostart.triggered.connect(self._on_autostart_toggled)
        menu.addAction(self.action_autostart)

        menu.addSeparator()

        self.action_about = QAction(f"{tr('tray_about')}  v{__version__}", menu)
        self.action_about.triggered.connect(self.open_settings_requested.emit)
        menu.addAction(self.action_about)

        self.action_exit = QAction(tr("tray_exit"), menu)
        self.action_exit.triggered.connect(self.exit_requested.emit)
        menu.addAction(self.action_exit)

        self.menu = menu
        self.icon.setContextMenu(menu)

    # ------------------------------------------------------------------ #
    def show(self) -> None:
        self.icon.show()

    def hide(self) -> None:
        self.icon.hide()

    def update_tooltip(self) -> None:
        try:
            nxt = self._scheduler.next_description()
        except Exception:  # noqa: BLE001
            nxt = ""
        extra = ""
        if self._link is not None and self._link.state == "connected":
            peer = self._link.peer or {}
            extra = f"\n🔗 {peer.get('name', '')}"
        if self._health_label:
            extra += f"\n💧 {self._health_label}"
        self.icon.setToolTip(tr("tray_tooltip", next=nxt) + extra)

    def set_health_label(self, text: str) -> None:
        self._health_label = text
        self.update_tooltip()

    def notify(self, title: str, body: str = "", kind: str = "info") -> None:
        icon = {
            "info": QSystemTrayIcon.MessageIcon.Information,
            "warning": QSystemTrayIcon.MessageIcon.Warning,
            "error": QSystemTrayIcon.MessageIcon.Critical,
        }.get(kind, QSystemTrayIcon.MessageIcon.Information)
        self.icon.showMessage(title, body, icon, 3200)

    def set_link_state(self, state: str) -> None:
        self.icon.setIcon(create_tray_icon("active" if state == "connected" else "idle"))
        self.update_tooltip()

    # ------------------------------------------------------------------ #
    def sync_widget(self) -> None:
        self.action_widget.setChecked(bool(self._cfg.get("widget.enabled", True)))

    def sync_pause(self) -> None:
        paused = bool(self._cfg.get("reminder.paused", False))
        self.action_pause.setChecked(paused)
        self.action_pause.setText(tr("tray_resume") if paused else tr("tray_pause"))

    def sync_link(self) -> None:
        self.action_link.setChecked(bool(self._cfg.get("link.enabled", False)))

    def sync_autostart(self) -> None:
        self.action_autostart.setChecked(is_autostart_enabled())

    def sync_all(self) -> None:
        self.sync_widget()
        self.sync_pause()
        self.sync_link()
        self.sync_autostart()
        self.update_tooltip()

    # ------------------------------------------------------------------ #
    def _on_widget_toggled(self, checked: bool) -> None:
        self._cfg.set("widget.enabled", bool(checked))
        self.widget_toggled.emit(bool(checked))

    def _on_pause_toggled(self, checked: bool) -> None:
        self._cfg.set("reminder.paused", bool(checked))
        self.action_pause.setText(tr("tray_resume") if checked else tr("tray_pause"))
        self.pause_toggled.emit(bool(checked))
        self.update_tooltip()
        self.notify(tr("app_name"), tr("reminder_paused") if checked else tr("reminder_working"))

    def _on_link_toggled(self, checked: bool) -> None:
        self._cfg.set("link.enabled", bool(checked))
        self.link_toggled.emit(bool(checked))

    def _on_autostart_toggled(self, checked: bool) -> None:
        if set_autostart(bool(checked)):
            self._cfg.set("system.autostart", bool(checked))
            self.notify(tr("app_name"), tr("sys_autostart") + ("：ON" if checked else "：OFF"))
        else:
            self.action_autostart.setChecked(not checked)

    def _on_activated(self, reason) -> None:  # noqa: ANN001
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.open_settings_requested.emit()
