from __future__ import annotations

import ctypes
import getpass
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def _server_name() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = "default"
    return f"KeyPulse-{user}"


class SingleInstance(QObject):
    """Allow one KeyPulse per user; later launches activate the first one.

    Two running instances would each install a keyboard hook and write to the
    same database, doubling every count.
    """

    activation_requested = Signal()

    def __init__(self, lock_path: Path) -> None:
        super().__init__()
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = QLockFile(str(lock_path))
        # Never expire by age; QLockFile still detects locks left by a crashed process.
        self._lock.setStaleLockTime(0)
        self._server: QLocalServer | None = None

    def acquire(self) -> bool:
        if not self._lock.tryLock(200):
            return False
        name = _server_name()
        QLocalServer.removeServer(name)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_new_connection)
        self._server.listen(name)
        return True

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        self._lock.unlock()

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            connection = self._server.nextPendingConnection()
            connection.disconnectFromServer()
            connection.deleteLater()
        self.activation_requested.emit()


def notify_running_instance() -> bool:
    """Ask the running instance to show its window. Return True on success."""
    if sys.platform == "win32":
        # The new process owns the foreground; let the running one take it.
        try:
            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
        except (AttributeError, OSError):
            pass
    socket = QLocalSocket()
    socket.connectToServer(_server_name())
    connected = socket.waitForConnected(1000)
    if connected:
        socket.disconnectFromServer()
    return connected
