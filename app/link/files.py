# -*- coding: utf-8 -*-
"""跨设备文件传输。

特性：
* **分片 + 确认窗口**：每 ``ACK_EVERY`` 片等待一次 ``file_ack``，天然背压，
  不会因为对端处理慢而把内存撑爆；
* **流式 SHA-256**：发送端边读边算，接收端边写边算，结束时比对，损坏立即报错；
* **断点保护**：接收端先写 ``.part`` 临时文件，校验通过才改名为正式文件；
* **重名自动去重**：``a.txt`` → ``a (1).txt``；
* **目录自动打包**：拖入文件夹时自动 zip；
* **进度节流**：进度事件最多每 100ms 一次，避免刷爆 UI；
* **可取消**：任何阶段都能 ``cancel``。
"""
from __future__ import annotations

import hashlib
import os
import random
import shutil
import threading
import time
import zipfile
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from app.link import protocol as proto
from app.link.transport import EventBus

MAX_AUTO_ACCEPT = 8 * 1024 * 1024 * 1024  # 8 GiB
HASH_CHUNK = 1024 * 1024
PROGRESS_INTERVAL = 0.1
OFFER_TIMEOUT = 60.0
ACK_TIMEOUT = 30.0
DONE_TIMEOUT = 120.0


@dataclass
class Transfer:
    """一次传输（发送或接收）的状态。"""

    id: int
    name: str
    size: int
    direction: str            # send | recv
    status: str = "pending"   # pending | active | done | error | cancelled
    done: int = 0
    path: str = ""
    error: str = ""
    started_at: float = field(default_factory=time.time)
    finished_at: float = 0.0
    sha256: str = ""
    chunks_total: int = 0
    _last_emit: float = 0.0
    _acked: int = -1
    _event: threading.Event = field(default_factory=threading.Event, repr=False)
    _result: Optional[Dict[str, Any]] = field(default=None, repr=False)
    _temp_path: str = ""

    @property
    def percent(self) -> float:
        if self.size <= 0:
            return 1.0 if self.status == "done" else 0.0
        return min(1.0, self.done / self.size)

    @property
    def speed(self) -> float:
        elapsed = (self.finished_at or time.time()) - self.started_at
        return self.done / elapsed if elapsed > 0 else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "size": self.size,
            "direction": self.direction,
            "status": self.status,
            "done": self.done,
            "path": self.path,
            "error": self.error,
            "percent": self.percent,
            "speed": self.speed,
        }


