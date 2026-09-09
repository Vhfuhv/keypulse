from __future__ import annotations


SHIFT_SYMBOLS = {
    "Digit1": "!",
    "Digit2": "@",
    "Digit3": "#",
    "Digit4": "$",
    "Digit5": "%",
    "Digit6": "^",
    "Digit7": "&",
    "Digit8": "*",
    "Digit9": "(",
    "Digit0": ")",
    "Minus": "_",
    "Equal": "+",
    "BracketLeft": "{",
    "BracketRight": "}",
    "Backslash": "|",
    "Semicolon": ":",
    "Quote": '"',
    "Comma": "<",
    "Period": ">",
    "Slash": "?",
    "Backquote": "~",
}


def infer_symbol(key_code: str, modifiers: set[str]) -> str | None:
    if "Shift" not in modifiers:
        return None
    return SHIFT_SYMBOLS.get(key_code)
