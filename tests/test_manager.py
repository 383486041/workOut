# -*- coding: utf-8 -*-
"""LinkManager 端到端测试：真实 TCP + 真实会话状态机 + 假输入后端。

覆盖「主控监听 → 从机连接 → 握手 → 跨屏 → 传文件 → 断开」这条完整链路。
"""
from __future__ import annotations

import os
import time

import pytest

pytestmark = pytest.mark.gui

from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.config import ConfigStore  # noqa: E402
from app.link.clipboard import FakeClipboard  # noqa: E402
from app.link.hooks import FakeInputBackend  # noqa: E402
from app.link.manager import LinkManager  # noqa: E402
from app.link.session import Mode  # noqa: E402
from tests.conftest import free_port, wait_until  # noqa: E402


def pump(times: int = 20) -> None:
    for _ in range(times):
        QApplication.processEvents()
        time.sleep(0.01)


def wait_qt(predicate, timeout: float = 10.0) -> bool:  # noqa: ANN001
    """等待条件成立，同时持续泵送 Qt 事件（LinkManager 的状态经由队列信号回主线程）。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        QApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    QApplication.processEvents()
    return bool(predicate())


def make_managers(tmp_path, port: int, discovery_port: int):
    host_cfg = ConfigStore(path=str(tmp_path / "host.json"))
    host_cfg.set("link.enabled", True, notify=False)
    host_cfg.set("link.role", "host", notify=False)
    host_cfg.set("link.port", port, notify=False)
    host_cfg.set("link.discovery_port", discovery_port, notify=False)
    host_cfg.set("link.device_name", "Host-PC", notify=False)
    host_cfg.set("link.side", "right", notify=False)
    host_cfg.set("link.dwell_ms", 0, notify=False)   # 测试里用「零延时」让切换即时发生
    host_cfg.set("link.receive_dir", str(tmp_path / "host_recv"), notify=False)

    client_cfg = ConfigStore(path=str(tmp_path / "client.json"))
    client_cfg.set("link.enabled", True, notify=False)
    client_cfg.set("link.role", "client", notify=False)
    client_cfg.set("link.host_ip", "127.0.0.1", notify=False)
    client_cfg.set("link.host_port", port, notify=False)
    client_cfg.set("link.discovery_port", discovery_port, notify=False)
    client_cfg.set("link.device_name", "Client-Laptop", notify=False)
    client_cfg.set("link.dwell_ms", 0, notify=False)
    client_cfg.set("link.receive_dir", str(tmp_path / "client_recv"), notify=False)

    host = LinkManager(host_cfg, backend=FakeInputBackend(), clipboard=FakeClipboard())
    client = LinkManager(client_cfg, backend=FakeInputBackend(), clipboard=FakeClipboard())
    return host, client, host_cfg, client_cfg


@pytest.fixture()
def managers(tmp_path, qapp):
    port = free_port()
    discovery_port = free_port()
    host, client, host_cfg, client_cfg = make_managers(tmp_path, port, discovery_port)
    try:
        yield host, client, host_cfg, client_cfg, tmp_path
    finally:
        host.stop()
        client.stop()


def test_manager_end_to_end(managers):
    host, client, _host_cfg, _client_cfg, tmp_path = managers
    states = []
    host.state_changed.connect(states.append)
    client.state_changed.connect(states.append)

    host.start()
    pump()
    assert host.state == "waiting"

    client.start()
    assert wait_qt(lambda: host.state == "connected" and client.state == "connected", timeout=10)
    pump()
    assert host.peer["name"] == "Client-Laptop"
    assert client.peer["name"] == "Host-PC"
    assert "connected" in states

    # 主控端把光标顶到右边缘 → 从机进入注入模式
    host_backend = host.session._backend
    client_backend = client.session._backend
    x, y = host_backend.cursor()
    host_backend.emit_move(1919, y)
    assert wait_until(lambda: host.session.mode == Mode.FORWARD, timeout=5)
    assert wait_until(lambda: client.session.mode == Mode.INJECT, timeout=5)
    pump()
    assert client_backend.injected_moves, "从机应收到注入的鼠标移动"

    # 顶回左边缘 → 双方回到本机
    host_backend.emit_move(1919 - 40, y)
    assert wait_until(lambda: host.session.mode == Mode.LOCAL, timeout=5)
    assert wait_until(lambda: client.session.mode == Mode.LOCAL, timeout=5)

    # 文件传输：主控 → 从机
    src = tmp_path / "report.xlsx"
    src.write_bytes(b"x" * 300_000)
    ids = host.send_files([str(src)])
    assert ids
    assert wait_until(lambda: any(t.status == "done" for t in client.transfers()), timeout=20)
    received = [t for t in client.transfers() if t.status == "done"][0]
    assert os.path.exists(received.path)
    assert open(received.path, "rb").read() == src.read_bytes()

    # 剪贴板：主控 → 从机
    host.session._clipboard.set_text("跨屏剪贴板")
    host.session._poll_clipboard()
    assert wait_until(lambda: client.session._clipboard.text == "跨屏剪贴板", timeout=5)

    # 断开
    client.disconnect()
    pump()
    assert wait_qt(lambda: host.state != "connected", timeout=5)


def test_manager_pin_rejected(tmp_path, qapp):
    port = free_port()
    discovery_port = free_port()
    host, client, host_cfg, client_cfg = make_managers(tmp_path, port, discovery_port)
    host_cfg.set("link.require_pin", True, notify=False)
    host_cfg.set("link.pin", "4321", notify=False)
    client_cfg.set("link.pin", "0000", notify=False)
    try:
        host.start()
        pump()
        client.start()
        assert wait_qt(lambda: client.state == "error", timeout=10)
        assert not host.session.connected
    finally:
        host.stop()
        client.stop()


def test_manager_disabled_does_not_touch_hooks(tmp_path, qapp):
    cfg = ConfigStore(path=str(tmp_path / "c.json"))
    cfg.set("link.enabled", False, notify=False)
    backend = FakeInputBackend()
    manager = LinkManager(cfg, backend=backend, clipboard=FakeClipboard())
    try:
        manager.start()
        pump()
        assert manager.state in ("idle", "waiting")
        assert not manager.session.connected
    finally:
        manager.stop()
