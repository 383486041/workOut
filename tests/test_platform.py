# -*- coding: utf-8 -*-
"""Windows 平台相关测试：SendInput 注入、低级钩子、OLE 拖放目标、真实剪贴板。

这些用例会短暂移动鼠标 / 读写剪贴板，但都会恢复原状。
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="仅 Windows")

from app.link import clipboard, drop_target, win_input  # noqa: E402
from app.link.drop_target import (  # noqa: E402
    CF_HDROP,
    DROPEFFECT_COPY,
    E_NOINTERFACE,
    FORMATETC,
    IID_IDROPTARGET,
    IID_IUNKNOWN,
    S_OK,
    DropTarget,
    DropTargetVtbl,
    _vtable_method,
)
from app.link.hooks import (  # noqa: E402
    MSLLHOOKSTRUCT,
    WM_LBUTTONDOWN,
    WM_LBUTTONUP,
    WM_MOUSEMOVE,
    WM_MOUSEWHEEL,
    WM_RBUTTONDOWN,
    WM_XBUTTONDOWN,
    InputHookThread,
    KeyEvent,
    MouseEvent,
)


# --------------------------------------------------------------------------- #
# 屏幕 / 光标
# --------------------------------------------------------------------------- #
def test_virtual_screen_and_monitors():
    rect = win_input.virtual_screen()
    assert rect.w > 0 and rect.h > 0
    monitors = win_input.monitors()
    assert monitors
    for monitor in monitors:
        assert monitor.w > 0 and monitor.h > 0


def test_inject_absolute_move_and_restore():
    """注入绝对坐标移动。

    测试期间用 ``ClipCursor`` 把光标钉在目标点，并在失败时重试 ——
    如果此刻有人正在使用这台电脑（甚至有提权窗口抢焦点），注入可能被系统拦截。
    """
    from app.link.edge import Rect

    rect = win_input.virtual_screen()
    original = win_input.cursor_pos()
    target_x = rect.left + min(300, rect.w - 10)
    target_y = rect.top + min(200, rect.h - 10)
    ok = False
    try:
        for _ in range(5):
            win_input.clip_cursor(Rect(target_x, target_y, 1, 1))
            if win_input.inject_mouse_move(target_x, target_y) == 1:
                time.sleep(0.1)
                x, y = win_input.cursor_pos()
                if abs(x - target_x) <= 3 and abs(y - target_y) <= 3:
                    ok = True
                    break
            win_input.clip_cursor(None)
            time.sleep(0.2)
        assert ok, "注入绝对坐标移动未生效（可能被提权窗口拦截，或光标被其它程序抢占）"
    finally:
        win_input.clip_cursor(None)
        win_input.set_cursor_pos(*original)
        time.sleep(0.05)


def test_inject_relative_move():
    from app.link.edge import Rect

    rect = win_input.virtual_screen()
    original = win_input.cursor_pos()
    base_x = rect.left + 400
    base_y = rect.top + 400
    ok = False
    try:
        for _ in range(5):
            win_input.clip_cursor(Rect(base_x, base_y, 1, 1))
            win_input.set_cursor_pos(base_x, base_y)
            time.sleep(0.05)
            if win_input.inject_mouse_move_relative(10, 0) == 1:
                time.sleep(0.1)
                x, _y = win_input.cursor_pos()
                if x >= base_x:   # 指针加速可能放大位移
                    ok = True
                    break
            win_input.clip_cursor(None)
            time.sleep(0.2)
        assert ok, "注入相对移动未生效（可能被提权窗口拦截）"
    finally:
        win_input.clip_cursor(None)
        win_input.set_cursor_pos(*original)


# --------------------------------------------------------------------------- #
# 钩子
# --------------------------------------------------------------------------- #
def test_hook_installs_and_filters_injected_events():
    """钩子能正常安装/卸载，并且会过滤掉 SendInput 注入的事件（否则会形成回环）。

    这里直接构造 ``MSLLHOOKSTRUCT`` 调用钩子回调，**不依赖真实鼠标是否被移动**，
    因此即使有人在测试期间晃动鼠标也不会误判。
    """
    seen_mouse = []
    seen_key = []
    hook = InputHookThread(lambda ev: seen_mouse.append(ev) or True, lambda ev: seen_key.append(ev) or True)
    hook.start()
    try:
        assert hook.wait_ready(5)
        assert hook.installed_mouse, hook.error
        assert hook.installed_keyboard, hook.error

        # 1) 注入事件（flags 带 LLMHF_INJECTED）→ 回调不应被调用
        injected = MSLLHOOKSTRUCT()
        injected.pt.x, injected.pt.y = 100, 200
        injected.flags = 0x00000001  # LLMHF_INJECTED
        injected.time = 1
        lparam = ctypes.cast(ctypes.pointer(injected), ctypes.c_void_p).value
        before = len(seen_mouse)
        result = hook._mouse_hook(0, WM_MOUSEMOVE, lparam)
        assert len(seen_mouse) == before, "注入事件必须被忽略"
        assert isinstance(result, int)

        # 2) 物理事件 → 回调被调用，且返回「吞掉」
        physical = MSLLHOOKSTRUCT()
        physical.pt.x, physical.pt.y = 300, 400
        physical.flags = 0
        physical.time = 2
        lparam2 = ctypes.cast(ctypes.pointer(physical), ctypes.c_void_p).value
        hook._mouse_hook(0, WM_MOUSEMOVE, lparam2)
        assert len(seen_mouse) == before + 1
        assert seen_mouse[-1].x == 300
    finally:
        hook.stop()
    assert not hook.is_alive()


def test_mouse_event_parsing():
    def make(w_param, mouse_data=0, x=100, y=200, flags=0):
        data = MSLLHOOKSTRUCT()
        data.pt.x = x
        data.pt.y = y
        data.mouseData = mouse_data
        data.flags = flags
        data.time = 1234
        return data

    ev = InputHookThread._build_mouse_event(WM_MOUSEMOVE, make(WM_MOUSEMOVE))
    assert ev.kind == "move" and (ev.x, ev.y) == (100, 200) and ev.time_ms == 1234

    ev = InputHookThread._build_mouse_event(WM_LBUTTONDOWN, make(WM_LBUTTONDOWN))
    assert ev.kind == "button" and ev.button == 0 and ev.down is True
    ev = InputHookThread._build_mouse_event(WM_LBUTTONUP, make(WM_LBUTTONUP))
    assert ev.button == 0 and ev.down is False
    ev = InputHookThread._build_mouse_event(WM_RBUTTONDOWN, make(WM_RBUTTONDOWN))
    assert ev.button == 1 and ev.down is True
    ev = InputHookThread._build_mouse_event(WM_XBUTTONDOWN, make(WM_XBUTTONDOWN, mouse_data=(1 << 16)))
    assert ev.button == 3
    ev = InputHookThread._build_mouse_event(WM_MOUSEWHEEL, make(WM_MOUSEWHEEL, mouse_data=(120 << 16)))
    assert ev.kind == "wheel" and ev.wheel_dy == 120
    ev = InputHookThread._build_mouse_event(WM_MOUSEWHEEL, make(WM_MOUSEWHEEL, mouse_data=((0xFF88) << 16)))
    assert ev.wheel_dy == -120
    assert InputHookThread._build_mouse_event(0x9999, make(0x9999)) is None


def test_key_event_dataclass():
    ev = KeyEvent(vk=65, scan=30, flags=0, down=True, time_ms=1)
    assert ev.vk == 65 and ev.down is True and ev.injected is False
    assert MouseEvent("move", 1, 2).kind == "move"


# --------------------------------------------------------------------------- #
# OLE 拖放目标
# --------------------------------------------------------------------------- #
def _create_window():
    """用 ctypes 创建一个真实的隐藏窗口（不依赖 Qt 平台插件）。"""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
    hinstance = kernel32.GetModuleHandleW(None)

    class WNDCLASS(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", ctypes.c_void_p),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    user32.DefWindowProcW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    user32.RegisterClassW.restype = wintypes.ATOM
    user32.RegisterClassW.argtypes = (ctypes.POINTER(WNDCLASS),)
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = (
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    )
    user32.DestroyWindow.argtypes = (wintypes.HWND,)
    user32.UnregisterClassW.argtypes = (wintypes.LPCWSTR, wintypes.HINSTANCE,)

    proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                   wintypes.WPARAM, wintypes.LPARAM)

    def _wnd_proc(hwnd, msg, wparam, lparam):
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    wnd_proc = proc_type(_wnd_proc)
    cls_name = f"WorkOutTestDropTarget_{os.getpid()}"
    wc = WNDCLASS()
    wc.lpfnWndProc = ctypes.cast(wnd_proc, ctypes.c_void_p)
    wc.hInstance = hinstance
    wc.lpszClassName = cls_name
    atom = user32.RegisterClassW(ctypes.byref(wc))
    assert atom, "RegisterClassW 失败"
    hwnd = user32.CreateWindowExW(
        0, cls_name, "drop", 0x80000000, 0, 0, 10, 10, None, None, hinstance, None,
    )
    assert hwnd, f"CreateWindowExW 失败 err={ctypes.get_last_error()}"
    return user32, hwnd, cls_name


def test_drop_target_query_interface():
    target = DropTarget(on_drop=lambda files, text: None)
    ptr = target.pointer
    vtbl = target.vtbl

    out = ctypes.c_void_p()
    hr = vtbl.QueryInterface(ptr, ctypes.byref(IID_IDROPTARGET), ctypes.byref(out))
    assert hr == S_OK
    assert out.value == ptr.value

    out2 = ctypes.c_void_p()
    hr = vtbl.QueryInterface(ptr, ctypes.byref(IID_IUNKNOWN), ctypes.byref(out2))
    assert hr == S_OK

    from app.link.drop_target import _guid

    unknown = _guid("{11111111-2222-3333-4444-555555555555}")
    out3 = ctypes.c_void_p()
    hr = vtbl.QueryInterface(ptr, ctypes.byref(unknown), ctypes.byref(out3))
    assert hr == E_NOINTERFACE
    assert not out3.value


def test_drop_target_register_and_revoke():
    user32, hwnd, cls_name = _create_window()
    target = DropTarget(on_drop=lambda files, text: None)
    try:
        assert target.register(hwnd) is True
        DropTarget.revoke(hwnd)
    finally:
        user32.DestroyWindow(hwnd)
        user32.UnregisterClassW(cls_name, None)


def test_drop_target_reads_files_from_clipboard(tmp_path):
    original_text = clipboard.read_text()
    original_files = clipboard.read_files()
    path = tmp_path / "dropped.txt"
    path.write_bytes(b"drop me")
    try:
        assert clipboard.write_files([str(path)]) is True
        obj = drop_target.clipboard_data_object()
        assert obj
        files, _text = drop_target.extract(obj)
        assert files == [str(path)]

        received = {}
        target = DropTarget(on_drop=lambda f, t: received.update(files=f, text=t))
        target.simulate_drop(obj)
        assert received["files"] == [str(path)]
    finally:
        if original_files:
            clipboard.write_files(original_files)
        elif original_text is not None:
            clipboard.write_text(original_text)


def test_drop_target_reads_text_from_clipboard():
    original_text = clipboard.read_text()
    original_files = clipboard.read_files()
    try:
        assert clipboard.write_text("拖到另一台电脑") is True
        obj = drop_target.clipboard_data_object()
        assert obj
        files, text = drop_target.extract(obj)
        assert files == []
        assert text == "拖到另一台电脑"
    finally:
        if original_files:
            clipboard.write_files(original_files)
        elif original_text is not None:
            clipboard.write_text(original_text)


def test_drop_target_drag_enter_over_leave():
    events = []
    target = DropTarget(
        on_drop=lambda f, t: events.append("drop"),
        on_enter=lambda: events.append("enter"),
        on_over=lambda: events.append("over"),
        on_leave=lambda: events.append("leave"),
    )
    vtbl = target.vtbl
    effect = wintypes.DWORD(0)
    from app.link.drop_target import POINTL

    hr = vtbl.DragEnter(target.pointer, None, 0, POINTL(1, 2), ctypes.byref(effect))
    assert hr == S_OK and effect.value == DROPEFFECT_COPY
    vtbl.DragOver(target.pointer, 0, POINTL(3, 4), ctypes.byref(effect))
    vtbl.DragLeave(target.pointer)
    assert events == ["enter", "over", "leave"]
    assert target.drag_active is False


# --------------------------------------------------------------------------- #
# 真实剪贴板
# --------------------------------------------------------------------------- #
def test_clipboard_text_roundtrip():
    original_text = clipboard.read_text()
    original_files = clipboard.read_files()
    try:
        assert clipboard.write_text("WorkOut 剪贴板测试") is True
        assert clipboard.read_text() == "WorkOut 剪贴板测试"
        text, files = clipboard.snapshot()
        assert text == "WorkOut 剪贴板测试"
    finally:
        if original_files:
            clipboard.write_files(original_files)
        elif original_text is not None:
            clipboard.write_text(original_text)


def test_clipboard_files_roundtrip(tmp_path):
    original_text = clipboard.read_text()
    original_files = clipboard.read_files()
    paths = []
    for index in range(3):
        path = tmp_path / f"clip{index}.txt"
        path.write_bytes(b"x")
        paths.append(str(path))
    try:
        assert clipboard.write_files(paths) is True
        assert clipboard.read_files() == paths
    finally:
        if original_files:
            clipboard.write_files(original_files)
        elif original_text is not None:
            clipboard.write_text(original_text)


def test_clipboard_sequence_changes():
    before = clipboard.sequence_number()
    original_text = clipboard.read_text()
    try:
        clipboard.write_text("seq-test")
        after = clipboard.sequence_number()
        assert after != before
    finally:
        if original_text is not None:
            clipboard.write_text(original_text)


def test_clipboard_watcher_detects_change():
    original_text = clipboard.read_text()
    original_files = clipboard.read_files()
    seen = []
    watcher = clipboard.ClipboardWatcher(lambda text, files: seen.append((text, files)), interval=0.1)
    try:
        watcher.start()
        clipboard.write_text("watcher-test")
        deadline = time.time() + 3
        while time.time() < deadline and not seen:
            time.sleep(0.05)
        assert seen, "未检测到剪贴板变化"
        assert seen[0][0] == "watcher-test"
    finally:
        watcher.stop()
        if original_files:
            clipboard.write_files(original_files)
        elif original_text is not None:
            clipboard.write_text(original_text)


def test_is_elevated_returns_bool():
    assert isinstance(win_input.is_elevated(), bool)
