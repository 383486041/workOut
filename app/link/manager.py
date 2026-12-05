# -*- coding: utf-8 -*-
"""跨屏协作的 Qt 门面。

把 :class:`~app.link.session.LinkSession`、传输层、发现服务、文件传输和配置
粘合在一起，并把内部事件（来自网络/钩子线程）安全地转发到 Qt 主线程。
"""
from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal

from app.config import ConfigStore
from app.link import clipboard as clip
from app.link import discovery
from app.link import protocol as proto
from app.link.files import FileTransferManager, Transfer, default_receive_dir
from app.link.hooks import InputBackend, WinInputBackend
from app.link.session import LinkSession, Mode
from app.link.transport import Connection, EventBus, LinkClient, LinkServer
from app.version import __version__

STATE_IDLE = "idle"
STATE_WAITING = "waiting"
STATE_CONNECTING = "connecting"
STATE_CONNECTED = "connected"
STATE_ERROR = "error"

_BUS_EVENTS = (
    "connected",
    "disconnected",
    "handshake_started",
    "handshake_failed",
    "mode_changed",
    "transfer_started",
    "transfer_progress",
    "transfer_finished",
    "transfer_incoming",
    "clipboard_sent",
    "clipboard_received",
    "edge_drag",
    "edge_drag_end",
    "files_sent",
)


class _BusBridge(QObject):
    """把事件总线的回调搬到 Qt 主线程。"""

    event = pyqtSignal(str, object)


