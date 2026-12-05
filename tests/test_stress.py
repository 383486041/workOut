# -*- coding: utf-8 -*-
"""压测：吞吐、风暴、长时间运行与内存稳定性。

这些用例默认包含在测试套件里（标记为 ``slow``），可用
``pytest -m "not slow"`` 跳过。运行时间约 1~3 分钟。
"""
from __future__ import annotations

import gc
import hashlib
import json
import os
import random
import socket
import time
import tracemalloc
from typing import List

import pytest

from app.config import ConfigStore
from app.link import protocol as proto
from app.link.edge import EdgeDetector, Rect
from app.link.files import FileTransferManager
from app.link.hooks import FakeInputBackend
from app.link.session import LinkSession, Mode
from app.link.transport import Connection, EventBus, LinkClient, LinkServer
from tests.conftest import EventRecorder, free_port, wait_until
from tests.test_files import Wire, make_file, sha
from tests.test_session import Pair

pytestmark = pytest.mark.slow


# --------------------------------------------------------------------------- #
# 协议层
# --------------------------------------------------------------------------- #
def test_protocol_encode_decode_throughput():
    messages = [{"t": "clip", "kind": "text", "data": "x" * 64} for _ in range(1000)]
    start = time.perf_counter()
    blob = b"".join(proto.encode_json(m) for m in messages)
    reader = proto.FrameReader()
    frames = reader.feed(blob)
    elapsed = time.perf_counter() - start
    assert len(frames) == len(messages)
    rate = len(messages) / elapsed
    print(f"\n[bench] JSON 帧编解码: {rate:,.0f} 帧/秒, {len(blob) / elapsed / 1024 / 1024:.1f} MB/s")
    assert rate > 5000


def test_mouse_frame_throughput():
    start = time.perf_counter()
    blob = b"".join(proto.encode_mouse(i % 1920, i % 1080) for i in range(20000))
    reader = proto.FrameReader()
    frames = reader.feed(blob)
    elapsed = time.perf_counter() - start
    assert len(frames) == 20000
    rate = len(frames) / elapsed
    print(f"\n[bench] 鼠标帧: {rate:,.0f} 帧/秒")
    assert rate > 20000


def test_frame_reader_fuzz_random_splits():
    rng = random.Random(42)
    blob = b"".join(proto.encode_json({"t": "ping", "i": i, "pad": "y" * rng.randint(0, 300)})
                    for i in range(5000))
    reader = proto.FrameReader()
    offset = 0
    seen = 0
    while offset < len(blob):
        step = rng.randint(1, 4096)
        seen += len(reader.feed(blob[offset:offset + step]))
        offset += step
    assert seen == 5000


def test_edge_detector_random_walk():
    rng = random.Random(7)
    rect = Rect(0, 0, 1920, 1080)
    det = EdgeDetector(dwell_ms=80, tolerance=2)
    x, y = 960, 540
    triggers = 0
    start = time.perf_counter()
    for step in range(200000):
        dx = rng.randint(0, 40)      # 持续向右推（模拟用户把鼠标顶在右边缘）
        dy = rng.randint(-12, 12)
        x = min(max(x + dx, rect.left), rect.right)
        y = min(max(y + dy, rect.top), rect.bottom)
        if det.feed(rect, x, y, dx, dy, "right", step * 4):
            triggers += 1
            x = 960
    elapsed = time.perf_counter() - start
    print(f"\n[bench] 边缘检测: {200000 / elapsed:,.0f} 次/秒, 触发 {triggers} 次")
    assert triggers > 100


# --------------------------------------------------------------------------- #
# 传输层
# --------------------------------------------------------------------------- #
def test_reconnect_storm():
    port = free_port()
    server = LinkServer(port=port, host="127.0.0.1", on_frame=lambda conn, t, p: None)
    server.start()
    try:
        for _ in range(200):
            client = LinkClient("127.0.0.1", port, on_frame=lambda t, p: None, reconnect=False)
            client.start()
            assert wait_until(lambda: client.connected, timeout=3)
            client.stop()
        assert server.connections == [] or all(c.closed for c in server.connections)
    finally:
        server.stop()


