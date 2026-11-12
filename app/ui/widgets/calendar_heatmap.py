from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QToolTip

from app.ui.widgets.common import ThemedWidget, format_count, pixel_font


WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


KEY_LIMITS = (0.06, 0.18, 0.38, 0.65)  # key counts are very skewed (Space vs F7)
DAY_LIMITS = (0.15, 0.35, 0.55, 0.8)  # daily totals are much more even


def heat_level(value: int, top: int, limits: tuple[float, ...] = KEY_LIMITS) -> int:
    """Map a count to the 0-5 colour ramp, relative to the busiest item."""
    if value <= 0 or top <= 0:
        return 0
    ratio = value / top
    for level, limit in enumerate(limits, start=1):
        if ratio < limit:
            return level
    return 5


class YearCalendar(ThemedWidget):
    """GitHub-style grid: one cell per day, one column per week."""

    LEFT = 26
    TOP = 20
    GAP = 3
    FOOTER = 34
    WEEKS = 53

    def __init__(self) -> None:
        super().__init__()
        self.year = date.today().year
        self.today = date.today()
        self.counts: dict[str, int] = {}
        self.first_day: date | None = None
        self.setMouseTracking(True)
        self.setMinimumWidth(420)
        self._sync_height()

    def set_data(self, year: int, counts: dict[str, int], today: date, first_day: date | None) -> None:
        self.year, self.counts, self.today, self.first_day = year, dict(counts), today, first_day
        self.update()

    def _start(self) -> date:
        jan1 = date(self.year, 1, 1)
        return jan1 - timedelta(days=jan1.weekday())

    def _cell(self) -> float:
        return max(4.0, (self.width() - self.LEFT - self.GAP * (self.WEEKS - 1)) / self.WEEKS)

    def _sync_height(self) -> None:
        cell = self._cell()
        height = int(self.TOP + cell * 7 + self.GAP * 6 + self.FOOTER)
        if self.height() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_height()

    def _cell_rect(self, week: int, weekday: int) -> QRectF:
        cell = self._cell()
        return QRectF(self.LEFT + week * (cell + self.GAP), self.TOP + weekday * (cell + self.GAP), cell, cell)

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = pixel_font(self.font(), 12)
        painter.setFont(font)
        start = self._start()
        cell = self._cell()
        top_value = max(self.counts.values(), default=0)

        painter.setPen(pal.c("muted"))
        for month in range(1, 13):
            first = date(self.year, month, 1)
            week = (first - start).days // 7
            painter.drawText(QRectF(self.LEFT + week * (cell + self.GAP), 0, 60, 16), Qt.AlignmentFlag.AlignVCenter, f"{month}月")
        for row, text in ((0, "一"), (2, "三"), (4, "五")):
            rect = self._cell_rect(0, row)
            painter.drawText(QRectF(0, rect.center().y() - 9, self.LEFT - 6, 18), Qt.AlignmentFlag.AlignVCenter, text)

        radius = min(3.0, cell / 4)
        for week in range(self.WEEKS):
            for weekday in range(7):
                day = start + timedelta(days=week * 7 + weekday)
                if day.year != self.year:
                    continue
                rect = self._cell_rect(week, weekday)
                if day > self.today:
                    painter.setPen(QPen(pal.c("border"), 1))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
                    continue
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pal.heat(heat_level(self.counts.get(day.isoformat(), 0), top_value, DAY_LIMITS)))
                painter.drawRoundedRect(rect, radius, radius)
                if day == self.today:
                    painter.setPen(QPen(pal.c("text"), 1.2))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), radius + 1, radius + 1)

        footer_y = self.height() - 18
        painter.setPen(pal.c("muted"))
        if self.first_day and self.first_day.year == self.year:
            caption = f"从 {self.first_day.month}月{self.first_day.day}日 开始记录"
        elif self.first_day:
            caption = f"{self.year} 年全年"
        else:
            caption = "还没有记录"
        painter.drawText(QRectF(self.LEFT, footer_y, 300, 16), Qt.AlignmentFlag.AlignVCenter, caption)
        x = self.width() - 6 * 18 - 40
        painter.drawText(QRectF(x - 24, footer_y, 20, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "少")
        for level in range(6):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(pal.heat(level))
            painter.drawRoundedRect(QRectF(x + level * 18, footer_y + 2, 14, 12), 3, 3)
        painter.setPen(pal.c("muted"))
        painter.drawText(QRectF(x + 6 * 18 + 2, footer_y, 30, 16), Qt.AlignmentFlag.AlignVCenter, "多")

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        cell = self._cell()
        week = int((pos.x() - self.LEFT) // (cell + self.GAP))
        weekday = int((pos.y() - self.TOP) // (cell + self.GAP))
        if 0 <= week < self.WEEKS and 0 <= weekday < 7 and self._cell_rect(week, weekday).contains(pos):
            day = self._start() + timedelta(days=week * 7 + weekday)
            if day.year == self.year:
                if day > self.today:
                    value = "—"
                else:
                    count = self.counts.get(day.isoformat(), 0)
                    value = f"{format_count(count)} 次" if count else "无记录"
                QToolTip.showText(
                    self.mapToGlobal(pos.toPoint() + QPoint(14, 16)),
                    f"{day.month}月{day.day}日 {WEEKDAYS[day.weekday()]}\n{value}",
                    self,
                )
                return
        QToolTip.hideText()