class LinkManager(QObject):
    """跨屏协作管理器。"""

    state_changed = pyqtSignal(str)                 # idle/waiting/connecting/connected/error
    peer_changed = pyqtSignal(object)               # dict | None
    device_found = pyqtSignal(dict)
    device_lost = pyqtSignal(str)
    mode_changed = pyqtSignal(str, str)             # mode, reason
    latency_changed = pyqtSignal(float)
    transfer_started = pyqtSignal(object)
    transfer_progress = pyqtSignal(object)
    transfer_finished = pyqtSignal(object)
    transfer_incoming = pyqtSignal(dict)
    clipboard_event = pyqtSignal(str, object)       # "sent"/"received", payload
    edge_drag = pyqtSignal(str, int, int)
    edge_drag_end = pyqtSignal()
    notification = pyqtSignal(str, str)             # title, body
    log = pyqtSignal(str)

    def __init__(
        self,
        config: ConfigStore,
        parent: Optional[QObject] = None,
        *,
        backend: Optional[InputBackend] = None,
        clipboard: Any = None,
        events: Optional[EventBus] = None,
        session: Optional[LinkSession] = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = config
        self._bus = events or EventBus("link")
        self._backend = backend or WinInputBackend()
        self._clipboard = clipboard if clipboard is not None else (clip.WinClipboard() if clip.IS_WINDOWS else None)
        self._state = STATE_IDLE
        self._active_conn: Optional[Connection] = None
        self._server: Optional[LinkServer] = None
        self._client: Optional[LinkClient] = None
        self._beacon: Optional[discovery.Beacon] = None
        self._listener: Optional[discovery.Listener] = None
        self._lock = threading.RLock()
        self._running = False

        self._bridge = _BusBridge(self)
        self._bridge.event.connect(self._on_bus_event, Qt.ConnectionType.QueuedConnection)
        for name in _BUS_EVENTS:
            self._bus.on(name, self._make_emitter(name))

        self._files = FileTransferManager(
            send_json=self._send_json,
            send_chunk=self._send_chunk,
            events=self._bus,
            receive_dir=self._receive_dir(),
            auto_accept=True,
        )
        self._session = session or LinkSession(
            events=self._bus,
            backend=self._backend,
            files=self._files,
            clipboard=self._clipboard,
            device_name=str(self._cfg.get("link.device_name") or "PC"),
            device_id=str(self._cfg.get("link.device_id") or ""),
            side=str(self._cfg.get("link.side") or "right"),
            share_mouse=bool(self._cfg.get("link.share_mouse", True)),
            share_keyboard=bool(self._cfg.get("link.share_keyboard", True)),
            share_clipboard=bool(self._cfg.get("link.share_clipboard", True)),
            share_files=bool(self._cfg.get("link.share_files", True)),
            dwell_ms=int(self._cfg.get("link.dwell_ms", 110) or 110),
            edge_px=int(self._cfg.get("link.edge_px", 2) or 2),
            require_pin=bool(self._cfg.get("link.require_pin", False)),
            pin=str(self._cfg.get("link.pin") or ""),
            app_version=__version__,
            start_threads=False,
        )
        self._session.device_name = str(self._cfg.get("link.device_name") or "PC")
        self._session.device_id = str(self._cfg.get("link.device_id") or "")

        self._latency_timer = QTimer(self)
        self._latency_timer.setInterval(1000)
        self._latency_timer.timeout.connect(self._emit_latency)

    # ------------------------------------------------------------------ #
    # 属性
    # ------------------------------------------------------------------ #
    @property
    def session(self) -> LinkSession:
        return self._session

    @property
    def files(self) -> FileTransferManager:
        return self._files

    @property
    def state(self) -> str:
        return self._state

    @property
    def peer(self) -> Optional[Dict[str, Any]]:
        return self._session.peer

    @property
    def mode(self) -> str:
        return self._session.mode

    @property
    def running(self) -> bool:
        return self._running

    def transfers(self) -> List[Transfer]:
        return self._files.transfers()

    def discovered_devices(self) -> List[Dict[str, Any]]:
        return self._listener.list_devices() if self._listener else []

    @staticmethod
    def lan_ips() -> List[str]:
        return discovery.lan_ips()

    def stats(self) -> Dict[str, Any]:
        data = self._session.stats()
        data["state"] = self._state
        return data

    # ------------------------------------------------------------------ #
    # 配置
    # ------------------------------------------------------------------ #
    def _receive_dir(self) -> str:
        configured = str(self._cfg.get("link.receive_dir") or "").strip()
        return configured or default_receive_dir()

    def apply_config(self) -> None:
        """把配置同步到运行时（可在运行中反复调用）。"""
        link = self._cfg.get("link", {}) or {}
        self._session.device_name = str(link.get("device_name") or "PC")
        self._session.device_id = str(link.get("device_id") or "")
        self._session.set_side(str(link.get("side") or "right"))
        self._session.set_shares(
            share_mouse=bool(link.get("share_mouse", True)),
            share_keyboard=bool(link.get("share_keyboard", True)),
            share_clipboard=bool(link.get("share_clipboard", True)),
            share_files=bool(link.get("share_files", True)),
        )
        # 注意：dwell_ms 允许为 0（零延时），不能用 `or` 兜底，否则 0 会被当成缺省值
        dwell = link.get("dwell_ms", 110)
        edge_px = link.get("edge_px", 2)
        self._session.set_dwell(
            110 if dwell is None else int(dwell),
            2 if edge_px is None else int(edge_px),
        )
        self._session.require_pin = bool(link.get("require_pin", False))
        self._session.pin = str(link.get("pin") or "")
        self._files.set_receive_dir(self._receive_dir())
        if self._beacon:
            self._beacon.update(
                name=self._session.device_name,
                port=self._server.port if self._server else int(link.get("port", 24800)),
                pin_required=self._session.require_pin,
            )

    # ------------------------------------------------------------------ #
    # 生命周期
    # ------------------------------------------------------------------ #
    def start(self) -> None:
        """按配置启动（主控监听 / 从机连接）。"""
        if self._running:
            self.apply_config()
            return
        self.apply_config()
        self._running = True
        self._session.start()
        role = str(self._cfg.get("link.role") or "host")
        if role == "host":
            self._start_host()
        else:
            self._start_client()
        self._latency_timer.start()

    def stop(self) -> None:
        self._latency_timer.stop()
        self._running = False
        for component in (self._client, self._server, self._beacon, self._listener):
            if component is None:
                continue
            try:
                component.stop()
            except Exception:  # noqa: BLE001
                pass
        self._client = self._server = self._beacon = self._listener = None
        self._active_conn = None
        try:
            self._session.shutdown()
        except Exception:  # noqa: BLE001
            pass
        self._set_state(STATE_IDLE)

    def restart(self) -> None:
        self.stop()
        self.start()

    # ---- 主控 ------------------------------------------------------------ #
    def _start_host(self) -> None:
        port = int(self._cfg.get("link.port", 24800) or 24800)
        server = LinkServer(
            port=port,
            on_frame=self._on_server_frame,
            on_connection=self._on_server_connection,
            on_close=self._on_server_close,
            on_error=self._on_error,
        )
        try:
            actual_port = server.start()
        except OSError as exc:
            self._set_state(STATE_ERROR)
            self.log.emit(f"监听端口 {port} 失败：{exc}")
            self.notification.emit("跨屏协作", f"监听端口 {port} 被占用或不可用")
            return
        self._server = server
        self._beacon = discovery.Beacon(
            name=self._session.device_name,
            device_id=self._session.device_id,
            port=actual_port,
            discovery_port=int(self._cfg.get("link.discovery_port", 24801) or 24801),
            pin_required=self._session.require_pin,
            app_version=__version__,
            on_error=self._on_error,
        )
        self._beacon.start()
        self._set_state(STATE_WAITING)

    def _on_server_connection(self, conn: Connection) -> None:
        with self._lock:
            if self._active_conn is not None and not self._active_conn.closed:
                conn.send_json(proto.hello_ack(ok=False, reason="busy"))
                conn.close("busy")
                return
            self._active_conn = conn
        self._session.attach(conn, role="host")

    def _on_server_frame(self, conn: Connection, msg_type: int, payload: bytes) -> None:
        if conn is not self._active_conn:
            return
        self._session.on_frame(msg_type, payload)

    def _on_server_close(self, conn: Connection, reason: str) -> None:
        if conn is self._active_conn:
            self._active_conn = None
            self._session.detach(reason)

    # ---- 从机 ------------------------------------------------------------ #
    def _start_client(self) -> None:
        self._listener = discovery.Listener(
            discovery_port=int(self._cfg.get("link.discovery_port", 24801) or 24801),
            on_found=lambda device: self.device_found.emit(dict(device)),
            on_lost=lambda device_id: self.device_lost.emit(str(device_id)),
            on_error=self._on_error,
            self_id=self._session.device_id,
        )
        self._listener.start()
        host = str(self._cfg.get("link.host_ip") or "").strip()
        if host:
            self.connect_to(host, int(self._cfg.get("link.host_port", 24800) or 24800),
                            str(self._cfg.get("link.pin") or ""))
        else:
            self._set_state(STATE_IDLE)

    def connect_to(self, host: str, port: int, pin: str = "") -> None:
        """从机主动连接主控。"""
        self.disconnect()
        self._session.pin = pin
        client = LinkClient(
            host,
            int(port),
            on_frame=lambda t, p: self._session.on_frame(t, p),
            on_connect=self._on_client_connect,
            on_close=self._on_client_close,
            on_error=self._on_error,
        )
        self._client = client
        self._set_state(STATE_CONNECTING)
        client.start()

    def _on_client_connect(self, conn: Connection) -> None:
        self._active_conn = conn
        self._session.attach(conn, role="client")

    def _on_client_close(self, conn: Connection, reason: str) -> None:
        if conn is self._active_conn:
            self._active_conn = None
            self._session.detach(reason)
            if self._running:
                self._set_state(STATE_CONNECTING)

    def disconnect(self) -> None:
        if self._client is not None:
            try:
                self._client.stop()
            except Exception:  # noqa: BLE001
                pass
            self._client = None
        if self._active_conn is not None:
            try:
                self._active_conn.close("disconnect")
            except Exception:  # noqa: BLE001
                pass
            self._active_conn = None
        self._session.detach("disconnect")

    # ------------------------------------------------------------------ #
    # 动作
    # ------------------------------------------------------------------ #
    def send_files(self, paths: List[str]) -> List[int]:
        return self._session.send_files(paths)

    def send_text(self, text: str) -> bool:
        return self._session.send_text(text)

    def cancel_transfer(self, transfer_id: int) -> bool:
        return self._files.cancel(transfer_id)

    def grab_back(self) -> None:
        self._session.request_grab()

    # ------------------------------------------------------------------ #
    # 内部
    # ------------------------------------------------------------------ #
    def _send_json(self, message: Dict[str, Any]) -> bool:
        conn = self._active_conn
        if conn is None or conn.closed:
            return False
        return conn.send_json(message)

    def _send_chunk(self, transfer_id: int, index: int, data: bytes) -> bool:
        conn = self._active_conn
        if conn is None or conn.closed:
            return False
        return conn.send_raw_frame(proto.encode_chunk(transfer_id, index, data))

    def _make_emitter(self, name: str):
        def _emit(**payload: Any) -> None:
            self._bridge.event.emit(name, payload)

        return _emit

    def _on_bus_event(self, name: str, payload: Dict[str, Any]) -> None:
        if name == "connected":
            peer = payload.get("peer") or {}
            self._set_state(STATE_CONNECTED)
            self.peer_changed.emit(dict(peer))
            self.notification.emit("跨屏协作", f"已连接 {peer.get('name', '')}")
        elif name == "disconnected":
            self.peer_changed.emit(None)
            if self._running:
                role = str(self._cfg.get("link.role") or "host")
                self._set_state(STATE_WAITING if role == "host" else STATE_CONNECTING)
        elif name == "handshake_failed":
            reason = str(payload.get("reason") or "")
            self._set_state(STATE_ERROR)
            message = {"bad_pin": "配对码不正确", "busy": "主控端已有设备连接", "version": "协议版本不兼容"}
            self.notification.emit("跨屏协作", message.get(reason, f"连接被拒绝（{reason}）"))
        elif name == "mode_changed":
            self.mode_changed.emit(str(payload.get("mode") or Mode.LOCAL), str(payload.get("reason") or ""))
        elif name == "transfer_started":
            self.transfer_started.emit(payload.get("transfer"))
        elif name == "transfer_progress":
            self.transfer_progress.emit(payload.get("transfer"))
        elif name == "transfer_finished":
            transfer = payload.get("transfer")
            self.transfer_finished.emit(transfer)
            self._on_transfer_finished(transfer)
        elif name == "transfer_incoming":
            self.transfer_incoming.emit(dict(payload.get("offer") or {}))
        elif name == "clipboard_sent":
            self.clipboard_event.emit("sent", dict(payload))
        elif name == "clipboard_received":
            self.clipboard_event.emit("received", dict(payload))
        elif name == "edge_drag":
            self.edge_drag.emit(
                str(payload.get("side") or self._session.side),
                int(payload.get("x", 0) or 0),
                int(payload.get("y", 0) or 0),
            )
        elif name == "edge_drag_end":
            self.edge_drag_end.emit()
        elif name == "files_sent":
            paths = payload.get("paths") or []
            if paths:
                self.notification.emit("跨屏协作", f"正在发送 {len(paths)} 个文件")

    def _on_transfer_finished(self, transfer: Any) -> None:
        if transfer is None:
            return
        if getattr(transfer, "direction", "") == "recv" and getattr(transfer, "status", "") == "done":
            path = getattr(transfer, "path", "")
            if path:
                self._session.notify_file_received([path])
                self.notification.emit("收到文件", f"{getattr(transfer, 'name', '')} → {path}")
        elif getattr(transfer, "direction", "") == "send":
            if getattr(transfer, "status", "") == "done":
                self.notification.emit("发送完成", getattr(transfer, "name", ""))
            elif getattr(transfer, "status", "") == "error":
                self.notification.emit("发送失败", f"{getattr(transfer, 'name', '')}：{getattr(transfer, 'error', '')}")

    def _emit_latency(self) -> None:
        conn = self._active_conn
        if conn is not None and not conn.closed:
            self.latency_changed.emit(float(conn.latency_ms))

    def _on_error(self, message: str) -> None:
        self.log.emit(message)

    def _set_state(self, state: str) -> None:
        if state == self._state:
            return
        self._state = state
        self.state_changed.emit(state)
