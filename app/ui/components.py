# -*- coding: utf-8 -*-
"""可复用 UI 组件（全部基于主题色，零外部依赖）。"""
from __future__ import annotations

from typing import List, Optional, Sequence

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPen,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.ui.icons import icon, icon_pixmap
from app.ui.safe import safe_paint
from app.ui.theme import (
    ACCENT,
    ACCENT_2,
    ACCENT_GRADIENT,
    BORDER,
    BORDER_STRONG,
    DANGER,
    RADIUS_MD,
    RADIUS_SM,
    SUCCESS,
    SURFACE_2,
    SURFACE_3,
    TEXT,
    TEXT_DIM,
    TEXT_FAINT,
    WARNING,
    qcolor,
)


# --------------------------------------------------------------------------- #
# 基础
# --------------------------------------------------------------------------- #
def label(text: str = "", cls: str = "", parent: Optional[QWidget] = None) -> QLabel:
    widget = QLabel(text, parent)
    if cls:
        widget.setProperty("cls", cls)
    return widget


def remember_icon(widget: QWidget, name: str, color: str, size: int) -> None:
    """记录图标元数据，皮肤切换时可按新色板重新着色。"""
    widget.setProperty("icon_name", name)
    widget.setProperty("icon_color", color)
    widget.setProperty("icon_size", int(size))


def icon_label(name: str, text: str = "", color: str = TEXT_DIM, size: int = 16,
               parent: Optional[QWidget] = None) -> QWidget:
    """图标 + 文字的横向组合。"""
    container = QWidget(parent)
    layout = QHBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    icon_widget = QLabel(container)
    icon_widget.setPixmap(icon_pixmap(name, color, size))
    remember_icon(icon_widget, name, color, size)
    layout.addWidget(icon_widget)
    text_widget = QLabel(text, container)
    text_widget.setStyleSheet(f"color: {color};")
    layout.addWidget(text_widget)
    layout.addStretch(1)
    container.text_label = text_widget  # type: ignore[attr-defined]
    return container


def button(text: str, cls: str = "", icon_name: str = "", parent: Optional[QWidget] = None) -> QPushButton:
    widget = QPushButton(text, parent)
    if cls:
        widget.setProperty("cls", cls)
    if icon_name:
        color = "#FFFFFF" if cls in ("primary",) else TEXT
        widget.setIcon(icon(icon_name, color, 16))
        remember_icon(widget, icon_name, color, 16)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def icon_button(icon_name: str, tooltip: str = "", color: str = TEXT_DIM,
                size: int = 18, parent: Optional[QWidget] = None) -> QPushButton:
    widget = QPushButton(parent)
    widget.setProperty("cls", "icon")
    widget.setIcon(icon(icon_name, color, size))
    remember_icon(widget, icon_name, color, size)
    widget.setFixedSize(32, 32)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        widget.setToolTip(tooltip)
    return widget


def divider(parent: Optional[QWidget] = None) -> QFrame:
    line = QFrame(parent)
    line.setFrameShape(QFrame.Shape.HLine)
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {BORDER}; border: none;")
    return line


def badge(text: str, color: str = ACCENT, parent: Optional[QWidget] = None) -> QLabel:
    widget = QLabel(text, parent)
    widget.setStyleSheet(
        f"color: {color}; background: {qcolor(color, 0.14).name(QColor.NameFormat.HexArgb)};"
        f"border: 1px solid {qcolor(color, 0.35).name(QColor.NameFormat.HexArgb)};"
        f"border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
    )
    return widget


class Card(QFrame):
    """带图标标题/副标题的卡片容器，内容追加到 ``body`` 布局。"""

    def __init__(self, title: str = "", subtitle: str = "", icon_name: str = "",
                 parent: Optional[QWidget] = None, cls: str = "card") -> None:
        super().__init__(parent)
        self.setProperty("cls", cls)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(20, 18, 20, 18)
        self._layout.setSpacing(14)

        if title or subtitle:
            header = QHBoxLayout()
            header.setSpacing(10)
            if icon_name:
                icon_widget = QLabel(self)
                icon_widget.setPixmap(icon_pixmap(icon_name, ACCENT, 18))
                remember_icon(icon_widget, icon_name, ACCENT, 18)
                icon_widget.setFixedSize(22, 22)
                icon_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
                header.addWidget(icon_widget)
            text_box = QVBoxLayout()
            text_box.setSpacing(2)
            self.title_label = QLabel(title, self)
            self.title_label.setProperty("cls", "h2")
            text_box.addWidget(self.title_label)
            if subtitle:
                self.subtitle_label = QLabel(subtitle, self)
                self.subtitle_label.setProperty("cls", "sub")
                self.subtitle_label.setWordWrap(True)
                text_box.addWidget(self.subtitle_label)
            header.addLayout(text_box, 1)
            self.header_extra = QHBoxLayout()
            self.header_extra.setSpacing(8)
            header.addLayout(self.header_extra)
            self._layout.addLayout(header)

        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        self._layout.addLayout(self.body)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.body.addWidget(widget, stretch)
        return widget

    def add_layout(self, layout) -> None:  # noqa: ANN001
        self.body.addLayout(layout)


