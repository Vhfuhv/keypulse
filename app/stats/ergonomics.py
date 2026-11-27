"""Standard touch-typing hand and finger load estimation.

Uses only aggregate physical key counts (``key_code -> count``); no input text
or key sequences are ever inspected.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FingerLoad:
    code: str
    label: str
    hand: str  # "left" | "thumb" | "right"
    count: int
    share: float
    top_keys: tuple[tuple[str, int], ...] = ()


# Physical left-to-right order across both hands, with Space centered under Thumb.
FINGER_DEFS: tuple[tuple[str, str, str], ...] = (
    ("L5", "左小指", "left"),
    ("L4", "左无名指", "left"),
    ("L3", "左中指", "left"),
    ("L2", "左食指", "left"),
    ("THUMB", "拇指", "thumb"),
    ("R2", "右食指", "right"),
    ("R3", "右中指", "right"),
    ("R4", "右无名指", "right"),
    ("R5", "右小指", "right"),
)
FINGER_LABELS: dict[str, str] = {code: label for code, label, _hand in FINGER_DEFS}
FINGER_HANDS: dict[str, str] = {code: hand for code, _label, hand in FINGER_DEFS}

_FINGER_KEY_GROUPS: dict[str, tuple[str, ...]] = {
    "L5": (
        "Escape", "F1", "Backquote", "Digit1", "Tab", "KeyQ",
        "CapsLock", "KeyA", "ShiftLeft", "KeyZ", "ControlLeft",
    ),
    "L4": ("F2", "Digit2", "KeyW", "KeyS", "KeyX", "MetaLeft"),
    "L3": ("F3", "Digit3", "KeyE", "KeyD", "KeyC", "AltLeft"),
    "L2": (
        "F4", "F5", "Digit4", "Digit5", "KeyR", "KeyT",
        "KeyF", "KeyG", "KeyV", "KeyB",
    ),
    "THUMB": ("Space",),
    "R2": (
        "F6", "F7", "Digit6", "Digit7", "KeyY", "KeyU",
        "KeyH", "KeyJ", "KeyN", "KeyM", "AltRight",
        "Insert", "Delete", "ArrowLeft",
        "NumLock", "Numpad7", "Numpad4", "Numpad1", "Numpad0",
    ),
    "R3": (
        "F8", "Digit8", "KeyI", "KeyK", "Comma", "MetaRight",
        "Home", "End", "ArrowUp", "ArrowDown",
        "NumpadDivide", "Numpad8", "Numpad5", "Numpad2",
    ),
    "R4": (
        "F9", "F10", "Digit9", "KeyO", "KeyL", "Period", "ContextMenu",
        "PageUp", "PageDown", "ArrowRight",
        "NumpadMultiply", "Numpad9", "Numpad6", "Numpad3", "NumpadDecimal",
    ),
    "R5": (
        "F11", "F12", "PrintScreen", "ScrollLock", "Pause",
        "Digit0", "Minus", "Equal", "Backspace",
        "KeyP", "BracketLeft", "BracketRight", "Backslash",
        "Semicolon", "Quote", "Enter",
        "Slash", "ShiftRight", "ControlRight",
        "NumpadSubtract", "NumpadAdd", "NumpadEnter",
    ),
}

KEY_TO_FINGER: dict[str, str] = {
    key_code: finger
    for finger, codes in _FINGER_KEY_GROUPS.items()
    for key_code in codes
}

KEY_DISPLAY: dict[str, str] = {
    "Escape": "Esc",
    "Backquote": "`",
    "Minus": "-",
    "Equal": "=",
    "Backspace": "Backspace",
    "BracketLeft": "[",
    "BracketRight": "]",
    "Backslash": "\\",
    "Semicolon": ";",
    "Quote": "'",
    "Comma": ",",
    "Period": ".",
    "Slash": "/",
    "CapsLock": "Caps",
    "ShiftLeft": "左 Shift",
    "ShiftRight": "右 Shift",
    "ControlLeft": "左 Ctrl",
    "ControlRight": "右 Ctrl",
    "AltLeft": "左 Alt",
    "AltRight": "右 Alt",
    "MetaLeft": "左 Win",
    "MetaRight": "右 Win",
    "ContextMenu": "Menu",
    "Space": "Space",
    "ArrowUp": "↑",
    "ArrowDown": "↓",
    "ArrowLeft": "←",
    "ArrowRight": "→",
    "Delete": "Del",
    "Insert": "Ins",
    "PageUp": "PgUp",
    "PageDown": "PgDn",
    "PrintScreen": "PrtSc",
    "ScrollLock": "ScrLk",
    "NumLock": "Num Lock",
    "NumpadAdd": "Num +",
    "NumpadSubtract": "Num -",
    "NumpadMultiply": "Num *",
    "NumpadDivide": "Num /",
    "NumpadDecimal": "Num .",
    "NumpadEnter": "Num Enter",
}


def finger_for_key(key_code: str) -> str | None:
    return KEY_TO_FINGER.get(key_code)


def finger_label(key_code: str) -> str | None:
    finger = KEY_TO_FINGER.get(key_code)
    return FINGER_LABELS.get(finger) if finger else None


def _friendly_key(code: str) -> str:
    if code in KEY_DISPLAY:
        return KEY_DISPLAY[code]
    if code.startswith("Key") and len(code) == 4:
        return code[3]
    if code.startswith("Digit") and len(code) == 6:
        return code[5]
    if code.startswith("Numpad") and code[6:].isdigit():
        return f"Num {code[6:]}"
    return code


def ergonomic_breakdown(counts: dict[str, int]) -> dict:
    """Estimate left/right hand balance and per-finger load from key_code counts."""
    per_finger: dict[str, int] = {code: 0 for code, _l, _h in FINGER_DEFS}
    per_finger_keys: dict[str, list[tuple[str, int]]] = {code: [] for code, _l, _h in FINGER_DEFS}
    hands = {"left": 0, "thumb": 0, "right": 0}
    mapped_total = 0
    unmapped_total = 0

    for key_code, raw_count in counts.items():
        count = int(raw_count)
        if count <= 0:
            continue
        finger = KEY_TO_FINGER.get(key_code)
        if finger is None:
            unmapped_total += count
            continue
        mapped_total += count
        per_finger[finger] += count
        per_finger_keys[finger].append((_friendly_key(key_code), count))
        hands[FINGER_HANDS[finger]] += count

    fingers: list[FingerLoad] = []
    for code, label, hand in FINGER_DEFS:
        count = per_finger[code]
        share = (count / mapped_total) if mapped_total else 0.0
        top = tuple(sorted(per_finger_keys[code], key=lambda item: (-item[1], item[0]))[:3])
        fingers.append(FingerLoad(code=code, label=label, hand=hand, count=count, share=share, top_keys=top))

    busiest = max(fingers, key=lambda f: f.count) if mapped_total else None
    pinky_total = per_finger["L5"] + per_finger["R5"]
    return {
        "hands": [
            ("左手", hands["left"]),
            ("拇指 · 空格", hands["thumb"]),
            ("右手", hands["right"]),
        ],
        "fingers": fingers,
        "busiest": busiest,
        "pinky_share": (pinky_total / mapped_total) if mapped_total else 0.0,
        "mapped_total": mapped_total,
        "unmapped_total": unmapped_total,
    }
