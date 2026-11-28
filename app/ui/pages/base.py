from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from app.ui.theme import palette


SCOPE_LABELS = {"today": "今日", "week": "本周", "month": "本月", "year": "本年"}
WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


class Page(QWidget):
    """A dashboard page. ``navigate`` asks the window to open another page."""

    navigate = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Page")
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(28, 12, 28, 28)
        self.layout_.setSpacing(16)

    def refresh(self, scope: str) -> None:  # pragma: no cover - overridden
        pass


def scroll_wrap(page: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(page)
    return scroll


def day_label(value: date | datetime) -> str:
    return f"{value.month}月{value.day}日"


def weekday_label(value: date | datetime) -> str:
    return WEEKDAYS[value.weekday()]


def small_unit(big: str, unit: str, size: int = 13) -> str:
    """Rich text: a number followed by a smaller, muted unit."""
    return f'{big}<span style="font-size:{size}px; font-weight:500; color:{palette().text2};">&nbsp;{unit}</span>'


def merge_by_label(rows: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Left and right Shift/Ctrl/Alt/Win share a label; show them as one key."""
    merged: dict[str, int] = {}
    for name, count in rows:
        merged[name] = merged.get(name, 0) + int(count)
    return sorted(((name, count) for name, count in merged.items() if count > 0), key=lambda item: (-item[1], item[0]))
