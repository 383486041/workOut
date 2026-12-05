# -*- coding: utf-8 -*-
"""会话状态机测试：LOCAL / FORWARD / INJECT、拖拽识别、剪贴板、文件、握手。"""
from __future__ import annotations

import json
import os
import socket
import threading
import time

import pytest

from app.link import protocol as proto
from app.link.clipboard import FakeClipboard
from app.link.edge import Rect, opposite
from app.link.files import FileTransferManager
from app.link.hooks import FakeInputBackend
from app.link.session import LinkSession, Mode
from app.link.transport import Connection, EventBus
from tests.conftest import Clock, EventRecorder, wait_until

EVENTS = [
    "connected", "disconnected", "handshake_started", "handshake_failed", "mode_changed",
    "edge_drag", "edge_drag_end", "clipboard_sent", "clipboard_received", "files_sent",
    "transfer_started", "transfer_finished", "transfer_progress", "transfer_incoming",
]


class Pair:
    """两台「电脑」：A 为主控，B 为从机，通过回环连接相连。"""

    def __init__(self, tmp_path, host_side="right", dwell_ms=0, require_pin=False, pin="",
                 share_mouse=True, share_keyboard=True, share_clipboard=True, share_files=True,
                 client_pin=""):
        self.clock = Clock(1000)
        left, right = socket.socketpair()
        self.bus_a = EventBus("sa")
        self.bus_b = EventBus("sb")
        self.rec_a = EventRecorder(self.bus_a, EVENTS)
        self.rec_b = EventRecorder(self.bus_b, EVENTS)
        self.backend_a = FakeInputBackend(Rect(0, 0, 1920, 1080), (960, 540))
        self.backend_b = FakeInputBackend(Rect(0, 0, 1600, 900), (800, 450))
        self.clip_a = FakeClipboard()
        self.clip_b = FakeClipboard()
        self.dir_a = tmp_path / "recv_a"
        self.dir_b = tmp_path / "recv_b"
        self.dir_a.mkdir(exist_ok=True)
        self.dir_b.mkdir(exist_ok=True)

        self.conn_a = Connection(left, ("local", 0), on_frame=lambda t, p: self.a.on_frame(t, p),
                                 on_close=lambda r: self.a.detach(r), name="sa")
        self.conn_b = Connection(right, ("local", 0), on_frame=lambda t, p: self.b.on_frame(t, p),
                                 on_close=lambda r: self.b.detach(r), name="sb")

        self.files_a = FileTransferManager(
            send_json=self.conn_a.send_json,
            send_chunk=lambda tid, i, d: self.conn_a.send_raw_frame(proto.encode_chunk(tid, i, d)),
            events=self.bus_a, receive_dir=str(self.dir_a),
        )
        self.files_b = FileTransferManager(
            send_json=self.conn_b.send_json,
            send_chunk=lambda tid, i, d: self.conn_b.send_raw_frame(proto.encode_chunk(tid, i, d)),
            events=self.bus_b, receive_dir=str(self.dir_b),
        )

        self.a = LinkSession(
            events=self.bus_a, backend=self.backend_a, files=self.files_a, clipboard=self.clip_a,
            device_name="A", device_id="aaa", side=host_side, dwell_ms=dwell_ms,
            share_mouse=share_mouse, share_keyboard=share_keyboard,
            share_clipboard=share_clipboard, share_files=share_files,
            require_pin=require_pin, pin=pin, app_version="test",
            clock_ms=self.clock, start_threads=False,
        )
        self.b = LinkSession(
            events=self.bus_b, backend=self.backend_b, files=self.files_b, clipboard=self.clip_b,
            device_name="B", device_id="bbb", side=opposite(host_side), dwell_ms=dwell_ms,
            share_mouse=share_mouse, share_keyboard=share_keyboard,
            share_clipboard=share_clipboard, share_files=share_files,
            pin=client_pin, app_version="test",
            clock_ms=self.clock, start_threads=False,
        )
        self.a.start_hooks()
        self.b.start_hooks()
        self.conn_a.start()
        self.conn_b.start()
        self.a.attach(self.conn_a, role="host")
        self.b.attach(self.conn_b, role="client")

    def wait_connected(self, timeout=3.0):
        return wait_until(lambda: self.a.connected and self.b.connected, timeout=timeout)

    def enter_forward(self):
        """把 A 的光标顶到右边缘，切换到 B。"""
        assert self.wait_connected(), "握手未完成"
        x, y = self.backend_a.cursor()
        self.backend_a.emit_move(1919, y)
        assert wait_until(lambda: self.a.mode == Mode.FORWARD, timeout=3)
        assert wait_until(lambda: self.b.mode == Mode.INJECT, timeout=3)

    def close(self):
        for conn in (self.conn_a, self.conn_b):
            try:
                conn.close("test")
            except Exception:  # noqa: BLE001
                pass
        self.a._backend.stop()
        self.b._backend.stop()
        self.bus_a.close()
        self.bus_b.close()


