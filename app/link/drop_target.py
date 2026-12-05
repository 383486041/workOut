# -*- coding: utf-8 -*-
"""OLE 拖放目标（IDropTarget）—— 实现「把文件拖到屏幕边缘即跨设备发送」的关键。

原理
----
Windows 的 OLE 拖放会在 **拖动过程中** 不断查询「光标下方的窗口是否实现了
``IDropTarget``」（通过 ``RegisterDragDrop`` 写入的窗口属性）。
因此只要我们在拖动开始后：

1. 在屏幕边缘显示一个置顶的「传送门」窗口；
2. 对它调用 ``RegisterDragDrop`` 注册本模块的 ``IDropTarget``；

那么当用户松手时，资源管理器就会把 ``IDataObject``（含 ``CF_HDROP`` 文件列表）
交给我们的 ``Drop`` 方法 —— 我们据此拿到被拖拽的文件路径并开始跨设备传输。

实现方式：纯 ctypes 手工构造 COM 对象（vtable + 函数指针），不依赖 pywin32。
"""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from typing import Callable, List, Optional, Tuple

IS_WINDOWS = sys.platform == "win32"

HRESULT = ctypes.c_long
S_OK = 0
S_FALSE = 1
E_NOINTERFACE = -2147467262          # 0x80004002
E_INVALIDARG = -2147024809           # 0x80070057

DROPEFFECT_NONE = 0
DROPEFFECT_COPY = 1
DROPEFFECT_MOVE = 2
DROPEFFECT_LINK = 4

DVASPECT_CONTENT = 1
TYMED_HGLOBAL = 1
CF_HDROP = 15
CF_UNICODETEXT = 13


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(text: str) -> GUID:
    text = text.strip("{}")
    parts = text.split("-")
    data4 = bytes.fromhex(parts[3] + parts[4])  # 2 + 6 = 8 字节
    return GUID(
        int(parts[0], 16),
        int(parts[1], 16),
        int(parts[2], 16),
        (ctypes.c_ubyte * 8)(*data4),
    )


def _guid_bytes(value: GUID) -> bytes:
    return ctypes.string_at(ctypes.byref(value), ctypes.sizeof(GUID))


IID_IUNKNOWN = _guid("{00000000-0000-0000-C000-000000000046}")
IID_IDROPTARGET = _guid("{00000122-0000-0000-C000-000000000046}")
_IID_IUNKNOWN_B = _guid_bytes(IID_IUNKNOWN)
_IID_IDROPTARGET_B = _guid_bytes(IID_IDROPTARGET)


class POINTL(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class FORMATETC(ctypes.Structure):
    _fields_ = [
        ("cfFormat", wintypes.WORD),
        ("ptd", ctypes.c_void_p),
        ("dwAspect", wintypes.DWORD),
        ("lindex", ctypes.c_long),
        ("tymed", wintypes.DWORD),
    ]


class STGMEDIUM(ctypes.Structure):
    _fields_ = [
        ("tymed", wintypes.DWORD),
        ("hGlobal", ctypes.c_void_p),
        ("pUnkForRelease", ctypes.c_void_p),
    ]


# ---- vtable 函数原型 ------------------------------------------------------- #
QI_FN = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))
ADDREF_FN = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
RELEASE_FN = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
DRAGENTER_FN = ctypes.WINFUNCTYPE(
    HRESULT, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, POINTL, ctypes.POINTER(wintypes.DWORD)
)
DRAGOVER_FN = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, wintypes.DWORD, POINTL, ctypes.POINTER(wintypes.DWORD))
DRAGLEAVE_FN = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p)
DROP_FN = ctypes.WINFUNCTYPE(
    HRESULT, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, POINTL, ctypes.POINTER(wintypes.DWORD)
)
GETDATA_FN = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, ctypes.POINTER(FORMATETC), ctypes.POINTER(STGMEDIUM))
QUERYGETDATA_FN = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, ctypes.POINTER(FORMATETC))


class DropTargetVtbl(ctypes.Structure):
    _fields_ = [
        ("QueryInterface", QI_FN),
        ("AddRef", ADDREF_FN),
        ("Release", RELEASE_FN),
        ("DragEnter", DRAGENTER_FN),
        ("DragOver", DRAGOVER_FN),
        ("DragLeave", DRAGLEAVE_FN),
        ("Drop", DROP_FN),
    ]


class DropTargetObject(ctypes.Structure):
    _fields_ = [("lpVtbl", ctypes.POINTER(DropTargetVtbl))]


_ole32 = None
_shell32 = None
_kernel32 = None