class FileTransferManager:
    """发送/接收文件的核心逻辑（与传输层解耦，便于测试）。"""

    def __init__(
        self,
        *,
        send_json: Callable[[Dict[str, Any]], bool],
        send_chunk: Callable[[int, int, bytes], bool],
        events: EventBus,
        receive_dir: str,
        auto_accept: bool = True,
        max_auto_accept: int = MAX_AUTO_ACCEPT,
        chunk_size: int = proto.CHUNK_SIZE,
        ack_every: int = proto.ACK_EVERY,
    ) -> None:
        self._send_json = send_json
        self._send_chunk = send_chunk
        self._events = events
        self.receive_dir = receive_dir
        self.auto_accept = auto_accept
        self.max_auto_accept = max_auto_accept
        self.chunk_size = chunk_size
        self.ack_every = max(1, ack_every)
        self._transfers: Dict[int, Transfer] = {}
        self._lock = threading.RLock()
        self._pending_offers: Dict[int, Dict[str, Any]] = {}
        self._chunk_buffers: Dict[int, Dict[int, bytes]] = {}
        self._temp_dirs: List[str] = []

    # ------------------------------------------------------------------ #
    # 对外 API
    # ------------------------------------------------------------------ #
    def transfers(self) -> List[Transfer]:
        with self._lock:
            return sorted(self._transfers.values(), key=lambda t: t.started_at)

    def get(self, transfer_id: int) -> Optional[Transfer]:
        with self._lock:
            return self._transfers.get(transfer_id)

    def set_receive_dir(self, path: str) -> None:
        self.receive_dir = path

    def send_files(self, paths: List[str]) -> List[int]:
        """发送若干文件/目录，返回传输 ID 列表。"""
        ids: List[int] = []
        for path in paths:
            path = os.path.abspath(path)
            if not os.path.exists(path):
                continue
            transfer_id = self._new_id()
            transfer = Transfer(
                id=transfer_id,
                name=os.path.basename(path.rstrip(os.sep)) or "file",
                size=0,
                direction="send",
            )
            with self._lock:
                self._transfers[transfer_id] = transfer
            threading.Thread(
                target=self._send_worker, args=(transfer, path), name=f"file-send-{transfer_id}", daemon=True
            ).start()
            ids.append(transfer_id)
        return ids

    def accept(self, transfer_id: int) -> bool:
        with self._lock:
            offer = self._pending_offers.pop(transfer_id, None)
        if not offer:
            return False
        self._start_receive(offer)
        return True

    def reject(self, transfer_id: int, reason: str = "rejected") -> bool:
        with self._lock:
            offer = self._pending_offers.pop(transfer_id, None)
        if not offer:
            return False
        self._send_json(proto.file_reject(transfer_id, reason))
        return True

    def cancel(self, transfer_id: int) -> bool:
        with self._lock:
            transfer = self._transfers.get(transfer_id)
        if not transfer or transfer.status in ("done", "error", "cancelled"):
            return False
        transfer.status = "cancelled"
        transfer.error = "cancelled"
        transfer.finished_at = time.time()
        transfer._event.set()
        self._send_json(proto.file_cancel(transfer_id, "cancelled by user"))
        self._emit("transfer_finished", transfer=transfer)
        return True

    # ------------------------------------------------------------------ #
    # 协议消息处理
    # ------------------------------------------------------------------ #
    def handle_message(self, message: Dict[str, Any]) -> None:
        kind = message.get("t")
        if kind == "file_offer":
            self._on_offer(message)
        elif kind == "file_accept":
            self._on_accept(message)
        elif kind == "file_reject":
            self._on_reject(message)
        elif kind == "file_ack":
            self._on_ack(message)
        elif kind == "file_done":
            self._on_done(message)
        elif kind == "file_complete":
            self._on_complete(message)
        elif kind == "file_cancel":
            self._on_cancel(message)

    def handle_chunk(self, transfer_id: int, index: int, data: bytes) -> None:
        with self._lock:
            transfer = self._transfers.get(transfer_id)
            buffer = self._chunk_buffers.setdefault(transfer_id, {})
            buffer[index] = data
        if transfer is None or transfer.direction != "recv":
            return
        self._flush_chunks(transfer)

    # ------------------------------------------------------------------ #
    # 发送端
    # ------------------------------------------------------------------ #
    def _send_worker(self, transfer: Transfer, path: str) -> None:
        temp_zip: Optional[str] = None
        try:
            source = path
            if os.path.isdir(path):
                source = self._zip_directory(path)
                temp_zip = source
                transfer.name = os.path.basename(source)

            size = os.path.getsize(source)
            transfer.size = size
            transfer.path = source
            transfer.chunks_total = max(1, (size + self.chunk_size - 1) // self.chunk_size)
            transfer.status = "pending"
            transfer.started_at = time.time()
            self._emit("transfer_started", transfer=transfer)

            transfer.sha256 = self._hash_file(source)
            self._send_json(
                proto.file_offer(transfer.id, transfer.name, size, transfer.sha256, transfer.chunks_total)
            )
            if not transfer._event.wait(OFFER_TIMEOUT):
                raise RuntimeError("等待对端确认超时")
            result = transfer._result or {}
            if result.get("t") != "file_accept":
                raise RuntimeError(result.get("reason") or "对端拒绝接收")

            transfer.status = "active"
            transfer._event.clear()
            transfer._acked = -1
            self._emit("transfer_progress", transfer=transfer)

            index = 0
            sent_bytes = 0
            with open(source, "rb") as fh:
                while True:
                    if transfer.status == "cancelled":
                        raise RuntimeError("cancelled")
                    chunk = fh.read(self.chunk_size)
                    if not chunk:
                        break
                    if not self._send_chunk(transfer.id, index, chunk):
                        raise RuntimeError("连接已断开")
                    sent_bytes += len(chunk)
                    transfer.done = sent_bytes
                    self._maybe_emit_progress(transfer)
                    index += 1
                    if index % self.ack_every == 0:
                        if not self._wait_ack(transfer, index - 1):
                            raise RuntimeError("等待分片确认超时")

            self._send_json(proto.file_done(transfer.id, transfer.sha256))
            transfer._event.clear()
            if not transfer._event.wait(DONE_TIMEOUT):
                raise RuntimeError("等待对端校验超时")
            result = transfer._result or {}
            if not result.get("ok"):
                raise RuntimeError(result.get("error") or "对端校验失败")

            transfer.status = "done"
            transfer.finished_at = time.time()
            self._emit("transfer_finished", transfer=transfer)
        except Exception as exc:  # noqa: BLE001
            if transfer.status != "cancelled":
                transfer.status = "error"
                transfer.error = str(exc)
            transfer.finished_at = time.time()
            self._emit("transfer_finished", transfer=transfer)
        finally:
            if temp_zip and os.path.exists(temp_zip):
                try:
                    os.remove(temp_zip)
                except OSError:
                    pass

    def _wait_ack(self, transfer: Transfer, index: int) -> bool:
        deadline = time.time() + ACK_TIMEOUT
        while time.time() < deadline:
            if transfer._acked >= index:
                return True
            if transfer.status in ("cancelled", "error"):
                return False
            time.sleep(0.005)
        return transfer._acked >= index

    def _on_ack(self, message: Dict[str, Any]) -> None:
        transfer = self.get(int(message.get("id", 0)))
        if transfer:
            transfer._acked = int(message.get("i", -1))
            transfer._event.set()

    def _on_accept(self, message: Dict[str, Any]) -> None:
        transfer = self.get(int(message.get("id", 0)))
        if transfer:
            transfer._result = message
            transfer._event.set()

    def _on_reject(self, message: Dict[str, Any]) -> None:
        transfer = self.get(int(message.get("id", 0)))
        if transfer:
            transfer._result = message
            transfer._event.set()

    def _on_complete(self, message: Dict[str, Any]) -> None:
        transfer = self.get(int(message.get("id", 0)))
        if transfer:
            transfer._result = message
            transfer._event.set()

    # ------------------------------------------------------------------ #
    # 接收端
    # ------------------------------------------------------------------ #
    def _on_offer(self, message: Dict[str, Any]) -> None:
        try:
            transfer_id = int(message["id"])
            name = os.path.basename(str(message.get("name") or "file")) or "file"
            size = max(0, int(message.get("size", 0)))
        except (KeyError, TypeError, ValueError):
            return
        offer = {
            "id": transfer_id,
            "name": name,
            "size": size,
            "sha256": str(message.get("sha256") or ""),
            "chunks": int(message.get("chunks") or 0),
        }
        if self.auto_accept and size <= self.max_auto_accept:
            self._start_receive(offer)
            return
        with self._lock:
            self._pending_offers[transfer_id] = offer
        self._emit("transfer_incoming", offer=offer)

    def _start_receive(self, offer: Dict[str, Any]) -> None:
        transfer_id = offer["id"]
        transfer = Transfer(
            id=transfer_id,
            name=offer["name"],
            size=offer["size"],
            direction="recv",
            sha256=offer["sha256"],
            chunks_total=offer["chunks"],
            status="active",
        )
        directory = self._ensure_receive_dir()
        final_path = self._unique_path(os.path.join(directory, transfer.name))
        transfer.path = final_path
        transfer._temp_path = final_path + ".part"
        with self._lock:
            self._transfers[transfer_id] = transfer
            self._chunk_buffers[transfer_id] = {}
        try:
            with open(transfer._temp_path, "wb"):
                pass
        except OSError as exc:
            transfer.status = "error"
            transfer.error = f"无法创建文件: {exc}"
            self._send_json(proto.file_complete(transfer_id, False, error=transfer.error))
            self._emit("transfer_finished", transfer=transfer)
            return
        self._send_json(proto.file_accept(transfer_id))
        self._emit("transfer_started", transfer=transfer)

    def _flush_chunks(self, transfer: Transfer) -> None:
        buffer = self._chunk_buffers.get(transfer.id)
        if buffer is None:
            return
        with self._lock:
            keys = sorted(buffer.keys())
        if not keys:
            return
        try:
            with open(transfer._temp_path, "ab") as fh:
                for key in keys:
                    data = buffer.pop(key, None)
                    if data is None:
                        continue
                    fh.write(data)
                    transfer.done += len(data)
        except OSError as exc:
            transfer.status = "error"
            transfer.error = f"写入失败: {exc}"
            self._send_json(proto.file_cancel(transfer.id, transfer.error))
            self._emit("transfer_finished", transfer=transfer)
            return
        self._maybe_emit_progress(transfer)
        # 确认窗口
        if transfer.chunks_total:
            done_chunks = transfer.done // max(1, self.chunk_size)
            if done_chunks and done_chunks % self.ack_every == 0:
                self._send_json(proto.file_ack(transfer.id, done_chunks - 1))

    def _on_done(self, message: Dict[str, Any]) -> None:
        transfer = self.get(int(message.get("id", 0)))
        if not transfer or transfer.direction != "recv":
            return
        self._flush_chunks(transfer)
        expected = str(message.get("sha256") or transfer.sha256 or "")
        actual = self._hash_file(transfer._temp_path)
        ok = True
        error = ""
        if expected and expected != actual:
            ok = False
            error = "校验失败（SHA-256 不一致）"
        elif transfer.size and transfer.done != transfer.size:
            ok = False
            error = f"大小不一致（{transfer.done}/{transfer.size}）"
        if ok:
            try:
                os.replace(transfer._temp_path, transfer.path)
            except OSError as exc:
                ok = False
                error = f"保存失败: {exc}"
        if not ok:
            try:
                os.remove(transfer._temp_path)
            except OSError:
                pass
            transfer.status = "error"
            transfer.error = error
        else:
            transfer.status = "done"
            transfer.sha256 = actual
        transfer.finished_at = time.time()
        self._send_json(proto.file_complete(transfer.id, ok, path=transfer.path, error=error))
        self._emit("transfer_finished", transfer=transfer)

    def _on_cancel(self, message: Dict[str, Any]) -> None:
        transfer = self.get(int(message.get("id", 0)))
        if not transfer:
            return
        transfer.status = "cancelled"
        transfer.error = str(message.get("reason") or "cancelled")
        transfer.finished_at = time.time()
        transfer._event.set()
        if transfer._temp_path and os.path.exists(transfer._temp_path):
            try:
                os.remove(transfer._temp_path)
            except OSError:
                pass
        self._emit("transfer_finished", transfer=transfer)

    # ------------------------------------------------------------------ #
    # 辅助
    # ------------------------------------------------------------------ #
    def _emit(self, event: str, **payload: Any) -> None:
        self._events.emit(event, **payload)

    def _maybe_emit_progress(self, transfer: Transfer) -> None:
        now = time.monotonic()
        if now - transfer._last_emit >= PROGRESS_INTERVAL:
            transfer._last_emit = now
            self._emit("transfer_progress", transfer=transfer)

    def _new_id(self) -> int:
        while True:
            candidate = random.randint(1, 0x7FFFFFFF)
            with self._lock:
                if candidate not in self._transfers:
                    return candidate

    def _ensure_receive_dir(self) -> str:
        directory = self.receive_dir or default_receive_dir()
        os.makedirs(directory, exist_ok=True)
        return directory

    @staticmethod
    def _unique_path(path: str) -> str:
        if not os.path.exists(path):
            return path
        base, ext = os.path.splitext(path)
        index = 1
        while True:
            candidate = f"{base} ({index}){ext}"
            if not os.path.exists(candidate):
                return candidate
            index += 1

    @staticmethod
    def _hash_file(path: str) -> str:
        digest = hashlib.sha256()
        try:
            with open(path, "rb") as fh:
                while True:
                    block = fh.read(HASH_CHUNK)
                    if not block:
                        break
                    digest.update(block)
        except OSError:
            return ""
        return digest.hexdigest()

    def _zip_directory(self, directory: str) -> str:
        import tempfile

        fd, temp_path = tempfile.mkstemp(prefix="workout-", suffix=".zip")
        os.close(fd)
        base = os.path.basename(directory.rstrip(os.sep)) or "folder"
        with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _dirs, files in os.walk(directory):
                for name in files:
                    full = os.path.join(root, name)
                    rel = os.path.relpath(full, directory)
                    try:
                        zf.write(full, os.path.join(base, rel))
                    except OSError:
                        continue
        return temp_path

    def cleanup(self) -> None:
        with self._lock:
            transfers = list(self._transfers.values())
        for transfer in transfers:
            if transfer._temp_path and os.path.exists(transfer._temp_path):
                try:
                    os.remove(transfer._temp_path)
                except OSError:
                    pass
        for path in self._temp_dirs:
            shutil.rmtree(path, ignore_errors=True)
        self._temp_dirs.clear()


def default_receive_dir() -> str:
    """默认接收目录：``~/Downloads/WorkOut``（失败时回退到用户目录）。"""
    home = os.path.expanduser("~")
    downloads = os.path.join(home, "Downloads")
    if not os.path.isdir(downloads):
        downloads = home
    return os.path.join(downloads, "WorkOut")
