# -*- coding: utf-8 -*-
"""局域网设备发现（UDP 广播）。

主控端每 ``interval`` 秒广播一次「信标」，从机端监听并维护设备列表。
同一台机器上的两个实例也能互相发现（额外向 127.0.0.1 发送一份）。
"""
from __future__ import annotations

import json
import socket
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from app.link.protocol import PROTOCOL_VERSION, SERVICE_NAME

BEACON_MAGIC = "workout-link-beacon"
DEFAULT_INTERVAL = 1.0
DEVICE_TTL = 6.0


def _is_private(ip: str) -> bool:
    """是否为局域网地址（10/8、172.16/12、192.168/16）。"""
    try:
        parts = [int(p) for p in ip.split(".")]
    except ValueError:
        return False
    if len(parts) != 4:
        return False
    if parts[0] == 10:
        return True
    if parts[0] == 192 and parts[1] == 168:
        return True
    if parts[0] == 172 and 16 <= parts[1] <= 31:
        return True
    return False


def lan_ips() -> List[str]:
    """本机所有局域网 IPv4 地址（用于 UI 展示，优先私有网段）。"""
    out: List[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip not in out and not ip.startswith("127."):
                out.append(ip)
    except OSError:
        pass
    if not any(_is_private(ip) for ip in out):
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            probe.connect(("8.8.8.8", 80))
            ip = probe.getsockname()[0]
            probe.close()
            if ip not in out:
                out.append(ip)
        except OSError:
            pass
    private = [ip for ip in out if _is_private(ip)]
    others = [ip for ip in out if not _is_private(ip)]
    return private + others


def _beacon_payload(name: str, device_id: str, port: int, pin_required: bool, app_version: str) -> bytes:
    data = {
        "magic": BEACON_MAGIC,
        "svc": SERVICE_NAME,
        "v": PROTOCOL_VERSION,
        "name": name,
        "id": device_id,
        "port": int(port),
        "pin": bool(pin_required),
        "app": app_version,
        "ts": int(time.time()),
    }
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


class Beacon:
    """主控端广播器。"""

    def __init__(
        self,
        *,
        name: str,
        device_id: str,
        port: int,
        discovery_port: int = 24801,
        pin_required: bool = False,
        app_version: str = "",
        interval: float = DEFAULT_INTERVAL,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.name = name
        self.device_id = device_id
        self.port = port
        self.discovery_port = discovery_port
        self.pin_required = pin_required
        self.app_version = app_version
        self.interval = interval
        self._on_error = on_error
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.sent = 0

    def start(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="link-beacon", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        payload = _beacon_payload(self.name, self.device_id, self.port, self.pin_required, self.app_version)
        while not self._stop.is_set():
            for target in ("255.255.255.255", "127.0.0.1"):
                try:
                    self._sock.sendto(payload, (target, self.discovery_port))  # type: ignore[union-attr]
                    self.sent += 1
                except OSError as exc:
                    if self._on_error:
                        self._on_error(f"beacon send failed: {exc}")
            self._stop.wait(self.interval)

    def update(self, *, name: Optional[str] = None, port: Optional[int] = None,
               pin_required: Optional[bool] = None) -> None:
        if name is not None:
            self.name = name
        if port is not None:
            self.port = port
        if pin_required is not None:
            self.pin_required = pin_required

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(1.0)
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None


class Listener:
    """从机端监听器：维护 ``device_id → 设备信息``。"""

    def __init__(
        self,
        *,
        discovery_port: int = 24801,
        on_found: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_lost: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
        self_id: str = "",
    ) -> None:
        self.discovery_port = discovery_port
        self._on_found = on_found
        self._on_lost = on_lost
        self._on_error = on_error
        self.self_id = self_id
        self.devices: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.received = 0

    def start(self) -> bool:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 0)
            except (AttributeError, OSError):
                pass
            sock.bind(("", self.discovery_port))
            sock.settimeout(0.5)
        except OSError as exc:
            if self._on_error:
                self._on_error(f"discovery bind failed: {exc}")
            return False
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="link-discovery", daemon=True)
        self._thread.start()
        return True

    def _loop(self) -> None:
        last_gc = time.monotonic()
        while not self._stop.is_set():
            try:
                data, addr = self._sock.recvfrom(4096)  # type: ignore[union-attr]
            except socket.timeout:  # noqa: UP041
                data = None
            except OSError as exc:
                if not self._stop.is_set() and self._on_error:
                    self._on_error(f"discovery recv failed: {exc}")
                break
            if data:
                self.received += 1
                self._handle(data, addr[0])
            now = time.monotonic()
            if now - last_gc >= 2.0:
                last_gc = now
                self._gc(now)

    def _handle(self, data: bytes, ip: str) -> None:
        try:
            info = json.loads(data.decode("utf-8"))
        except Exception:  # noqa: BLE001
            return
        if not isinstance(info, dict) or info.get("magic") != BEACON_MAGIC:
            return
        if int(info.get("v", 0)) != PROTOCOL_VERSION:
            return
        device_id = str(info.get("id") or "")
        if not device_id or (self.self_id and device_id == self.self_id):
            return
        device = {
            "id": device_id,
            "name": str(info.get("name") or ip),
            "ip": ip,
            "port": int(info.get("port") or 24800),
            "pin": bool(info.get("pin")),
            "app": str(info.get("app") or ""),
            "last_seen": time.monotonic(),
        }
        with self._lock:
            known = device_id in self.devices
            self.devices[device_id] = device
        if not known and self._on_found:
            try:
                self._on_found(dict(device))
            except Exception:  # noqa: BLE001
                pass

    def _gc(self, now: float) -> None:
        with self._lock:
            expired = [k for k, v in self.devices.items() if now - v["last_seen"] > DEVICE_TTL]
            for key in expired:
                self.devices.pop(key, None)
        for key in expired:
            if self._on_lost:
                try:
                    self._on_lost(key)
                except Exception:  # noqa: BLE001
                    pass

    def list_devices(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(v) for v in self.devices.values()]

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(1.0)
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