def _dlls():
    global _ole32, _shell32, _kernel32
    if _ole32 is None:
        _ole32 = ctypes.WinDLL("ole32", use_last_error=True)
        _shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _ole32.RegisterDragDrop.argtypes = (wintypes.HWND, ctypes.c_void_p)
        _ole32.RegisterDragDrop.restype = HRESULT
        _ole32.RevokeDragDrop.argtypes = (wintypes.HWND,)
        _ole32.RevokeDragDrop.restype = HRESULT
        _ole32.OleInitialize.argtypes = (ctypes.c_void_p,)
        _ole32.OleInitialize.restype = HRESULT
        _ole32.OleUninitialize.argtypes = ()
        _ole32.OleUninitialize.restype = None
        _ole32.ReleaseStgMedium.argtypes = (ctypes.POINTER(STGMEDIUM),)
        _ole32.ReleaseStgMedium.restype = None
        _ole32.OleGetClipboard.argtypes = (ctypes.POINTER(ctypes.c_void_p),)
        _ole32.OleGetClipboard.restype = HRESULT
        _shell32.DragQueryFileW.argtypes = (wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT)
        _shell32.DragQueryFileW.restype = wintypes.UINT
        _kernel32.GlobalLock.argtypes = (wintypes.HGLOBAL,)
        _kernel32.GlobalLock.restype = ctypes.c_void_p
        _kernel32.GlobalUnlock.argtypes = (wintypes.HGLOBAL,)
        _kernel32.GlobalUnlock.restype = wintypes.BOOL
    return _ole32, _shell32, _kernel32


def _as_void_p(value) -> ctypes.c_void_p:  # noqa: ANN001
    """把 int / c_void_p 统一成 c_void_p（ctypes.c_void_p 不能直接包另一个 c_void_p）。"""
    if isinstance(value, ctypes.c_void_p):
        return value
    return ctypes.c_void_p(value)


def _vtable_method(obj_ptr, index: int, prototype):  # noqa: ANN001
    """取出 COM 对象 vtable 中第 ``index`` 个方法并套上 ``prototype``。"""
    vtbl = ctypes.cast(_as_void_p(obj_ptr), ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))
    return prototype(vtbl.contents[index])


# --------------------------------------------------------------------------- #
# IDataObject 读取
# --------------------------------------------------------------------------- #
def read_files(data_obj) -> List[str]:  # noqa: ANN001
    """从 ``IDataObject`` 读取 ``CF_HDROP`` 文件路径列表。"""
    if not IS_WINDOWS or not data_obj:
        return []
    ole32, shell32, _ = _dlls()
    fmt = FORMATETC(cfFormat=CF_HDROP, ptd=None, dwAspect=DVASPECT_CONTENT, lindex=-1, tymed=TYMED_HGLOBAL)
    medium = STGMEDIUM()
    try:
        get_data = _vtable_method(data_obj, 3, GETDATA_FN)
    except Exception:  # noqa: BLE001
        return []
    hr = get_data(_as_void_p(data_obj), ctypes.byref(fmt), ctypes.byref(medium))
    if hr != S_OK:
        return []
    out: List[str] = []
    try:
        handle = medium.hGlobal
        if medium.tymed != TYMED_HGLOBAL or not handle:
            return []
        count = int(shell32.DragQueryFileW(handle, 0xFFFFFFFF, None, 0))
        for index in range(count):
            buf = ctypes.create_unicode_buffer(4096)
            length = int(shell32.DragQueryFileW(handle, index, buf, 4096))
            if length:
                out.append(buf.value)
    finally:
        ole32.ReleaseStgMedium(ctypes.byref(medium))
    return out


def read_text(data_obj) -> Optional[str]:  # noqa: ANN001
    """从 ``IDataObject`` 读取 ``CF_UNICODETEXT`` 文本。"""
    if not IS_WINDOWS or not data_obj:
        return None
    ole32, _, kernel32 = _dlls()
    fmt = FORMATETC(cfFormat=CF_UNICODETEXT, ptd=None, dwAspect=DVASPECT_CONTENT, lindex=-1, tymed=TYMED_HGLOBAL)
    medium = STGMEDIUM()
    try:
        get_data = _vtable_method(data_obj, 3, GETDATA_FN)
    except Exception:  # noqa: BLE001
        return None
    hr = get_data(_as_void_p(data_obj), ctypes.byref(fmt), ctypes.byref(medium))
    if hr != S_OK:
        return None
    try:
        handle = medium.hGlobal
        if medium.tymed != TYMED_HGLOBAL or not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        ole32.ReleaseStgMedium(ctypes.byref(medium))


def extract(data_obj) -> Tuple[List[str], Optional[str]]:  # noqa: ANN001
    """一次取出文件列表与文本（优先文件）。"""
    files = read_files(data_obj)
    text = None if files else read_text(data_obj)
    return files, text


def clipboard_data_object():  # noqa: ANN201
    """获取当前系统剪贴板的 ``IDataObject``（测试/兜底用）。返回指针或 None。"""
    if not IS_WINDOWS:
        return None
    ole32, _, _ = _dlls()
    ole32.OleInitialize(None)
    ptr = ctypes.c_void_p()
    if ole32.OleGetClipboard(ctypes.byref(ptr)) != S_OK:
        return None
    return ptr


def extract_from_clipboard() -> Tuple[List[str], Optional[str]]:
    obj = clipboard_data_object()
    if not obj:
        return [], None
    try:
        return extract(obj)
    finally:
        try:
            release = _vtable_method(obj, 2, RELEASE_FN)
            release(_as_void_p(obj))
        except Exception:  # noqa: BLE001
            pass


