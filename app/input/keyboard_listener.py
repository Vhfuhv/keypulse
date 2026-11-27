from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
import time
from typing import TYPE_CHECKING, Callable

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
    def __init__(self, key_state: KeyStateProbe | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        self._lock = Lock()
        self._counts = BufferedCounts()
        self._paused = False
        self._key_state = key_state
        # Virtual-key codes currently held down -> last press timestamp,
        # used to ignore auto-repeat while recovering from missed releases.
        self._down: dict[int, float] = {}
        self.combo_tracker = ComboTracker(key_state)
        # Continuous-typing session for the break reminder: a pause longer
        # than ``session_gap`` seconds starts a new session.
        self._clock = clock
        self.session_gap = 300.0
        self._session_start: float | None = None
        self._last_press: float | None = None

    def activity(self) -> tuple[float | None, float | None]:
        """``(session_start, last_press)`` on the aggregator's clock."""
        with self._lock:
            return self._session_start, self._last_press

    def reset_session(self) -> None:
        with self._lock:
            self._session_start = self._last_press = None

    def set_session_gap(self, seconds: float) -> None:
        with self._lock:
            self.session_gap = max(1.0, float(seconds))

    def reset_input_state(self) -> None:
        """Clear held keys/modifiers (e.g. after sleep/resume or hook restart)."""
        with self._lock:
            self._down.clear()
            self.combo_tracker.reset()

    @property
    def paused(self) -> bool:
        return self._paused

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused
            if paused:
                self._session_start = self._last_press = None
            else:
                self._forget_released_keys(except_vk=-1)
                self.combo_tracker.sync_with_keyboard()

    def handle_press(self, raw_key: object, extended: bool | None = None) -> None:
        try:
            key = normalize_key(raw_key, extended)
            vk = raw_vk(raw_key)
        except Exception:
            return
        if key is None:
            return
        with self._lock:
            if self._is_auto_repeat(vk):
                return
            if self._paused:
                if key.is_modifier:
                    self.combo_tracker.press(key)
                return
            minute = current_minute()
            now = self._clock()
            if self._last_press is None or now - self._last_press > self.session_gap:
                self._session_start = now
            self._last_press = now
            self._counts.keys[(minute, key.code, key.label, key.kind)] += 1
            combo = self.combo_tracker.press(key)
            if combo:
                self._counts.combos[(minute, combo)] += 1
            symbol = infer_symbol(key.code, self.combo_tracker.modifiers)
            if symbol:
                self._counts.symbols[(minute, symbol)] += 1

    def handle_release(self, raw_key: object, extended: bool | None = None) -> None:
        try:
            key = normalize_key(raw_key, extended)
            vk = raw_vk(raw_key)
        except Exception:
            return
        if key is None:
            return
        with self._lock:
            if vk is not None:
                self._down.pop(vk, None)
            self.combo_tracker.release(key)

    _STALE_HOLD_SECONDS = 3.0

    def _is_auto_repeat(self, vk: int | None) -> bool:
        """Holding a key makes Windows resend key-down; count it only once."""
        if vk is None:
            return False
        now = self._clock()
        self._forget_released_keys(except_vk=vk)
        prev = self._down.get(vk)
        if prev is not None and now - prev < self._STALE_HOLD_SECONDS:
            self._down[vk] = now
            return True
        self._down[vk] = now
        return False

    def _forget_released_keys(self, except_vk: int) -> None:
        """Drop held keys whose release event was missed (e.g. after Win+L)."""
        if self._key_state is None:
            return
        for held in list(self._down):
            if held != except_vk and not self._key_state.is_vk_down(held):
                self._down.pop(held, None)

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


LLKHF_EXTENDED = 0x01
VK_PACKET = 0xE7
WM_KEY_MESSAGES = frozenset((0x0100, 0x0101, 0x0104, 0x0105))


class KeyboardListener:
    def __init__(self, aggregator: KeyEventAggregator) -> None:
        self.aggregator = aggregator
        self._listener: keyboard.Listener | None = None
        # pynput hands us the key but not the hook flags. The event filter sees
        # every raw event first, in the same order the callbacks run, so its
        # extended-key flags are queued here and matched up by virtual-key code.
        self._flags: deque[tuple[int, bool]] = deque(maxlen=256)

    def start(self) -> None:
        if self._listener is not None and self._listener.is_alive():
            return
        if self._listener is not None:
            self.stop()
        from pynput import keyboard

        self._flags.clear()
        self._listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
            win32_event_filter=self._win32_filter,
        )
        self._listener.daemon = True
        self._listener.start()

    def is_alive(self) -> bool:
        return bool(self._listener is not None and self._listener.is_alive())

    def restart(self) -> None:
        self.stop()
        self.aggregator.reset_input_state()
        self.start()

    def stop(self) -> None:
        listener = self._listener
        self._listener = None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass
            try:
                listener.join(timeout=1.5)
            except RuntimeError:
                pass
        self._flags.clear()

    def _win32_filter(self, msg, data) -> bool:
        if data.vkCode == VK_PACKET:
            return False
        if msg in WM_KEY_MESSAGES:
            self._flags.append((int(data.vkCode), bool(data.flags & LLKHF_EXTENDED)))
        return True

    def _extended_for(self, raw_key: object) -> bool | None:
        vk = raw_vk(raw_key)
        if vk is None:
            return None
        while self._flags:
            queued_vk, extended = self._flags.popleft()
            if queued_vk == vk:
                return extended
        return None

    def _on_press(self, key, injected: bool = False) -> None:
        if key is None:
            return
        self.aggregator.handle_press(key, self._extended_for(key))

    def _on_release(self, key, injected: bool = False) -> None:
        if key is None:
            return
        self.aggregator.handle_release(key, self._extended_for(key))
