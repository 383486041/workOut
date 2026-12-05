# -*- coding: utf-8 -*-
"""传输层：TCP 连接、读写线程、心跳、自动重连，以及一个极简事件总线。

线程模型
--------
* **读线程**：``recv`` → 帧解析 → ``on_frame(type, payload)``；
* **写线程**：从队列取帧 → ``sendall``。连续的鼠标帧会被 **合并**（只发最后一帧），
  因为鼠标使用绝对坐标，丢中间帧不丢信息，却能显著降低包量；
* **心跳**：空闲时发 ``ping``，对端回 ``pong``，据此计算延迟并判定掉线；
* **背压**：队列过长时丢弃鼠标帧（可安全丢弃），控制/文件帧永不丢弃。
"""
from __future__ import annotations

import errno
import random
import socket
import threading
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

from app.link import protocol as proto

FrameCallback = Callable[[int, bytes], None]
CloseCallback = Callable[[str], None]
ErrorCallback = Callable[[str], None]


# --------------------------------------------------------------------------- #
# 事件总线
# --------------------------------------------------------------------------- #
class EventBus:
    """线程安全事件总线。

    ``emit`` 只是入队（永不阻塞调用方，钩子线程安全），
    由单独的分发线程按序回调订阅者。
    """

    def __init__(self, name: str = "link") -> None:
        self._subs: Dict[str, List[Callable[..., None]]] = {}
        self._lock = threading.RLock()
        self._queue: Deque[Tuple[str, Dict[str, Any]]] = deque(maxlen=8192)
        self._cv = threading.Condition(self._lock)
        self._closed = False
        self._thread = threading.Thread(target=self._loop, name=f"{name}-bus", daemon=True)
        self._thread.start()
        self.dropped = 0

    def on(self, event: str, callback: Callable[..., None]) -> None:
        with self._lock:
            self._subs.setdefault(event, []).append(callback)

    def off(self, event: str, callback: Callable[..., None]) -> None:
        with self._lock:
            if event in self._subs and callback in self._subs[event]:
                self._subs[event].remove(callback)

    def emit(self, event: str, **payload: Any) -> None:
        with self._lock:
            if self._closed:
                return
            if len(self._queue) >= self._queue.maxlen:  # type: ignore[operator]
                self.dropped += 1
                return
            self._queue.append((event, payload))
            self._cv.notify()

    def _loop(self) -> None:
        while True:
            with self._lock:
                while not self._queue and not self._closed:
                    self._cv.wait(0.5)
                if self._closed and not self._queue:
                    return
                event, payload = self._queue.popleft()
                subs = list(self._subs.get(event, ()))
            for cb in subs:
                try:
                    cb(**payload)
                except Exception as exc:  # noqa: BLE001
                    print(f"[bus] 订阅者异常 event={event}: {exc}")

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._cv.notify_all()
        if self._thread.is_alive():
            self._thread.join(1.5)


# --------------------------------------------------------------------------- #
# 连接
# --------------------------------------------------------------------------- #
MAX_QUEUE = 4096
RECV_SIZE = 256 * 1024