class Row(QWidget):
    """左标题右控件的一行（可选前置图标）。"""

    def __init__(self, title: str, description: str = "", parent: Optional[QWidget] = None,
                 icon_name: str = "", icon_color: str = ACCENT) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        if icon_name:
            icon_widget = QLabel(self)
            icon_widget.setPixmap(icon_pixmap(icon_name, icon_color, 16))
            remember_icon(icon_widget, icon_name, icon_color, 16)
            icon_widget.setFixedSize(20, 20)
            icon_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(icon_widget)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        self.title_label = QLabel(title, self)
        self.title_label.setStyleSheet(f"color: {TEXT}; font-size: 13px;")
        text_box.addWidget(self.title_label)
        if description:
            self.desc_label = QLabel(description, self)
            self.desc_label.setProperty("cls", "sub")
            self.desc_label.setWordWrap(True)
            text_box.addWidget(self.desc_label)
        layout.addLayout(text_box, 1)
        self.right = QHBoxLayout()
        self.right.setSpacing(8)
        layout.addLayout(self.right)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.right.addWidget(widget, stretch)
        return widget


# --------------------------------------------------------------------------- #
# 开关
# --------------------------------------------------------------------------- #
class Switch(QAbstractButton):
    """动画开关（iOS 风格）。"""

    def __init__(self, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._offset = 1.0 if checked else 0.0
        self._animation = QPropertyAnimation(self, b"offset", self)
        self._animation.setDuration(160)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._offset)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, value: float) -> None:
        self._offset = float(value)
        self.update()

    offset = pyqtProperty(float, _get_offset, _set_offset)

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        track = QRectF(0, 0, w, h)
        off = QColor("#2A3552")
        on = QColor(ACCENT)
        track_color = QColor(
            int(off.red() + (on.red() - off.red()) * self._offset),
            int(off.green() + (on.green() - off.green()) * self._offset),
            int(off.blue() + (on.blue() - off.blue()) * self._offset),
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(track_color))
        painter.drawRoundedRect(track, h / 2.0, h / 2.0)

        knob_radius = h - 8.0
        x = 4.0 + (w - knob_radius - 8.0) * self._offset
        knob = QRectF(x, 4.0, knob_radius, knob_radius)
        shadow = QColor(0, 0, 0, 70)
        painter.setBrush(QBrush(shadow))
        painter.drawEllipse(knob.translated(0, 1.2))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawEllipse(knob)
        painter.end()

    def sizeHint(self):  # noqa: ANN201
        from PyQt6.QtCore import QSize

        return QSize(46, 26)


# --------------------------------------------------------------------------- #
# 滑块
# --------------------------------------------------------------------------- #
class Slider(QSlider):
    """统一样式的滑块。"""

    def __init__(self, minimum: int = 0, maximum: int = 100, value: int = 0,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setRange(minimum, maximum)
        self.setValue(value)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"""
            QSlider::groove:horizontal {{
                height: 6px; border-radius: 3px; background: {SURFACE_3};
            }}
            QSlider::sub-page:horizontal {{
                border-radius: 3px;
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                            stop:0 {ACCENT_GRADIENT[0]}, stop:1 {ACCENT_GRADIENT[1]});
            }}
            QSlider::add-page:horizontal {{ background: {SURFACE_3}; border-radius: 3px; }}
            QSlider::handle:horizontal {{
                background: #FFFFFF; border: none; width: 16px; height: 16px;
                margin: -6px 0; border-radius: 8px;
            }}
            QSlider::handle:horizontal:hover {{ background: #E2E8F0; }}
        """)


