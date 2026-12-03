"""One window per user session, with files forwarded from later launches."""

from __future__ import annotations

import json
from typing import Callable, List, Optional

from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtNetwork import QLocalServer, QLocalSocket

SERVER_NAME = "ImageView.SingleInstance.v1"


class SingleInstanceServer(QObject):
    arguments_received = pyqtSignal(list)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_new_connection)
        self._connections = []
        self._buffers: dict[QLocalSocket, bytes] = {}

    def listen(self) -> bool:
        QLocalServer.removeServer(SERVER_NAME)
        return self._server.listen(SERVER_NAME)

    def _on_new_connection(self) -> None:
        while self._server.hasPendingConnections():
            connection = self._server.nextPendingConnection()
            self._connections.append(connection)
            connection.readyRead.connect(lambda conn=connection: self._read(conn))
            connection.disconnected.connect(lambda conn=connection: self._drop(conn))
            if connection.bytesAvailable():
                self._read(connection)

    def _read(self, connection: QLocalSocket) -> None:
        try:
            data = bytes(connection.readAll())
        except Exception:
            return
        if not data:
            return
        buffer = self._buffers.get(connection, b"") + data
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            if not line.strip():
                continue
            try:
                payload = json.loads(line.decode("utf-8", "replace"))
                args = payload.get("args", [])
                if isinstance(args, list):
                    self.arguments_received.emit([str(item) for item in args if item])
            except Exception:
                pass
        self._buffers[connection] = buffer

    def _drop(self, connection: QLocalSocket) -> None:
        try:
            self._connections.remove(connection)
        except ValueError:
            pass
        self._buffers.pop(connection, None)
        connection.deleteLater()


def send_to_existing(args: List[str], timeout_ms: int = 700) -> bool:
    """Return True when another ImageView accepted our arguments."""
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if not socket.waitForConnected(timeout_ms):
        return False
    payload = json.dumps({"args": args}, ensure_ascii=False).encode("utf-8") + b"\n"
    socket.write(payload)
    socket.flush()
    socket.waitForBytesWritten(timeout_ms)
    socket.disconnectFromServer()
    return True
