# -*- coding: utf-8 -*-
"""Win32 低级鼠标/键盘钩子。

要点：
* 钩子必须安装在 **拥有消息循环的线程** 上，因此这里用独立线程 + ``GetMessageW`` 循环；
* 钩子回调必须 **极快**（超时会被系统静默摘除），因此只做「是否吞掉事件」的判断，
  真正的协议处理在 :mod:`app.link.session` 里，且同样保持轻量；
* 通过 ``LLMHF_INJECTED`` / ``LLKHF_INJECTED`` 过滤 ``SendInput`` 注入的事件，
  既避免「本机注入 → 本机钩子 → 再转发」的回环，也避免干扰用户自己的自动化脚本；
* 回调抛异常时一律放行事件，绝不把用户的鼠标卡死。
"""
from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable, Optional

from app.link import win_input
from app.link.edge import Rect

WH_MOUSE_LL = 14
WH_KEYBOARD_LL = 13

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MOUSEWHEEL = 0x020A
WM_XBUTTONDOWN = 0x020B
WM_XBUTTONUP = 0x020C
WM_MOUSEHWHEEL = 0x020E

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105

WM_QUIT = 0x0012
PM_NOREMOVE = 0x0000

LLMHF_INJECTED = 0x00000001
LLKHF_INJECTED = 0x00000010

VK_ESCAPE = 0x1B

LRESULT = ctypes.c_ssize_t
ULONG_PTR = win_input.ULONG_PTR


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


# --------------------------------------------------------------------------- #
# 事件模型
# --------------------------------------------------------------------------- #
MOVE = "move"
BUTTON = "button"
WHEEL = "wheel"


@dataclass
class MouseEvent:
    kind: str                  # move | button | wheel
    x: int = 0
    y: int = 0
    button: int = -1           # 0 左 1 右 2 中 3/4 侧键
    down: bool = False
    wheel_dx: int = 0
    wheel_dy: int = 0
    time_ms: int = 0
    injected: bool = False


@dataclass
class KeyEvent:
    vk: int
    scan: int
    flags: int
    down: bool
    time_ms: int = 0
    injected: bool = False


MouseCallback = Callable[[MouseEvent], bool]   # 返回 True 表示吞掉该事件
KeyCallback = Callable[[KeyEvent], bool]


