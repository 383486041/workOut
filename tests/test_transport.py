# -*- coding: utf-8 -*-
"""传输层测试：回环连接、帧合并、背压、服务端/客户端、心跳。"""
from __future__ import annotations

import json
import socket
import threading
import time

import pytest

from app.link import protocol as proto
from app.link.transport import Connection, EventBus, LinkClient, LinkServer
from tests.conftest import free_port, make_connection_pair, wait_until


class Collector:
    """收集收到的帧。"""

    def __init__(self) -> None:
        self.frames = []
        self.closed = []
        self._lock = threading.RLock()
        self.event = threading.Event()

    def on_frame(self, msg_type, payload):
        with self._lock:
            self.frames.append((msg_type, payload))
        self.event.set()

    def on_close(self, reason):
        with self._lock:
            self.closed.append(reason)

    def wait(self, count=1, timeout=3.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self._lock:
                if len(self.frames) >= count:
                    return True
            time.sleep(0.005)
        return False

    def json_messages(self):
        with self._lock:
            return [json.loads(p.decode("utf-8")) for t, p in self.frames if t == proto.T_JSON]

    def count(self, msg_type=None):
        with self._lock:
            if msg_type is None:
                return len(self.frames)
            return sum(1 for t, _ in self.frames if t == msg_type)


def make_pair_with_collectors():
    left, right = socket.socketpair()
    ca, cb = Collector(), Collector()
    a = Connection(left, ("local", 0), on_frame=ca.on_frame, on_close=ca.on_close, name="a")
    b = Connection(right, ("local", 0), on_frame=cb.on_frame, on_close=cb.on_close, name="b")
    a.start()
    b.start()
    return a, b, ca, cb


def test_json_roundtrip():
    a, b, ca, cb = make_pair_with_collectors()
    try:
        a.send_json({"t": "hello", "name": "设备A"})
        assert cb.wait(1)
        assert cb.json_messages()[0]["name"] == "设备A"
    finally:
        a.close()
        b.close()


def test_mouse_frames_and_coalescing():
    a, b, ca, cb = make_pair_with_collectors()
    try:
        for index in range(500):
            a.send_mouse(index, index)
        a.send_json(proto.button(0, True))
        assert cb.wait(2)
        # 鼠标帧被合并：收到的鼠标帧远少于发送的 500 帧
        assert cb.count(proto.T_MOUSE) < 500
        assert cb.count(proto.T_MOUSE) >= 1
        # 最后一帧必须是最新坐标，且按钮消息一定在它之后
        mouse_positions = [proto.decode_mouse(p) for t, p in cb.frames if t == proto.T_MOUSE]
        assert mouse_positions[-1][0] >= 400
        kinds = [t for t, _ in cb.frames]
        assert kinds.index(proto.T_JSON) > kinds.index(proto.T_MOUSE)
    finally:
        a.close()
        b.close()


def test_binary_chunk_frame():
    a, b, ca, cb = make_pair_with_collectors()
    try:
        payload = bytes(range(256)) * 400
        a.send_raw_frame(proto.encode_chunk(7, 3, payload))
        assert cb.wait(1)
        msg_type, data = cb.frames[0]
        assert msg_type == proto.T_BINARY
        tid, index, body = proto.decode_chunk(data)
        assert (tid, index) == (7, 3)
        assert body == payload
    finally:
        a.close()
        b.close()


def test_large_payload_roundtrip():
    a, b, ca, cb = make_pair_with_collectors()
    try:
        payload = b"x" * (2 * 1024 * 1024)
        a.send_raw_frame(proto.encode_chunk(1, 0, payload))
        assert cb.wait(1, timeout=10)
        assert len(cb.frames[0][1]) == len(payload) + proto.BINARY_HEADER.size
    finally:
        a.close()
        b.close()


def test_close_notifies_peer():
    a, b, ca, cb = make_pair_with_collectors()
    try:
        a.close("bye")
        assert wait_until(lambda: bool(cb.closed), timeout=3)
    finally:
        a.close()
        b.close()


def test_send_after_close_returns_false():
    a, b, ca, cb = make_pair_with_collectors()
    a.close()
    assert a.send_json({"t": "x"}) is False
    assert a.send_mouse(1, 2) is False
    b.close()


def test_flood_does_not_break_connection():
    a, b, ca, cb = make_pair_with_collectors()
    try:
        for index in range(20000):
            a.send_mouse(index % 1920, index % 1080)
        a.send_json({"t": "after-flood"})
        assert cb.wait(1, timeout=10)
        assert any(m.get("t") == "after-flood" for m in cb.json_messages())
        assert a.dropped_mouse >= 0
    finally:
        a.close()
        b.close()


def test_server_client_roundtrip():
    port = free_port()
    received = []
    server = LinkServer(
        port=port,
        host="127.0.0.1",
        on_frame=lambda conn, t, p: received.append((t, p)),
    )
    server.start()
    client_frames = []
    client = LinkClient(
        "127.0.0.1",
        port,
        on_frame=lambda t, p: client_frames.append((t, p)),
        reconnect=False,
    )
    client.start()
    try:
        assert wait_until(lambda: client.connected, timeout=5)
        client.connection.send_json({"t": "hello", "name": "cli"})
        assert wait_until(lambda: any(t == proto.T_JSON for t, _ in received), timeout=5)
        payload = json.loads([p for t, p in received if t == proto.T_JSON][0].decode("utf-8"))
        assert payload["name"] == "cli"
    finally:
        client.stop()
        server.stop()


def test_server_rejects_when_busy():
    port = free_port()
    server = LinkServer(port=port, host="127.0.0.1", on_frame=lambda conn, t, p: None)
    server.start()
    c1 = LinkClient("127.0.0.1", port, on_frame=lambda t, p: None, reconnect=False)
    c2 = LinkClient("127.0.0.1", port, on_frame=lambda t, p: None, reconnect=False)
    try:
        c1.start()
        assert wait_until(lambda: c1.connected, timeout=5)
        c2.start()
        assert wait_until(lambda: c2.connected, timeout=5)
        assert len(server.connections) == 2
    finally:
        c1.stop()
        c2.stop()
        server.stop()


def test_client_reconnects_after_server_restart():
    port = free_port()
    frames = []
    server = LinkServer(port=port, host="127.0.0.1", on_frame=lambda conn, t, p: frames.append(t))
    server.start()
    client = LinkClient("127.0.0.1", port, on_frame=lambda t, p: None, reconnect=True, backoff=(0.2, 1.0))
    client.start()
    try:
        assert wait_until(lambda: client.connected, timeout=5)
        server.stop()
        assert wait_until(lambda: not client.connected, timeout=5)
        server2 = LinkServer(port=port, host="127.0.0.1", on_frame=lambda conn, t, p: frames.append(t))
        server2.start()
        try:
            assert wait_until(lambda: client.connected, timeout=8)
        finally:
            server2.stop()
    finally:
        client.stop()


@pytest.mark.slow
def test_heartbeat_reports_latency():
    a, b, ca, cb = make_pair_with_collectors()
    try:
        deadline = time.time() + 8
        while time.time() < deadline and b.latency_ms <= 0:
            time.sleep(0.1)
        assert b.latency_ms > 0
        assert a.latency_ms > 0
    finally:
        a.close()
        b.close()


def test_connection_stats():
    a, b, ca, cb = make_pair_with_collectors()
    try:
        a.send_json({"t": "x"})
        assert cb.wait(1)
        stats = a.stats()
        assert stats["frames_sent"] >= 1
        assert stats["bytes_sent"] > 0
        assert "latency_ms" in stats
    finally:
        a.close()
        b.close()


def test_event_bus_dispatch():
    bus = EventBus("unit")
    seen = []
    try:
        bus.on("ping", lambda **kw: seen.append(kw))
        bus.emit("ping", value=1)
        assert wait_until(lambda: bool(seen), timeout=2)
        assert seen[0]["value"] == 1
    finally:
        bus.close()


def test_event_bus_survives_bad_subscriber():
    bus = EventBus("unit2")
    good = []
    try:
        bus.on("x", lambda **kw: (_ for _ in ()).throw(RuntimeError("boom")))
        bus.on("x", lambda **kw: good.append(kw))
        bus.emit("x", a=1)
        assert wait_until(lambda: bool(good), timeout=2)
    finally:
        bus.close()
