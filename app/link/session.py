# -*- coding: utf-8 -*-
"""会话状态机：把「本机输入 / 网络 / 对端输入」三件事编排起来。

三种模式
--------
``LOCAL``    本机光标自由活动；持续监听「顶到边缘」以切换到对端。
``FORWARD``  本机键鼠被吞掉并转发给对端（本机用户正在操作对端）。
``INJECT``   接收对端转发来的事件并注入本机；本机物理输入被忽略（Esc 可夺回控制）。

关键实现细节
------------
* **绝对坐标传输**：转发端在「对端屏幕坐标系」里维护一个虚拟光标，
  注入端用 ``MOUSEEVENTF_ABSOLUTE`` 精确落点 —— 不受指针加速影响，也不会漂移。
* **锚点增量**：``FORWARD`` 模式下我们吞掉本机鼠标移动事件，此时系统光标停在锚点不动，
  因此「事件坐标 − 锚点」就是用户的真实物理位移（比相邻事件做差更可靠）。
* **拖拽识别**：左键按下 + 顶到边缘 → 不切换设备，而是发出 ``edge_drag`` 事件，
  由 UI 层在边缘显示「传送门」并注册 OLE 拖放目标，实现跨设备拖文件。
* **安全阀**：被控端（``INJECT``）按 ``Esc`` 立即夺回控制权。
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.link import protocol as proto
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
from app.link.files import FileTransferManager
from app.link.hooks import BUTTON, MOVE, VK_ESCAPE, WHEEL, InputBackend, KeyEvent, MouseEvent
from app.link.transport import Connection, EventBus


class Mode:
    LOCAL = "local"
    FORWARD = "forward"
    INJECT = "inject"


class LinkSession:
    """一条跨屏会话（主控/从机共用）。"""

    def __init__(
        self,
        *,
        events: EventBus,
        backend: InputBackend,
        files: FileTransferManager,
        clipboard: Any = None,
        device_name: str = "PC",
        device_id: str = "",
        side: str = "right",
        share_mouse: bool = True,
        share_keyboard: bool = True,
        share_clipboard: bool = True,
        share_files: bool = True,
        dwell_ms: int = 110,
        edge_px: int = 2,
        require_pin: bool = False,
        pin: str = "",
        app_version: str = "",
        clock_ms: Optional[Callable[[], int]] = None,
        housekeeping_ms: int = 30,
        clipboard_interval_ms: int = 450,
        start_threads: bool = True,
    ) -> None:
        self._events = events
        self._backend = backend
        self._files = files
        self._clipboard = clipboard
        self.device_name = device_name
        self.device_id = device_id
        self.app_version = app_version

        self._side = normalize_side(side)
        self.share_mouse = share_mouse
        self.share_keyboard = share_keyboard
        self.share_clipboard = share_clipboard
        self.share_files = share_files
        self.require_pin = require_pin
        self.pin = pin
        self.dwell_ms = max(0, int(dwell_ms))
        self.edge_px = max(1, int(edge_px))
        self._now_ms = clock_ms or (lambda: int(time.monotonic() * 1000))

        self._lock = threading.RLock()
        self._mode = Mode.LOCAL
        self._conn: Optional[Connection] = None
        self._role = "host"
        self._handshake_done = False
        self._peer: Optional[Dict[str, Any]] = None
        self._my_rect: Rect = self._backend.screen()
        self._peer_rect: Rect = Rect(0, 0, 1920, 1080)
        self._peer_entry_side = opposite(self._side)
        self._peer_cursor: List[int] = [0, 0]
        self._anchor: Tuple[int, int] = (0, 0)
        self._last_local: Tuple[int, int] = self._backend.cursor()
        self._left_down = False
        self._drag_armed = False

        self._detector = EdgeDetector(self.dwell_ms, self.edge_px)
        self._exit_detector = EdgeDetector(self.dwell_ms, self.edge_px)
        self._edge_push_at: Optional[int] = None
        self._last_outward_push = 0
        self._exit_push_at: Optional[int] = None
        self._last_exit_push = 0

        self._pressed_keys: set = set()
        self._pressed_buttons: set = set()
        self._forwarded_keys: set = set()
        self._forwarded_buttons: set = set()

        self._clip_seq = 0
        self._clip_suppress_until = 0.0
        self._last_clip_text: Optional[str] = None
        self._last_clip_files: List[str] = []
        self._clipboard_interval_ms = max(100, int(clipboard_interval_ms))

        self._housekeeping_ms = max(10, int(housekeeping_ms))
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._started = False
        self._last_screen_refresh = 0

        # 统计
        self.forwarded_moves = 0
        self.forwarded_buttons = 0
        self.forwarded_keys = 0
        self.injected_moves = 0
        self.injected_buttons = 0
        self.injected_keys = 0
        self.switches = 0

        if start_threads:
            self.start()

    # ------------------------------------------------------------------ #
    # 生命周期
    # ------------------------------------------------------------------ #
    def start(self) -> None:
        if self._started:
            return
        self._started = True
        self._stop.clear()
        self.start_hooks()
        self._thread = threading.Thread(target=self._housekeeping, name="link-housekeeping", daemon=True)
        self._thread.start()

    def start_hooks(self) -> None:
        """只启动输入后端（钩子），不启动后台线程 —— 供测试精确控制时序。"""
        self._backend.start(self._on_mouse, self._on_key)

    def shutdown(self) -> None:
        self._stop.set()
        try:
            self._backend.stop()
        except Exception:  # noqa: BLE001
            pass
        conn = self._conn
        if conn is not None:
            try:
                conn.send_json(proto.bye("shutdown"))
            except Exception:  # noqa: BLE001
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(1.0)
        self._started = False

    # ------------------------------------------------------------------ #
    # 连接与握手
    # ------------------------------------------------------------------ #
    def attach(self, conn: Connection, *, role: str) -> None:
        """接管一条新连接并开始握手。"""
        with self._lock:
            self._conn = conn
            self._role = role
            self._handshake_done = False
        if role == "client":
            conn.send_json(
                proto.hello(
                    role="client",
                    name=self.device_name,
                    device_id=self.device_id,
                    screen=self._my_rect.to_dict(),
                    pin=self.pin,
                    version=self.app_version,
                )
            )
        self._events.emit("handshake_started", role=role)

    def detach(self, reason: str = "") -> None:
        with self._lock:
            had_peer = self._peer is not None
            self._conn = None
            self._peer = None
            self._handshake_done = False
            if self._mode != Mode.LOCAL:
                self._mode = Mode.LOCAL
            self._release_injected()
            self._forwarded_keys.clear()
            self._forwarded_buttons.clear()
            self._edge_push_at = None
            self._exit_push_at = None
            self._drag_armed = False
            self._left_down = False
        if had_peer:
            self._events.emit("disconnected", reason=reason)
            self._events.emit("mode_changed", mode=Mode.LOCAL, reason=reason)

    @property
    def connected(self) -> bool:
        conn = self._conn
        return bool(self._handshake_done and conn is not None and not conn.closed and self._peer)

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def peer(self) -> Optional[Dict[str, Any]]:
        return dict(self._peer) if self._peer else None

    @property
    def side(self) -> str:
        return self._side

    def set_side(self, side: str) -> None:
        with self._lock:
            self._side = normalize_side(side)
            self._peer_entry_side = opposite(self._side)

    def set_shares(self, **kwargs: bool) -> None:
        for key in ("share_mouse", "share_keyboard", "share_clipboard", "share_files"):
            if key in kwargs:
                setattr(self, key, bool(kwargs[key]))

    def set_dwell(self, dwell_ms: int, edge_px: int = 2) -> None:
        self.dwell_ms = max(0, int(dwell_ms))
        self.edge_px = max(1, int(edge_px))
        self._detector = EdgeDetector(self.dwell_ms, self.edge_px)
        self._exit_detector = EdgeDetector(self.dwell_ms, self.edge_px)

    def stats(self) -> Dict[str, Any]:
        conn = self._conn
        data = {
            "mode": self._mode,
            "side": self._side,
            "peer": self.peer,
            "forwarded_moves": self.forwarded_moves,
            "forwarded_buttons": self.forwarded_buttons,
            "forwarded_keys": self.forwarded_keys,
            "injected_moves": self.injected_moves,
            "injected_buttons": self.injected_buttons,
            "injected_keys": self.injected_keys,
            "switches": self.switches,
        }
        if conn is not None:
            data["conn"] = conn.stats()
        return data

    # ------------------------------------------------------------------ #
    # 帧处理
    # ------------------------------------------------------------------ #
    def on_frame(self, msg_type: int, payload: bytes) -> None:
        if msg_type == proto.T_JSON:
            try:
                message = json.loads(payload.decode("utf-8"))
            except Exception:  # noqa: BLE001
                return
            if isinstance(message, dict):
                self._handle_json(message)
        elif msg_type == proto.T_MOUSE:
            try:
                x, y = proto.decode_mouse(payload)
            except Exception:  # noqa: BLE001
                return
            self._handle_mouse_frame(x, y)
        elif msg_type == proto.T_BINARY:
            try:
                transfer_id, index, data = proto.decode_chunk(payload)
            except Exception:  # noqa: BLE001
                return
            self._files.handle_chunk(transfer_id, index, data)

    def _handle_json(self, message: Dict[str, Any]) -> None:
        kind = message.get("t")
        if kind == "hello":
            self._on_hello(message)
            return
        if kind == "hello_ack":
            self._on_hello_ack(message)
            return
        if not self._handshake_done:
            return
        if kind == "enter":
            self._on_enter(message)
        elif kind == "leave":
            self._on_peer_leave()
        elif kind == "grab":
            self._on_peer_grab()
        elif kind == "release_all":
            with self._lock:
                self._release_injected()
        elif kind == "mb":
            self._inject_button(int(message.get("b", 0)), bool(message.get("d")))
        elif kind == "wh":
            self._backend.inject_wheel(int(message.get("dx", 0)), int(message.get("dy", 0)))
        elif kind == "key":
            self._inject_key(
                int(message.get("vk", 0)),
                int(message.get("scan", 0)),
                int(message.get("f", 0)),
                bool(message.get("d")),
            )
        elif kind == "clip":
            self._on_clip(message)
        elif kind == "bye":
            self.detach(str(message.get("reason") or "peer bye"))
        elif isinstance(kind, str) and kind.startswith("file_"):
            self._files.handle_message(message)

    # ---- 握手 ------------------------------------------------------------ #
    def _reject(self, reason: str, close_reason: str) -> None:
        """拒绝握手：先回消息，稍等片刻再断开，确保对端能读到拒绝原因。"""
        conn = self._conn
        if conn is None:
            return
        conn.send_json(proto.hello_ack(ok=False, reason=reason))
        self._events.emit("handshake_failed", reason=reason)
        timer = threading.Timer(0.3, lambda: conn.close(close_reason))
        timer.daemon = True
        timer.start()

    def _on_hello(self, message: Dict[str, Any]) -> None:
        conn = self._conn
        if conn is None:
            return
        if int(message.get("v", 0)) != proto.PROTOCOL_VERSION:
            self._reject("version", "protocol version mismatch")
            return
        if self._peer is not None and self._handshake_done:
            self._reject("busy", "busy")
            return
        if self.require_pin and str(message.get("pin", "")) != self.pin:
            self._reject("bad_pin", "bad pin")
            return
        self._peer = {
            "id": str(message.get("id") or ""),
            "name": str(message.get("name") or conn.peer[0]),
            "ip": conn.peer[0],
            "app": str(message.get("app") or ""),
        }
        self._peer_rect = Rect.from_dict(message.get("screen"))
        self._peer_entry_side = opposite(self._side)
        self._handshake_done = True
        conn.send_json(
            proto.hello_ack(
                ok=True,
                name=self.device_name,
                device_id=self.device_id,
                screen=self._my_rect.to_dict(),
                side=self._side,
                version=self.app_version,
            )
        )
        self._events.emit("connected", peer=dict(self._peer), role="host")

    def _on_hello_ack(self, message: Dict[str, Any]) -> None:
        conn = self._conn
        if conn is None:
            return
        if not message.get("ok"):
            reason = str(message.get("reason") or "rejected")
            self._events.emit("handshake_failed", reason=reason)
            conn.close(reason)
            return
        self._peer = {
            "id": str(message.get("id") or ""),
            "name": str(message.get("name") or conn.peer[0]),
            "ip": conn.peer[0],
            "app": str(message.get("app") or ""),
        }
        self._peer_rect = Rect.from_dict(message.get("screen"))
        # 主控告诉我「它认为对端在我屏幕的哪一侧」，我取反即得对端在我屏幕的哪一侧
        self.set_side(opposite(normalize_side(str(message.get("side") or "right"))))
        self._handshake_done = True
        self._events.emit("connected", peer=dict(self._peer), role="client")

    # ------------------------------------------------------------------ #
    # 模式切换
    # ------------------------------------------------------------------ #
    def _enter_forward(self, x: int, y: int) -> None:
        conn = self._conn
        with self._lock:
            if self._mode != Mode.LOCAL or conn is None or self._peer is None:
                return
            self._mode = Mode.FORWARD
            self._anchor = (int(x), int(y))
            self._peer_entry_side = opposite(self._side)
            pos = edge_position(self._my_rect, int(x), int(y), self._side)
            self._peer_cursor = list(entry_point(self._peer_rect, self._peer_entry_side, pos))
            self._detector.arm_cooldown(self._now_ms())
            self._exit_detector.reset()
            self._edge_push_at = None
            self._exit_push_at = None
            self.switches += 1
            target = list(self._peer_cursor)
        conn.send_json(proto.release_all())
        conn.send_json(proto.enter(self._peer_entry_side, pos, self.device_id))
        conn.send_mouse(target[0], target[1])
        self._events.emit("mode_changed", mode=Mode.FORWARD, peer=self.peer)

    def _leave_forward(self, reason: str = "edge") -> None:
        conn = self._conn
        with self._lock:
            if self._mode != Mode.FORWARD:
                return
            self._mode = Mode.LOCAL
            pos = edge_position(self._peer_rect, self._peer_cursor[0], self._peer_cursor[1], self._peer_entry_side)
            x, y = entry_point(self._my_rect, self._side, pos)
            self._forwarded_keys.clear()
            self._forwarded_buttons.clear()
            self._exit_push_at = None
        try:
            self._backend.warp(x, y)
        except Exception:  # noqa: BLE001
            pass
        self._last_local = (x, y)
        self._detector.arm_cooldown(self._now_ms())
        if conn is not None:
            conn.send_json(proto.release_all())
            conn.send_json(proto.leave())
        self._events.emit("mode_changed", mode=Mode.LOCAL, reason=reason)

    def _on_enter(self, message: Dict[str, Any]) -> None:
        side = normalize_side(str(message.get("side") or "left"))
        pos = float(message.get("pos", 0.5) or 0.5)
        with self._lock:
            if self._mode == Mode.FORWARD:
                # 对端先发制人：让出控制权
                self._mode = Mode.LOCAL
            self._mode = Mode.INJECT
            self._release_injected()
            self._left_down = False
            self._drag_armed = False
            self._edge_push_at = None
            self.switches += 1
            x, y = entry_point(self._my_rect, side, pos)
        self._backend.inject_move(x, y)
        self.injected_moves += 1
        self._events.emit("mode_changed", mode=Mode.INJECT, peer=self.peer)

    def _on_peer_leave(self) -> None:
        with self._lock:
            if self._mode != Mode.INJECT:
                return
            self._mode = Mode.LOCAL
            self._release_injected()
        self._events.emit("mode_changed", mode=Mode.LOCAL, reason="peer_left")

    def _on_peer_grab(self) -> None:
        """对端夺回控制权：若我正在转发，立即回到本机。"""
        with self._lock:
            if self._mode != Mode.FORWARD:
                return
            self._mode = Mode.LOCAL
            self._forwarded_keys.clear()
            self._forwarded_buttons.clear()
        self._detector.arm_cooldown(self._now_ms())
        self._events.emit("mode_changed", mode=Mode.LOCAL, reason="peer_grab")

    def _grab_back(self) -> None:
        conn = self._conn
        with self._lock:
            if self._mode != Mode.INJECT:
                return
            self._mode = Mode.LOCAL
            self._release_injected()
        if conn is not None:
            conn.send_json(proto.grab())
        self._events.emit("mode_changed", mode=Mode.LOCAL, reason="grab")

    def request_grab(self) -> None:
        """对外暴露：主动夺回控制权。"""
        if self._mode == Mode.INJECT:
            self._grab_back()
        elif self._mode == Mode.FORWARD:
            self._leave_forward("manual")

    # ------------------------------------------------------------------ #
    # 本机输入（钩子回调，必须快）
    # ------------------------------------------------------------------ #
    def _on_mouse(self, event: MouseEvent) -> bool:
        if event.injected:
            return False
        mode = self._mode
        if mode == Mode.LOCAL:
            self._local_mouse(event)
            return False
        if mode == Mode.FORWARD:
            self._forward_mouse(event)
            return True
        return True  # INJECT：吞掉本机鼠标

    def _on_key(self, event: KeyEvent) -> bool:
        if event.injected:
            return False
        mode = self._mode
        if mode == Mode.LOCAL:
            return False
        if mode == Mode.INJECT:
            if event.vk == VK_ESCAPE and event.down:
                self._grab_back()
            return True
        conn = self._conn
        if conn is None:
            return True
        if self.share_keyboard:
            conn.send_json(proto.key(event.vk, event.scan, event.flags, event.down))
            self.forwarded_keys += 1
            if event.down:
                self._forwarded_keys.add(event.vk)
            else:
                self._forwarded_keys.discard(event.vk)
        return True

    def _local_mouse(self, event: MouseEvent) -> None:
        if event.kind == BUTTON:
            self._last_local = (event.x, event.y)
            if event.button == 0:
                self._left_down = event.down
                if not event.down and self._drag_armed:
                    self._drag_armed = False
                    self._events.emit("edge_drag_end")
            return
        if event.kind == WHEEL:
            self._last_local = (event.x, event.y)
            return

        # 鼠标移动
        dx = event.x - self._last_local[0]
        dy = event.y - self._last_local[1]
        self._last_local = (event.x, event.y)
        if not self.share_mouse or self._peer is None:
            return
        now = self._now_ms()
        rect = self._my_rect
        at_edge = is_at_edge(rect, event.x, event.y, self._side, self.edge_px)
        if at_edge and is_pushing(self._side, dx, dy):
            self._last_outward_push = now
            if self._edge_push_at is None:
                self._edge_push_at = now
        elif not at_edge:
            self._edge_push_at = None

        if self._detector.feed(rect, event.x, event.y, dx, dy, self._side, now):
            self._edge_push_at = None
            self._trigger_edge(event.x, event.y)

    def _trigger_edge(self, x: int, y: int) -> None:
        if self._left_down:
            if not self._drag_armed:
                self._drag_armed = True
                self._events.emit("edge_drag", side=self._side, x=int(x), y=int(y))
            return
        self._enter_forward(x, y)

    def _forward_mouse(self, event: MouseEvent) -> None:
        conn = self._conn
        if conn is None or self._peer is None:
            self._leave_forward("disconnected")
            return
        if event.kind == MOVE:
            dx = event.x - self._anchor[0]
            dy = event.y - self._anchor[1]
            if dx == 0 and dy == 0:
                return
            # 防御：系统光标若意外离开锚点，重新钉回去
            try:
                cur = self._backend.cursor()
                if abs(cur[0] - self._anchor[0]) > 3 or abs(cur[1] - self._anchor[1]) > 3:
                    self._backend.warp(self._anchor[0], self._anchor[1])
            except Exception:  # noqa: BLE001
                pass
            nx = self._peer_cursor[0] + dx
            ny = self._peer_cursor[1] + dy
            cx, cy = self._peer_rect.clamp(nx, ny)
            self._peer_cursor = [cx, cy]
            conn.send_mouse(cx, cy)
            self.forwarded_moves += 1
            now = self._now_ms()
            # 记录「在对端边缘持续外推」的起点，供后台线程处理「顶住不动」的情况
            if is_at_edge(self._peer_rect, cx, cy, self._peer_entry_side, self.edge_px) and \
                    is_pushing(self._peer_entry_side, dx, dy):
                self._last_exit_push = now
                if self._exit_push_at is None:
                    self._exit_push_at = now
            else:
                self._exit_push_at = None
            if self._exit_detector.feed(self._peer_rect, cx, cy, dx, dy, self._peer_entry_side, now):
                self._exit_push_at = None
                self._leave_forward("edge")
        elif event.kind == BUTTON:
            conn.send_json(proto.button(event.button, event.down))
            self.forwarded_buttons += 1
            if event.down:
                self._forwarded_buttons.add(event.button)
            else:
                self._forwarded_buttons.discard(event.button)
        elif event.kind == WHEEL:
            conn.send_json(proto.wheel(event.wheel_dx, event.wheel_dy))

    def _handle_mouse_frame(self, x: int, y: int) -> None:
        if self._mode != Mode.INJECT:
            return
        self._backend.inject_move(int(x), int(y))
        self.injected_moves += 1

    def _inject_button(self, index: int, down: bool) -> None:
        if self._mode != Mode.INJECT:
            return
        self._backend.inject_button(index, down)
        self.injected_buttons += 1
        if down:
            self._pressed_buttons.add(index)
        else:
            self._pressed_buttons.discard(index)

    def _inject_key(self, vk: int, scan: int, flags: int, down: bool) -> None:
        if self._mode != Mode.INJECT:
            return
        self._backend.inject_key(vk, scan, flags, down)
        self.injected_keys += 1
        if down:
            self._pressed_keys.add(vk)
        else:
            self._pressed_keys.discard(vk)

    def _release_injected(self) -> None:
        """释放所有我们注入过的按键/按钮，避免「卡键」。"""
        for vk in list(self._pressed_keys):
            try:
                self._backend.inject_key(vk, 0, 0, False)
            except Exception:  # noqa: BLE001
                pass
        self._pressed_keys.clear()
        for index in list(self._pressed_buttons):
            try:
                self._backend.inject_button(index, False)
            except Exception:  # noqa: BLE001
                pass
        self._pressed_buttons.clear()

    # ------------------------------------------------------------------ #
    # 后台杂务：边缘保持检测 + 剪贴板同步 + 屏幕刷新
    # ------------------------------------------------------------------ #
    def _housekeeping(self) -> None:
        last_clip = 0
        while not self._stop.wait(self._housekeeping_ms / 1000.0):
            now = self._now_ms()
            try:
                self._check_edge_hold(now)
                if now - self._last_screen_refresh > 2000:
                    self._last_screen_refresh = now
                    self._my_rect = self._backend.screen()
                if now - last_clip >= self._clipboard_interval_ms:
                    last_clip = now
                    self._poll_clipboard()
            except Exception as exc:  # noqa: BLE001
                print(f"[session] housekeeping 异常: {exc}")

    def _check_edge_hold(self, now: int) -> None:
        """光标「顶住边缘不动」也应触发切换（不要求持续抖动）。"""
        if self._mode == Mode.FORWARD:
            self._check_exit_hold(now)
            return
        if self._mode != Mode.LOCAL or self._peer is None or not self.share_mouse:
            self._edge_push_at = None
            return
        if self._edge_push_at is None:
            return
        if now - self._edge_push_at < self.dwell_ms:
            return
        if now - self._last_outward_push > 400:
            self._edge_push_at = None
            return
        try:
            cur = self._backend.cursor()
        except Exception:  # noqa: BLE001
            return
        if not is_at_edge(self._my_rect, cur[0], cur[1], self._side, self.edge_px):
            self._edge_push_at = None
            return
        self._edge_push_at = None
        self._detector.arm_cooldown(now)
        self._trigger_edge(cur[0], cur[1])

    def _check_exit_hold(self, now: int) -> None:
        """FORWARD 模式下，对端虚拟光标「顶住边缘不动」也应切回本机。"""
        if self._exit_push_at is None or self._conn is None:
            return
        if now - self._exit_push_at < self.dwell_ms:
            return
        if now - self._last_exit_push > 400:
            self._exit_push_at = None
            return
        cx, cy = self._peer_cursor
        if not is_at_edge(self._peer_rect, cx, cy, self._peer_entry_side, self.edge_px):
            self._exit_push_at = None
            return
        self._exit_push_at = None
        self._leave_forward("edge")

    def _poll_clipboard(self) -> None:
        if not self.share_clipboard or self._clipboard is None or not self.connected:
            return
        try:
            seq = self._clipboard.sequence_number()
        except Exception:  # noqa: BLE001
            return
        if seq == self._clip_seq:
            return
        self._clip_seq = seq
        if time.monotonic() < self._clip_suppress_until:
            return
        try:
            text, files = self._clipboard.read()
        except Exception:  # noqa: BLE001
            return
        conn = self._conn
        if conn is None:
            return
        if files and self.share_files:
            if list(files) != self._last_clip_files:
                self._last_clip_files = list(files)
                self._send_clip_files(files)
        elif text and text != self._last_clip_text:
            self._last_clip_text = text
            conn.send_json(proto.clip_text(text))
            self._events.emit("clipboard_sent", kind="text", size=len(text))

    def _send_clip_files(self, paths: List[str]) -> None:
        conn = self._conn
        if conn is None:
            return
        infos = []
        for path in paths:
            try:
                size = os.path.getsize(path) if os.path.isfile(path) else 0
            except OSError:
                size = 0
            infos.append({"name": os.path.basename(path.rstrip(os.sep)) or path, "size": size})
        conn.send_json(proto.clip_files(infos))
        self._files.send_files(paths)
        self._events.emit("clipboard_sent", kind="files", count=len(paths))

    def _on_clip(self, message: Dict[str, Any]) -> None:
        kind = str(message.get("kind") or "")
        if kind == "text":
            text = str(message.get("data") or "")
            if self._clipboard is not None:
                try:
                    self._clipboard.write_text(text)
                    self._clip_suppress_until = time.monotonic() + 1.0
                    self._clip_seq = self._clipboard.sequence_number()
                except Exception:  # noqa: BLE001
                    pass
            self._last_clip_text = text
            self._events.emit("clipboard_received", kind="text", text=text)
        elif kind == "files":
            files = message.get("files") or []
            self._events.emit("clipboard_received", kind="files", files=files)

    # ------------------------------------------------------------------ #
    # 对外动作
    # ------------------------------------------------------------------ #
    def send_files(self, paths: List[str]) -> List[int]:
        """把本地文件发送到对端（拖拽 / 复制 / 手动投递都走这里）。"""
        if not self.share_files or not self.connected:
            return []
        ids = self._files.send_files(paths)
        self._events.emit("files_sent", paths=list(paths), ids=ids)
        return ids

    def send_text(self, text: str) -> bool:
        """把文本放到对端剪贴板（拖拽文本时使用）。"""
        conn = self._conn
        if conn is None or not self.connected:
            return False
        conn.send_json(proto.clip_text(text))
        self._events.emit("clipboard_sent", kind="text", size=len(text))
        return True

    def notify_file_received(self, paths: List[str]) -> None:
        """接收完成后由上层调用：把文件写进本机剪贴板，方便直接粘贴。"""
        if self._clipboard is None or not paths:
            return
        try:
            self._clipboard.write_files(paths)
            self._clip_suppress_until = time.monotonic() + 1.0
            self._clip_seq = self._clipboard.sequence_number()
        except Exception:  # noqa: BLE001
            pass
