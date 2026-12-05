# -*- coding: utf-8 -*-
"""pytest 公共夹具。"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
from typing import Callable, List, Optional, Tuple

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.config import ConfigStore  # noqa: E402
from app.link.transport import Connection, EventBus  # noqa: E402


# --------------------------------------------------------------------------- #
# 基础夹具
# --------------------------------------------------------------------------- #
@pytest.fixture()
def tmp_config(tmp_path) -> ConfigStore:
    return ConfigStore(path=str(tmp_path / "config.json"))


@pytest.fixture()
def bus() -> EventBus:
    event_bus = EventBus("test")
    try:
        yield event_bus
    finally:
        event_bus.close()


@pytest.fixture(scope="session")
def qapp():
    """离屏 Qt 应用（整个会话只创建一次）。"""
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


class Clock:
    """可控毫秒时钟。"""

    def __init__(self, start: int = 0) -> None:
        self.now = start

    def __call__(self) -> int:
        return self.now

    def advance(self, ms: int) -> int:
        self.now += ms
        return self.now


@pytest.fixture()
def clock() -> Clock:
    return Clock()


# --------------------------------------------------------------------------- #
# 事件收集器
# --------------------------------------------------------------------------- #
class EventRecorder:
    """订阅事件总线并记录事件，便于断言。"""

    def __init__(self, event_bus: EventBus, names: Optional[List[str]] = None) -> None:
        self.bus = event_bus
        self.events: List[Tuple[str, dict]] = []
        self._lock = threading.RLock()
        self.names = names or []
        for name in self.names:
            self.bus.on(name, self._make(name))

    def _make(self, name: str) -> Callable:
        def _cb(**payload):
            with self._lock:
                self.events.append((name, payload))

        return _cb

    def count(self, name: str) -> int:
        with self._lock:
            return sum(1 for n, _ in self.events if n == name)

    def last(self, name: str) -> Optional[dict]:
        with self._lock:
            for n, payload in reversed(self.events):
                if n == name:
                    return payload
        return None

    def all(self, name: str) -> List[dict]:
        with self._lock:
            return [p for n, p in self.events if n == name]

    def wait_for(self, name: str, timeout: float = 3.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.count(name):
                return True
            time.sleep(0.01)
        return False


@pytest.fixture()
def recorder(bus) -> EventRecorder:
    return EventRecorder(bus)


# --------------------------------------------------------------------------- #
# 回环连接
# --------------------------------------------------------------------------- #
def make_connection_pair(name: str = "pair") -> Tuple[Connection, Connection]:
    """用 socketpair 构造一对已连接的 :class:`Connection`。"""
    left, right = socket.socketpair()
    a = Connection(left, left.getsockname() or ("local", 0), on_frame=lambda t, p: None, name=f"{name}-a")
    b = Connection(right, right.getsockname() or ("local", 0), on_frame=lambda t, p: None, name=f"{name}-b")
    a.start()
    b.start()
    return a, b


def wait_until(predicate: Callable[[], bool], timeout: float = 3.0, interval: float = 0.01) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


@pytest.fixture()
def conn_pair():
    a, b = make_connection_pair()
    try:
        yield a, b
    finally:
        a.close("test end")
        b.close("test end")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
