# -*- coding: utf-8 -*-
"""设置中心：侧边导航 + 页面栈（所有更改即时生效并自动保存）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from PyQt6.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizeGrip,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import ConfigStore
from app.i18n import tr
from app.ui.assets import create_app_icon
from app.ui.components import (
    TitleBar,
    ToastManager,
    button,
    status_color,
)
from app.ui.icons import icon
from app.ui.safe import safe_paint
from app.ui.skins import GLASS
from app.ui.theme import (
    ACCENT,
    BG,
    BORDER,
    SURFACE,
    SURFACE_2,
    TEXT,
    TEXT_DIM,
    TEXT_FAINT,
    build_qss,
)
from app.version import __version__


@dataclass
class PageContext:
    """页面共享的上下文。"""

    config: ConfigStore
    scheduler: Any = None
    weather: Any = None
    link: Any = None
    health: Any = None
    tray: Any = None
    toasts: ToastManager = field(default_factory=ToastManager)
    preview: Callable[[], None] = lambda: None
    apply: Callable[[], None] = lambda: None
    window: Any = None

    def notify(self, title: str, body: str = "", icon_name: str = "info", color: str = ACCENT) -> None:
        self.toasts.show(title, body, icon_name, color)

    def changed(self) -> None:
        """配置已变化：通知其它组件刷新。"""
        self.apply()


NAV_ITEMS = [
    ("dashboard", "nav_dashboard", "dashboard"),
    ("schedule", "nav_schedule", "clock"),
    ("appearance", "nav_appearance", "palette"),
    ("widget", "nav_widget", "paw"),
    ("link", "nav_link", "link"),
    ("health", "nav_health", "heart"),
    ("system", "nav_system", "sliders"),
    ("about", "nav_about", "info"),
]


class NavButton(QPushButton):
    """侧边导航按钮（带选中指示条）。"""

    def __init__(self, text: str, icon_name: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(42)
        self._icon_color = TEXT_DIM
        self._active_icon_color = "#FFFFFF"
        self.setIcon(icon(icon_name, self._icon_color, 18))
        self.setStyleSheet(f"""
            QPushButton {{
                text-align: left; padding-left: 16px; border: none; border-radius: 10px;
                background: transparent; color: {TEXT_DIM}; font-size: 13px; font-weight: 500;
            }}
            QPushButton:hover {{ background: rgba(255,255,255,0.05); color: {TEXT}; }}
            QPushButton:checked {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                            stop:0 rgba(91,140,255,0.22), stop:1 rgba(34,211,238,0.08));
                color: #FFFFFF; font-weight: 600;
            }}
        """)

    def set_active(self, active: bool) -> None:
        self.setChecked(active)
        color = self._active_icon_color if active else self._icon_color
        self.setIcon(icon(self.property("icon_name") or "info", color, 18))

    def set_icon_colors(self, normal: str, active: str) -> None:
        """皮肤切换时同步图标颜色。"""
        self._icon_color = normal
        self._active_icon_color = active
        self.set_active(self.isChecked())


class SettingsWindow(QWidget):
    """设置中心主窗口。"""

    preview_requested = pyqtSignal()
    closed = pyqtSignal()

    def __init__(
        self,
        config: ConfigStore,
        scheduler=None,
        weather=None,
        link=None,
        tray=None,
        health=None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = config
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(f"{tr('app_name')} · {tr('tray_open')}")
        self.resize(1120, 740)
        self.setMinimumSize(960, 620)
        from app.ui import theme as theme_mod
        from app.ui.skins import skin as get_skin

        self._skin = get_skin(config.get("appearance.skin"))
        theme_mod.apply_skin(self._skin)
        self.setStyleSheet(build_qss(self._skin))

        self.ctx = PageContext(
            config=config,
            scheduler=scheduler,
            weather=weather,
            link=link,
            health=health,
            tray=tray,
            preview=self._emit_preview,
            apply=self.apply_changes,
            window=self,
        )

        self._build_ui()
        self._build_pages()
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(1000)
        self._refresh_timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.frame = QFrame(self)
        self.frame.setObjectName("Root")
        self.frame.setStyleSheet(
            f"QFrame#Root {{ background: {BG}; border: 1px solid {BORDER}; border-radius: 16px; }}"
        )
        outer.addWidget(self.frame)

        frame_layout = QVBoxLayout(self.frame)
        frame_layout.setContentsMargins(0, 0, 0, 0)
        frame_layout.setSpacing(0)

        self.title_bar = TitleBar(tr("app_name"), self.frame)
        self.title_bar.icon_label.setPixmap(create_app_icon(20).pixmap(20, 20))
        self.title_bar.minimizeRequested.connect(self.showMinimized)
        self.title_bar.closeRequested.connect(self.hide)
        frame_layout.addWidget(self.title_bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        frame_layout.addLayout(body, 1)

        # 侧边栏
        self.sidebar = QFrame(self.frame)
        self.sidebar.setFixedWidth(236)
        self.sidebar.setStyleSheet(
            f"QFrame {{ background: {SURFACE}; border: none; border-right: 1px solid {BORDER};"
            f" border-bottom-left-radius: 16px; }}"
        )
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(16, 14, 16, 16)
        sidebar_layout.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel(self.sidebar)
        logo.setPixmap(create_app_icon(40).pixmap(40, 40))
        brand.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        self.brand_title = QLabel(tr("app_name"), self.sidebar)
        self.brand_title.setStyleSheet(f"color: {TEXT}; font-size: 17px; font-weight: 700;")
        self.brand_tagline = QLabel(tr("app_tagline"), self.sidebar)
        self.brand_tagline.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 11px;")
        brand_text.addWidget(self.brand_title)
        brand_text.addWidget(self.brand_tagline)
        brand.addLayout(brand_text, 1)
        sidebar_layout.addLayout(brand)
        sidebar_layout.addSpacing(14)

        self.nav_buttons: Dict[str, NavButton] = {}
        for key, text_key, icon_name in NAV_ITEMS:
            btn = NavButton(tr(text_key), icon_name, self.sidebar)
            btn.setProperty("icon_name", icon_name)
            btn.clicked.connect(lambda _checked=False, k=key: self.switch_page(k))
            sidebar_layout.addWidget(btn)
            self.nav_buttons[key] = btn
        sidebar_layout.addStretch(1)

        # 底部状态卡
        self.status_card = QFrame(self.sidebar)
        self.status_card.setStyleSheet(
            f"QFrame {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 12px; }}"
        )
        status_layout = QVBoxLayout(self.status_card)
        status_layout.setContentsMargins(12, 10, 12, 10)
        status_layout.setSpacing(4)
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.status_dot = QLabel(self.status_card)
        self.status_dot.setFixedSize(8, 8)
        self.status_title = QLabel(tr("link_status_idle"), self.status_card)
        self.status_title.setStyleSheet(f"color: {TEXT}; font-size: 12px; font-weight: 600;")
        status_row.addWidget(self.status_dot)
        status_row.addWidget(self.status_title)
        status_row.addStretch(1)
        status_layout.addLayout(status_row)
        self.status_detail = QLabel("", self.status_card)
        self.status_detail.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 11px;")
        self.status_detail.setWordWrap(True)
        status_layout.addWidget(self.status_detail)
        sidebar_layout.addWidget(self.status_card)

        self.version_label = QLabel(f"v{__version__}", self.sidebar)
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.version_label.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 11px;")
        sidebar_layout.addWidget(self.version_label)

        body.addWidget(self.sidebar)

        # 右侧内容
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(28, 18, 28, 6)
        header.setSpacing(12)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.page_title = QLabel("", self.frame)
        self.page_title.setProperty("cls", "h1")
        self.page_subtitle = QLabel("", self.frame)
        self.page_subtitle.setProperty("cls", "sub")
        title_box.addWidget(self.page_title)
        title_box.addWidget(self.page_subtitle)
        header.addLayout(title_box, 1)

        self.autosave_label = QLabel("● " + tr("sys_saved"), self.frame)
        self.autosave_label.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 11px;")
        header.addWidget(self.autosave_label)

        self.btn_preview = button(tr("tray_preview"), "primary", "play", self.frame)
        self.btn_preview.clicked.connect(self._emit_preview)
        header.addWidget(self.btn_preview)
        right.addLayout(header)

        self.stack = QStackedWidget(self.frame)
        right.addWidget(self.stack, 1)
        body.addLayout(right, 1)

        grip = QSizeGrip(self.frame)
        grip.setFixedSize(16, 16)
        frame_layout.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)

    # ------------------------------------------------------------------ #
    def _build_pages(self) -> None:
        from app.ui.pages.about import AboutPage
        from app.ui.pages.appearance import AppearancePage
        from app.ui.pages.dashboard import DashboardPage
        from app.ui.pages.health_page import HealthPage
        from app.ui.pages.link_page import LinkPage
        from app.ui.pages.schedule import SchedulePage
        from app.ui.pages.system import SystemPage
        from app.ui.pages.widget_page import WidgetPage

        self.pages: Dict[str, Any] = {}
        for key, page_cls in (
            ("dashboard", DashboardPage),
            ("schedule", SchedulePage),
            ("appearance", AppearancePage),
            ("widget", WidgetPage),
            ("link", LinkPage),
            ("health", HealthPage),
            ("system", SystemPage),
            ("about", AboutPage),
        ):
            page = page_cls(self.ctx)
            self.pages[key] = page
            self.stack.addWidget(page)

        if self.ctx.link is not None:
            self.ctx.link.state_changed.connect(self._on_link_state)
            self.ctx.link.latency_changed.connect(self._on_latency)
            self.ctx.link.notification.connect(lambda t, b: self.ctx.notify(t, b, "link"))
        self.switch_page("dashboard")
        self._on_link_state(self.ctx.link.state if self.ctx.link else "idle")
        self._apply_skin_chrome(self._skin)

    def _apply_skin_chrome(self, skin_obj) -> None:  # noqa: ANN001
        """皮肤变化时同步窗口自身的配色（标题栏、侧栏、背景）。"""
        from app.ui.skins import hard_shadow_effect

        self.frame.setStyleSheet(
            f"QFrame#Root {{ background: {skin_obj.bg}; border: {skin_obj.border_width}px solid {skin_obj.border};"
            f" border-radius: {16 if skin_obj.key == 'glass' else 10}px; }}"
        )
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setStyleSheet(
            f"QFrame#Sidebar {{ background: {skin_obj.surface}; border: none;"
            f" border-right: {skin_obj.border_width}px solid {skin_obj.border};"
            f" border-bottom-left-radius: {16 if skin_obj.key == 'glass' else 10}px; }}"
        )
        self.status_card.setObjectName("StatusCard")
        self.status_card.setStyleSheet(
            f"QFrame#StatusCard {{ background: {skin_obj.surface_2};"
            f" border: {max(1, skin_obj.border_width - 1)}px solid {skin_obj.border};"
            f" border-radius: 12px; }}"
        )
        self.title_bar.title_label.setStyleSheet(
            f"color: {skin_obj.text_dim}; font-size: 12px; font-weight: 700;"
        )
        self.autosave_label.setStyleSheet(f"color: {skin_obj.text_faint}; font-size: 11px;")
        self.status_title.setStyleSheet(f"color: {skin_obj.text}; font-size: 12px; font-weight: 700;")
        self.status_detail.setStyleSheet(f"color: {skin_obj.text_faint}; font-size: 11px;")
        self.page_title.setStyleSheet(f"color: {skin_obj.text}; font-size: 26px; font-weight: 800;")
        if hasattr(self, "brand_title"):
            self.brand_title.setStyleSheet(f"color: {skin_obj.text}; font-size: 17px; font-weight: 800;")
        if hasattr(self, "brand_tagline"):
            self.brand_tagline.setStyleSheet(f"color: {skin_obj.text_faint}; font-size: 11px;")
        if hasattr(self, "version_label"):
            self.version_label.setStyleSheet(f"color: {skin_obj.text_faint}; font-size: 11px;")
        self.page_subtitle.setStyleSheet(f"color: {skin_obj.text_dim}; font-size: 12px;")
        for btn in self.nav_buttons.values():
            btn.setStyleSheet(f"""
                QPushButton {{
                    text-align: left; padding-left: 16px; border: none; border-radius: 10px;
                    background: transparent; color: {skin_obj.text_dim}; font-size: 13px; font-weight: 600;
                }}
                QPushButton:hover {{ background: {skin_obj.surface_3}; color: {skin_obj.text}; }}
                QPushButton:checked {{
                    background: {skin_obj.accent}; color: {skin_obj.on_accent}; font-weight: 800;
                }}
            """)
            btn.set_icon_colors(skin_obj.text_dim, skin_obj.on_accent)
        if skin_obj.hard_shadow:
            self.frame.setGraphicsEffect(hard_shadow_effect(self.frame, (0, 0), skin_obj.border))
        else:
            self.frame.setGraphicsEffect(None)

    # ------------------------------------------------------------------ #
    def switch_page(self, key: str) -> None:
        if key not in self.pages:
            return
        for name, btn in self.nav_buttons.items():
            btn.set_active(name == key)
        self.stack.setCurrentWidget(self.pages[key])
        title_key = {k: t for k, t, _ in NAV_ITEMS}.get(key, "")
        self.page_title.setText(tr(title_key))
        self.page_subtitle.setText(self._subtitle_for(key))
        page = self.pages[key]
        if hasattr(page, "refresh"):
            page.refresh()

    @staticmethod
    def _subtitle_for(key: str) -> str:
        return {
            "dashboard": tr("app_tagline"),
            "schedule": tr("sched_times_sub"),
            "appearance": tr("appear_theme_sub"),
            "widget": tr("widget_preview"),
            "link": tr("link_sub"),
            "health": tr("health_sub"),
            "system": tr("sys_saved_body"),
            "about": tr("about_desc"),
        }.get(key, "")

    def _emit_preview(self) -> None:
        self.preview_requested.emit()

    # ------------------------------------------------------------------ #
    def apply_changes(self) -> None:
        """配置变更后刷新各组件（由页面在写入配置后调用）。"""
        from app.ui import theme as theme_mod
        from app.ui.skins import skin as get_skin

        skin_obj = get_skin(self._cfg.get("appearance.skin"))
        current = getattr(self, "_skin", None)
        if current is None or skin_obj.key != current.key:
            mapping = theme_mod.apply_skin(skin_obj)
            self._skin = skin_obj
            self.setStyleSheet(build_qss(skin_obj))
            theme_mod.restyle_widgets(self, mapping)
            self._apply_skin_chrome(skin_obj)
        if self.ctx.tray is not None:
            try:
                self.ctx.tray.sync_all()
            except Exception:  # noqa: BLE001
                pass
        if self.ctx.link is not None:
            try:
                self.ctx.link.apply_config()
            except Exception:  # noqa: BLE001
                pass
        for page in self.pages.values():
            if hasattr(page, "on_config_changed"):
                try:
                    page.on_config_changed()
                except Exception:  # noqa: BLE001
                    pass
        self._flash_autosave()

    def _flash_autosave(self) -> None:
        self.autosave_label.setStyleSheet("color: #34D399; font-size: 11px;")
        faint = getattr(self, "_skin", GLASS).text_faint
        QTimer.singleShot(1200, lambda: self.autosave_label.setStyleSheet(f"color: {faint}; font-size: 11px;"))

    def _tick(self) -> None:
        page = self.stack.currentWidget()
        if page is not None and hasattr(page, "tick"):
            page.tick()

    def _on_link_state(self, state: str) -> None:
        color = status_color(state)
        self.status_dot.setStyleSheet(
            f"background: {color}; border-radius: 4px; border: 1px solid {getattr(self, '_skin', GLASS).border};"
        )
        text = {
            "idle": tr("link_status_idle"),
            "waiting": tr("link_status_waiting"),
            "connecting": tr("link_status_connecting"),
            "connected": tr("link_status_connected"),
            "error": tr("link_status_error"),
        }.get(state, state)
        self.status_title.setText(text)
        peer = self.ctx.link.peer if self.ctx.link else None
        self.status_detail.setText(peer.get("name", "") if peer else "")

    def _on_latency(self, ms: float) -> None:
        if self.ctx.link and self.ctx.link.state == "connected":
            peer = self.ctx.link.peer or {}
            self.status_detail.setText(f"{peer.get('name', '')} · {tr('link_latency', ms=int(ms))}")

    # ------------------------------------------------------------------ #
    def show_window(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self._refresh_timer.start()
        page = self.stack.currentWidget()
        if page is not None and hasattr(page, "refresh"):
            page.refresh()

    def hideEvent(self, event) -> None:  # noqa: ANN001
        super().hideEvent(event)
        self._refresh_timer.stop()
        self.closed.emit()

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        skin_obj = getattr(self, "_skin", None)
        radius = 16 if skin_obj is None or skin_obj.key == "glass" else 10
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect().adjusted(0, 0, -1, -1)), radius, radius)
        if skin_obj is not None and skin_obj.key != "glass":
            painter.setPen(QPen(QColor(skin_obj.border), skin_obj.border_width))
            painter.setBrush(QColor(skin_obj.bg))
            painter.drawPath(path)
            # 网点底纹
            painter.save()
            painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
            from app.ui.skins import draw_halftone

            draw_halftone(painter, QRectF(self.rect()), skin_obj.dot_color,
                          spacing=22, max_radius=5, angle=0.4, alpha=16)
            painter.restore()
        else:
            painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
            painter.setBrush(QColor(BG))
            painter.drawPath(path)
        painter.end()