@pytest.fixture()
def pair(tmp_path):
    p = Pair(tmp_path)
    try:
        yield p
    finally:
        p.close()


# --------------------------------------------------------------------------- #
# 握手
# --------------------------------------------------------------------------- #
def test_handshake_exchanges_peer_info(pair):
    assert pair.wait_connected()
    assert pair.a.peer["name"] == "B"
    assert pair.b.peer["name"] == "A"
    assert pair.b.side == opposite("right")
    # 事件经由事件总线异步分发，这里等待一下再断言
    assert wait_until(lambda: pair.rec_a.count("connected") == 1, timeout=3)
    assert wait_until(lambda: pair.rec_b.count("connected") == 1, timeout=3)


def test_bad_pin_rejected(tmp_path):
    p = Pair(tmp_path, require_pin=True, pin="1234", client_pin="9999")
    try:
        assert wait_until(lambda: p.rec_b.count("handshake_failed") == 1, timeout=3)
        assert not p.a.connected
    finally:
        p.close()


def test_correct_pin_accepted(tmp_path):
    p = Pair(tmp_path, require_pin=True, pin="1234", client_pin="1234")
    try:
        assert p.wait_connected()
    finally:
        p.close()


# --------------------------------------------------------------------------- #
# 模式切换
# --------------------------------------------------------------------------- #
def test_push_edge_switches_to_peer(pair):
    pair.enter_forward()
    assert pair.rec_a.count("mode_changed") >= 1
    # B 收到 enter 后把光标放到自己屏幕的左边缘
    assert wait_until(lambda: bool(pair.backend_b.injected_moves), timeout=3)
    x, y = pair.backend_b.injected_moves[0]
    assert x <= 5
    assert 0 <= y <= 899


def test_forwarded_moves_are_injected_absolute(pair):
    pair.enter_forward()
    pair.backend_b.clear()
    pair.backend_a.emit_move(1919 + 120, 540)   # 锚点右侧 120px
    assert wait_until(lambda: bool(pair.backend_b.injected_moves), timeout=3)
    x, y = pair.backend_b.injected_moves[-1]
    assert 100 <= x <= 200   # 入口 x≈3，加上 120 左右的位移
    assert pair.a.forwarded_moves >= 1
    assert pair.b.injected_moves >= 1


def test_moves_are_clamped_to_peer_screen(pair):
    pair.enter_forward()
    pair.backend_b.clear()
    pair.backend_a.emit_move(1919 + 5000, 540)
    assert wait_until(lambda: bool(pair.backend_b.injected_moves), timeout=3)
    x, _y = pair.backend_b.injected_moves[-1]
    assert x <= 1599


def test_push_back_returns_to_local(pair):
    pair.enter_forward()
    pair.backend_a.emit_move(1919 - 40, 540)   # 往回推，越过对端左边缘
    assert wait_until(lambda: pair.a.mode == Mode.LOCAL, timeout=3)
    assert wait_until(lambda: pair.b.mode == Mode.LOCAL, timeout=3)
    # A 的光标被放回自己的右边缘
    x, _y = pair.backend_a.cursor()
    assert x >= 1915


def test_buttons_and_wheel_forwarded(pair):
    pair.enter_forward()
    pair.backend_b.clear()
    pair.backend_a.emit_button(0, True)
    pair.backend_a.emit_button(0, False)
    pair.backend_a.emit_wheel(0, 120)
    assert wait_until(lambda: len(pair.backend_b.injected_buttons) >= 2, timeout=3)
    assert (0, True) in pair.backend_b.injected_buttons
    assert (0, False) in pair.backend_b.injected_buttons
    assert wait_until(lambda: bool(pair.backend_b.injected_wheels), timeout=3)


def test_keyboard_forwarded(pair):
    pair.enter_forward()
    pair.backend_b.clear()
    assert pair.backend_a.emit_key(65, True) is True   # 被吞掉
    assert pair.backend_a.emit_key(65, False) is True
    assert wait_until(lambda: len(pair.backend_b.injected_keys) >= 2, timeout=3)
    assert pair.backend_b.injected_keys[0][0] == 65