# --------------------------------------------------------------------------- #
# 钩子线程
# --------------------------------------------------------------------------- #
class InputHookThread(threading.Thread):
    """安装并运行低级钩子的线程。"""

    def __init__(self, on_mouse: MouseCallback, on_key: KeyCallback) -> None:
        super().__init__(name="workout-hooks", daemon=True)
        self._on_mouse = on_mouse
        self._on_key = on_key
        self._ready = threading.Event()
        self._stop_requested = threading.Event()
        self._tid = 0
        self._h_mouse = None
        self._h_key = None
        self._error: Optional[str] = None
        self.installed_mouse = False
        self.installed_keyboard = False

        self._HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        self._mouse_proc = self._HOOKPROC(self._mouse_hook)
        self._key_proc = self._HOOKPROC(self._keyboard_hook)
        self._user32 = None

    # ---- 生命周期 -------------------------------------------------------- #
    def run(self) -> None:  # noqa: C901 - 钩子循环天然分支多
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        # 回调里必须复用同一个（已声明 argtypes 的）user32，否则整数会被当成 32 位传递
        self._user32 = user32
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.SetWindowsHookExW.argtypes = (ctypes.c_int, self._HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
        user32.CallNextHookEx.restype = LRESULT
        user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
        user32.UnhookWindowsHookEx.restype = wintypes.BOOL
        user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
        user32.GetMessageW.restype = wintypes.BOOL
        user32.PeekMessageW.argtypes = (
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT
        )
        user32.TranslateMessage.argtypes = (ctypes.POINTER(wintypes.MSG),)
        user32.DispatchMessageW.argtypes = (ctypes.POINTER(wintypes.MSG),)
        user32.PostThreadMessageW.argtypes = (wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD

        self._tid = int(kernel32.GetCurrentThreadId())
        msg = wintypes.MSG()
        # 先创建消息队列，保证后续 PostThreadMessage(WM_QUIT) 可投递
        user32.PeekMessageW(ctypes.byref(msg), 0, 0, 0, PM_NOREMOVE)

        try:
            self._h_mouse = user32.SetWindowsHookExW(WH_MOUSE_LL, self._mouse_proc, 0, 0)
            self.installed_mouse = bool(self._h_mouse)
            self._h_key = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._key_proc, 0, 0)
            self.installed_keyboard = bool(self._h_key)
            if not self.installed_mouse:
                self._error = f"mouse hook failed err={ctypes.get_last_error()}"
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)
        finally:
            self._ready.set()

        try:
            while not self._stop_requested.is_set():
                result = user32.GetMessageW(ctypes.byref(msg), 0, 0, 0)
                if result in (0, -1):
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            for handle in (self._h_mouse, self._h_key):
                if handle:
                    try:
                        user32.UnhookWindowsHookEx(handle)
                    except Exception:  # noqa: BLE001
                        pass
            self._h_mouse = self._h_key = None

    def wait_ready(self, timeout: float = 3.0) -> bool:
        return self._ready.wait(timeout)

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_requested.set()
        if self._tid:
            try:
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            except Exception:  # noqa: BLE001
                pass
        if self.is_alive():
            self.join(timeout)

    @property
    def error(self) -> Optional[str]:
        return self._error

    # ---- 钩子回调 -------------------------------------------------------- #
    def _next(self, n_code: int, w_param: int, l_param: int) -> int:
        user32 = getattr(self, "_user32", None) or ctypes.WinDLL("user32", use_last_error=True)
        return user32.CallNextHookEx(0, n_code, w_param, l_param)

    def _mouse_hook(self, n_code: int, w_param: int, l_param: int) -> int:  # noqa: C901
        if n_code < 0:
            return self._next(n_code, w_param, l_param)
        try:
            data = ctypes.cast(ctypes.c_void_p(l_param), ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            injected = bool(data.flags & LLMHF_INJECTED)
            if injected:
                return self._next(n_code, w_param, l_param)
            event = self._build_mouse_event(int(w_param), data)
            if event is not None and self._on_mouse(event):
                return 1  # 吞掉
        except Exception:  # noqa: BLE001 - 绝不能把用户的鼠标卡死
            pass
        return self._next(n_code, w_param, l_param)

    def _keyboard_hook(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code < 0:
            return self._next(n_code, w_param, l_param)
        try:
            data = ctypes.cast(ctypes.c_void_p(l_param), ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if data.flags & LLKHF_INJECTED:
                return self._next(n_code, w_param, l_param)
            down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)
            event = KeyEvent(
                vk=int(data.vkCode),
                scan=int(data.scanCode),
                flags=int(data.flags),
                down=down,
                time_ms=int(data.time),
                injected=False,
            )
            if self._on_key(event):
                return 1
        except Exception:  # noqa: BLE001
            pass
        return self._next(n_code, w_param, l_param)

    @staticmethod
    def _build_mouse_event(w_param: int, data) -> Optional[MouseEvent]:  # noqa: ANN001
        time_ms = int(data.time)
        injected = bool(data.flags & LLMHF_INJECTED)
        if w_param == WM_MOUSEMOVE:
            return MouseEvent(MOVE, int(data.pt.x), int(data.pt.y), time_ms=time_ms, injected=injected)
        if w_param in (WM_LBUTTONDOWN, WM_LBUTTONUP):
            return MouseEvent(BUTTON, int(data.pt.x), int(data.pt.y), button=0,
                              down=w_param == WM_LBUTTONDOWN, time_ms=time_ms, injected=injected)
        if w_param in (WM_RBUTTONDOWN, WM_RBUTTONUP):
            return MouseEvent(BUTTON, int(data.pt.x), int(data.pt.y), button=1,
                              down=w_param == WM_RBUTTONDOWN, time_ms=time_ms, injected=injected)
        if w_param in (WM_MBUTTONDOWN, WM_MBUTTONUP):
            return MouseEvent(BUTTON, int(data.pt.x), int(data.pt.y), button=2,
                              down=w_param == WM_MBUTTONDOWN, time_ms=time_ms, injected=injected)
        if w_param in (WM_XBUTTONDOWN, WM_XBUTTONUP):
            which = (int(data.mouseData) >> 16) & 0xFFFF
            button = 3 if which == 1 else 4
            return MouseEvent(BUTTON, int(data.pt.x), int(data.pt.y), button=button,
                              down=w_param == WM_XBUTTONDOWN, time_ms=time_ms, injected=injected)
        if w_param == WM_MOUSEWHEEL:
            delta = ctypes.c_short((int(data.mouseData) >> 16) & 0xFFFF).value
            return MouseEvent(WHEEL, int(data.pt.x), int(data.pt.y), wheel_dy=delta,
                              time_ms=time_ms, injected=injected)
        if w_param == WM_MOUSEHWHEEL:
            delta = ctypes.c_short((int(data.mouseData) >> 16) & 0xFFFF).value
            return MouseEvent(WHEEL, int(data.pt.x), int(data.pt.y), wheel_dx=delta,
                              time_ms=time_ms, injected=injected)
        return None


# --------------------------------------------------------------------------- #
# 后端抽象
# --------------------------------------------------------------------------- #
class InputBackend:
    """输入后端接口（真实实现 + 测试替身共用）。"""

    name = "base"

    def start(self, on_mouse: MouseCallback, on_key: KeyCallback) -> None:  # pragma: no cover
        raise NotImplementedError

    def stop(self) -> None:  # pragma: no cover
        raise NotImplementedError

    # 屏幕/光标
    def screen(self) -> Rect:
        return Rect(0, 0, 1920, 1080)

    def cursor(self) -> tuple:  # noqa: D401
        return (0, 0)

    def warp(self, x: int, y: int) -> None:
        pass

    # 注入
    def inject_move(self, x: int, y: int) -> None:
        pass

    def inject_button(self, index: int, down: bool) -> None:
        pass

    def inject_wheel(self, dx: int, dy: int) -> None:
        pass

    def inject_key(self, vk: int, scan: int, flags: int, down: bool) -> None:
        pass


class WinInputBackend(InputBackend):
    """真实 Windows 后端：低级钩子 + SendInput。"""

    name = "win32"

    def __init__(self, capture: bool = True) -> None:
        self._hook: Optional[InputHookThread] = None
        self._capture = capture

    def start(self, on_mouse: MouseCallback, on_key: KeyCallback) -> None:
        if not self._capture:
            return
        if self._hook is not None:
            return
        self._hook = InputHookThread(on_mouse, on_key)
        self._hook.start()
        self._hook.wait_ready(3.0)
        if self._hook.error:
            print(f"[hooks] {self._hook.error}")

    def stop(self) -> None:
        if self._hook is not None:
            self._hook.stop()
            self._hook = None

    @property
    def hook(self) -> Optional[InputHookThread]:
        return self._hook

    # 屏幕/光标
    def screen(self) -> Rect:
        return win_input.virtual_screen()

    def cursor(self) -> tuple:
        return win_input.cursor_pos()

    def warp(self, x: int, y: int) -> None:
        win_input.set_cursor_pos(x, y)

    # 注入
    def inject_move(self, x: int, y: int) -> None:
        win_input.inject_mouse_move(x, y)

    def inject_button(self, index: int, down: bool) -> None:
        win_input.inject_button(index, down)

    def inject_wheel(self, dx: int, dy: int) -> None:
        win_input.inject_wheel(dx, dy)

    def inject_key(self, vk: int, scan: int, flags: int, down: bool) -> None:
        win_input.inject_key(vk, scan, flags, down)


class FakeInputBackend(InputBackend):
    """测试/压测替身：可脚本化地产生「物理」事件，并记录注入结果。"""

    name = "fake"

    def __init__(self, screen: Optional[Rect] = None, cursor: tuple = (960, 540)) -> None:
        self._screen = screen or Rect(0, 0, 1920, 1080)
        self._cursor = cursor
        self._on_mouse: Optional[MouseCallback] = None
        self._on_key: Optional[KeyCallback] = None
        self.started = False
        self.injected_moves: list = []
        self.injected_buttons: list = []
        self.injected_wheels: list = []
        self.injected_keys: list = []
        self.swallow_moves = 0
        self._lock = threading.RLock()

    # ---- 后端接口 -------------------------------------------------------- #
    def start(self, on_mouse: MouseCallback, on_key: KeyCallback) -> None:
        self._on_mouse = on_mouse
        self._on_key = on_key
        self.started = True

    def stop(self) -> None:
        self.started = False
        self._on_mouse = self._on_key = None

    def screen(self) -> Rect:
        return self._screen

    def cursor(self) -> tuple:
        with self._lock:
            return self._cursor

    def warp(self, x: int, y: int) -> None:
        with self._lock:
            self._cursor = (int(x), int(y))

    def inject_move(self, x: int, y: int) -> None:
        with self._lock:
            self.injected_moves.append((int(x), int(y)))
            self._cursor = (int(x), int(y))

    def inject_button(self, index: int, down: bool) -> None:
        with self._lock:
            self.injected_buttons.append((int(index), bool(down)))

    def inject_wheel(self, dx: int, dy: int) -> None:
        with self._lock:
            self.injected_wheels.append((int(dx), int(dy)))

    def inject_key(self, vk: int, scan: int, flags: int, down: bool) -> None:
        with self._lock:
            self.injected_keys.append((int(vk), int(scan), int(flags), bool(down)))

    # ---- 模拟物理输入 ---------------------------------------------------- #
    def emit_move(self, x: int, y: int, time_ms: int = 0) -> bool:
        """模拟一次物理鼠标移动；返回是否被吞掉。"""
        with self._lock:
            old = self._cursor
            self._cursor = (int(x), int(y))
        if not self._on_mouse:
            return False
        swallowed = bool(self._on_mouse(MouseEvent(MOVE, int(x), int(y), time_ms=time_ms)))
        if swallowed:
            with self._lock:
                self._cursor = old
                self.swallow_moves += 1
        return swallowed

    def emit_button(self, button: int, down: bool, time_ms: int = 0) -> bool:
        if not self._on_mouse:
            return False
        x, y = self.cursor()
        return bool(self._on_mouse(MouseEvent(BUTTON, x, y, button=button, down=down, time_ms=time_ms)))

    def emit_wheel(self, dy: int = 120, dx: int = 0, time_ms: int = 0) -> bool:
        if not self._on_mouse:
            return False
        x, y = self.cursor()
        return bool(self._on_mouse(MouseEvent(WHEEL, x, y, wheel_dx=dx, wheel_dy=dy, time_ms=time_ms)))

    def emit_key(self, vk: int, down: bool, scan: int = 0, flags: int = 0, time_ms: int = 0) -> bool:
        if not self._on_key:
            return False
        return bool(self._on_key(KeyEvent(vk=vk, scan=scan, flags=flags, down=down, time_ms=time_ms)))

    # ---- 断言辅助 -------------------------------------------------------- #
    def clear(self) -> None:
        with self._lock:
            self.injected_moves.clear()
            self.injected_buttons.clear()
            self.injected_wheels.clear()
            self.injected_keys.clear()
            self.swallow_moves = 0