# --------------------------------------------------------------------------- #
# 分段控件 / 标签片
# --------------------------------------------------------------------------- #
class SegmentedControl(QWidget):
    """分段选择器。"""

    currentChanged = pyqtSignal(int)

    def __init__(self, options: Sequence[str], current: int = 0,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        self.setStyleSheet(
            f"background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: {RADIUS_MD}px;"
        )
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: List[QPushButton] = []
        for index, text in enumerate(options):
            btn = QPushButton(text, self)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent; border: none; border-radius: {RADIUS_SM}px;
                    padding: 6px 14px; color: {TEXT_DIM}; font-weight: 500;
                }}
                QPushButton:hover {{ color: {TEXT}; }}
                QPushButton:checked {{
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 {ACCENT_GRADIENT[0]}, stop:1 {ACCENT_GRADIENT[1]});
                    color: #FFFFFF; font-weight: 600;
                }}
            """)
            self._group.addButton(btn, index)
            layout.addWidget(btn)
            self._buttons.append(btn)
        self.set_current(current)
        self._group.idClicked.connect(self.currentChanged.emit)

    def set_current(self, index: int) -> None:
        if 0 <= index < len(self._buttons):
            self._buttons[index].setChecked(True)

    def current(self) -> int:
        return self._group.checkedId()

    def set_text(self, index: int, text: str) -> None:
        if 0 <= index < len(self._buttons):
            self._buttons[index].setText(text)


class Chip(QPushButton):
    """可多选/单选的胶囊标签。"""

    def __init__(self, text: str, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"""
            QPushButton {{
                background: {SURFACE_2}; border: 1px solid {BORDER};
                border-radius: 14px; padding: 5px 14px; color: {TEXT_DIM};
            }}
            QPushButton:hover {{ border-color: {BORDER_STRONG}; color: {TEXT}; }}
            QPushButton:checked {{
                background: rgba(91,140,255,0.18); border-color: {ACCENT}; color: #FFFFFF; font-weight: 600;
            }}
        """)


# --------------------------------------------------------------------------- #
# 进度环
# --------------------------------------------------------------------------- #
class ProgressRing(QWidget):
    """环形进度（0~1），中心可显示文字。"""

    def __init__(self, value: float = 0.0, size: int = 72, thickness: int = 7,
                 color: str = ACCENT, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._value = max(0.0, min(1.0, value))
        self._thickness = thickness
        self._color = color
        self._text = ""
        self.setFixedSize(size, size)

    def setValue(self, value: float) -> None:  # noqa: N802
        self._value = max(0.0, min(1.0, float(value)))
        self.update()

    def setText(self, text: str) -> None:  # noqa: N802
        self._text = text
        self.update()

    def set_colors(self, start: str, end: str) -> None:
        """自定义进度环渐变色（漫画皮肤用）。"""
        self._start = start
        self._end = end
        self.update()

    def set_text_color(self, color: str) -> None:
        self._text_color = color
        self.update()

    def set_track_color(self, color: str) -> None:
        self._track_color = color
        self.update()

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self._thickness / 2.0, self._thickness / 2.0,
                      self.width() - self._thickness, self.height() - self._thickness)
        base = QPen(QColor(getattr(self, "_track_color", "rgba(255, 255, 255, 26)")))
        base.setWidth(self._thickness)
        base.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(base)
        painter.drawEllipse(rect)

        if self._value > 0.001:
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, QColor(getattr(self, "_start", ACCENT_GRADIENT[0])))
            gradient.setColorAt(1.0, QColor(getattr(self, "_end", ACCENT_GRADIENT[1])))
            pen = QPen(QBrush(gradient), self._thickness)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(rect, 90 * 16, int(-360 * 16 * self._value))

        if self._text:
            font = QFont("Microsoft YaHei UI", max(8, int(self.width() * 0.2)), QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(QColor(getattr(self, "_text_color", TEXT)))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._text)
        painter.end()


# --------------------------------------------------------------------------- #
# 滚动页面
# --------------------------------------------------------------------------- #
class ScrollPage(QScrollArea):
    """带内边距的滚动页面容器。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._container = QWidget(self)
        self._container.setProperty("cls", "page")
        self.content = QVBoxLayout(self._container)
        self.content.setContentsMargins(28, 22, 28, 28)
        self.content.setSpacing(16)
        self.setWidget(self._container)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.content.addWidget(widget, stretch)
        return widget

    def add_stretch(self) -> None:
        self.content.addStretch(1)