def test_local_input_ignored_while_injecting(pair):
    pair.enter_forward()
    pair.backend_b.clear()
    assert pair.backend_b.emit_move(500, 500) is True   # 被吞掉
    assert pair.backend_b.emit_button(0, True) is True
    assert pair.backend_b.injected_moves == []
    assert pair.backend_b.injected_buttons == []


def test_escape_grabs_back(pair):
    pair.enter_forward()
    pair.backend_b.emit_key(0x1B, True)   # B 的用户按 Esc 夺回控制
    assert wait_until(lambda: pair.b.mode == Mode.LOCAL, timeout=3)
    assert wait_until(lambda: pair.a.mode == Mode.LOCAL, timeout=3)


def test_request_grab_while_forwarding(pair):
    pair.enter_forward()
    pair.a.request_grab()
    assert wait_until(lambda: pair.a.mode == Mode.LOCAL, timeout=3)
    assert wait_until(lambda: pair.b.mode == Mode.LOCAL, timeout=3)


def test_release_all_on_leave(pair):
    pair.enter_forward()
    pair.backend_b.clear()
    pair.backend_a.emit_button(0, True)
    assert wait_until(lambda: bool(pair.backend_b.injected_buttons), timeout=3)
    pair.backend_b.clear()
    pair.backend_a.emit_move(1919 - 40, 540)   # 返回
    assert wait_until(lambda: pair.b.mode == Mode.LOCAL, timeout=3)
    assert (0, False) in pair.backend_b.injected_buttons


def test_disconnect_while_forwarding(pair):
    pair.enter_forward()
    pair.conn_a.close("boom")
    assert wait_until(lambda: pair.a.mode == Mode.LOCAL, timeout=3)
    assert wait_until(lambda: not pair.b.connected, timeout=3)


def test_switch_counter_and_stats(pair):
    pair.enter_forward()
    stats = pair.a.stats()
    assert stats["mode"] == Mode.FORWARD
    assert stats["switches"] >= 1
    assert "conn" in stats


# --------------------------------------------------------------------------- #
# 拖拽识别
# --------------------------------------------------------------------------- #
def test_drag_at_edge_does_not_switch(pair):
    assert pair.wait_connected()
    assert pair.backend_a.emit_button(0, True) is False
    pair.backend_a.emit_move(1919, 540)
    assert pair.a.mode == Mode.LOCAL
    assert wait_until(lambda: pair.rec_a.count("edge_drag") == 1, timeout=3)
    assert pair.rec_a.last("edge_drag")["side"] == "right"


def test_drag_end_event(pair):
    assert pair.wait_connected()
    pair.backend_a.emit_button(0, True)
    pair.backend_a.emit_move(1919, 540)
    assert wait_until(lambda: pair.rec_a.count("edge_drag") == 1, timeout=3)
    pair.backend_a.emit_button(0, False)
    assert wait_until(lambda: pair.rec_a.count("edge_drag_end") == 1, timeout=3)


def test_normal_push_after_drag_switches(pair):
    assert pair.wait_connected()
    pair.backend_a.emit_button(0, True)
    pair.backend_a.emit_move(1919, 540)
    pair.backend_a.emit_button(0, False)
    pair.clock.advance(1000)
    pair.backend_a.emit_move(1500, 540)
    pair.backend_a.emit_move(1919, 540)
    assert wait_until(lambda: pair.a.mode == Mode.FORWARD, timeout=3)


# --------------------------------------------------------------------------- #
# 边缘保持（顶住不动）
# --------------------------------------------------------------------------- #
def test_hold_at_edge_triggers_switch(tmp_path):
    p = Pair(tmp_path, dwell_ms=100)
    try:
        assert p.wait_connected()
        p.backend_a.emit_move(1919, 540)          # 顶到边缘
        assert p.a.mode == Mode.LOCAL             # 停留时间不够，尚未触发
        p.clock.advance(150)
        p.a._check_edge_hold(p.clock())
        assert p.a.mode == Mode.FORWARD
    finally:
        p.close()


def test_hold_expires_if_no_recent_push(tmp_path):
    p = Pair(tmp_path, dwell_ms=100)
    try:
        assert p.wait_connected()
        p.backend_a.emit_move(1919, 540)
        p.clock.advance(600)                      # 超过 400ms 的「最近外推」窗口
        p.a._check_edge_hold(p.clock())
        assert p.a.mode == Mode.LOCAL
    finally:
        p.close()


def test_exit_hold_returns_to_local(tmp_path):
    """对端虚拟光标「顶住边缘不动」也应切回本机（与进入时手感一致）。"""
    p = Pair(tmp_path, dwell_ms=100)
    try:
        assert p.wait_connected()
        p.backend_a.emit_move(1919, 540)
        p.clock.advance(150)
        p.a._check_edge_hold(p.clock())
        assert p.a.mode == Mode.FORWARD

        p.backend_a.emit_move(1919 - 40, 540)     # 往回推一下，然后停住
        p.clock.advance(150)
        p.a._check_edge_hold(p.clock())
        assert p.a.mode == Mode.LOCAL
    finally:
        p.close()


