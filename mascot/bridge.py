"""Two tiny local servers.

PermissionBridge: TCP on 127.0.0.1, random port, token-protected. The MCP
permission tool connects, sends one JSON line (the tool call Claude wants to
make) and waits for one JSON line back (allow or deny).

ControlServer: a named pipe (Windows) or a socket file in the data folder
(macOS) so a second `run.pyw --show` or `--ask "text"` reaches the running
instance instead of starting another one. The hook client in hook.py talks to
it too, without Qt.
"""
from __future__ import annotations

import json
import logging
import os
import secrets

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QHostAddress, QLocalServer, QLocalSocket, QTcpServer, QTcpSocket

from . import config

log = logging.getLogger(__name__)

PIPE_NAME = config.CONTROL_NAME


class PermissionBridge(QObject):
    request = Signal(object)   # dict with tool_name, input, tool_use_id, _socket

    def __init__(self, parent=None):
        super().__init__(parent)
        self.token = secrets.token_hex(16)
        self._server = QTcpServer(self)
        self._server.newConnection.connect(self._accept)
        if not self._server.listen(QHostAddress.LocalHost, 0):
            raise RuntimeError("permission bridge could not listen: " + self._server.errorString())
        self.port = self._server.serverPort()
        self._buffers: dict[QTcpSocket, bytes] = {}

    def _accept(self) -> None:
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            self._buffers[sock] = b""
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(lambda s=sock: self._buffers.pop(s, None))

    def _read(self, sock: QTcpSocket) -> None:
        self._buffers[sock] = self._buffers.get(sock, b"") + bytes(sock.readAll())
        buf = self._buffers[sock]
        if b"\n" not in buf:
            return
        line, _, rest = buf.partition(b"\n")
        self._buffers[sock] = rest
        try:
            req = json.loads(line.decode("utf-8"))
        except ValueError:
            self.answer(sock, False, "malformed request")
            return
        if req.get("token") != self.token:
            log.warning("permission request with a bad token ignored")
            self.answer(sock, False, "bad token")
            return
        req["_socket"] = sock
        self.request.emit(req)

    @staticmethod
    def answer(sock: QTcpSocket, allow: bool, message: str = "") -> None:
        if sock.state() != QTcpSocket.ConnectedState:
            return
        body = {"behavior": "allow" if allow else "deny", "message": message}
        sock.write((json.dumps(body) + "\n").encode("utf-8"))
        sock.flush()
        sock.disconnectFromHost()


class ControlServer(QObject):
    command = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.UserAccessOption)
        if not config.IS_WIN:
            os.makedirs(os.path.dirname(PIPE_NAME), exist_ok=True)
        # A socket file outlives a crash, so clear it. main() has pinged first: no running mascot is cut off by this.
        QLocalServer.removeServer(PIPE_NAME)
        if not self._server.listen(PIPE_NAME):
            raise RuntimeError("control pipe busy: " + self._server.errorString())
        self._server.newConnection.connect(self._accept)
        self._bufs: dict[QLocalSocket, bytes] = {}

    def _accept(self) -> None:
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            self._bufs[sock] = b""
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(lambda s=sock: self._bufs.pop(s, None))

    def _read(self, sock: QLocalSocket) -> None:
        data = self._bufs.get(sock, b"") + bytes(sock.readAll())
        if b"\n" not in data:                     # the rest of the line is still on its way
            self._bufs[sock] = data
            return
        self._bufs[sock] = b""
        for line in data.split(b"\n"):
            if not line.strip():
                continue
            try:
                self.command.emit(json.loads(line.decode("utf-8")))
            except ValueError:
                log.warning("bad control line: %r", line[:80])
        sock.write(b"ok\n")
        sock.flush()
        sock.disconnectFromServer()


def send_control(cmd: dict, timeout_ms: int = 1500) -> bool:
    """Deliver a command to a running instance; False when none is running. Works before a QApplication exists."""
    sock = QLocalSocket()
    sock.connectToServer(PIPE_NAME)
    if not sock.waitForConnected(timeout_ms):
        return False
    sock.write((json.dumps(cmd) + "\n").encode("utf-8"))
    sock.flush()
    sock.waitForReadyRead(timeout_ms)
    sock.disconnectFromServer()
    return True
