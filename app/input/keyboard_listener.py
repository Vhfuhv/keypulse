from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import TYPE_CHECKING

from app.input.combo_tracker import ComboTracker
from app.input.key_normalizer import normalize_key, raw_vk
from app.input.key_state import KeyStateProbe
from app.input.symbol_infer import infer_symbol

if TYPE_CHECKING:
    from pynput import keyboard


def current_minute() -> str:
    return datetime.now().replace(second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:00")


@dataclass
class BufferedCounts:
    keys: Counter[tuple[str, str, str, str]] = field(default_factory=Counter)
    combos: Counter[tuple[str, str]] = field(default_factory=Counter)
    symbols: Counter[tuple[str, str]] = field(default_factory=Counter)


class KeyEventAggregator:
    def __init__(self, key_state: KeyStateProbe | None = None) -> None:
        self._lock = Lock()
        self._counts = BufferedCounts()
        self._paused = False
        self._key_state = key_state
        # Virtual-key codes currently held down, used to ignore auto-repeat.
        self._down: set[int] = set()
        self.combo_tracker = ComboTracker(key_state)

    @property
    def paused(self) -> bool:
        return self._paused

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused

    def handle_press(self, raw_key: object) -> None:
        try:
            key = normalize_key(raw_key)
            vk = raw_vk(raw_key)
        except Exception:
            return
        with self._lock:
            if self._is_auto_repeat(vk):
                return
            if self._paused:
                if key.is_modifier:
                    self.combo_tracker.press(key)
                return
            minute = current_minute()
            self._counts.keys[(minute, key.code, key.label, key.kind)] += 1
            combo = self.combo_tracker.press(key)
            if combo:
                self._counts.combos[(minute, combo)] += 1
            symbol = infer_symbol(key.code, self.combo_tracker.modifiers)
            if symbol:
                self._counts.symbols[(minute, symbol)] += 1

    def handle_release(self, raw_key: object) -> None:
        try:
            key = normalize_key(raw_key)
            vk = raw_vk(raw_key)
        except Exception:
            return
        with self._lock:
            if vk is not None:
                self._down.discard(vk)
            self.combo_tracker.release(key)

    def _is_auto_repeat(self, vk: int | None) -> bool:
        """Holding a key makes Windows resend key-down; count it only once."""
        if vk is None:
            return False
        self._forget_released_keys(except_vk=vk)
        if vk in self._down:
            return True
        self._down.add(vk)
        return False

    def _forget_released_keys(self, except_vk: int) -> None:
        """Drop held keys whose release event was missed (e.g. after Win+L)."""
        if self._key_state is None:
            return
        for held in list(self._down):
            if held != except_vk and not self._key_state.is_vk_down(held):
                self._down.discard(held)

    def drain(self) -> BufferedCounts:
        with self._lock:
            counts = self._counts
            self._counts = BufferedCounts()
            return counts

    def restore(self, counts: BufferedCounts) -> None:
        with self._lock:
            self._counts.keys.update(counts.keys)
            self._counts.combos.update(counts.combos)
            self._counts.symbols.update(counts.symbols)


class KeyboardListener:
    def __init__(self, aggregator: KeyEventAggregator) -> None:
        self.aggregator = aggregator
        self._listener: keyboard.Listener | None = None

    def start(self) -> None:
        if self._listener:
            return
        from pynput import keyboard

        self._listener = keyboard.Listener(
            on_press=self.aggregator.handle_press,
            on_release=self.aggregator.handle_release,
        )
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
            self._listener = None
