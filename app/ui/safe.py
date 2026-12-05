# -*- coding: utf-8 -*-
"""绘制安全网。

PyQt6 在 C++ 回调（如 ``paintEvent``）里遇到未捕获的 Python 异常时会直接
``qFatal`` 终止进程 —— 这对桌面应用是灾难性的。这里提供一个装饰器：
绘制过程中的异常只记录日志并放弃本次绘制，从而保证「画错了也不会崩」。
"""
from __future__ import annotations

import functools
import traceback
from typing import Any, Callable


def safe_paint(func: Callable) -> Callable:
    """包装 ``paintEvent``：捕获异常并打印日志，避免 Qt abort。"""

    @functools.wraps(func)
    def wrapper(self: Any, event: Any) -> Any:
        try:
            return func(self, event)
        except Exception:  # noqa: BLE001 - 绘制异常绝不能终止进程
            print(f"[paint] {type(self).__name__}.{func.__name__} 异常:\n{traceback.format_exc()}")
            return None

    return wrapper


def safe_slot(func: Callable) -> Callable:
    """包装槽函数：异常只记录日志。"""

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return func(*args, **kwargs)
        except Exception:  # noqa: BLE001
            print(f"[slot] {getattr(func, '__qualname__', func)} 异常:\n{traceback.format_exc()}")
            return None

    return wrapper
