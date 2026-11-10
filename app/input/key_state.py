from __future__ import annotations

import ctypes
import sys
from typing import Protocol


class KeyStateProbe(Protocol):
    """Query the physical keyboard state independently of hook events."""

    def is_vk_down(self, vk: int) -> bool: ...

    def is_modifier_down(self, modifier_name: str) -> bool: ...


# Generic virtual-key codes that match either the left or the right key.
_MODIFIER_VKS = {
    "Shift": (0x10,),
    "Ctrl": (0x11,),
    "Alt": (0x12,),
    "Win": (0x5B, 0x5C),
}


class Win32KeyState:
    """Read key state with GetAsyncKeyState.

    Release events can be lost when Windows switches to the secure desktop
    (Win+L, Ctrl+Alt+Del) or when an elevated window has focus. Checking the
    physical state lets the tracker recover from those missed releases.
    """

    def __init__(self) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._get_async_key_state = user32.GetAsyncKeyState
        self._get_async_key_state.argtypes = [ctypes.c_int]
        self._get_async_key_state.restype = ctypes.c_short

    def is_vk_down(self, vk: int) -> bool:
        return bool(self._get_async_key_state(vk) & 0x8000)

    def is_modifier_down(self, modifier_name: str) -> bool:
        vks = _MODIFIER_VKS.get(modifier_name)
        if not vks:
            return True
        return any(self.is_vk_down(vk) for vk in vks)


def default_key_state() -> KeyStateProbe | None:
    if sys.platform != "win32":
        return None
    try:
        return Win32KeyState()
    except (AttributeError, OSError):
        return None
