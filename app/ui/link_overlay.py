# -*- coding: utf-8 -*-
"""跨屏协作的浮层：边缘传送门（拖拽文件到屏幕边缘）与模式切换提示。"""
from __future__ import annotations

import ctypes
import math
import os
import sys
from typing import List, Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from app.i18n import tr
from app.ui.icons import icon_pixmap
from app.ui.safe import safe_paint
from app.ui.theme import ACCENT, ACCENT_2, TEXT, TEXT_DIM

PORTAL_THICKNESS = 84
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080


def _make_no_activate(widget: QWidget) -> None:
    """让窗口不抢焦点（否则会打断正在进行的拖拽）。"""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.GetWindowLongW.argtypes = (ctypes.c_void_p, ctypes.c_int)
        user32.SetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_long)
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    except Exception:  # noqa: BLE001
        pass


class EdgePortal(QWidget):
    """屏幕边缘的「传送门」。

    拖拽文件顶到屏幕边缘时出现，并注册 OLE 拖放目标；
    用户松手后即可拿到文件列表并跨设备发送。
    """

    files_dropped = pyqtSignal(list)
    text_dropped = pyqtSignal(str)
    drag_entered = pyqtSignal()
    drag_left = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("WorkOut Portal")

        self._side = "right"
        self._armed = False
        self._peer_name = ""
        self._drop_target = None
        self._pulse = 0.0
        self._hover_drag = False

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(33)
        self._pulse_timer.timeout.connect(self._tick)

        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.setInterval(700)
        self._timeout.timeout.connect(self._on_timeout)

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(160)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)

    # ------------------------------------------------------------------ #
    @property
    def armed(self) -> bool:
        return self._armed

    def arm(self, side: str, peer_name: str = "", pos: Optional[tuple] = None) -> None:
        """在 ``side`` 侧显示传送门并注册拖放目标。"""
        if self._armed:
            return
        self._side = side if side in ("left", "right", "up", "down") else "right"
        self._peer_name = peer_name
        self._hover_drag = False

        screen = None
        if pos is not None:
            from PyQt6.QtCore import QPoint

            screen = QApplication.screenAt(QPoint(int(pos[0]), int(pos[1])))
        screen = screen or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        if self._side == "right":
            rect = (area.right() - PORTAL_THICKNESS + 1, area.top(), PORTAL_THICKNESS, area.height())
        elif self._side == "left":
            rect = (area.left(), area.top(), PORTAL_THICKNESS, area.height())
        elif self._side == "up":
            rect = (area.left(), area.top(), area.width(), PORTAL_THICKNESS)
        else:
            rect = (area.left(), area.bottom() - PORTAL_THICKNESS + 1, area.width(), PORTAL_THICKNESS)
        self.setGeometry(*rect)

        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        _make_no_activate(self)

        self._register_drop_target()
        self._armed = True
        self._pulse_timer.start()
        self._timeout.start()
        self._fade.stop()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()

    def disarm(self) -> None:
        if not self._armed:
            return
        self._armed = False
        self._pulse_timer.stop()
        self._timeout.stop()
        self._revoke_drop_target()
        self.hide()

    def _register_drop_target(self) -> None:
        if sys.platform != "win32":
            return
        try:
            from app.link.drop_target import DropTarget

            target = DropTarget(
                on_drop=self._on_drop,
                on_enter=self._on_drag_enter,
                on_over=self._on_drag_enter,
                on_leave=self._on_drag_leave,
            )
            if target.register(int(self.winId())):
                self._drop_target = target
        except Exception as exc:  # noqa: BLE001
            print(f"[portal] 注册拖放目标失败: {exc}")

    def _revoke_drop_target(self) -> None:
        if self._drop_target is None or sys.platform != "win32":
            self._drop_target = None
            return
        try:
            from app.link.drop_target import DropTarget

            DropTarget.revoke(int(self.winId()))
        except Exception:  # noqa: BLE001
            pass
        self._drop_target = None

    # ------------------------------------------------------------------ #
    def _on_drag_enter(self) -> None:
        self._hover_drag = True
        self._timeout.stop()
        self.drag_entered.emit()
        self.update()

    def _on_drag_leave(self) -> None:
        self._hover_drag = False
        self.drag_left.emit()
        self.disarm()

    def _on_drop(self, files: List[str], text: Optional[str]) -> None:
        self._hover_drag = False
        self.disarm()
        if files:
            self.files_dropped.emit(list(files))
        elif text:
            self.text_dropped.emit(text)

    def _on_timeout(self) -> None:
        """一段时间内没有 OLE 拖拽进入 → 说明用户不是在拖文件，隐藏传送门。"""
        if not self._hover_drag:
            self.disarm()

    def _tick(self) -> None:
        self._pulse += 0.06
        self.update()

    # ------------------------------------------------------------------ #
    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        horizontal = self._side in ("up", "down")

        # 渐变光带
        if self._side == "right":
            gradient = QLinearGradient(w, 0, 0, 0)
        elif self._side == "left":
            gradient = QLinearGradient(0, 0, w, 0)
        elif self._side == "up":
            gradient = QLinearGradient(0, 0, 0, h)
        else:
            gradient = QLinearGradient(0, h, 0, 0)
        strength = 0.55 + 0.25 * (0.5 + 0.5 * math.sin(self._pulse))
        if self._hover_drag:
            strength = 0.95
        gradient.setColorAt(0.0, QColor(34, 211, 238, int(210 * strength)))
        gradient.setColorAt(0.45, QColor(91, 140, 255, int(140 * strength)))
        gradient.setColorAt(1.0, QColor(91, 140, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRect(0, 0, w, h)

        # 图标 + 文案
        painter.save()
        if horizontal:
            painter.translate(w / 2.0, h / 2.0)
        else:
            painter.translate(w / 2.0, h / 2.0)
            painter.rotate(-90)
        pixmap = icon_pixmap("send", "#FFFFFF", 26)
        painter.drawPixmap(QRectF(-13, -40, 26, 26), pixmap, QRectF(0, 0, pixmap.width(), pixmap.height()))
        font = QFont("Microsoft YaHei UI", 11, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))
        title = tr("link_title")
        painter.drawText(QRectF(-200, -8, 400, 22), Qt.AlignmentFlag.AlignCenter, title)
        font_small = QFont("Microsoft YaHei UI", 8)
        painter.setFont(font_small)
        painter.setPen(QColor(255, 255, 255, 210))
        subtitle = self._peer_name or tr("link_drag_tip")
        painter.drawText(QRectF(-260, 14, 520, 18), Qt.AlignmentFlag.AlignCenter, subtitle)
        painter.restore()

        # 边框高亮
        if self._hover_drag:
            painter.setPen(QPen(QColor(255, 255, 255, 200), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(1, 1, w - 2, h - 2)
        painter.end()


class LinkOverlayController:
    """把 LinkManager 的信号接到浮层与通知上。"""

    def __init__(self, link, config=None, toasts=None) -> None:  # noqa: ANN001
        self._link = link
        self._cfg = config
        self._toasts = toasts
        self.portal = EdgePortal()
        self.hud = ModeHud()
        self._peer_name = ""

        link.edge_drag.connect(self._on_edge_drag)
        link.edge_drag_end.connect(self._on_edge_drag_end)
        link.peer_changed.connect(self._on_peer_changed)
        link.mode_changed.connect(self._on_mode_changed)
        link.notification.connect(self._notify)
        self.portal.files_dropped.connect(self._on_files_dropped)
        self.portal.text_dropped.connect(self._on_text_dropped)
        self.portal.drag_entered.connect(self._on_drag_entered)

    # ---- 事件 ------------------------------------------------------------ #
    def _on_peer_changed(self, peer) -> None:  # noqa: ANN001
        self._peer_name = (peer or {}).get("name", "") if isinstance(peer, dict) else ""

    def _on_edge_drag(self, side: str, x: int, y: int) -> None:
        self.portal.arm(side, self._peer_name, (x, y))

    def _on_edge_drag_end(self) -> None:
        # 延迟一点再收起，给 OLE 留出投递 Drop 的时间窗口
        QTimer.singleShot(380, self.portal.disarm)

    def _on_drag_entered(self) -> None:
        self.hud.flash(tr("link_drag_tip"), self._peer_name, ACCENT_2)

    def _on_files_dropped(self, files: List[str]) -> None:
        ids = self._link.send_files(files)
        if ids:
            extra = f"  +{len(files) - 1}" if len(files) > 1 else ""
            self._notify(tr("link_title"), tr("link_file_sent", name=os.path.basename(files[0])) + extra)
        else:
            self._notify(tr("link_title"), tr("link_status_idle"))

    def _on_text_dropped(self, text: str) -> None:
        if self._link.send_text(text):
            self._notify(tr("link_title"), tr("link_share_clipboard"))

    def _on_mode_changed(self, mode: str, reason: str) -> None:
        if mode == "forward":
            self.hud.flash(tr("link_switched", device=self._peer_name or "…"), tr("link_return_hint"), ACCENT)
        elif mode == "inject":
            self.hud.flash(tr("link_title"), tr("link_return_hint"), ACCENT_2)

    def _notify(self, title: str, body: str = "") -> None:
        if self._toasts is not None:
            self._toasts.show(title, body, "link")
        else:
            self.hud.flash(title, body, ACCENT)


class ModeHud(QWidget):
    """模式切换提示条（显示 1.6 秒后淡出）。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedHeight(44)
        self._text = ""
        self._sub = ""
        self._color = ACCENT

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(200)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)

    def flash(self, text: str, sub: str = "", color: str = ACCENT) -> None:
        self._text = text
        self._sub = sub
        self._color = color
        self.adjustSize()
        screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.center().x() - self.width() // 2, area.top() + 72)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._fade.stop()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()
        self._hide_timer.start(1800)
        self.update()

    def sizeHint(self):  # noqa: ANN201
        from PyQt6.QtCore import QSize

        return QSize(360, 44)

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
        painter.setBrush(QColor(13, 20, 38, 225))
        painter.drawRoundedRect(rect, 22, 22)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._color))
        painter.drawEllipse(QRectF(18, self.height() / 2 - 5, 10, 10))

        font = QFont("Microsoft YaHei UI", 10, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        painter.drawText(QRectF(38, 0, self.width() - 60, self.height() / 2 + 4),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._text)
        if self._sub:
            font_small = QFont("Microsoft YaHei UI", 8)
            painter.setFont(font_small)
            painter.setPen(QColor(TEXT_DIM))
            painter.drawText(QRectF(38, self.height() / 2 - 2, self.width() - 60, self.height() / 2),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._sub)
        painter.end()
