from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class NormalizedKey:
    code: str
    label: str
    kind: str
    is_modifier: bool = False
    modifier_name: str | None = None


VK_PACKET = 0xE7

SPECIAL_CHAR_CODES = {
    "`": ("Backquote", "`"),
    "-": ("Minus", "-"),
    "=": ("Equal", "="),
    "[": ("BracketLeft", "["),
    "]": ("BracketRight", "]"),
    "\\": ("Backslash", "\\"),
    ";": ("Semicolon", ";"),
    "'": ("Quote", "'"),
    ",": ("Comma", ","),
    ".": ("Period", "."),
    "/": ("Slash", "/"),
}

CONTROL_CHAR_CODES = {
    27: ("BracketLeft", "["),
    28: ("Backslash", "\\"),
    29: ("BracketRight", "]"),
}

SHIFTED_CHAR_TO_BASE = {
    "~": "`",
    "_": "-",
    "+": "=",
    "{": "[",
    "}": "]",
    "|": "\\",
    ":": ";",
    '"': "'",
    "<": ",",
    ">": ".",
    "?": "/",
    "!": "1",
    "@": "2",
    "#": "3",
    "$": "4",
    "%": "5",
    "^": "6",
    "&": "7",
    "*": "8",
    "(": "9",
    ")": "0",
}

SPECIAL_KEYS = {
    "space": ("Space", "Space", "function"),
    "enter": ("Enter", "Enter", "function"),
    "tab": ("Tab", "Tab", "function"),
    "backspace": ("Backspace", "Backspace", "function"),
    "delete": ("Delete", "Del", "function"),
    "esc": ("Escape", "Esc", "function"),
    "escape": ("Escape", "Esc", "function"),
    "caps_lock": ("CapsLock", "Caps", "function"),
    "up": ("ArrowUp", "Up", "navigation"),
    "down": ("ArrowDown", "Down", "navigation"),
    "left": ("ArrowLeft", "Left", "navigation"),
    "right": ("ArrowRight", "Right", "navigation"),
    "home": ("Home", "Home", "navigation"),
    "end": ("End", "End", "navigation"),
    "page_up": ("PageUp", "PgUp", "navigation"),
    "page_down": ("PageDown", "PgDn", "navigation"),
    "insert": ("Insert", "Ins", "navigation"),
    "print_screen": ("PrintScreen", "PrtSc", "function"),
    "scroll_lock": ("ScrollLock", "ScrLk", "function"),
    "pause": ("Pause", "Pause", "function"),
    "menu": ("ContextMenu", "Menu", "function"),
    "num_lock": ("NumLock", "Num Lock", "function"),
}