class Connection:
    """一条已建立的 TCP 连接。"""

    def __init__(
        self,
        sock: socket.socket,
        peer: Tuple[str, int],
        *,
        on_frame: FrameCallback,
        on_close: Optional[CloseCallback] = None,
        on_error: Optional[ErrorCallback] = None,
        heartbeat: float = 2.0,
        timeout: float = 8.0,
        name: str = "conn",
    ) -> None:
        self.sock = sock
        self.peer = peer
        self._on_frame = on_frame
        self._on_close = on_close
        self._on_error = on_error
        self.heartbeat = heartbeat
        self.timeout = timeout
        self.name = name

        self._queue: Deque[Tuple[int, bytes]] = deque()
        self._cv = threading.Condition(threading.RLock())
        self._closed = False
        self._close_notified = False
        self._close_reason = ""
        self._reader: Optional[threading.Thread] = None
        self._writer: Optional[threading.Thread] = None
        self._last_recv = time.monotonic()
        self._last_send = time.monotonic()
        self.latency_ms: float = 0.0
        self.dropped_mouse = 0
        self.bytes_sent = 0
        self.bytes_recv = 0
        self.frames_sent = 0
        self.frames_recv = 0
        self.peer_info: Dict[str, Any] = {}

        try:
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except OSError:
            pass

    # ---- 生命周期 -------------------------------------------------------- #
    def start(self) -> None:
        self._reader = threading.Thread(target=self._read_loop, name=f"{self.name}-rx", daemon=True)
        self._writer = threading.Thread(target=self._write_loop, name=f"{self.name}-tx", daemon=True)
        self._reader.start()
        self._writer.start()

    @property
    def closed(self) -> bool:
        return self._closed

    def close(self, reason: str = "") -> None:
        with self._cv:
            if self._closed:
                return
            self._closed = True
            self._close_reason = reason or self._close_reason
            self._cv.notify_all()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass
        self._notify_closed()

    def _notify_closed(self) -> None:
        """确保 ``on_close`` 只被调用一次（主动 close 与被动断开都会触发）。"""
        with self._cv:
            if self._close_notified:
                return
            self._close_notified = True
            reason = self._close_reason
        if self._on_close:
            try:
                self._on_close(reason)
            except Exception:  # noqa: BLE001
                pass

    # ---- 发送 ------------------------------------------------------------ #
    def send_json(self, message: Dict[str, Any]) -> bool:
        return self._enqueue(proto.T_JSON, proto.encode_json(message)[proto.HEADER_SIZE:])

    def send_raw_frame(self, data: bytes) -> bool:
        """直接入队一个已编码的完整帧（用于文件分片，避免二次拷贝）。"""
        if len(data) < proto.HEADER_SIZE:
            return False
        msg_type = data[proto.HEADER_SIZE - 1]
        return self._enqueue(msg_type, data[proto.HEADER_SIZE:])

    def send_mouse(self, x: int, y: int) -> bool:
        return self._enqueue(proto.T_MOUSE, proto.MOUSE_STRUCT.pack(int(x), int(y)))

    def _enqueue(self, msg_type: int, payload: bytes) -> bool:
        overflow = False
        with self._cv:
            if self._closed:
                return False
            if msg_type == proto.T_MOUSE and len(self._queue) >= MAX_QUEUE:
                self.dropped_mouse += 1
                return False
            if len(self._queue) >= MAX_QUEUE * 4:
                # 控制帧也不让无限堆积：标记后在外层断开，交由上层重连
                overflow = True
            else:
                self._queue.append((msg_type, payload))
                self._cv.notify()
        if overflow:
            self.close("send queue overflow")
            return False
        return True

    def _drain(self, timeout: float = 0.25) -> List[Tuple[int, bytes]]:
        """最多等待 ``timeout`` 秒取出一批待发帧；队列为空时返回空列表。"""
        with self._cv:
            if not self._queue and not self._closed:
                self._cv.wait(timeout)
            if not self._queue:
                return []
            items = list(self._queue)
            self._queue.clear()
        # 合并连续鼠标帧：只保留最后一个
        out: List[Tuple[int, bytes]] = []
        pending_mouse: Optional[bytes] = None
        for msg_type, payload in items:
            if msg_type == proto.T_MOUSE:
                pending_mouse = payload
                continue
            if pending_mouse is not None:
                out.append((proto.T_MOUSE, pending_mouse))
                pending_mouse = None
            out.append((msg_type, payload))
        if pending_mouse is not None:
            out.append((proto.T_MOUSE, pending_mouse))
        return out

    def _write_loop(self) -> None:
        while not self._closed:
            frames = self._drain()
            now = time.monotonic()
            if not frames and now - self._last_send >= self.heartbeat:
                frames = [(proto.T_JSON, proto.encode_json(proto.ping(time.time()))[proto.HEADER_SIZE:])]
            for msg_type, payload in frames:
                if self._closed:
                    return
                data = proto.frame(msg_type, payload)
                try:
                    self.sock.sendall(data)
                except OSError as exc:
                    self._fail(f"send failed: {exc}")
                    return
                self.bytes_sent += len(data)
                self.frames_sent += 1
                self._last_send = time.monotonic()
            if now - self._last_recv > self.timeout:
                self._fail("heartbeat timeout")
                return

    # ---- 接收 ------------------------------------------------------------ #
    def _read_loop(self) -> None:
        reader = proto.FrameReader()
        try:
            while not self._closed:
                try:
                    chunk = self.sock.recv(RECV_SIZE)
                except socket.timeout:  # noqa: UP041
                    continue
                except OSError as exc:
                    if exc.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
                        continue
                    if self._closed:
                        return
                    self._fail(f"recv failed: {exc}")
                    return
                if not chunk:
                    self._fail("peer closed")
                    return
                self.bytes_recv += len(chunk)
                self._last_recv = time.monotonic()
                try:
                    frames = reader.feed(chunk)
                except proto.ProtocolError as exc:
                    self._fail(f"protocol error: {exc}")
                    return
                for msg_type, payload in frames:
                    self.frames_recv += 1
                    if msg_type == proto.T_JSON:
                        import json

                        try:
                            message = json.loads(payload.decode("utf-8"))
                        except Exception:  # noqa: BLE001
                            continue
                        if message.get("t") == "ping":
                            self.send_json(proto.pong(message.get("ts", 0)))
                            continue
                        if message.get("t") == "pong":
                            ts = message.get("ts", 0)
                            if ts:
                                self.latency_ms = max(0.0, (time.time() - float(ts)) * 1000.0)
                            continue
                    try:
                        self._on_frame(msg_type, payload)
                    except Exception as exc:  # noqa: BLE001
                        if self._on_error:
                            self._on_error(f"frame handler error: {exc}")
        finally:
            if not self._closed:
                self._fail("reader exit")

    def _fail(self, reason: str) -> None:
        self.close(reason)
        self._notify_closed()

    # ---- 统计 ------------------------------------------------------------ #
    def stats(self) -> Dict[str, Any]:
        return {
            "peer": f"{self.peer[0]}:{self.peer[1]}",
            "latency_ms": round(self.latency_ms, 2),
            "bytes_sent": self.bytes_sent,
            "bytes_recv": self.bytes_recv,
            "frames_sent": self.frames_sent,
            "frames_recv": self.frames_recv,
            "dropped_mouse": self.dropped_mouse,
            "queue": len(self._queue),
        }


