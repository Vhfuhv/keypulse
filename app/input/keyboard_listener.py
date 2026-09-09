from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock

from pynput import keyboard

from app.input.combo_tracker import ComboTracker
from app.input.key_normalizer import normalize_key
from app.input.symbol_infer import infer_symbol


def current_minute() -> str:
    return datetime.now().replace(second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:00")


@dataclass
class BufferedCounts:
    keys: Counter[tuple[str, str, str, str]] = field(default_factory=Counter)
    combos: Counter[tuple[str, str]] = field(default_factory=Counter)
    symbols: Counter[tuple[str, str]] = field(default_factory=Counter)


class KeyEventAggregator:
    def __init__(self) -> None:
        self._lock = Lock()
        self._counts = BufferedCounts()
        self._paused = False
        self.combo_tracker = ComboTracker()

    @property
    def paused(self) -> bool:
        return self._paused

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused

    def handle_press(self, raw_key: object) -> None:
        try:
            key = normalize_key(raw_key)
        except Exception:
            return
        with self._lock:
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
        except Exception:
            return
        with self._lock:
            self.combo_tracker.release(key)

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
