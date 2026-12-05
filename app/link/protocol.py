# -*- coding: utf-8 -*-
"""跨屏协作线协议（WorkOut Link Protocol, WLP）。

帧格式（TCP 之上，字节序为大端）::

    +----------------+----------+--------------------+
    | payload length |  type    |      payload       |
    |   (uint32)     | (uint8)  |  (length bytes)    |
    +----------------+----------+--------------------+

* ``type = 1`` JSON 控制消息（UTF-8）
* ``type = 2`` 二进制数据块（文件分片）
* ``type = 3`` 鼠标绝对坐标（8 字节，``<ii`` 小端 x/y）

设计取舍：
* **长度前缀** 而非分隔符 —— 二进制分片无需转义；
* **鼠标走二进制帧** —— 1000Hz 采样下每帧仅 13 字节，且绝对坐标不会漂移；
* **JSON 控制面** —— 握手/剪贴板/文件协商可读性好、易调试、易扩展；
* **协议版本号** —— 握手阶段校验，不兼容时明确拒绝而不是静默出错。
"""
from __future__ import annotations

import json
import struct
from typing import Any, Dict, Iterable, List, Optional, Tuple

PROTOCOL_VERSION = 2
SERVICE_NAME = "workout-link"

HEADER = struct.Struct(">IB")
HEADER_SIZE = HEADER.size
MAX_PAYLOAD = 16 * 1024 * 1024  # 16 MiB，防止恶意/异常帧撑爆内存

T_JSON = 1
T_BINARY = 2
T_MOUSE = 3

MOUSE_STRUCT = struct.Struct("<ii")
BINARY_HEADER = struct.Struct(">II")  # transfer_id, chunk_index

# 文件分片
CHUNK_SIZE = 256 * 1024
ACK_EVERY = 16  # 每发送多少个分片等待一次确认（背压）


# --------------------------------------------------------------------------- #
# 编码
# --------------------------------------------------------------------------- #
def frame(msg_type: int, payload: bytes) -> bytes:
    if len(payload) > MAX_PAYLOAD:
        raise ValueError(f"payload too large: {len(payload)} > {MAX_PAYLOAD}")
    return HEADER.pack(len(payload), msg_type) + payload