# --------------------------------------------------------------------------- #
# 服务端 / 客户端
# --------------------------------------------------------------------------- #
class LinkServer:
    """TCP 服务端（主控端使用）。``on_frame(conn, msg_type, payload)``。"""

    def __init__(
        self,
        *,
        port: int = 24800,
        host: str = "0.0.0.0",
        on_frame: Callable[[int, bytes, Connection], None],
        on_connection: Optional[Callable[[Connection], None]] = None,
        on_close: Optional[Callable[[Connection, str], None]] = None,
        on_error: Optional[ErrorCallback] = None,
        heartbeat: float = 2.0,
        timeout: float = 8.0,
    ) -> None:
        self.host = host
        self.requested_port = port
        self.port = port
        self._on_frame = on_frame
        self._on_connection = on_connection
        self._on_close = on_close
        self._on_error = on_error
        self.heartbeat = heartbeat
        self.timeout = timeout
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.connections: List[Connection] = []
        self._lock = threading.RLock()

    def start(self) -> int:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.requested_port))
        sock.listen(8)
        sock.settimeout(0.5)
        self.port = sock.getsockname()[1]
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._accept_loop, name="link-server", daemon=True)
        self._thread.start()
        return self.port

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                client, addr = self._sock.accept()  # type: ignore[union-attr]
            except socket.timeout:  # noqa: UP041
                continue
            except OSError:
                break
            holder: Dict[str, Connection] = {}

            def _closed(reason: str, _holder=holder) -> None:
                self._handle_close(_holder.get("conn"), reason)

            conn = Connection(
                client,
                addr,
                on_frame=lambda t, p, _h=holder: self._on_frame(_h["conn"], t, p),
                on_close=_closed,
                on_error=self._on_error,
                heartbeat=self.heartbeat,
                timeout=self.timeout,
                name=f"server-{addr[1]}",
            )
            holder["conn"] = conn
            with self._lock:
                self.connections.append(conn)
            conn.start()
            if self._on_connection:
                try:
                    self._on_connection(conn)
                except Exception as exc:  # noqa: BLE001
                    if self._on_error:
                        self._on_error(str(exc))

    def _handle_close(self, conn: Optional[Connection], reason: str) -> None:
        if conn is None:
            return
        with self._lock:
            if conn in self.connections:
                self.connections.remove(conn)
        if self._on_close:
            try:
                self._on_close(conn, reason)
            except Exception:  # noqa: BLE001
                pass

    def stop(self) -> None:
        self._stop.set()
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        with self._lock:
            conns = list(self.connections)
        for conn in conns:
            conn.close("server stopped")
        if self._thread and self._thread.is_alive():
            self._thread.join(1.5)


