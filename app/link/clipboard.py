# -*- coding: utf-8 -*-
"""Windows 剪贴板读写（文本 + 文件列表），纯 ctypes。

* 文本：``CF_UNICODETEXT``；
* 文件：``CF_HDROP`` —— 既能读取（在资源管理器里 Ctrl+C 的文件），
  也能写入（接收完成后直接粘贴到任意应用）；
* :class:`ClipboardWatcher` 通过 ``GetClipboardSequenceNumber`` 轮询变化，
  零事件开销，且不会因为注册监听器而污染系统消息循环。
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from typing import Callable, List, Optional, Tuple

IS_WINDOWS = sys.platform == "win32"

CF_TEXT = 1
CF_UNICODETEXT = 13
CF_HDROP = 15

GMEM_MOVEABLE = 0x0002

_user32 = None
_kernel32 = None
_shell32 = None


def _dlls():
    global _user32, _kernel32, _shell32
    if _user32 is None:
        _user32 = ctypes.WinDLL("user32", use_last_error=True)
        _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _shell32 = ctypes.WinDLL("shell32", use_last_error=True)

        _user32.OpenClipboard.argtypes = (wintypes.HWND,)
        _user32.OpenClipboard.restype = wintypes.BOOL
        _user32.CloseClipboard.argtypes = ()
        _user32.CloseClipboard.restype = wintypes.BOOL
        _user32.EmptyClipboard.argtypes = ()
        _user32.EmptyClipboard.restype = wintypes.BOOL
        _user32.GetClipboardData.argtypes = (wintypes.UINT,)
        _user32.GetClipboardData.restype = wintypes.HANDLE
        _user32.SetClipboardData.argtypes = (wintypes.UINT, wintypes.HANDLE)
        _user32.SetClipboardData.restype = wintypes.HANDLE
        _user32.IsClipboardFormatAvailable.argtypes = (wintypes.UINT,)
        _user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
        _user32.GetClipboardSequenceNumber.argtypes = ()
        _user32.GetClipboardSequenceNumber.restype = wintypes.DWORD

        _kernel32.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
        _kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        _kernel32.GlobalLock.argtypes = (wintypes.HGLOBAL,)
        _kernel32.GlobalLock.restype = ctypes.c_void_p
        _kernel32.GlobalUnlock.argtypes = (wintypes.HGLOBAL,)
        _kernel32.GlobalUnlock.restype = wintypes.BOOL
        _kernel32.GlobalFree.argtypes = (wintypes.HGLOBAL,)
        _kernel32.GlobalFree.restype = wintypes.HGLOBAL

        _shell32.DragQueryFileW.argtypes = (wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT)
        _shell32.DragQueryFileW.restype = wintypes.UINT
    return _user32, _kernel32, _shell32


def _open(retries: int = 8, delay: float = 0.02) -> bool:
    user32, _, _ = _dlls()
    for _ in range(max(1, retries)):
        if user32.OpenClipboard(None):
            return True
        time.sleep(delay)
    return False


def sequence_number() -> int:
    if not IS_WINDOWS:
        return 0
    user32, _, _ = _dlls()
    return int(user32.GetClipboardSequenceNumber())


def read_text() -> Optional[str]:
    """读取剪贴板文本；没有文本时返回 None。"""
    if not IS_WINDOWS:
        return None
    user32, kernel32, _ = _dlls()
    if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
        return None
    if not _open():
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def write_text(text: str) -> bool:
    if not IS_WINDOWS:
        return False
    user32, kernel32, _ = _dlls()
    if not _open():
        return False
    try:
        user32.EmptyClipboard()
        data = (text or "") + "\0"
        size = len(data) * ctypes.sizeof(ctypes.c_wchar)
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
        if not handle:
            return False
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            kernel32.GlobalFree(handle)
            return False
        try:
            ctypes.memmove(ptr, ctypes.create_unicode_buffer(data), size)
        finally:
            kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            return False
        return True
    finally:
        user32.CloseClipboard()


def read_files() -> List[str]:
    """读取剪贴板中的文件路径列表（CF_HDROP）。"""
    if not IS_WINDOWS:
        return []
    user32, _, shell32 = _dlls()
    if not user32.IsClipboardFormatAvailable(CF_HDROP):
        return []
    if not _open():
        return []
    try:
        handle = user32.GetClipboardData(CF_HDROP)
        if not handle:
            return []
        count = int(shell32.DragQueryFileW(handle, 0xFFFFFFFF, None, 0))
        out: List[str] = []
        for index in range(count):
            buf = ctypes.create_unicode_buffer(4096)
            length = int(shell32.DragQueryFileW(handle, index, buf, 4096))
            if length:
                out.append(buf.value)
        return out
    finally:
        user32.CloseClipboard()


def write_files(paths: List[str]) -> bool:
    """把文件列表写入剪贴板（之后可在资源管理器/编辑器里直接粘贴）。"""
    if not IS_WINDOWS or not paths:
        return False
    user32, kernel32, _ = _dlls()
    if not _open():
        return False
    try:
        user32.EmptyClipboard()
        joined = "\0".join(paths) + "\0\0"
        payload = joined.encode("utf-16-le")
        # DROPFILES: pFiles(DWORD) + pt(POINT) + fNC(BOOL) + fWide(BOOL) = 20 字节
        header = ctypes.create_string_buffer(20)
        dwords = ctypes.cast(header, ctypes.POINTER(wintypes.DWORD))
        dwords[0] = 20  # pFiles：数据区相对结构体起始的偏移
        dwords[4] = 1   # fWide：路径为 UTF-16
        blob = header.raw + payload
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(blob))
        if not handle:
            return False
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            kernel32.GlobalFree(handle)
            return False
        try:
            ctypes.memmove(ptr, blob, len(blob))
        finally:
            kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_HDROP, handle):
            kernel32.GlobalFree(handle)
            return False
        return True
    finally:
        user32.CloseClipboard()


def snapshot() -> Tuple[Optional[str], List[str]]:
    """一次性读取文本与文件列表（减少开关剪贴板次数）。"""
    text = read_text()
    files = read_files()
    return text, files


class ClipboardWatcher:
    """轮询剪贴板变化；变化时回调 ``on_change(text, files)``。"""

    def __init__(
        self,
        on_change: Callable[[Optional[str], List[str]], None],
        interval: float = 0.45,
    ) -> None:
        self._on_change = on_change
        self.interval = interval
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._last_seq = sequence_number()
        self._suppress_until = 0.0
        self._last_text: Optional[str] = None
        self._last_files: List[str] = []
        self.changes = 0

    def suppress(self, seconds: float = 1.2) -> None:
        """接下来一段时间内的变化视为「自己写入」，不再回传。"""
        self._suppress_until = time.monotonic() + seconds

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._last_seq = sequence_number()
        self._thread = threading.Thread(target=self._loop, name="clipboard-watch", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._stop.wait(self.interval)
            if self._stop.is_set():
                break
            try:
                self.poll()
            except Exception as exc:  # noqa: BLE001
                print(f"[clipboard] 轮询异常: {exc}")

    def poll(self) -> bool:
        seq = sequence_number()
        if seq == self._last_seq:
            return False
        self._last_seq = seq
        if time.monotonic() < self._suppress_until:
            return False
        text, files = snapshot()
        if text == self._last_text and files == self._last_files:
            return False
        self._last_text = text
        self._last_files = list(files)
        self.changes += 1
        self._on_change(text, files)
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(1.0)
        self._thread = None


# --------------------------------------------------------------------------- #
# 后端适配（真实 / 测试替身）
# --------------------------------------------------------------------------- #
class WinClipboard:
    """真实系统剪贴板。"""

    name = "win32"

    def sequence_number(self) -> int:
        return sequence_number()

    def read(self):
        return snapshot()

    def write_text(self, text: str) -> bool:
        return write_text(text)

    def write_files(self, paths: List[str]) -> bool:
        return write_files(paths)


class FakeClipboard:
    """内存剪贴板（测试/压测用）。"""

    name = "fake"

    def __init__(self) -> None:
        self.text: Optional[str] = None
        self.files: List[str] = []
        self._seq = 1
        self._lock = threading.RLock()
        self.writes = 0

    def sequence_number(self) -> int:
        with self._lock:
            return self._seq

    def read(self):
        with self._lock:
            return self.text, list(self.files)

    def write_text(self, text: str) -> bool:
        with self._lock:
            self.text = text
            self.files = []
            self._seq += 1
            self.writes += 1
        return True

    def write_files(self, paths: List[str]) -> bool:
        with self._lock:
            self.files = list(paths)
            self.text = None
            self._seq += 1
            self.writes += 1
        return True

    # ---- 模拟用户复制 ---- #
    def set_text(self, text: str) -> None:
        with self._lock:
            self.text = text
            self.files = []
            self._seq += 1

    def set_files(self, paths: List[str]) -> None:
        with self._lock:
            self.files = list(paths)
            self.text = None
            self._seq += 1