def test_connection_frame_flood():
    left, right = socket.socketpair()
    received = []
    a = Connection(left, ("l", 0), on_frame=lambda t, p: None, name="a")
    b = Connection(right, ("r", 0), on_frame=lambda t, p: received.append(t), name="b")
    a.start()
    b.start()
    try:
        start = time.perf_counter()
        for index in range(50000):
            a.send_mouse(index % 1920, index % 1080)
        a.send_json({"t": "end"})
        assert wait_until(lambda: any(t == proto.T_JSON for t in received), timeout=20)
        elapsed = time.perf_counter() - start
        print(f"\n[bench] 鼠标帧洪泛: {50000 / elapsed:,.0f} 帧/秒, "
              f"接收 {len(received)} 帧, 丢弃 {a.dropped_mouse}")
        assert len(received) > 0
    finally:
        a.close()
        b.close()


def test_large_payload_stream():
    left, right = socket.socketpair()
    received: List[bytes] = []
    a = Connection(left, ("l", 0), on_frame=lambda t, p: None, name="a")
    b = Connection(right, ("r", 0), on_frame=lambda t, p: received.append(p), name="b")
    a.start()
    b.start()
    try:
        payload = os.urandom(4 * 1024 * 1024)
        start = time.perf_counter()
        a.send_raw_frame(proto.encode_chunk(1, 0, payload))
        assert wait_until(lambda: bool(received), timeout=30)
        elapsed = time.perf_counter() - start
        assert len(received[0]) == len(payload) + proto.BINARY_HEADER.size
        print(f"\n[bench] 4MB 单帧吞吐: {len(payload) / elapsed / 1024 / 1024:.1f} MB/s")
    finally:
        a.close()
        b.close()


# --------------------------------------------------------------------------- #
# 文件传输
# --------------------------------------------------------------------------- #
def test_file_transfer_64mb(tmp_path):
    wire = Wire(tmp_path)
    try:
        src = make_file(tmp_path / "big64.bin", 64 * 1024 * 1024, b"\x5a")
        start = time.perf_counter()
        wire.a.send_files([str(src)])
        assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=180)
        elapsed = time.perf_counter() - start
        received = [t for t in wire.b.transfers() if t.status == "done"][0]
        assert sha(received.path) == sha(src)
        print(f"\n[bench] 64MB 文件传输: {64 / elapsed:.1f} MB/s, 校验通过")
    finally:
        wire.close()


def test_many_small_files(tmp_path):
    wire = Wire(tmp_path)
    try:
        sources = []
        for index in range(40):
            path = tmp_path / f"small{index}.bin"
            path.write_bytes(os.urandom(20_000))
            sources.append(path)
        start = time.perf_counter()
        wire.a.send_files([str(p) for p in sources])
        assert wait_until(
            lambda: sum(1 for t in wire.b.transfers() if t.status == "done") == len(sources),
            timeout=120,
        )
        elapsed = time.perf_counter() - start
        print(f"\n[bench] 40 个小文件: {elapsed:.1f}s")
        for src in sources:
            assert any(sha(t.path) == sha(src) for t in wire.b.transfers() if t.status == "done")
    finally:
        wire.close()


def test_transfer_memory_is_stable(tmp_path):
    wire = Wire(tmp_path)
    try:
        src = tmp_path / "mem.bin"
        src.write_bytes(b"m" * 200_000)
        for _ in range(5):   # 预热
            wire.a.send_files([str(src)])
            assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=20)
            wire.a._transfers.clear()
            wire.b._transfers.clear()
        gc.collect()
        tracemalloc.start()
        before = tracemalloc.take_snapshot()
        for _ in range(40):
            wire.a.send_files([str(src)])
            assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=20)
            wire.a._transfers.clear()
            wire.b._transfers.clear()
        gc.collect()
        after = tracemalloc.take_snapshot()
        growth = sum(stat.size_diff for stat in after.compare_to(before, "lineno"))
        tracemalloc.stop()
        print(f"\n[bench] 40 次传输后内存增长: {growth / 1024:.0f} KB")
        assert growth < 8 * 1024 * 1024
    finally:
        wire.close()


# --------------------------------------------------------------------------- #
# 会话状态机
# --------------------------------------------------------------------------- #
def test_switch_storm(tmp_path):
    pair = Pair(tmp_path, dwell_ms=0)
    try:
        assert pair.wait_connected()
        start = time.perf_counter()
        for _index in range(200):
            pair.backend_a.emit_move(1919, 540)
            assert wait_until(lambda: pair.a.mode == Mode.FORWARD, timeout=5)
            pair.clock.advance(400)
            pair.backend_a.emit_move(1919 - 40, 540)
            assert wait_until(lambda: pair.a.mode == Mode.LOCAL, timeout=5)
            pair.clock.advance(400)
        elapsed = time.perf_counter() - start
        print(f"\n[bench] 200 次来回切换: {elapsed:.1f}s, 切换计数 {pair.a.switches}")
        assert pair.a.switches >= 200
    finally:
        pair.close()


