from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QToolTip

from app.ui.widgets.calendar_heatmap import DAY_LIMITS, heat_level
from app.ui.widgets.common import ThemedWidget, format_count, pixel_font


WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


class PunchCard(ThemedWidget):
    """Weekday × hour grid showing when typing usually happens."""

    LEFT = 40
    TOP = 22
    GAP = 4
    ROW_H = 22

    def __init__(self) -> None:
        super().__init__()
        self.grid: list[list[int]] = [[0] * 24 for _ in range(7)]
        self.setMouseTracking(True)
        self.setFixedHeight(self.TOP + 7 * self.ROW_H + 6 * self.GAP + 2)

    def set_grid(self, grid: list[list[int]]) -> None:
        self.grid = [list(row) for row in grid]
        self.update()

    def peak(self) -> tuple[int, int, int] | None:
        """(weekday, hour, total) of the busiest cell, or None without data."""
        best = max(((d, h, v) for d, row in enumerate(self.grid) for h, v in enumerate(row)), key=lambda c: c[2])
        return best if best[2] > 0 else None

    def _cell_w(self) -> float:
        return (self.width() - self.LEFT - self.GAP * 23) / 24

    def _cell(self, day: int, hour: int) -> QRectF:
        w = self._cell_w()
        return QRectF(self.LEFT + hour * (w + self.GAP), self.TOP + day * (self.ROW_H + self.GAP), w, self.ROW_H)

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(pixel_font(self.font(), 12))
        top = max((v for row in self.grid for v in row), default=0)
        painter.setPen(pal.c("muted"))
        for hour in range(0, 24, 3):
            rect = self._cell(0, hour)
            painter.drawText(QRectF(rect.left(), 0, 60, 16), Qt.AlignmentFlag.AlignVCenter, f"{hour:02d}:00")
        for day, name in enumerate(WEEKDAYS):
            rect = self._cell(day, 0)
            painter.drawText(QRectF(0, rect.top(), self.LEFT - 8, rect.height()), Qt.AlignmentFlag.AlignVCenter, name)
        radius = min(4.0, self._cell_w() / 4)
        painter.setPen(Qt.PenStyle.NoPen)
        for day, row in enumerate(self.grid):
            for hour, value in enumerate(row):
                painter.setBrush(pal.heat(heat_level(value, top, DAY_LIMITS)))
                painter.drawRoundedRect(self._cell(day, hour), radius, radius)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        for day in range(7):
            for hour in range(24):
                if self._cell(day, hour).contains(pos):
                    value = self.grid[day][hour]
                    QToolTip.showText(
                        self.mapToGlobal(pos.toPoint() + QPoint(14, 16)),
                        f"{WEEKDAYS[day]} {hour:02d}:00 – {hour:02d}:59\n{format_count(value)} 次" if value else
                        f"{WEEKDAYS[day]} {hour:02d}:00 – {hour:02d}:59\n无记录",
                        self,
                    )
                    return
        QToolTip.hideText()