def test_exit_hold_expires(tmp_path):
    p = Pair(tmp_path, dwell_ms=100)
    try:
        assert p.wait_connected()
        p.backend_a.emit_move(1919, 540)
        p.clock.advance(150)
        p.a._check_edge_hold(p.clock())
        assert p.a.mode == Mode.FORWARD

        p.backend_a.emit_move(1919 - 40, 540)
        p.clock.advance(600)                      # 超过「最近外推」窗口
        p.a._check_edge_hold(p.clock())
        assert p.a.mode == Mode.FORWARD           # 仍然停留在对端
    finally:
        p.close()


def test_share_mouse_disabled(tmp_path):
    p = Pair(tmp_path, share_mouse=False)
    try:
        assert p.wait_connected()
        p.backend_a.emit_move(1919, 540)
        assert p.a.mode == Mode.LOCAL
    finally:
        p.close()


def test_share_keyboard_disabled(tmp_path):
    p = Pair(tmp_path, share_keyboard=False)
    try:
        assert p.wait_connected()
        p.enter_forward()
        p.backend_b.clear()
        assert p.backend_a.emit_key(65, True) is True
        time.sleep(0.2)
        assert p.backend_b.injected_keys == []
    finally:
        p.close()


# --------------------------------------------------------------------------- #
# 剪贴板
# --------------------------------------------------------------------------- #
def test_clipboard_text_a_to_b(pair):
    assert pair.wait_connected()
    pair.clip_a.set_text("下班啦")
    pair.a._poll_clipboard()
    assert wait_until(lambda: pair.clip_b.text == "下班啦", timeout=3)
    assert wait_until(lambda: pair.rec_b.count("clipboard_received") == 1, timeout=3)


def test_clipboard_text_b_to_a(pair):
    assert pair.wait_connected()
    pair.clip_b.set_text("hello from B")
    pair.b._poll_clipboard()
    assert wait_until(lambda: pair.clip_a.text == "hello from B", timeout=3)


def test_clipboard_no_echo(pair):
    assert pair.wait_connected()
    pair.clip_a.set_text("x")
    pair.a._poll_clipboard()
    assert wait_until(lambda: pair.clip_b.text == "x", timeout=3)
    # B 写入剪贴板后不应再回传给 A
    pair.b._poll_clipboard()
    time.sleep(0.2)
    assert pair.rec_a.count("clipboard_sent") <= 1


def test_clipboard_files_trigger_transfer(pair, tmp_path):
    assert pair.wait_connected()
    src = tmp_path / "shared.txt"
    src.write_bytes(b"cross-device clipboard" * 100)
    pair.clip_a.set_files([str(src)])
    pair.a._poll_clipboard()
    assert wait_until(lambda: any(t.status == "done" for t in pair.files_b.transfers()), timeout=10)
    received = [t for t in pair.files_b.transfers() if t.status == "done"][0]
    assert os.path.exists(received.path)
    assert open(received.path, "rb").read() == src.read_bytes()
    assert wait_until(lambda: pair.rec_b.count("clipboard_received") == 1, timeout=3)


def test_send_files_direct(pair, tmp_path):
    assert pair.wait_connected()
    src = tmp_path / "direct.bin"
    src.write_bytes(b"direct" * 1000)
    ids = pair.a.send_files([str(src)])
    assert len(ids) == 1
    assert wait_until(lambda: any(t.status == "done" for t in pair.files_b.transfers()), timeout=10)
    assert wait_until(lambda: pair.rec_a.count("files_sent") == 1, timeout=3)


def test_send_text_puts_on_peer_clipboard(pair):
    assert pair.wait_connected()
    assert pair.a.send_text("拖拽的文本") is True
    assert wait_until(lambda: pair.clip_b.text == "拖拽的文本", timeout=3)


def test_notify_file_received_writes_clipboard(pair, tmp_path):
    assert pair.wait_connected()
    src = tmp_path / "clip.bin"
    src.write_bytes(b"z" * 100)
    pair.a.send_files([str(src)])
    assert wait_until(lambda: any(t.status == "done" for t in pair.files_b.transfers()), timeout=10)
    received = [t for t in pair.files_b.transfers() if t.status == "done"][0]
    pair.b.notify_file_received([received.path])
    assert pair.clip_b.files == [received.path]
