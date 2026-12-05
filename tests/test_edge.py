# -*- coding: utf-8 -*-
"""边缘检测与坐标映射测试。"""
from __future__ import annotations

import random

from app.link.edge import (
    EdgeDetector,
    Rect,
    edge_position,
    entry_point,
    is_at_edge,
    is_pushing,
    normalize_side,
    opposite,
)


def test_rect_properties():
    rect = Rect(-1920, -100, 3840, 2160)
    assert rect.left == -1920
    assert rect.right == 1919
    assert rect.top == -100
    assert rect.bottom == 2059
    assert rect.contains(0, 0)
    assert not rect.contains(-1921, 0)
    assert rect.clamp(99999, -99999) == (1919, -100)


def test_rect_dict_roundtrip():
    rect = Rect(10, 20, 30, 40)
    assert Rect.from_dict(rect.to_dict()) == rect
    assert Rect.from_dict(None) == Rect(0, 0, 1920, 1080)


def test_is_at_edge_all_sides():
    rect = Rect(0, 0, 1920, 1080)
    assert is_at_edge(rect, 0, 500, "left")
    assert is_at_edge(rect, 1, 500, "left", 2)
    assert not is_at_edge(rect, 5, 500, "left", 2)
    assert is_at_edge(rect, 1919, 500, "right")
    assert not is_at_edge(rect, 1910, 500, "right", 2)
    assert is_at_edge(rect, 500, 0, "up")
    assert is_at_edge(rect, 500, 1079, "down")
    assert not is_at_edge(rect, 500, 1070, "down", 2)
    # 越界坐标仍算贴边（光标被系统夹住时常见）
    assert is_at_edge(rect, 1930, 500, "right")


def test_is_pushing():
    assert is_pushing("right", 3, 0)
    assert not is_pushing("right", -3, 0)
    assert is_pushing("left", -1, 0)
    assert is_pushing("up", 0, -2)
    assert is_pushing("down", 0, 2)
    assert not is_pushing("down", 0, 0)


def test_edge_position_and_entry_point():
    rect = Rect(0, 0, 1920, 1080)
    assert edge_position(rect, 1919, 0, "right") == 0.0
    assert edge_position(rect, 1919, 1079, "right") == 1.0
    assert abs(edge_position(rect, 1919, 540, "right") - 0.5) < 0.01
    x, y = entry_point(rect, "left", 0.5)
    assert x == rect.left + 3 and abs(y - 540) <= 1
    x, y = entry_point(rect, "down", 0.0)
    # 极端位置会被夹到 2%~98% 的安全区间，避免一进入就卡在角落
    assert y == rect.bottom - 3 and rect.left < x < rect.right
    # 极端位置被夹到安全区间
    x, y = entry_point(rect, "right", 0.0)
    assert rect.top < y < rect.bottom


def test_opposite_and_normalize():
    assert opposite("left") == "right"
    assert opposite("up") == "down"
    assert normalize_side("bogus") == "right"
    assert normalize_side("up") == "up"


def test_edge_detector_requires_dwell():
    rect = Rect(0, 0, 1920, 1080)
    det = EdgeDetector(dwell_ms=100, tolerance=2)
    assert det.feed(rect, 1919, 500, 2, 0, "right", 0) is False
    assert det.feed(rect, 1919, 500, 2, 0, "right", 50) is False
    assert det.feed(rect, 1919, 500, 2, 0, "right", 100) is True
    # 触发后进入冷却，避免重复触发
    assert det.feed(rect, 1919, 500, 2, 0, "right", 120) is False
    assert det.feed(rect, 1919, 500, 2, 0, "right", 600) is False


def test_edge_detector_resets_when_leaving_edge():
    rect = Rect(0, 0, 1920, 1080)
    det = EdgeDetector(dwell_ms=100, tolerance=2)
    det.feed(rect, 1919, 500, 2, 0, "right", 0)
    det.feed(rect, 1800, 500, -1, 0, "right", 60)   # 离开边缘
    det.feed(rect, 1919, 500, 2, 0, "right", 80)
    assert det.feed(rect, 1919, 500, 2, 0, "right", 120) is False


def test_edge_detector_ignores_inward_motion():
    rect = Rect(0, 0, 1920, 1080)
    det = EdgeDetector(dwell_ms=0, tolerance=2)
    assert det.feed(rect, 1919, 500, -3, 0, "right", 0) is False


def test_edge_detector_zero_dwell_triggers_immediately():
    rect = Rect(0, 0, 1920, 1080)
    det = EdgeDetector(dwell_ms=0, tolerance=2)
    assert det.feed(rect, 1919, 500, 1, 0, "right", 0) is True


def test_edge_fuzz_never_stuck():
    """带偏置的随机游走：检测器应能多次触发（触发后必须能从冷却中恢复）。"""
    rng = random.Random(1234)
    rect = Rect(0, 0, 800, 600)
    det = EdgeDetector(dwell_ms=50, tolerance=2)
    x, y = 400, 300
    triggers = 0
    for step in range(20000):
        dx = rng.randint(-30, 30) + 12      # 向右偏置，模拟用户一直往右推
        dy = rng.randint(-10, 10)
        x = min(max(x + dx, rect.left), rect.right)
        y = min(max(y + dy, rect.top), rect.bottom)
        if det.feed(rect, x, y, dx, dy, "right", step * 8):
            triggers += 1
            x = 400   # 触发后回到中间，验证可以再次触发
    assert triggers > 5


def test_entry_point_never_outside_rect():
    rng = random.Random(99)
    rect = Rect(-500, -300, 1000, 600)
    for _ in range(2000):
        side = rng.choice(["left", "right", "up", "down"])
        pos = rng.random()
        x, y = entry_point(rect, side, pos)
        assert rect.contains(x, y), (side, pos, x, y)
