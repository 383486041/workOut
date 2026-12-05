# -*- coding: utf-8 -*-
"""动效：极光流体背景、星尘粒子、下班彩带。

所有动效都只在 **可见时** 运行定时器，隐藏后立即停止，保证后台 0 占用。
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import QWidget

from app.ui.safe import safe_paint
from app.ui.theme import PopupTheme

FPS = 30


@dataclass
class Blob:
    """极光流体中的一团光。"""

    color: str
    radius: float
    cx: float
    cy: float
    ax: float
    ay: float
    speed: float
    phase: float
    alpha: int = 110

    def position(self, t: float, w: float, h: float) -> Tuple[float, float]:
        x = (self.cx + math.sin(t * self.speed + self.phase) * self.ax) * w
        y = (self.cy + math.cos(t * self.speed * 0.8 + self.phase * 1.7) * self.ay) * h
        return x, y


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    size: float
    alpha: float
    twinkle: float
    phase: float


@dataclass
class ConfettiPiece:
    x: float
    y: float
    vx: float
    vy: float
    size: float
    color: str
    angle: float
    spin: float
    life: float
    shape: int = 0


class AnimatedBackground(QWidget):
    """全屏背景：渐变 + 极光流体 / 星尘粒子 / 极简。"""

    def __init__(self, theme: PopupTheme, mode: str = "aurora", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._theme = theme
        self._mode = mode
        self._time = 0.0
        self._blobs: List[Blob] = []
        self._particles: List[Particle] = []
        self._timer = QTimer(self)
        self._timer.setInterval(int(1000 / FPS))
        self._timer.timeout.connect(self._tick)
        self._rebuild()

    # ---- 配置 ------------------------------------------------------------ #
    def set_theme(self, theme: PopupTheme) -> None:
        self._theme = theme
        self._rebuild()
        self.update()

    def set_mode(self, mode: str) -> None:
        self._mode = mode if mode in (
            "aurora", "particles", "stars", "ink", "minimal",
            "speedlines", "screentone", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli",
        ) else "aurora"
        self._rebuild()
        self.update()

    def set_skin(self, skin_key: str, accent: str = "#FFD60A", dot_color: str = "#111111") -> None:
        """切换皮肤背景（漫画风皮肤使用 speedlines / screentone / pop）。"""
        self._skin_key = skin_key
        self._skin_accent = accent
        self._skin_dot = dot_color
        if skin_key in ("comic", "manga", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli"):
            self._mode = {"comic": "speedlines", "manga": "screentone", "pop": "pop", "pixel": "pixel", "reimu": "reimu", "marisa": "marisa", "reimari": "reimari", "remilia": "remilia", "sakuya": "sakuya", "lofi": "lofi", "ghibli": "ghibli"}[skin_key]
        elif self._mode in ("speedlines", "screentone", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli"):
            self._mode = "aurora"
        self.update()

    def set_image(self, pixmap) -> None:  # noqa: ANN001
        self._image = pixmap
        self.update()

    def set_overlay(self, value: float) -> None:
        self._overlay = max(0.0, min(1.0, float(value)))
        self.update()

    def set_solid_color(self, color: str) -> None:
        self._solid = color
        self.update()

    def set_comic_outline(self, enabled: bool) -> None:
        """彩带是否带漫画描边。"""
        self._outline = bool(enabled)
        self.update()

    def _rebuild(self) -> None:
        rng = random.Random(20261205)
        stops = self._theme.stops
        self._blobs = [
            Blob(self._theme.glow, 0.55, 0.22, 0.28, 0.16, 0.14, 0.35, 0.0, 120),
            Blob(stops[2], 0.62, 0.78, 0.30, 0.14, 0.18, 0.27, 1.9, 105),
            Blob(self._theme.accent, 0.48, 0.55, 0.76, 0.20, 0.12, 0.22, 3.3, 95),
            Blob(stops[1], 0.70, 0.15, 0.80, 0.12, 0.16, 0.30, 4.4, 110),
        ]
        self._particles = [
            Particle(
                x=rng.random(),
                y=rng.random(),
                vx=rng.uniform(-0.012, 0.012),
                vy=rng.uniform(-0.020, -0.004),
                size=rng.uniform(1.0, 2.6),
                alpha=rng.uniform(0.25, 0.85),
                twinkle=rng.uniform(0.6, 2.2),
                phase=rng.uniform(0, math.pi * 2),
            )
            for _ in range(70)
        ]
        # 星河模式：更多更小的星点 + 星云
        self._stars = [
            Particle(
                x=rng.random(),
                y=rng.random(),
                vx=rng.uniform(-0.004, 0.004),
                vy=rng.uniform(-0.004, 0.004),
                size=rng.uniform(0.6, 2.4),
                alpha=rng.uniform(0.3, 1.0),
                twinkle=rng.uniform(0.8, 3.0),
                phase=rng.uniform(0, math.pi * 2),
            )
            for _ in range(180)
        ]
        self._shooting = {"t": -1.0, "x": 0.2, "y": 0.1, "angle": 0.5, "len": 0.22}
        # 水墨模式：墨团 + 笔触
        self._ink_blobs = [
            Blob("#FFFFFF", 0.42, 0.20, 0.30, 0.14, 0.12, 0.10, 0.4, 26),
            Blob("#D6D3D1", 0.50, 0.78, 0.42, 0.12, 0.16, 0.08, 1.7, 22),
            Blob("#A8A29E", 0.38, 0.52, 0.78, 0.18, 0.10, 0.07, 3.1, 20),
            Blob("#E7E5E4", 0.34, 0.12, 0.74, 0.10, 0.14, 0.09, 4.4, 18),
        ]
        self._ink_strokes = [
            (0.10, 0.32, 0.45, 0.18, 0.80, 0.42, 26.0, 0.0),
            (0.18, 0.66, 0.55, 0.52, 0.92, 0.70, 20.0, 1.3),
            (0.05, 0.86, 0.40, 0.74, 0.72, 0.92, 16.0, 2.6),
        ]

    # ---- 生命周期 -------------------------------------------------------- #
    def start(self) -> None:
        if self._mode != "minimal" and not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def showEvent(self, event) -> None:  # noqa: ANN001
        super().showEvent(event)
        self.start()

    def hideEvent(self, event) -> None:  # noqa: ANN001
        super().hideEvent(event)
        self.stop()

    def _tick(self) -> None:
        self._time += 1.0 / FPS
        self.update()

    # ---- 绘制 ------------------------------------------------------------ #
    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            painter.end()
            return

        source = getattr(self, "_image", None)
        solid = getattr(self, "_solid", None)
        if source is not None and not source.isNull():
            scaled = source.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
            sx = (scaled.width() - w) // 2
            sy = (scaled.height() - h) // 2
            painter.drawPixmap(0, 0, scaled, sx, sy, w, h)
            overlay = getattr(self, "_overlay", 0.55)
            painter.fillRect(0, 0, w, h, QColor(6, 10, 22, int(overlay * 255)))
        elif solid:
            color = QColor(solid)
            overlay = getattr(self, "_overlay", 0.55)
            painter.fillRect(0, 0, w, h, QColor(6, 10, 22, int(overlay * 255)))
            painter.fillRect(0, 0, w, h, QColor(color.red(), color.green(), color.blue(), 90))
        else:
            gradient = QLinearGradient(0, 0, w, h)
            gradient.setColorAt(0.0, QColor(self._theme.stops[0]))
            gradient.setColorAt(0.55, QColor(self._theme.stops[1]))
            gradient.setColorAt(1.0, QColor(self._theme.stops[2]))
            painter.fillRect(0, 0, w, h, QBrush(gradient))

        if self._mode == "aurora":
            self._paint_aurora(painter, w, h)
        elif self._mode == "particles":
            self._paint_particles(painter, w, h)
        elif self._mode == "stars":
            self._paint_stars(painter, w, h)
        elif self._mode == "ink":
            self._paint_ink(painter, w, h)
        elif self._mode in ("speedlines", "screentone", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli"):
            from app.ui.skins import paint_comic_background

            paint_comic_background(
                painter, w, h, self._mode,
                getattr(self, "_skin_accent", "#FFD60A"),
                getattr(self, "_skin_dot", "#111111"),
                self._time,
            )

        if self._mode not in ("speedlines", "screentone", "pop", "pixel", "reimu", "marisa", "reimari", "remilia", "sakuya", "lofi", "ghibli"):
            self._paint_vignette(painter, w, h)
        painter.end()

    def _paint_aurora(self, painter: QPainter, w: int, h: int) -> None:
        t = self._time
        painter.setPen(Qt.PenStyle.NoPen)
        for blob in self._blobs:
            x, y = blob.position(t, w, h)
            radius = blob.radius * max(w, h)
            gradient = QRadialGradient(QPointF(x, y), radius)
            base = QColor(blob.color)
            gradient.setColorAt(0.0, QColor(base.red(), base.green(), base.blue(), blob.alpha))
            gradient.setColorAt(0.55, QColor(base.red(), base.green(), base.blue(), int(blob.alpha * 0.35)))
            gradient.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 0))
            painter.setBrush(QBrush(gradient))
            painter.drawEllipse(QPointF(x, y), radius, radius)

    def _paint_particles(self, painter: QPainter, w: int, h: int) -> None:
        t = self._time
        painter.setPen(Qt.PenStyle.NoPen)
        base = QColor(self._theme.accent)
        for particle in self._particles:
            px = ((particle.x + particle.vx * t) % 1.0) * w
            py = ((particle.y + particle.vy * t) % 1.0) * h
            alpha = particle.alpha * (0.55 + 0.45 * math.sin(t * particle.twinkle + particle.phase))
            painter.setBrush(QBrush(QColor(base.red(), base.green(), base.blue(), int(max(0.0, alpha) * 255))))
            painter.drawEllipse(QPointF(px, py), particle.size, particle.size)

    def _paint_vignette(self, painter: QPainter, w: int, h: int) -> None:
        gradient = QRadialGradient(QPointF(w / 2.0, h / 2.0), max(w, h) * 0.75)
        gradient.setColorAt(0.0, QColor(0, 0, 0, 0))
        gradient.setColorAt(1.0, QColor(0, 0, 0, 130))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawRect(0, 0, w, h)

    # ---- 星河 ----------------------------------------------------------- #
    def _paint_stars(self, painter: QPainter, w: int, h: int) -> None:
        t = self._time
        painter.setPen(Qt.PenStyle.NoPen)
        # 星云
        for blob in self._blobs[:3]:
            x, y = blob.position(t * 0.4, w, h)
            radius = blob.radius * max(w, h) * 1.1
            gradient = QRadialGradient(QPointF(x, y), radius)
            base = QColor(blob.color)
            gradient.setColorAt(0.0, QColor(base.red(), base.green(), base.blue(), int(blob.alpha * 0.7)))
            gradient.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 0))
            painter.setBrush(QBrush(gradient))
            painter.drawEllipse(QPointF(x, y), radius, radius)
        # 星点
        for star in self._stars:
            px = ((star.x + star.vx * t) % 1.0) * w
            py = ((star.y + star.vy * t) % 1.0) * h
            alpha = star.alpha * (0.45 + 0.55 * math.sin(t * star.twinkle + star.phase))
            if alpha <= 0.02:
                continue
            painter.setBrush(QBrush(QColor(255, 255, 255, int(min(1.0, alpha) * 255))))
            painter.drawEllipse(QPointF(px, py), star.size * 0.7, star.size * 0.7)
        # 流星
        shot = self._shooting
        if shot["t"] < 0 and random.random() < 0.012:
            shot.update(t=0.0, x=random.uniform(0.1, 0.9), y=random.uniform(0.02, 0.35),
                        angle=random.uniform(0.35, 0.75), len=random.uniform(0.14, 0.26))
        if shot["t"] >= 0:
            shot["t"] += 1.0 / FPS / 1.6
            if shot["t"] >= 1.0:
                shot["t"] = -1.0
            else:
                head_x = (shot["x"] + math.cos(shot["angle"]) * shot["len"] * shot["t"] * 3.2) * w
                head_y = (shot["y"] + math.sin(shot["angle"]) * shot["len"] * shot["t"] * 3.2) * h
                tail_x = head_x - math.cos(shot["angle"]) * shot["len"] * w * 0.5
                tail_y = head_y - math.sin(shot["angle"]) * shot["len"] * h * 0.5
                fade = 1.0 - shot["t"]
                gradient = QLinearGradient(tail_x, tail_y, head_x, head_y)
                gradient.setColorAt(0.0, QColor(255, 255, 255, 0))
                gradient.setColorAt(1.0, QColor(255, 255, 255, int(235 * fade)))
                pen = QPen(QBrush(gradient), 2.4)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawLine(QPointF(tail_x, tail_y), QPointF(head_x, head_y))
                painter.setPen(Qt.PenStyle.NoPen)

    # ---- 水墨 ----------------------------------------------------------- #
    def _paint_ink(self, painter: QPainter, w: int, h: int) -> None:
        t = self._time
        painter.setPen(Qt.PenStyle.NoPen)
        for blob in self._ink_blobs:
            x, y = blob.position(t, w, h)
            radius = blob.radius * max(w, h)
            gradient = QRadialGradient(QPointF(x, y), radius)
            base = QColor(blob.color)
            gradient.setColorAt(0.0, QColor(base.red(), base.green(), base.blue(), blob.alpha))
            gradient.setColorAt(0.6, QColor(base.red(), base.green(), base.blue(), int(blob.alpha * 0.35)))
            gradient.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 0))
            painter.setBrush(QBrush(gradient))
            painter.drawEllipse(QPointF(x, y), radius, radius)
        # 笔触：缓慢摆动的墨线
        for x0, y0, cx, cy, x1, y1, width, phase in self._ink_strokes:
            sway = math.sin(t * 0.25 + phase) * 0.02
            path = QPainterPath()
            path.moveTo(x0 * w, y0 * h)
            path.quadTo((cx + sway) * w, (cy - sway) * h, x1 * w, y1 * h)
            pen = QPen(QColor(255, 255, 255, 26), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        painter.setPen(Qt.PenStyle.NoPen)


class ConfettiOverlay(QWidget):
    """下班彩带：一次性喷发，约 4 秒后自动淡出。"""

    COLORS = ("#5B8CFF", "#22D3EE", "#34D399", "#FBBF24", "#FB7185", "#A78BFA", "#FFFFFF")

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._pieces: List[ConfettiPiece] = []
        self._timer = QTimer(self)
        self._timer.setInterval(int(1000 / 60))
        self._timer.timeout.connect(self._tick)
        self._running = False

    def burst(self, count: int = 140) -> None:
        rng = random.Random()
        w, h = max(1, self.width()), max(1, self.height())
        self._pieces = [
            ConfettiPiece(
                x=rng.uniform(0.05, 0.95) * w,
                y=-rng.uniform(10, h * 0.35),
                vx=rng.uniform(-2.2, 2.2),
                vy=rng.uniform(1.5, 5.0),
                size=rng.uniform(5, 11),
                color=rng.choice(self.COLORS),
                angle=rng.uniform(0, 360),
                spin=rng.uniform(-9, 9),
                life=rng.uniform(2.6, 4.4),
                shape=rng.randint(0, 2),
            )
            for _ in range(max(0, int(count)))
        ]
        self._running = True
        self._timer.start()
        self.update()

    def clear(self) -> None:
        self._pieces.clear()
        self._running = False
        self._timer.stop()
        self.update()

    def set_comic_outline(self, enabled: bool) -> None:
        """彩带是否带漫画描边（漫画皮肤下开启）。"""
        self._outline = bool(enabled)
        self.update()

    def _tick(self) -> None:
        alive: List[ConfettiPiece] = []
        for piece in self._pieces:
            piece.x += piece.vx
            piece.y += piece.vy
            piece.vy += 0.12
            piece.vx *= 0.995
            piece.angle += piece.spin
            piece.life -= 1.0 / 60.0
            if piece.life > 0 and piece.y < self.height() + 30:
                alive.append(piece)
        self._pieces = alive
        if not alive:
            self.clear()
            return
        self.update()

    @safe_paint
    def paintEvent(self, _event) -> None:  # noqa: ANN001
        if not self._pieces:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outline = getattr(self, "_outline", False)
        for piece in self._pieces:
            alpha = max(0.0, min(1.0, piece.life / 1.2))
            color = QColor(piece.color)
            color.setAlpha(int(alpha * 235))
            painter.setBrush(QBrush(color))
            if outline:
                pen = QPen(QColor(17, 17, 17, int(alpha * 255)), 2.2)
                painter.setPen(pen)
            else:
                painter.setPen(Qt.PenStyle.NoPen)
            painter.save()
            painter.translate(piece.x, piece.y)
            painter.rotate(piece.angle)
            if piece.shape == 0:
                painter.drawRect(QRectF(-piece.size / 2, -piece.size / 4, piece.size, piece.size / 2))
            elif piece.shape == 1:
                painter.drawEllipse(QRectF(-piece.size / 3, -piece.size / 3, piece.size / 1.5, piece.size / 1.5))
            else:
                path = QPainterPath()
                path.moveTo(0, -piece.size / 2)
                path.lineTo(piece.size / 2, piece.size / 2)
                path.lineTo(-piece.size / 2, piece.size / 2)
                path.closeSubpath()
                painter.drawPath(path)
            painter.restore()
        painter.end()
