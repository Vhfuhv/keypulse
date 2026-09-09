from __future__ import annotations

from app.input.key_normalizer import NormalizedKey


MODIFIER_ORDER = ["Ctrl", "Alt", "Shift", "Win"]


class ComboTracker:
    def __init__(self) -> None:
        self.modifiers: set[str] = set()

    def press(self, key: NormalizedKey) -> str | None:
        if key.is_modifier and key.modifier_name:
            self.modifiers.add(key.modifier_name)
            return None
        if not self.modifiers:
            return None
        parts = [name for name in MODIFIER_ORDER if name in self.modifiers]
        parts.append(key.label)
        return "+".join(parts)

    def release(self, key: NormalizedKey) -> None:
        if key.is_modifier and key.modifier_name:
            self.modifiers.discard(key.modifier_name)
