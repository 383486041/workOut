# -*- coding: utf-8 -*-
"""单实例守护：重复启动时唤醒已运行实例并退出。"""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import QObject
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

PIPE_NAME = "WorkOut_SingleInstance_v2"
ACTIVATE = b"ACTIVATE"


class SingleInstance(QObject):
    """基于命名管道的单实例管理。"""

    def __init__(self, parent=None, pipe: str = PIPE_NAME) -> None:
        super().__init__(parent)
        self.pipe = pipe
        self._server: Optional[QLocalServer] = None
        self._on_activate: Optional[Callable[[], None]] = None

    def try_acquire(self) -> bool:
        """若已有实例在运行，向其发送激活指令并返回 False；否则占用管道返回 True。"""
        socket = QLocalSocket()
        socket.connectToServer(self.pipe)
        if socket.waitForConnected(400):
            socket.write(ACTIVATE)
            socket.waitForBytesWritten(800)
            socket.disconnectFromServer()
            return False
        return True

    def listen(self, on_activate: Callable[[], None]) -> None:
        self._on_activate = on_activate
        server = QLocalServer(self)
        # 清理可能残留的管道（上次异常退出）
        QLocalServer.removeServer(self.pipe)
        if not server.listen(self.pipe):
            print(f"[single-instance] 无法监听管道: {server.errorString()}")
            return
        server.newConnection.connect(self._handle)
        self._server = server

    def _handle(self) -> None:
        if not self._server:
            return
        client = self._server.nextPendingConnection()
        if client is None:
            return
        client.waitForReadyRead(300)
        if ACTIVATE in bytes(client.readAll()):
            if self._on_activate:
                self._on_activate()
        client.disconnectFromServer()

    def close(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
