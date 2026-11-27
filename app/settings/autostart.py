"""Start KeyPulse when the user signs in, via the per-user Run registry key.

No administrator rights are needed. Windows' Task Manager can disable a Run
entry without deleting it (it records that under ``StartupApproved``), so that
state is respected when reporting whether autostart is on.
"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows
    winreg = None  # type: ignore[assignment]

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
VALUE_NAME = "KeyPulse"
TRAY_FLAG = "--tray"
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def supported() -> bool:
    return winreg is not None


def launch_command(tray_only: bool) -> str:
    """Command line that starts this copy of KeyPulse (exe or source checkout)."""
    if getattr(sys, "frozen", False):
        parts = [f'"{sys.executable}"']
    else:
        python = Path(sys.executable)
        pythonw = python.with_name("pythonw.exe")
        parts = [f'"{pythonw if pythonw.exists() else python}"', f'"{PROJECT_ROOT / "run_keypulse.pyw"}"']
    if tray_only:
        parts.append(TRAY_FLAG)
    return " ".join(parts)


def registered_command() -> str | None:
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, VALUE_NAME)
            return str(value)
    except OSError:
        return None


def _disabled_in_task_manager() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, VALUE_NAME)
    except OSError:
        return False
    if not isinstance(value, (bytes, bytearray)) or not value:
        return False
    # First byte: 0x02 / 0x06 = enabled, 0x03 / 0x07 = disabled by the user.
    return value[0] & 0x01 == 0x01


def _command_executable(command: str) -> Path | None:
    stripped = command.strip()
    if not stripped:
        return None
    if stripped.startswith('"'):
        end = stripped.find('"', 1)
        if end > 1:
            return Path(stripped[1:end])
    return Path(stripped.split()[0])


def is_enabled() -> bool:
    return registered_command() is not None and not _disabled_in_task_manager()


def set_enabled(enabled: bool, tray_only: bool = True) -> None:
    if winreg is None:
        return
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, launch_command(tray_only))
        else:
            try:
                winreg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass
    # Clear a Task Manager "disabled" marker so our switch is the one that counts.
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except OSError:
        pass


def sync(tray_only: bool) -> None:
    """Point an existing entry at this exe only if the previously registered exe is gone.

    Only the packaged exe does this, so running from source for development or
    testing a temporary portable copy never steals autostart from an installed copy.
    """
    if winreg is None or not getattr(sys, "frozen", False):
        return
    if not is_enabled():
        return
    current = registered_command()
    if current is None:
        return
    desired = launch_command(tray_only)
    if current == desired:
        return
    registered_exe = _command_executable(current)
    # Keep the existing autostart intact if its target still exists at another path.
    if registered_exe is not None and registered_exe.exists() and registered_exe.resolve() != Path(sys.executable).resolve():
        return
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, desired)
