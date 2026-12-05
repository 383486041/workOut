# -*- coding: utf-8 -*-
"""开机自启动（Windows 注册表 ``CurrentVersion\\Run``，无需管理员权限）。"""
from __future__ import annotations

import os
import sys

APP_NAME = "WorkOut"

try:  # pragma: no cover - 非 Windows 环境
    import winreg
except ImportError:  # pragma: no cover
    winreg = None  # type: ignore[assignment]

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_launch_command() -> str:
    """自启动命令行。打包后直接用 exe；开发环境优先使用 pythonw（无控制台窗口）。"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    main_py = os.path.join(base_dir, "main.py")
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    runner = pythonw if os.path.exists(pythonw) else sys.executable
    return f'"{runner}" "{main_py}" --minimized'


def is_autostart_enabled() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, APP_NAME)
            return bool(value)
    except FileNotFoundError:
        return False
    except OSError as exc:  # pragma: no cover
        print(f"[autostart] 查询失败: {exc}")
        return False


def set_autostart(enable: bool) -> bool:
    """开启/关闭自启动，返回是否成功。"""
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enable:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, get_launch_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError as exc:  # pragma: no cover
        print(f"[autostart] 设置失败: {exc}")
        return False


def sync_autostart(enable: bool) -> bool:
    """确保注册表状态与期望一致（幂等）。"""
    if is_autostart_enabled() == bool(enable):
        return True
    return set_autostart(enable)
