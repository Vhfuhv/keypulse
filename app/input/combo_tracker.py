from __future__ import annotations

from app.input.key_normalizer import NormalizedKey
from app.input.key_state import KeyStateProbe


MODIFIER_ORDER = ["Ctrl", "Alt", "Shift", "Win"]

# Keys that produce text. Holding only Shift while pressing one of these is
# ordinary typing (capital letters, !@#, etc.), not a shortcut.
TYPING_KINDS = {"letter", "number", "symbol", "numpad"}
TYPING_CODES = {"Space"}


class ComboTracker:
    def __init__(self, key_state: KeyStateProbe | None = None) -> None:
        # Held modifier keys by physical code, so left/right keys are independent.
        self._held: dict[str, str] = {}
        self._key_state = key_state

    @property
    def modifiers(self) -> set[str]:
        return set(self._held.values())

    def press(self, key: NormalizedKey) -> str | None:
        if key.is_modifier and key.modifier_name:
            self._held[key.code] = key.modifier_name
            return None
        self.sync_with_keyboard()
        modifiers = self.modifiers
        if not modifiers:
            return None
        if modifiers == {"Shift"} and _is_typing_key(key):
            return None
        parts = [name for name in MODIFIER_ORDER if name in modifiers]
        parts.append(key.label)
        return "+".join(parts)

    def release(self, key: NormalizedKey) -> None:
        if key.is_modifier:
            self._held.pop(key.code, None)

    def sync_with_keyboard(self) -> None:
        """Drop modifiers whose release event was missed."""
        if self._key_state is None:
            return
        code_probe = getattr(self._key_state, "is_modifier_code_down", None)
        for code, name in list(self._held.items()):
            down = code_probe(code, name) if code_probe is not None else self._key_state.is_modifier_down(name)
            if not down:
                del self._held[code]

    def reset(self) -> None:
        self._held.clear()


def _is_typing_key(key: NormalizedKey) -> bool:
    return key.kind in TYPING_KINDS or key.code in TYPING_CODES
