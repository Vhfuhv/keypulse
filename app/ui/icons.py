from __future__ import annotations

import ctypes
from pathlib import Path
import sys

from PySide6.QtGui import QIcon


ICON_PATH = Path(__file__).resolve().parents[2] / "icon.png"


def app_icon() -> QIcon:
    """Load the shared application icon used by the window and tray."""
    return QIcon(str(ICON_PATH)) if ICON_PATH.exists() else QIcon()


def set_windows_app_user_model_id() -> None:
    """Give Windows taskbar buttons an identity independent of python.exe."""
    if sys.platform != "win32":
        return
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        set_app_id = shell32.SetCurrentProcessExplicitAppUserModelID
        set_app_id.argtypes = [ctypes.c_wchar_p]
        set_app_id.restype = ctypes.c_long
        set_app_id("KeyPulse.Desktop")
    except (AttributeError, OSError):
        pass