# --------------------------------------------------------------------------- #
# Toast
# --------------------------------------------------------------------------- #
class Toast(QFrame):
    """轻量通知条（自动淡出）。"""

    closed = pyqtSignal()

    def __init__(self, title: str, body: str = "", icon_name: str = "info",
                 color: str = ACCENT, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        icon_widget = QLabel(self)
        icon_widget.setPixmap(icon_pixmap(icon_name, color, 20))
        remember_icon(icon_widget, icon_name, color, 20)
        icon_widget.setFixedSize(24, 24)
        icon_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_widget)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        title_label = QLabel(title, self)
        title_label.setStyleSheet(f"color: {TEXT}; font-size: 13px; font-weight: 600;")
        text_box.addWidget(title_label)
        if body:
            body_label = QLabel(body, self)
            body_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px;")
            body_label.setWordWrap(True)
            body_label.setMaximumWidth(320)
            text_box.addWidget(body_label)
        layout.addLayout(text_box, 1)

        self.setStyleSheet(
            f"QFrame {{ background: rgba(17, 26, 46, 0.96); border: 1px solid {BORDER_STRONG};"
            f"border-radius: {RADIUS_MD}px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setColor(QColor(0, 0, 0, 150))
        shadow.setOffset(0, 8)
        self.setGraphicsEffect(shadow)

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(220)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)

    def show_for(self, msec: int = 2600) -> None:
        self.setWindowOpacity(0.0)
        self.show()
        self._fade.stop()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()
        self._timer.start(msec)

    def _fade_out(self) -> None:
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(0.0)
        try:
            self._fade.finished.disconnect()
        except TypeError:
            pass
        self._fade.finished.connect(self._close)
        self._fade.start()

    def _close(self) -> None:
        self.hide()
        self.closed.emit()
        self.deleteLater()


class ToastManager:
    """在屏幕右下角堆叠 Toast。"""

    def __init__(self) -> None:
        self._toasts: List[Toast] = []

    def show(self, title: str, body: str = "", icon_name: str = "info",
             color: str = ACCENT, msec: int = 2600) -> Toast:
        from PyQt6.QtGui import QGuiApplication

        toast = Toast(title, body, icon_name, color)
        toast.closed.connect(lambda t=toast: self._remove(t))
        self._toasts.append(toast)
        screen = QGuiApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            toast.adjustSize()
            x = area.right() - toast.width() - 24
            y = area.bottom() - toast.height() - 24 - sum(t.height() + 10 for t in self._toasts[:-1])
            toast.move(x, y)
        toast.show_for(msec)
        return toast

    def _remove(self, toast: Toast) -> None:
        if toast in self._toasts:
            self._toasts.remove(toast)


# --------------------------------------------------------------------------- #
# 标题栏（无边框窗口）
# --------------------------------------------------------------------------- #
class TitleBar(QWidget):
    """无边框窗口的拖拽标题栏。"""

    minimizeRequested = pyqtSignal()
    closeRequested = pyqtSignal()

    def __init__(self, title: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(44)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 10, 0)
        layout.setSpacing(10)
        self.icon_label = QLabel(self)
        layout.addWidget(self.icon_label)
        self.title_label = QLabel(title, self)
        self.title_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 12px; font-weight: 600;")
        layout.addWidget(self.title_label)
        layout.addStretch(1)
        self.btn_min = icon_button("chevron-right", "最小化", TEXT_DIM, 16, self)
        self.btn_min.setIcon(icon("minus", TEXT_DIM, 16))
        remember_icon(self.btn_min, "minus", TEXT_DIM, 16)
        self.btn_close = icon_button("x", "关闭", TEXT_DIM, 16, self)
        self.btn_min.clicked.connect(self.minimizeRequested.emit)
        self.btn_close.clicked.connect(self.closeRequested.emit)
        layout.addWidget(self.btn_min)
        layout.addWidget(self.btn_close)
        self._drag_offset: Optional[QPoint] = None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            self._drag_offset = event.globalPosition().toPoint() - window.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)


# --------------------------------------------------------------------------- #
# 空状态
# --------------------------------------------------------------------------- #
class EmptyState(QWidget):
    def __init__(self, icon_name: str, title: str, description: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 26, 0, 26)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_widget = QLabel(self)
        icon_widget.setPixmap(icon_pixmap(icon_name, TEXT_FAINT, 30))
        remember_icon(icon_widget, icon_name, TEXT_FAINT, 30)
        icon_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_widget)
        title_label = QLabel(title, self)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet(f"color: {TEXT_DIM}; font-size: 13px; font-weight: 600;")
        layout.addWidget(title_label)
        if description:
            desc = QLabel(description, self)
            desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
            desc.setWordWrap(True)
            desc.setStyleSheet(f"color: {TEXT_FAINT}; font-size: 12px;")
            layout.addWidget(desc)


def status_color(state: str) -> str:
    return {
        "connected": SUCCESS,
        "waiting": WARNING,
        "connecting": ACCENT_2,
        "error": DANGER,
        "idle": TEXT_FAINT,
    }.get(state, TEXT_FAINT)
