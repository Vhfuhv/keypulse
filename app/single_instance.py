from __future__ import annotations

import ctypes
import getpass
import hashlib
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


ERROR_ALREADY_EXISTS = 183


def _server_name() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = "default"
    digest = hashlib.sha256(user.encode("utf-8", errors="replace")).hexdigest()[:12]
    safe = "".join(ch for ch in user if ch.isalnum() or ch in ("-", "_"))[:24] or "user"
    return f"KeyPulse-{safe}-{digest}"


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
        self._mutex_handle: int | None = None

    def _acquire_mutex(self, name: str) -> bool:
        if sys.platform != "win32":
            return True
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            create_mutex = kernel32.CreateMutexW
            create_mutex.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
            create_mutex.restype = ctypes.c_void_p
            close_handle = kernel32.CloseHandle
            close_handle.argtypes = [ctypes.c_void_p]
            close_handle.restype = ctypes.c_bool
            handle = create_mutex(None, False, f"Local\\{name}")
            if not handle:
                return True  # fallback to file lock + local server
            if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
                close_handle(handle)
                return False
            self._mutex_handle = handle
            return True
        except (AttributeError, OSError):
            return True

    def _release_mutex(self) -> None:
        if self._mutex_handle is None or sys.platform != "win32":
            self._mutex_handle = None
            return
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            close_handle = kernel32.CloseHandle
            close_handle.argtypes = [ctypes.c_void_p]
            close_handle.restype = ctypes.c_bool
            close_handle(self._mutex_handle)
        except (AttributeError, OSError):
            pass
        finally:
            self._mutex_handle = None

    def acquire(self) -> bool:
        name = _server_name()
        if not self._acquire_mutex(name):
            return False
        if not self._lock.tryLock(200):
            self._release_mutex()
            return False
        QLocalServer.removeServer(name)
        server = QLocalServer(self)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        server.newConnection.connect(self._on_new_connection)
        if not server.listen(name):
            server.close()
            self._lock.unlock()
            self._release_mutex()
            return False
        self._server = server
        return True

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        self._lock.unlock()
        self._release_mutex()

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        activate = False
        while self._server.hasPendingConnections():
            connection = self._server.nextPendingConnection()
            # Callers say "show" to raise the window or "probe" to just check
            # that we are alive; anything else (older clients) means show.
            connection.waitForReadyRead(200)
            message = bytes(connection.readAll()).strip()
            activate = activate or message != PROBE
            connection.disconnectFromServer()
            connection.deleteLater()
        if activate:
            self.activation_requested.emit()


SHOW = b"show"
PROBE = b"probe"


def _send(message: bytes) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(_server_name())
    if not socket.waitForConnected(1000):
        return False
    socket.write(message)
    socket.flush()
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


def instance_running() -> bool:
    """True if another KeyPulse of this user is listening, without showing it.

    The lock file alone is not enough: copies that keep their data in
    different folders (e.g. Store Python vs. the exe) hold different locks.
    """
    return _send(PROBE)


def notify_running_instance() -> bool:
    """Ask the running instance to show its window. Return True on success."""
    if sys.platform == "win32":
        # The new process owns the foreground; let the running one take it.
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            allow = user32.AllowSetForegroundWindow
            allow.argtypes = [ctypes.c_uint32]
            allow.restype = ctypes.c_bool
            allow(0xFFFFFFFF)  # ASFW_ANY
        except (AttributeError, OSError):
            pass
    return _send(SHOW)
