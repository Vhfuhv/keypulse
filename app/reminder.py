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

    @property
    def enabled(self) -> bool:
        return bool(self.config.get("break_reminder", True))

    def work_seconds(self) -> float:
        return max(1, int(self.config.get("break_work_minutes", 50))) * 60

    def rest_seconds(self) -> float:
        return max(1, int(self.config.get("break_rest_minutes", 5))) * 60

    def apply_settings(self) -> None:
        self.aggregator.session_gap = self.rest_seconds()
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
        if self._next_due is not None and now >= self._next_due:
            self.due.emit(int((now - start) // 60))
            self._next_due = now + self.work_seconds()