class LinkClient:
    """TCP 客户端（从机使用），支持自动重连。"""

    def __init__(
        self,
        host: str,
        port: int,
        *,
        on_frame: FrameCallback,
        on_connect: Optional[Callable[[Connection], None]] = None,
        on_close: Optional[Callable[[Connection, str], None]] = None,
        on_error: Optional[ErrorCallback] = None,
        reconnect: bool = True,
        backoff: Tuple[float, float] = (0.6, 8.0),
        heartbeat: float = 2.0,
        timeout: float = 8.0,
    ) -> None:
        self.host = host
        self.port = port
        self._on_frame = on_frame
        self._on_connect = on_connect
        self._on_close = on_close
        self._on_error = on_error
        self.reconnect = reconnect
        self.backoff = backoff
        self.heartbeat = heartbeat
        self.timeout = timeout
        self.connection: Optional[Connection] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.attempts = 0

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="link-client", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        delay = self.backoff[0]
        while not self._stop.is_set():
            self.attempts += 1
            try:
                sock = socket.create_connection((self.host, self.port), timeout=3.0)
            except OSError as exc:
                if self._on_error:
                    self._on_error(f"connect failed: {exc}")
                if not self.reconnect:
                    return
                self._stop.wait(delay + random.uniform(0, 0.3))
                delay = min(self.backoff[1], delay * 1.7)
                continue
            delay = self.backoff[0]
            conn = Connection(
                sock,
                sock.getpeername(),
                on_frame=lambda t, p: self._on_frame(t, p),
                on_close=self._handle_close,
                on_error=self._on_error,
                heartbeat=self.heartbeat,
                timeout=self.timeout,
                name="client",
            )
            self.connection = conn
            conn.start()
            if self._on_connect:
                try:
                    self._on_connect(conn)
                except Exception as exc:  # noqa: BLE001
                    if self._on_error:
                        self._on_error(str(exc))
            # 等待连接结束
            while not self._stop.is_set() and not conn.closed:
                self._stop.wait(0.2)
            self.connection = None
            if not self.reconnect or self._stop.is_set():
                return
            self._stop.wait(delay)

    def _handle_close(self, reason: str) -> None:
        conn = self.connection
        if conn and self._on_close:
            try:
                self._on_close(conn, reason)
            except Exception:  # noqa: BLE001
                pass

    @property
    def connected(self) -> bool:
        conn = self.connection
        return bool(conn and not conn.closed)

    def stop(self) -> None:
        self._stop.set()
        conn = self.connection
        if conn:
            conn.close("client stopped")
        if self._thread and self._thread.is_alive():
            self._thread.join(1.5)
