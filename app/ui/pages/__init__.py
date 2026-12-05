# -*- coding: utf-8 -*-
"""设置页公共基类。"""
from __future__ import annotations

from typing import Any

from app.ui.components import ScrollPage


class BasePage(ScrollPage):
    """所有设置页的基类：提供配置写入 + 通知刷新 + 定时刷新钩子。"""

    def __init__(self, ctx) -> None:  # noqa: ANN001
        super().__init__()
        self.ctx = ctx
        self.cfg = ctx.config

    # ---- 配置写入 -------------------------------------------------------- #
    def write(self, key: str, value: Any) -> None:
        """写入配置并通知其它组件刷新。"""
        self.cfg.set(key, value)
        self.ctx.apply()

    def write_many(self, values: dict) -> None:
        self.cfg.update(values)
        self.ctx.apply()

    # ---- 生命周期钩子 ---------------------------------------------------- #
    def refresh(self) -> None:
        """页面被切换到时调用。"""

    def tick(self) -> None:
        """每秒调用一次（仅当前可见页面）。"""

    def on_config_changed(self) -> None:
        """任意配置变化后调用。"""