VK_KEYS = {
    8: ("Backspace", "Backspace", "function"),
    9: ("Tab", "Tab", "function"),
    13: ("Enter", "Enter", "function"),
    16: ("ShiftLeft", "Shift", "modifier"),
    17: ("ControlLeft", "Ctrl", "modifier"),
    18: ("AltLeft", "Alt", "modifier"),
    20: ("CapsLock", "Caps", "function"),
    27: ("Escape", "Esc", "function"),
    32: ("Space", "Space", "function"),
    33: ("PageUp", "PgUp", "navigation"),
    34: ("PageDown", "PgDn", "navigation"),
    35: ("End", "End", "navigation"),
    36: ("Home", "Home", "navigation"),
    37: ("ArrowLeft", "Left", "navigation"),
    38: ("ArrowUp", "Up", "navigation"),
    39: ("ArrowRight", "Right", "navigation"),
    40: ("ArrowDown", "Down", "navigation"),
    45: ("Insert", "Ins", "navigation"),
    46: ("Delete", "Del", "function"),
    91: ("MetaLeft", "Win", "modifier"),
    92: ("MetaRight", "Win", "modifier"),
    93: ("ContextMenu", "Menu", "function"),
    96: ("Numpad0", "Num 0", "numpad"),
    97: ("Numpad1", "Num 1", "numpad"),
    98: ("Numpad2", "Num 2", "numpad"),
    99: ("Numpad3", "Num 3", "numpad"),
    100: ("Numpad4", "Num 4", "numpad"),
    101: ("Numpad5", "Num 5", "numpad"),
    102: ("Numpad6", "Num 6", "numpad"),
    103: ("Numpad7", "Num 7", "numpad"),
    104: ("Numpad8", "Num 8", "numpad"),
    105: ("Numpad9", "Num 9", "numpad"),
    106: ("NumpadMultiply", "Num *", "numpad"),
    107: ("NumpadAdd", "Num +", "numpad"),
    109: ("NumpadSubtract", "Num -", "numpad"),
    110: ("NumpadDecimal", "Num .", "numpad"),
    111: ("NumpadDivide", "Num /", "numpad"),
    144: ("NumLock", "Num Lock", "function"),
    160: ("ShiftLeft", "Shift", "modifier"),
    161: ("ShiftRight", "Shift", "modifier"),
    162: ("ControlLeft", "Ctrl", "modifier"),
    163: ("ControlRight", "Ctrl", "modifier"),
    164: ("AltLeft", "Alt", "modifier"),
    165: ("AltRight", "Alt", "modifier"),
    186: ("Semicolon", ";", "symbol"),
    187: ("Equal", "=", "symbol"),
    188: ("Comma", ",", "symbol"),
    189: ("Minus", "-", "symbol"),
    190: ("Period", ".", "symbol"),
    191: ("Slash", "/", "symbol"),
    192: ("Backquote", "`", "symbol"),
    219: ("BracketLeft", "[", "symbol"),
    220: ("Backslash", "\\", "symbol"),
    221: ("BracketRight", "]", "symbol"),
    222: ("Quote", "'", "symbol"),
}

MODIFIER_NAMES = {
    "ShiftLeft": "Shift",
    "ShiftRight": "Shift",
    "ControlLeft": "Ctrl",
    "ControlRight": "Ctrl",
    "AltLeft": "Alt",
    "AltRight": "Alt",
    "MetaLeft": "Win",
    "MetaRight": "Win",
}

# Numpad virtual keys are unique, so they win over the translated character
# (pynput reports Num * as "*", which would otherwise look like Shift+8).
NUMPAD_VKS = frozenset((*range(96, 108), *range(109, 112)))

# With NumLock off the numpad sends navigation keys. They are told apart from
# the dedicated navigation cluster by the hook's "extended key" flag, which the
# dedicated keys carry and the numpad keys do not.
NUMPAD_NAV_VKS = {
    45: 96,  # Insert -> Num 0
    35: 97,  # End -> Num 1
    40: 98,  # Down -> Num 2
    34: 99,  # PageDown -> Num 3
    37: 100,  # Left -> Num 4
    12: 101,  # Clear -> Num 5
    39: 102,  # Right -> Num 6
    36: 103,  # Home -> Num 7
    38: 104,  # Up -> Num 8
    33: 105,  # PageUp -> Num 9
    46: 110,  # Delete -> Num .
}
NUMPAD_ENTER = ("NumpadEnter", "Num Enter", "numpad")

for _vk in range(48, 58):
    VK_KEYS[_vk] = (f"Digit{_vk - 48}", str(_vk - 48), "number")
for _vk in range(65, 91):
    _letter = chr(_vk)
    VK_KEYS[_vk] = (f"Key{_letter}", _letter, "letter")
for _vk in range(112, 124):
    _label = f"F{_vk - 111}"
    VK_KEYS[_vk] = (_label, _label, "function")

MODIFIERS = {
    "shift": ("ShiftLeft", "Shift"),
    "shift_l": ("ShiftLeft", "Shift"),
    "shift_r": ("ShiftRight", "Shift"),
    "ctrl": ("ControlLeft", "Ctrl"),
    "ctrl_l": ("ControlLeft", "Ctrl"),
    "ctrl_r": ("ControlRight", "Ctrl"),
    "alt": ("AltLeft", "Alt"),
    "alt_l": ("AltLeft", "Alt"),
    "alt_r": ("AltRight", "Alt"),
    "alt_gr": ("AltRight", "Alt"),
    "cmd": ("MetaLeft", "Win"),
    "cmd_l": ("MetaLeft", "Win"),
    "cmd_r": ("MetaRight", "Win"),
}


