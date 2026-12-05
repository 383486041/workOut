# -*- coding: utf-8 -*-
"""屏幕边缘检测与坐标映射（纯逻辑，无平台依赖，可直接压测）。

术语
----
``side``  : 某个方向，``left | right | up | down``。
``my_side``: **对方设备位于本机的哪一侧**（来自配置或握手协商）。
            本机光标从 ``my_side`` 侧顶出屏幕 → 切换到对方设备；
            对方光标从 ``opposite(my_side)`` 侧顶回 → 切回本机。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

SIDES = ("left", "right", "up", "down")
OPPOSITE: Dict[str, str] = {"left": "right", "right": "left", "up": "down", "down": "up"}
# 从某侧顶出屏幕时的“向外”方向（dx, dy 符号）
OUTWARD: Dict[str, Tuple[int, int]] = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}


def opposite(side: str) -> str:
    return OPPOSITE.get(side, "right")


def normalize_side(side: str) -> str:
    return side if side in SIDES else "right"


@dataclass(frozen=True)
class Rect:
    """虚拟桌面矩形（可为负坐标）。"""

    x: int
    y: int
    w: int
    h: int

    # ---- 便捷属性 -------------------------------------------------------- #
    @property
    def left(self) -> int:
        return self.x

    @property
    def top(self) -> int:
        return self.y

    @property
    def right(self) -> int:
        return self.x + self.w - 1

    @property
    def bottom(self) -> int:
        return self.y + self.h - 1

    def contains(self, px: int, py: int) -> bool:
        return self.left <= px <= self.right and self.top <= py <= self.bottom

    def clamp(self, px: int, py: int) -> Tuple[int, int]:
        return (
            min(max(px, self.left), self.right),
            min(max(py, self.top), self.bottom),
        )

    def to_dict(self) -> Dict[str, int]:
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h}

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, int]]) -> Rect:
        if not data:
            return cls(0, 0, 1920, 1080)
        return cls(int(data.get("x", 0)), int(data.get("y", 0)),
                   max(1, int(data.get("w", 1920))), max(1, int(data.get("h", 1080))))


# --------------------------------------------------------------------------- #
# 边缘判定
# --------------------------------------------------------------------------- #
def is_at_edge(rect: Rect, px: int, py: int, side: str, px_tolerance: int = 2) -> bool:
    """点 ``(px, py)`` 是否贴在 ``rect`` 的 ``side`` 侧边缘上。"""
    tol = max(1, int(px_tolerance))
    if side == "left":
        return px <= rect.left + tol - 1 and rect.top <= py <= rect.bottom
    if side == "right":
        return px >= rect.right - tol + 1 and rect.top <= py <= rect.bottom
    if side == "up":
        return py <= rect.top + tol - 1 and rect.left <= px <= rect.right
    if side == "down":
        return py >= rect.bottom - tol + 1 and rect.left <= px <= rect.right
    return False


def is_pushing(side: str, dx: int, dy: int) -> bool:
    """移动增量是否朝 ``side`` 侧向外推。"""
    ox, oy = OUTWARD.get(side, (0, 0))
    return dx * ox + dy * oy > 0


def edge_position(rect: Rect, px: int, py: int, side: str) -> float:
    """点在边缘上的相对位置（0..1），用于跨设备映射。"""
    if side in ("left", "right"):
        span = max(1, rect.h - 1)
        return min(1.0, max(0.0, (py - rect.top) / span))
    span = max(1, rect.w - 1)
    return min(1.0, max(0.0, (px - rect.left) / span))


def entry_point(rect: Rect, side: str, pos: float, inset: int = 3) -> Tuple[int, int]:
    """光标从 ``side`` 侧进入 ``rect`` 时的落点（略微内缩，避免立刻判定为贴边）。"""
    pos = min(0.98, max(0.02, float(pos)))
    inset = max(1, int(inset))
    if side == "left":
        return rect.left + inset, int(round(rect.top + pos * (rect.h - 1)))
    if side == "right":
        return rect.right - inset, int(round(rect.top + pos * (rect.h - 1)))
    if side == "up":
        return int(round(rect.left + pos * (rect.w - 1))), rect.top + inset
    return int(round(rect.left + pos * (rect.w - 1))), rect.bottom - inset


def map_between(from_rect: Rect, to_rect: Rect, px: int, py: int, from_side: str) -> float:
    """把 ``from_rect`` 上 ``from_side`` 边缘的点映射为 ``to_rect`` 对侧边缘的相对位置。"""
    return edge_position(from_rect, px, py, from_side)


# --------------------------------------------------------------------------- #
# 边缘触发器（带停留判定，防误触）
# --------------------------------------------------------------------------- #
class EdgeDetector:
    """跟踪“贴边并持续外推”的时长，超过 ``dwell_ms`` 时返回 True。

    * 时间戳由调用方传入（毫秒），便于测试与压测；
    * 一旦光标离开边缘或不再外推，计时立即清零；
    * 触发后进入 ``cooldown``，避免一次推边重复触发。
    """

    __slots__ = ("dwell_ms", "tolerance", "_since", "_cooldown_until")

    def __init__(self, dwell_ms: int = 110, tolerance: int = 2) -> None:
        self.dwell_ms = max(0, int(dwell_ms))
        self.tolerance = max(1, int(tolerance))
        self._since: Optional[int] = None
        self._cooldown_until: int = 0

    def reset(self) -> None:
        self._since = None

    def feed(self, rect: Rect, px: int, py: int, dx: int, dy: int, side: str, now_ms: int) -> bool:
        """喂入一次鼠标移动；返回是否应当触发切换。"""
        if now_ms < self._cooldown_until:
            self._since = None
            return False
        if not is_at_edge(rect, px, py, side, self.tolerance):
            self._since = None
            return False
        if not is_pushing(side, dx, dy):
            # 贴边但没有继续外推：保持计时不清零（用户可能只是停顿），
            # 但也不新增进度；这里选择清零以获得更“干脆”的手感。
            self._since = None
            return False
        if self._since is None:
            self._since = now_ms
            return self.dwell_ms == 0
        if now_ms - self._since >= self.dwell_ms:
            self._since = None
            self._cooldown_until = now_ms + max(250, self.dwell_ms * 2)
            return True
        return False

    def arm_cooldown(self, now_ms: int, ms: int = 400) -> None:
        self._since = None
        self._cooldown_until = now_ms + ms