# --------------------------------------------------------------------------- #
# IDropTarget 实现
# --------------------------------------------------------------------------- #
class DropTarget:
    """可注册到任意 HWND 的拖放目标。

    回调签名：``on_drop(files: list[str], text: str | None)``。
    """

    def __init__(
        self,
        on_drop: Callable[[List[str], Optional[str]], None],
        on_enter: Optional[Callable[[], None]] = None,
        on_over: Optional[Callable[[], None]] = None,
        on_leave: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_drop = on_drop
        self._on_enter = on_enter
        self._on_over = on_over
        self._on_leave = on_leave
        self._refcount = 1
        self._lock = threading.RLock()
        self.drag_active = False
        self.drop_count = 0
        self.enter_count = 0

        # 注意：这些对象必须被强引用，否则函数指针会在回调时失效
        self._vtbl = DropTargetVtbl(
            QueryInterface=QI_FN(self._query_interface),
            AddRef=ADDREF_FN(self._add_ref),
            Release=RELEASE_FN(self._release),
            DragEnter=DRAGENTER_FN(self._drag_enter),
            DragOver=DRAGOVER_FN(self._drag_over),
            DragLeave=DRAGLEAVE_FN(self._drag_leave),
            Drop=DROP_FN(self._drop),
        )
        self._object = DropTargetObject()
        self._object.lpVtbl = ctypes.pointer(self._vtbl)
        self._pointer = ctypes.cast(ctypes.pointer(self._object), ctypes.c_void_p)

    # ---- 注册 ------------------------------------------------------------ #
    def register(self, hwnd: int) -> bool:
        """把拖放目标注册到窗口（必须在已 ``OleInitialize`` 的线程上调用）。"""
        if not IS_WINDOWS:
            return False
        ole32, _, _ = _dlls()
        ole32.OleInitialize(None)  # 重复初始化返回 S_FALSE，属正常
        hr = ole32.RegisterDragDrop(wintypes.HWND(int(hwnd)), self._pointer)
        if hr == S_OK:
            return True
        print(f"[drop_target] RegisterDragDrop 失败 hr=0x{hr & 0xFFFFFFFF:08X}")
        return False

    @staticmethod
    def revoke(hwnd: int) -> None:
        if not IS_WINDOWS:
            return
        ole32, _, _ = _dlls()
        try:
            ole32.RevokeDragDrop(wintypes.HWND(int(hwnd)))
        except Exception:  # noqa: BLE001
            pass

    # ---- IUnknown -------------------------------------------------------- #
    def _query_interface(self, _this, riid, ppv):  # noqa: ANN001
        try:
            iid = _guid_bytes(riid.contents)
        except Exception:  # noqa: BLE001
            ppv[0] = None
            return E_NOINTERFACE
        if iid in (_IID_IUNKNOWN_B, _IID_IDROPTARGET_B):
            ppv[0] = ctypes.cast(self._pointer, ctypes.c_void_p).value
            self._add_ref(_this)
            return S_OK
        ppv[0] = None
        return E_NOINTERFACE

    def _add_ref(self, _this) -> int:  # noqa: ANN001
        with self._lock:
            self._refcount += 1
            return self._refcount

    def _release(self, _this) -> int:  # noqa: ANN001
        with self._lock:
            self._refcount = max(1, self._refcount - 1)
            return self._refcount

    # ---- IDropTarget ----------------------------------------------------- #
    def _drag_enter(self, _this, data_obj, _key_state, _pt, effect):  # noqa: ANN001
        self.drag_active = True
        self.enter_count += 1
        if effect:
            effect[0] = DROPEFFECT_COPY
        if self._on_enter:
            try:
                self._on_enter()
            except Exception:  # noqa: BLE001
                pass
        return S_OK

    def _drag_over(self, _this, _key_state, _pt, effect):  # noqa: ANN001
        if effect:
            effect[0] = DROPEFFECT_COPY
        if self._on_over:
            try:
                self._on_over()
            except Exception:  # noqa: BLE001
                pass
        return S_OK

    def _drag_leave(self, _this):  # noqa: ANN001
        self.drag_active = False
        if self._on_leave:
            try:
                self._on_leave()
            except Exception:  # noqa: BLE001
                pass
        return S_OK

    def _drop(self, _this, data_obj, _key_state, _pt, effect):  # noqa: ANN001
        self.drag_active = False
        self.drop_count += 1
        if effect:
            effect[0] = DROPEFFECT_COPY
        try:
            files, text = extract(data_obj)
            if self._on_drop:
                self._on_drop(files, text)
        except Exception as exc:  # noqa: BLE001
            print(f"[drop_target] Drop 处理异常: {exc}")
        return S_OK

    # ---- 直接调用（测试用） ---------------------------------------------- #
    @property
    def vtbl(self) -> DropTargetVtbl:
        """真实的 vtable 结构（测试/调试用）。"""
        return self._vtbl

    @property
    def pointer(self) -> ctypes.c_void_p:
        """指向 COM 对象的指针（``IUnknown*``）。"""
        return self._pointer

    def simulate_drop(self, data_obj) -> None:  # noqa: ANN001
        files, text = extract(data_obj)
        if self._on_drop:
            self._on_drop(files, text)