def encode_json(message: Dict[str, Any]) -> bytes:
    return frame(T_JSON, json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def encode_mouse(x: int, y: int) -> bytes:
    return frame(T_MOUSE, MOUSE_STRUCT.pack(int(x), int(y)))


def encode_chunk(transfer_id: int, index: int, data: bytes) -> bytes:
    return frame(T_BINARY, BINARY_HEADER.pack(transfer_id & 0xFFFFFFFF, index & 0xFFFFFFFF) + data)


def decode_chunk(payload: bytes) -> Tuple[int, int, bytes]:
    transfer_id, index = BINARY_HEADER.unpack_from(payload, 0)
    return transfer_id, index, payload[BINARY_HEADER.size:]


def decode_mouse(payload: bytes) -> Tuple[int, int]:
    return MOUSE_STRUCT.unpack(payload)


# --------------------------------------------------------------------------- #
# 解码（增量解析器）
# --------------------------------------------------------------------------- #
class FrameReader:
    """把任意切分的字节流还原成帧列表。"""

    __slots__ = ("_buf", "_max_payload")

    def __init__(self, max_payload: int = MAX_PAYLOAD) -> None:
        self._buf = bytearray()
        self._max_payload = max_payload

    def feed(self, data: bytes) -> List[Tuple[int, bytes]]:
        if not data:
            return []
        self._buf.extend(data)
        out: List[Tuple[int, bytes]] = []
        while True:
            if len(self._buf) < HEADER_SIZE:
                break
            length, msg_type = HEADER.unpack_from(self._buf, 0)
            if length > self._max_payload:
                raise ProtocolError(f"frame too large: {length}")
            total = HEADER_SIZE + length
            if len(self._buf) < total:
                break
            payload = bytes(self._buf[HEADER_SIZE:total])
            del self._buf[:total]
            out.append((msg_type, payload))
        return out

    def reset(self) -> None:
        self._buf.clear()

    @property
    def pending(self) -> int:
        return len(self._buf)


class ProtocolError(Exception):
    """协议层错误（帧损坏 / 版本不兼容 / 握手失败）。"""


# --------------------------------------------------------------------------- #
# 常用消息构造
# --------------------------------------------------------------------------- #
def hello(
    *,
    role: str,
    name: str,
    device_id: str,
    screen: Dict[str, int],
    pin: str = "",
    version: str = "",
) -> Dict[str, Any]:
    return {
        "t": "hello",
        "v": PROTOCOL_VERSION,
        "svc": SERVICE_NAME,
        "role": role,
        "name": name,
        "id": device_id,
        "screen": screen,
        "pin": pin,
        "app": version,
    }


def hello_ack(
    *,
    ok: bool,
    name: str = "",
    device_id: str = "",
    screen: Optional[Dict[str, int]] = None,
    side: str = "right",
    reason: str = "",
    version: str = "",
) -> Dict[str, Any]:
    msg: Dict[str, Any] = {"t": "hello_ack", "v": PROTOCOL_VERSION, "ok": ok}
    if ok:
        msg.update({"name": name, "id": device_id, "screen": screen or {}, "side": side, "app": version})
    else:
        msg["reason"] = reason
    return msg


def screen_dict(x: int, y: int, w: int, h: int) -> Dict[str, int]:
    return {"x": int(x), "y": int(y), "w": int(w), "h": int(h)}


def ping(ts: float) -> Dict[str, Any]:
    return {"t": "ping", "ts": ts}


def pong(ts: float) -> Dict[str, Any]:
    return {"t": "pong", "ts": ts}


def enter(side: str, pos: float, device_id: str = "") -> Dict[str, Any]:
    return {"t": "enter", "side": side, "pos": round(float(pos), 4), "from": device_id}


def leave() -> Dict[str, Any]:
    return {"t": "leave"}


def grab() -> Dict[str, Any]:
    return {"t": "grab"}


def release_all() -> Dict[str, Any]:
    return {"t": "release_all"}


def button(index: int, down: bool) -> Dict[str, Any]:
    return {"t": "mb", "b": int(index), "d": 1 if down else 0}


def wheel(dx: int, dy: int) -> Dict[str, Any]:
    return {"t": "wh", "dx": int(dx), "dy": int(dy)}


def key(vk: int, scan: int, flags: int, down: bool) -> Dict[str, Any]:
    return {"t": "key", "vk": int(vk), "scan": int(scan), "f": int(flags), "d": 1 if down else 0}


def clip_text(text: str) -> Dict[str, Any]:
    return {"t": "clip", "kind": "text", "data": text}


def clip_files(files: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    return {"t": "clip", "kind": "files", "files": list(files)}


def file_offer(transfer_id: int, name: str, size: int, sha256: str = "", chunks: int = 0) -> Dict[str, Any]:
    return {
        "t": "file_offer",
        "id": int(transfer_id),
        "name": name,
        "size": int(size),
        "sha256": sha256,
        "chunks": int(chunks),
    }


def file_accept(transfer_id: int) -> Dict[str, Any]:
    return {"t": "file_accept", "id": int(transfer_id)}


def file_reject(transfer_id: int, reason: str = "") -> Dict[str, Any]:
    return {"t": "file_reject", "id": int(transfer_id), "reason": reason}


def file_ack(transfer_id: int, index: int) -> Dict[str, Any]:
    return {"t": "file_ack", "id": int(transfer_id), "i": int(index)}


def file_done(transfer_id: int, sha256: str = "") -> Dict[str, Any]:
    return {"t": "file_done", "id": int(transfer_id), "sha256": sha256}


def file_complete(transfer_id: int, ok: bool, path: str = "", error: str = "") -> Dict[str, Any]:
    return {"t": "file_complete", "id": int(transfer_id), "ok": bool(ok), "path": path, "error": error}


def file_cancel(transfer_id: int, reason: str = "") -> Dict[str, Any]:
    return {"t": "file_cancel", "id": int(transfer_id), "reason": reason}


def bye(reason: str = "") -> Dict[str, Any]:
    return {"t": "bye", "reason": reason}