def normalize_key(key: Any, extended: bool | None = None) -> NormalizedKey | None:
    """Map a pynput key to a stable code.

    ``extended`` is the low-level hook's extended-key flag when known (Windows);
    it separates the numpad from the main Enter key and the navigation cluster.
    Returns ``None`` for injected Unicode/IME packets or non-ASCII text events
    so real typed text is never stored in the database.
    """
    if key is None:
        return None
    vk = raw_vk(key)
    if vk == VK_PACKET:
        return None
    if vk in NUMPAD_VKS:
        code, label, kind = VK_KEYS[vk]
        return NormalizedKey(code=code, label=label, kind=kind)
    if extended is False and vk in NUMPAD_NAV_VKS:
        code, label, kind = VK_KEYS[NUMPAD_NAV_VKS[vk]]
        return NormalizedKey(code=code, label=label, kind=kind)
    if extended is True and vk == 13:
        code, label, kind = NUMPAD_ENTER
        return NormalizedKey(code=code, label=label, kind=kind)

    # Prefer physical virtual-key codes over translated characters so IME,
    # non-US layouts, and Ctrl+symbol control characters never pollute stats.
    if vk in VK_KEYS:
        code, label, kind = VK_KEYS[vk]
        is_modifier = kind == "modifier"
        modifier_name = MODIFIER_NAMES.get(code)
        return NormalizedKey(code=code, label=label, kind=kind, is_modifier=is_modifier, modifier_name=modifier_name)

    char = key if isinstance(key, str) else getattr(key, "char", None)
    if char is not None:
        return _normalize_char(char)

    name = getattr(key, "name", None)
    if name:
        name = str(name).lower()
        if name in MODIFIERS:
            code, modifier = MODIFIERS[name]
            return NormalizedKey(code=code, label=modifier, kind="modifier", is_modifier=True, modifier_name=modifier)

        if name.startswith("f") and name[1:].isdigit():
            label = name.upper()
            return NormalizedKey(code=label, label=label, kind="function")

        if name in SPECIAL_KEYS:
            code, label, kind = SPECIAL_KEYS[name]
            return NormalizedKey(code=code, label=label, kind=kind)

        label = name.replace("_", " ").title()
        code = "".join(part.title() for part in name.replace("-", "_").split("_") if part)
        return NormalizedKey(code=code or label, label=label, kind="unknown")

    if vk is not None:
        return NormalizedKey(code=f"VK{vk}", label=f"VK {vk}", kind="unknown")
    return None


def raw_vk(key: Any) -> int | None:
    """Return the Windows virtual-key code of a pynput key, if available.

    ``KeyCode`` exposes ``vk`` directly; ``Key`` enum members wrap a
    ``KeyCode`` in ``value``.
    """
    vk = getattr(key, "vk", None)
    if vk is None:
        vk = getattr(getattr(key, "value", None), "vk", None)
    return vk if isinstance(vk, int) else None


def _normalize_char(char: str) -> NormalizedKey | None:
    if len(char) != 1:
        return None
    code_point = ord(char)
    if 1 <= code_point <= 26:
        upper = chr(ord("A") + code_point - 1)
        return NormalizedKey(code=f"Key{upper}", label=upper, kind="letter")

    if code_point in CONTROL_CHAR_CODES:
        code, label = CONTROL_CHAR_CODES[code_point]
        return NormalizedKey(code=code, label=label, kind="symbol")

    if char == " ":
        return NormalizedKey(code="Space", label="Space", kind="function")

    if char in SHIFTED_CHAR_TO_BASE:
        char = SHIFTED_CHAR_TO_BASE[char]

    if char.isascii() and char.isalpha():
        upper = char.upper()
        return NormalizedKey(code=f"Key{upper}", label=upper, kind="letter")

    if char.isascii() and char.isdigit():
        return NormalizedKey(code=f"Digit{char}", label=char, kind="number")

    if char in SPECIAL_CHAR_CODES:
        code, label = SPECIAL_CHAR_CODES[char]
        return NormalizedKey(code=code, label=label, kind="symbol")

    # Never fall back to raw Unicode characters (privacy boundary).
    return None
