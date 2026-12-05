# -*- coding: utf-8 -*-
"""文件传输测试：端到端回环、校验、去重、打包、取消。"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import threading
import time

import pytest

from app.link import protocol as proto
from app.link.files import FileTransferManager, Transfer, default_receive_dir
from app.link.transport import Connection, EventBus
from tests.conftest import EventRecorder, wait_until


class Wire:
    """把两个 :class:`FileTransferManager` 通过回环连接接起来。"""

    def __init__(self, tmp_path, chunk_size=proto.CHUNK_SIZE, ack_every=proto.ACK_EVERY):
        left, right = socket.socketpair()
        self.bus_a = EventBus("files-a")
        self.bus_b = EventBus("files-b")
        self.rec_a = EventRecorder(self.bus_a, ["transfer_started", "transfer_progress", "transfer_finished",
                                                 "transfer_incoming"])
        self.rec_b = EventRecorder(self.bus_b, ["transfer_started", "transfer_progress", "transfer_finished",
                                                 "transfer_incoming"])
        self.conn_a = Connection(left, ("local", 0), on_frame=self._frame_a, name="fa")
        self.conn_b = Connection(right, ("local", 0), on_frame=self._frame_b, name="fb")
        self.dir_a = tmp_path / "a"
        self.dir_b = tmp_path / "b"
        self.dir_a.mkdir(exist_ok=True)
        self.dir_b.mkdir(exist_ok=True)
        self.a = FileTransferManager(
            send_json=self.conn_a.send_json,
            send_chunk=lambda tid, idx, data: self.conn_a.send_raw_frame(proto.encode_chunk(tid, idx, data)),
            events=self.bus_a,
            receive_dir=str(self.dir_a),
            chunk_size=chunk_size,
            ack_every=ack_every,
        )
        self.b = FileTransferManager(
            send_json=self.conn_b.send_json,
            send_chunk=lambda tid, idx, data: self.conn_b.send_raw_frame(proto.encode_chunk(tid, idx, data)),
            events=self.bus_b,
            receive_dir=str(self.dir_b),
            chunk_size=chunk_size,
            ack_every=ack_every,
        )
        self.conn_a.start()
        self.conn_b.start()

    def _frame_a(self, msg_type, payload):
        """A 收到的帧来自 B → 交给 A 自己的管理器处理。"""
        if msg_type == proto.T_JSON:
            self.a.handle_message(json.loads(payload.decode("utf-8")))
        elif msg_type == proto.T_BINARY:
            tid, idx, data = proto.decode_chunk(payload)
            self.a.handle_chunk(tid, idx, data)

    def _frame_b(self, msg_type, payload):
        """B 收到的帧来自 A → 交给 B 自己的管理器处理。"""
        if msg_type == proto.T_JSON:
            self.b.handle_message(json.loads(payload.decode("utf-8")))
        elif msg_type == proto.T_BINARY:
            tid, idx, data = proto.decode_chunk(payload)
            self.b.handle_chunk(tid, idx, data)

    def close(self):
        self.conn_a.close()
        self.conn_b.close()
        self.bus_a.close()
        self.bus_b.close()


def make_file(path, size, seed=b"0"):
    data = (seed * 1024)[:size] if size <= 1024 else (seed * (size // len(seed) + 1))[:size]
    path.write_bytes(data)
    return path


def _to_manager(manager, msg_type, payload):
    """把连接收到的帧交给 FileTransferManager。"""
    if msg_type == proto.T_JSON:
        manager.handle_message(json.loads(payload.decode("utf-8")))
    elif msg_type == proto.T_BINARY:
        tid, idx, data = proto.decode_chunk(payload)
        manager.handle_chunk(tid, idx, data)


def sha(path):
    from pathlib import Path

    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.fixture()
def wire(tmp_path):
    w = Wire(tmp_path)
    try:
        yield w
    finally:
        w.close()


def test_send_and_receive_small_file(wire, tmp_path):
    src = make_file(tmp_path / "hello.txt", 1234, b"abc")
    ids = wire.a.send_files([str(src)])
    assert len(ids) == 1
    assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=10)
    received = [t for t in wire.b.transfers() if t.status == "done"][0]
    assert received.name == "hello.txt"
    assert received.size == 1234
    assert os.path.exists(received.path)
    assert sha(received.path) == sha(src)
    assert wire.rec_b.count("transfer_started") == 1
    assert wire.rec_b.count("transfer_finished") == 1


def test_send_and_receive_multi_chunk_file(wire, tmp_path):
    src = make_file(tmp_path / "big.bin", 3 * 1024 * 1024 + 17, b"\x01\x02\x03")
    wire.a.send_files([str(src)])
    assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=30)
    received = [t for t in wire.b.transfers() if t.status == "done"][0]
    assert sha(received.path) == sha(src)
    # 进度事件被节流，不应等于分片数
    assert wire.rec_b.count("transfer_progress") < 20


def test_zero_byte_file(wire, tmp_path):
    src = tmp_path / "empty.txt"
    src.write_bytes(b"")
    wire.a.send_files([str(src)])
    assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=10)
    received = [t for t in wire.b.transfers() if t.status == "done"][0]
    assert os.path.getsize(received.path) == 0


def test_deduplicates_existing_name(wire, tmp_path):
    src = make_file(tmp_path / "dup.txt", 100, b"x")
    wire.a.send_files([str(src)])
    assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=10)
    wire.a.send_files([str(src)])
    assert wait_until(lambda: sum(1 for t in wire.b.transfers() if t.status == "done") == 2, timeout=10)
    names = sorted(os.path.basename(t.path) for t in wire.b.transfers() if t.status == "done")
    assert names == ["dup (1).txt", "dup.txt"]


def test_directory_is_zipped(wire, tmp_path):
    folder = tmp_path / "folder"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_bytes(b"hello")
    (folder / "sub" / "b.txt").write_bytes(b"world")
    wire.a.send_files([str(folder)])
    assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=20)
    received = [t for t in wire.b.transfers() if t.status == "done"][0]
    assert received.name.endswith(".zip")
    import zipfile

    with zipfile.ZipFile(received.path) as zf:
        names = set(zf.namelist())
    assert any(n.endswith("a.txt") for n in names)
    assert any(n.endswith("b.txt") for n in names)


def test_multiple_files_in_parallel(wire, tmp_path):
    sources = [make_file(tmp_path / f"f{i}.bin", 200_000, bytes([i])) for i in range(5)]
    wire.a.send_files([str(p) for p in sources])
    assert wait_until(lambda: sum(1 for t in wire.b.transfers() if t.status == "done") == 5, timeout=30)
    for src in sources:
        assert any(sha(t.path) == sha(src) for t in wire.b.transfers() if t.status == "done")


def test_cancel_transfer(wire, tmp_path):
    # 调小分片让传输足够慢，确保取消发生在传输过程中
    wire.a.chunk_size = wire.b.chunk_size = 4096
    wire.a.ack_every = wire.b.ack_every = 16
    src = make_file(tmp_path / "cancel.bin", 8 * 1024 * 1024, b"z")
    ids = wire.a.send_files([str(src)])
    time.sleep(0.05)
    assert wire.a.cancel(ids[0]) is True
    assert wait_until(lambda: any(t.status == "cancelled" for t in wire.a.transfers()), timeout=5)


def test_manual_accept_flow(wire, tmp_path):
    wire.b.auto_accept = False
    src = make_file(tmp_path / "manual.txt", 500, b"m")
    ids = wire.a.send_files([str(src)])
    assert wait_until(lambda: bool(wire.rec_b.count("transfer_incoming")), timeout=10)
    assert wire.b.accept(ids[0]) is True
    assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=10)


def test_reject_transfer(wire, tmp_path):
    wire.b.auto_accept = False
    src = make_file(tmp_path / "reject.txt", 500, b"r")
    ids = wire.a.send_files([str(src)])
    assert wait_until(lambda: bool(wire.rec_b.count("transfer_incoming")), timeout=10)
    assert wire.b.reject(ids[0], "no") is True
    assert wait_until(lambda: any(t.status == "error" for t in wire.a.transfers()), timeout=10)


def test_checksum_mismatch_detected(tmp_path):
    """伪造一个 SHA-256 不匹配的文件，接收端必须报错。"""
    left, right = socket.socketpair()
    bus = EventBus("bad")
    EventRecorder(bus, ["transfer_finished"])
    received = {}

    def on_frame(msg_type, payload):
        if msg_type == proto.T_JSON:
            message = json.loads(payload.decode("utf-8"))
            received["last"] = message
            if message["t"] == "file_offer":
                conn_b.send_json(proto.file_accept(message["id"]))
            elif message["t"] == "file_done":
                # 谎报校验失败
                conn_b.send_json(proto.file_complete(message["id"], False, error="bad"))
        elif msg_type == proto.T_BINARY:
            tid, idx, _data = proto.decode_chunk(payload)
            conn_b.send_json(proto.file_ack(tid, idx))

    conn_a = Connection(left, ("local", 0), on_frame=lambda t, p: _to_manager(manager, t, p))
    conn_b = Connection(right, ("local", 0), on_frame=on_frame)
    manager = FileTransferManager(
        send_json=conn_a.send_json,
        send_chunk=lambda tid, idx, data: conn_a.send_raw_frame(proto.encode_chunk(tid, idx, data)),
        events=bus,
        receive_dir=str(tmp_path / "recv"),
        chunk_size=1024,
        ack_every=4,
    )
    conn_a.start()
    conn_b.start()
    try:
        src = tmp_path / "corrupt.bin"
        src.write_bytes(b"a" * 4096)
        manager.send_files([str(src)])
        assert wait_until(lambda: any(t.status == "error" for t in manager.transfers()), timeout=10)
    finally:
        conn_a.close()
        conn_b.close()
        bus.close()


def test_transfer_progress_and_speed(wire, tmp_path):
    src = make_file(tmp_path / "speed.bin", 1024 * 1024, b"q")
    wire.a.send_files([str(src)])
    assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=20)
    transfer = [t for t in wire.b.transfers() if t.status == "done"][0]
    assert transfer.percent == 1.0
    assert transfer.speed > 0
    data = transfer.to_dict()
    assert data["direction"] == "recv"
    assert data["status"] == "done"


def test_default_receive_dir_is_under_downloads():
    path = default_receive_dir()
    assert path.endswith("WorkOut")
    assert os.path.isabs(path)


def test_small_chunks_and_frequent_acks(tmp_path):
    """把分片调小、确认窗口调紧，验证背压逻辑不会死锁。"""
    wire = Wire(tmp_path, chunk_size=4096, ack_every=2)
    try:
        src = make_file(tmp_path / "tight.bin", 200_000, b"t")
        wire.a.send_files([str(src)])
        assert wait_until(lambda: any(t.status == "done" for t in wire.b.transfers()), timeout=30)
        received = [t for t in wire.b.transfers() if t.status == "done"][0]
        assert sha(received.path) == sha(src)
    finally:
        wire.close()