def test_mouse_flood_through_session(tmp_path):
    pair = Pair(tmp_path, dwell_ms=0)
    try:
        assert pair.wait_connected()
        pair.enter_forward()
        pair.backend_b.clear()
        start = time.perf_counter()
        for index in range(20000):
            pair.backend_a.emit_move(1919 + (index % 50) + 1, 540)
        elapsed = time.perf_counter() - start
        # 事件全部被转发端处理；注入端收到的是「合并后的最终位置」
        assert pair.a.forwarded_moves == 20000
        assert wait_until(lambda: bool(pair.backend_b.injected_moves), timeout=20)
        last_x, _last_y = pair.backend_b.injected_moves[-1]
        assert last_x == 1599, f"最终位置应被夹到对端屏幕右边缘, 实际 {last_x}"
        print(f"\n[bench] 会话转发: {20000 / elapsed:,.0f} 事件/秒, "
              f"发送端处理 {pair.a.forwarded_moves} 次, 注入端收到 {pair.b.injected_moves} 帧"
              f"（合并率 {100 * (1 - pair.b.injected_moves / 20000):.1f}%）")
    finally:
        pair.close()


def test_concurrent_sessions(tmp_path):
    """5 条会话并行收发，验证互不干扰。"""
    for index in range(5):
        (tmp_path / f"p{index}").mkdir(parents=True, exist_ok=True)
    pairs = [Pair(tmp_path / f"p{i}", dwell_ms=0) for i in range(5)]
    try:
        for pair in pairs:
            assert pair.wait_connected()
        for pair in pairs:
            pair.enter_forward()
        for index, pair in enumerate(pairs):
            pair.backend_a.emit_move(1919 + 30 + index, 540)
        for pair in pairs:
            assert wait_until(lambda: pair.b.injected_moves > 0, timeout=5)
            assert pair.a.mode == Mode.FORWARD
    finally:
        for pair in pairs:
            pair.close()


def test_clipboard_churn(tmp_path):
    pair = Pair(tmp_path, dwell_ms=0)
    try:
        assert pair.wait_connected()
        for index in range(200):
            pair.clip_a.set_text(f"text-{index}")
            pair.a._poll_clipboard()
            assert wait_until(lambda: pair.clip_b.text == f"text-{index}", timeout=5)
        assert wait_until(lambda: pair.rec_a.count("clipboard_sent") >= 200, timeout=5)
    finally:
        pair.close()


# --------------------------------------------------------------------------- #
# 配置 / 调度
# --------------------------------------------------------------------------- #
def test_config_save_load_cycles(tmp_path):
    path = str(tmp_path / "config.json")
    cfg = ConfigStore(path=path)
    start = time.perf_counter()
    for index in range(500):
        cfg.set("reminder.snooze_minutes", (index % 60) + 1)
        other = ConfigStore(path=path)
        assert other.get("reminder.snooze_minutes") == (index % 60) + 1
    elapsed = time.perf_counter() - start
    print(f"\n[bench] 配置写入+重载: {500 / elapsed:.0f} 次/秒")


def test_scheduler_three_years(tmp_path):
    """三年分钟级模拟：触发次数必须精确。"""
    import datetime as dt

    from app.scheduler import ReminderScheduler

    cfg = ConfigStore(path=str(tmp_path / "c.json"))
    cfg.set("reminder.times", ["18:00"], notify=False)
    clock = {"now": dt.datetime(2026, 1, 1)}
    sched = ReminderScheduler(cfg, now_fn=lambda: clock["now"])
    fired = []
    sched.triggered.connect(lambda reason: fired.append(reason))

    start = clock["now"]
    end = dt.datetime(2029, 1, 1)
    delta = dt.timedelta(minutes=1)
    current = start
    while current < end:
        clock["now"] = current
        sched.poll()
        current += delta

    expected = 0
    day = start.date()
    while day < end.date():
        if day.weekday() < 5:
            expected += 1
        day += dt.timedelta(days=1)
    assert len(fired) == expected
    print(f"\n[bench] 三年调度模拟: {len(fired)} 次触发，与预期一致")
