from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QPainter, QPen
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


def calendar_start(year: int) -> date:
    jan1 = date(year, 1, 1)
    return jan1 - timedelta(days=jan1.weekday())


def calendar_weeks(year: int) -> int:
    """Columns needed for ``year`` (53 normally, 54 for leap years starting Sunday)."""
    start = calendar_start(year)
    return ((date(year, 12, 31) - start).days // 7) + 1


class YearCalendar(ThemedWidget):
    """GitHub-style grid: one cell per day, one column per week."""

    day_clicked = Signal(object)  # datetime.date

    LEFT = 26
    RIGHT = 2
    TOP = 20
    GAP = 3
    FOOTER = 34

    def __init__(self) -> None:
        super().__init__()
        self.year = date.today().year
        self.today = date.today()
        self.counts: dict[str, int] = {}
        self.first_day: date | None = None
        self._hover_day: date | None = None
        self.setMouseTracking(True)
        self.setMinimumWidth(420)
        self._sync_height()

    def set_data(self, year: int, counts: dict[str, int], today: date, first_day: date | None) -> None:
        year_changed = year != self.year
        self.year, self.counts, self.today, self.first_day = year, dict(counts), today, first_day
        self._hover_day = None
        if year_changed:
            self._sync_height()
        self.update()

    def _weeks(self) -> int:
        return calendar_weeks(self.year)

    def _start(self) -> date:
        return calendar_start(self.year)

    def _cell(self) -> float:
        weeks = self._weeks()
        return max(4.0, (self.width() - self.LEFT - self.RIGHT - self.GAP * (weeks - 1)) / weeks)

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
        metrics = QFontMetricsF(font)
        start = self._start()
        weeks = self._weeks()
        cell = self._cell()
        top_value = max(self.counts.values(), default=0)

        painter.setPen(pal.c("muted"))
        last_month_right = -100.0
        for month in range(1, 13):
            first = date(self.year, month, 1)
            week = (first - start).days // 7
            label = f"{month}月"
            mx = self.LEFT + week * (cell + self.GAP)
            if mx >= last_month_right + 4:
                painter.drawText(QRectF(mx, 0, 44, 16), Qt.AlignmentFlag.AlignVCenter, label)
                last_month_right = mx + metrics.horizontalAdvance(label)
        for row, text in ((0, "一"), (2, "三"), (4, "五")):
            rect = self._cell_rect(0, row)
            painter.drawText(QRectF(0, rect.center().y() - 9, self.LEFT - 6, 18), Qt.AlignmentFlag.AlignVCenter, text)

        radius = min(3.0, cell / 4)
        today_rect: QRectF | None = None
        hover_rect: QRectF | None = None
        for week in range(weeks):
            for weekday in range(7):
                day = start + timedelta(days=week * 7 + weekday)
                if day.year != self.year:
                    continue
                rect = self._cell_rect(week, weekday)
                if day == self._hover_day:
                    hover_rect = rect
                if day > self.today:
                    painter.setPen(QPen(pal.c("border"), 1))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
                    continue
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pal.heat(heat_level(self.counts.get(day.isoformat(), 0), top_value, DAY_LIMITS)))
                painter.drawRoundedRect(rect, radius, radius)
                if day == self.today:
                    today_rect = rect

        if today_rect is not None:
            painter.setPen(QPen(pal.c("text"), 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(today_rect.adjusted(-1, -1, 1, 1), radius + 1, radius + 1)
        if hover_rect is not None and hover_rect != today_rect:
            painter.setPen(QPen(pal.c("text2"), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(hover_rect.adjusted(-1, -1, 1, 1), radius + 1, radius + 1)

        footer_y = self.height() - 18
        x = self.width() - 6 * 18 - 40
        painter.setPen(pal.c("muted"))
        if self.first_day and self.first_day.year == self.year:
            caption = f"从 {self.first_day.month}月{self.first_day.day}日 开始记录"
        elif self.first_day:
            caption = f"{self.year} 年全年"
        else:
            caption = "还没有记录"
        caption_w = max(0.0, x - 32 - self.LEFT)
        if caption_w > 24:
            elided = metrics.elidedText(caption, Qt.TextElideMode.ElideRight, caption_w)
            painter.drawText(QRectF(self.LEFT, footer_y, caption_w, 16), Qt.AlignmentFlag.AlignVCenter, elided)
        painter.drawText(QRectF(x - 24, footer_y, 20, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "少")
        for level in range(6):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(pal.heat(level))
            painter.drawRoundedRect(QRectF(x + level * 18, footer_y + 2, 14, 12), 3, 3)
        painter.setPen(pal.c("muted"))
        painter.drawText(QRectF(x + 6 * 18 + 2, footer_y, 30, 16), Qt.AlignmentFlag.AlignVCenter, "多")

    def _day_at(self, pos) -> date | None:
        cell = self._cell()
        weeks = self._weeks()
        week = int((pos.x() - self.LEFT) // (cell + self.GAP))
        weekday = int((pos.y() - self.TOP) // (cell + self.GAP))
        if 0 <= week < weeks and 0 <= weekday < 7 and self._cell_rect(week, weekday).contains(pos):
            day = self._start() + timedelta(days=week * 7 + weekday)
            if day.year == self.year:
                return day
        return None

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        hovered = self._day_at(pos)
        if hovered != self._hover_day:
            self._hover_day = hovered
            self.update()
        clickable = hovered is not None and hovered <= self.today
        self.setCursor(Qt.CursorShape.PointingHandCursor if clickable else Qt.CursorShape.ArrowCursor)
        if hovered is not None:
            if hovered > self.today:
                value = "—"
            else:
                count = self.counts.get(hovered.isoformat(), 0)
                value = f"{format_count(count)} 次 · 点击查看详情" if count else "无记录 · 点击查看"
            QToolTip.showText(
                self.mapToGlobal(pos.toPoint() + QPoint(14, 16)),
                f"{hovered.month}月{hovered.day}日 {WEEKDAYS[hovered.weekday()]}\n{value}",
                self,
            )
            return
        QToolTip.hideText()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            clicked = self._day_at(event.position())
            if clicked is not None and clicked <= self.today:
                self.day_clicked.emit(clicked)
        super().mousePressEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover_day is not None:
            self._hover_day = None
            self.update()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        QToolTip.hideText()
        super().leaveEvent(event)
