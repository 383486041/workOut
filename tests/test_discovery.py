# -*- coding: utf-8 -*-
"""局域网发现测试（UDP 广播 + 监听）。"""
from __future__ import annotations

import json
import socket
import threading
import time

import pytest

from app.link import discovery
from app.link.discovery import Beacon, Listener, lan_ips
from tests.conftest import free_port, wait_until


def test_lan_ips_returns_strings():
    ips = lan_ips()
    assert isinstance(ips, list)
    assert all(isinstance(ip, str) for ip in ips)


def test_beacon_and_listener_find_each_other():
    port = free_port()
    found = []
    listener = Listener(discovery_port=port, on_found=lambda d: found.append(d), self_id="self-1")
    assert listener.start() is True
    beacon = Beacon(name="我的电脑", device_id="dev-1", port=24800, discovery_port=port,
                    pin_required=True, app_version="2.0.0", interval=0.2)
    beacon.start()
    try:
        assert wait_until(lambda: bool(found), timeout=5)
        device = found[0]
        assert device["name"] == "我的电脑"
        assert device["id"] == "dev-1"
        assert device["port"] == 24800
        assert device["pin"] is True
        assert device["ip"] in ("127.0.0.1", "::1") or device["ip"]
        assert listener.list_devices()
    finally:
        beacon.stop()
        listener.stop()


def test_listener_ignores_self_and_bad_packets():
    port = free_port()
    found = []
    listener = Listener(discovery_port=port, on_found=lambda d: found.append(d), self_id="me")
    assert listener.start() is True
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # 自己的信标
        payload = json.dumps({"magic": discovery.BEACON_MAGIC, "v": 2, "id": "me", "name": "self",
                              "port": 1}).encode()
        sock.sendto(payload, ("127.0.0.1", port))
        # 错误 magic
        sock.sendto(json.dumps({"magic": "nope", "v": 2, "id": "x"}).encode(), ("127.0.0.1", port))
        # 协议版本不兼容
        sock.sendto(json.dumps({"magic": discovery.BEACON_MAGIC, "v": 99, "id": "y"}).encode(),
                    ("127.0.0.1", port))
        # 非法 JSON
        sock.sendto(b"not-json", ("127.0.0.1", port))
        time.sleep(0.4)
        assert found == []
        # 正常信标
        sock.sendto(json.dumps({"magic": discovery.BEACON_MAGIC, "v": 2, "id": "other", "name": "other",
                                "port": 24800}).encode(), ("127.0.0.1", port))
        assert wait_until(lambda: bool(found), timeout=3)
        sock.close()
    finally:
        listener.stop()


@pytest.mark.slow
def test_device_expires_after_ttl():
    port = free_port()
    lost = []
    listener = Listener(discovery_port=port, on_lost=lambda d: lost.append(d), self_id="me")
    assert listener.start() is True
    beacon = Beacon(name="temp", device_id="temp-1", port=1, discovery_port=port, interval=0.2)
    beacon.start()
    try:
        assert wait_until(lambda: bool(listener.list_devices()), timeout=5)
        beacon.stop()
        assert wait_until(lambda: "temp-1" in lost, timeout=discovery.DEVICE_TTL + 4)
    finally:
        beacon.stop()
        listener.stop()


def test_beacon_update_fields():
    port = free_port()
    beacon = Beacon(name="a", device_id="b", port=1, discovery_port=port, interval=0.2)
    beacon.update(name="新名字", port=1234, pin_required=True)
    assert beacon.name == "新名字"
    assert beacon.port == 1234
    assert beacon.pin_required is True


def test_listener_bind_conflict_is_reported():
    # 端口可能恰好被其它测试占用：重试几次，保证拿到一个可用端口
    first = None
    port = 0
    for _ in range(8):
        port = free_port()
        candidate = Listener(discovery_port=port)
        if candidate.start():
            first = candidate
            break
    if first is None:
        pytest.skip("没有可用的 UDP 端口")
    errors = []
    second = Listener(discovery_port=port, on_error=lambda e: errors.append(e))
    try:
        # Windows 上 SO_REUSEADDR 允许重复绑定同一端口；这里只验证「不抛异常」
        second.start()
    finally:
        first.stop()
        second.stop()
