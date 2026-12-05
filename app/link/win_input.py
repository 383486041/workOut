# -*- coding: utf-8 -*-
"""Win32 输入注入与屏幕/光标查询（纯 ctypes，无第三方依赖）。

* 鼠标移动使用 **绝对坐标 + VIRTUALDESK**，不受指针加速影响、不会累积漂移；
* 键鼠事件通过 ``SendInput`` 注入，与真实硬件事件等价；
* 所有函数都是线程安全的（SendInput 本身线程安全）。
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import List, Optional, Tuple

from app.link.edge import Rect

IS_WINDOWS = sys.platform == "win32"

# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008

LLKHF_EXTENDED = 0x0001
LLKHF_INJECTED = 0x00000010

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

BUTTON_DOWN_FLAGS = {
    0: MOUSEEVENTF_LEFTDOWN,
    1: MOUSEEVENTF_RIGHTDOWN,
    2: MOUSEEVENTF_MIDDLEDOWN,
    3: MOUSEEVENTF_XDOWN,
    4: MOUSEEVENTF_XDOWN,
}
BUTTON_UP_FLAGS = {
    0: MOUSEEVENTF_LEFTUP,
    1: MOUSEEVENTF_RIGHTUP,
    2: MOUSEEVENTF_MIDDLEUP,
    3: MOUSEEVENTF_XUP,
    4: MOUSEEVENTF_XUP,
}
XBUTTON_DATA = {3: 0x0001, 4: 0x0002}

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUnion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUnion)]


# --------------------------------------------------------------------------- #
# DLL 绑定（延迟到真正使用时，导入本模块在非 Windows 上也不会炸）
# --------------------------------------------------------------------------- #
_user32 = None
_kernel32 = None


def _dlls():
    global _user32, _kernel32
    if _user32 is None:
        _user32 = ctypes.WinDLL("user32", use_last_error=True)
        _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
        _user32.SendInput.restype = wintypes.UINT
        _user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
        _user32.GetCursorPos.restype = wintypes.BOOL
        _user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
        _user32.SetCursorPos.restype = wintypes.BOOL
        _user32.ClipCursor.argtypes = (ctypes.POINTER(wintypes.RECT),)
        _user32.ClipCursor.restype = wintypes.BOOL
        _user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
        _user32.GetSystemMetrics.restype = ctypes.c_int
        _user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
        _user32.MapVirtualKeyW.restype = wintypes.UINT
    return _user32, _kernel32


def _require_windows() -> None:
    if not IS_WINDOWS:
        raise RuntimeError("Win32 input backend requires Windows")


# --------------------------------------------------------------------------- #
# 屏幕 / 光标
# --------------------------------------------------------------------------- #
def virtual_screen() -> Rect:
    """整个虚拟桌面（所有显示器并集）的矩形。"""
    if not IS_WINDOWS:
        return Rect(0, 0, 1920, 1080)
    user32, _ = _dlls()
    x = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    y = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    if w <= 0 or h <= 0:  # 极少数远程会话下会返回 0
        w = user32.GetSystemMetrics(0) or 1920
        h = user32.GetSystemMetrics(1) or 1080
        x = y = 0
    return Rect(int(x), int(y), int(w), int(h))


def monitors() -> List[Rect]:
    """枚举物理显示器矩形（失败时回退为虚拟桌面）。"""
    if not IS_WINDOWS:
        return [virtual_screen()]
    user32, _ = _dlls()
    rects: List[Rect] = []

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    monitor_enum_proc = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
    )

    def _cb(_hmon, _hdc, lprc, _lparam):
        try:
            r = lprc.contents
            rects.append(Rect(r.left, r.top, r.right - r.left, r.bottom - r.top))
        except Exception:  # noqa: BLE001
            pass
        return True

    try:
        user32.EnumDisplayMonitors(0, 0, monitor_enum_proc(_cb), 0)
    except Exception:  # noqa: BLE001
        rects = []
    return rects or [virtual_screen()]


def cursor_pos() -> Tuple[int, int]:
    if not IS_WINDOWS:
        return (0, 0)
    user32, _ = _dlls()
    pt = wintypes.POINT()
    if user32.GetCursorPos(ctypes.byref(pt)):
        return int(pt.x), int(pt.y)
    return (0, 0)


def set_cursor_pos(x: int, y: int) -> bool:
    if not IS_WINDOWS:
        return False
    user32, _ = _dlls()
    return bool(user32.SetCursorPos(int(x), int(y)))


def clip_cursor(rect: Optional[Rect] = None) -> bool:
    """把光标限制在 ``rect`` 内（``None`` 表示解除限制）。

    主要用于测试：避免真实用户在测试期间移动鼠标干扰断言。
    """
    if not IS_WINDOWS:
        return False
    user32, _ = _dlls()
    if rect is None:
        return bool(user32.ClipCursor(None))
    win_rect = wintypes.RECT(rect.left, rect.top, rect.right + 1, rect.bottom + 1)
    return bool(user32.ClipCursor(ctypes.byref(win_rect)))


# --------------------------------------------------------------------------- #
# 注入
# --------------------------------------------------------------------------- #
def _send(inputs: List[INPUT]) -> int:
    if not inputs:
        return 0
    user32, _ = _dlls()
    array = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        err = ctypes.get_last_error()
        # 5 = ACCESS_DENIED：目标窗口以管理员权限运行（UIPI 限制）
        print(f"[win_input] SendInput 部分失败 sent={sent}/{len(inputs)} err={err}")
    return int(sent)


def _mouse_input(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.u.mi = MOUSEINPUT(dx=dx, dy=dy, mouseData=data & 0xFFFFFFFF, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def inject_mouse_move(x: int, y: int, screen: Optional[Rect] = None) -> int:
    """把光标移动到虚拟桌面的绝对坐标 ``(x, y)``。"""
    _require_windows()
    rect = screen or virtual_screen()
    span_w = max(1, rect.w - 1)
    span_h = max(1, rect.h - 1)
    nx = int(round((int(x) - rect.x) * 65535 / span_w))
    ny = int(round((int(y) - rect.y) * 65535 / span_h))
    nx = min(65535, max(0, nx))
    ny = min(65535, max(0, ny))
    flags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK
    return _send([_mouse_input(flags, nx, ny)])


def inject_mouse_move_relative(dx: int, dy: int) -> int:
    _require_windows()
    return _send([_mouse_input(MOUSEEVENTF_MOVE, int(dx), int(dy))])


def inject_button(index: int, down: bool) -> int:
    """index: 0=左 1=右 2=中 3=侧键1 4=侧键2。"""
    _require_windows()
    flags = (BUTTON_DOWN_FLAGS if down else BUTTON_UP_FLAGS).get(index)
    if flags is None:
        return 0
    data = XBUTTON_DATA.get(index, 0)
    return _send([_mouse_input(flags, data=data)])


def inject_wheel(dx: int = 0, dy: int = 0) -> int:
    """滚轮：``dy`` 正数向上，``dx`` 正数向右（单位与 Windows 一致，120 = 一格）。"""
    _require_windows()
    inputs: List[INPUT] = []
    if dy:
        inputs.append(_mouse_input(MOUSEEVENTF_WHEEL, data=int(dy)))
    if dx:
        inputs.append(_mouse_input(MOUSEEVENTF_HWHEEL, data=int(dx)))
    return _send(inputs)


def inject_key(vk: int, scan: int, flags: int, down: bool) -> int:
    """注入按键。``flags`` 使用钩子层的 ``LLKHF_*`` 语义。"""
    _require_windows()
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    dw_flags = 0
    if flags & LLKHF_EXTENDED:
        dw_flags |= KEYEVENTF_EXTENDEDKEY
    if not down:
        dw_flags |= KEYEVENTF_KEYUP
    if not vk and scan:
        dw_flags |= KEYEVENTF_SCANCODE
        inp.u.ki = KEYBDINPUT(wVk=0, wScan=scan & 0xFF, dwFlags=dw_flags, time=0, dwExtraInfo=0)
    else:
        inp.u.ki = KEYBDINPUT(wVk=vk & 0xFFFF, wScan=scan & 0xFF, dwFlags=dw_flags, time=0, dwExtraInfo=0)
    return _send([inp])


def is_elevated() -> bool:
    """当前进程是否以管理员权限运行（影响能否向提权窗口注入输入）。"""
    if not IS_WINDOWS:
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def idle_seconds() -> float:
    """距离最后一次键鼠输入过去了多少秒（用于判断用户是否离开座位）。"""
    if not IS_WINDOWS:
        return 0.0
    user32, kernel32 = _dlls()
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(LASTINPUTINFO)
    try:
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        kernel32.GetTickCount.restype = wintypes.DWORD
        elapsed = int(kernel32.GetTickCount()) - int(info.dwTime)
        return max(0.0, elapsed / 1000.0)
    except Exception:  # noqa: BLE001
        return 0.0
