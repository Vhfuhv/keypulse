"""Remind the user to take a break after a long stretch of typing."""

from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Signal

from app.input.keyboard_listener import KeyEventAggregator
from app.settings.config import ConfigManager


class BreakReminder(QObject):
    """Emits ``due(minutes)`` once a typing session reaches the configured length.

    A session is a run of key presses without a pause longer than the rest
    time. While typing continues, the reminder repeats every work interval;
    a long enough pause starts a fresh session.
    """

    due = Signal(int)

    def __init__(
        self,
        aggregator: KeyEventAggregator,
        config: ConfigManager,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__()
        self.aggregator = aggregator
        self.config = config
        self.clock = clock
        self._session: float | None = None
        self._next_due: float | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(30_000)
        self.timer.timeout.connect(self.check)
        self.apply_settings()

    _ACTIVE_WINDOW_SECONDS = 60.0

    @property
    def enabled(self) -> bool:
        return bool(self.config.get("break_reminder", True))

    def _safe_minutes(self, key: str, default: int) -> int:
        try:
            return max(1, int(self.config.get(key, default)))
        except (TypeError, ValueError):
            return default

    def work_seconds(self) -> float:
        return self._safe_minutes("break_work_minutes", 50) * 60

    def rest_seconds(self) -> float:
        return self._safe_minutes("break_rest_minutes", 5) * 60

    def apply_settings(self) -> None:
        self.aggregator.set_session_gap(self.rest_seconds())
        self.aggregator.reset_session()
        self._session = self._next_due = None
        if self.enabled:
            self.timer.start()
        else:
            self.timer.stop()

    def check(self) -> None:
        if not self.enabled or self.aggregator.paused:
            return
        start, last = self.aggregator.activity()
        now = self.clock()
        if start is None or last is None or now - last > self.rest_seconds():
            self._session = self._next_due = None
            return
        if start != self._session:
            self._session = start
            self._next_due = start + self.work_seconds()
        # Do not nag the user if they have already stepped away from the keyboard.
        if now - last > self._ACTIVE_WINDOW_SECONDS:
            return
        if self._next_due is not None and now >= self._next_due:
            self.due.emit(max(1, int((last - start) // 60)))
            self._next_due = now + self.work_seconds()
