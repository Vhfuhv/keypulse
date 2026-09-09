from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget


CHART_BLUE = QColor("#5965f2")
TEXT = QColor("#132238")
MUTED = QColor("#8290a5")
GRID = QColor("#e9eef5")


class LineChart(QWidget):
    def __init__(self, title: str = "", subtitle: str = "") -> None:
        super().__init__()
        self.title = title
        self.subtitle = subtitle
        self.series: list[tuple[str, int]] = []
        self._hover_index = -1
        self.setObjectName("Chart")
        self.setMinimumHeight(248)
        self.setMouseTracking(True)

    def set_series(self, series: list[tuple[str, int]]) -> None:
        self.series = [(str(label), int(value)) for label, value in series]
        self._hover_index = -1
        self.update()

    def set_subtitle(self, subtitle: str) -> None:
        self.subtitle = subtitle
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        _draw_surface(painter, self.rect())

        painter.setPen(TEXT)
        painter.drawText(QRectF(22, 16, self.width() - 44, 22), self.title)
        if self.subtitle:
            painter.setPen(MUTED)
            painter.drawText(QRectF(22, 38, self.width() - 44, 18), self.subtitle)

        chart = _plot_rect(self.rect(), top=62)
        if not self.series:
            _draw_empty(painter, chart)
            return

        max_value = max((value for _, value in self.series), default=0) or 1
        _draw_grid(painter, chart, max_value)

        points: list[QPointF] = []
        count = len(self.series)
        for index, (_, value) in enumerate(self.series):
            x = chart.left() + chart.width() * index / max(1, count - 1)
            y = chart.bottom() - chart.height() * (value / max_value)
            points.append(QPointF(x, y))

        line = QPainterPath(points[0])
        for point in points[1:]:
            line.lineTo(point)

        area = QPainterPath(points[0])
        for point in points[1:]:
            area.lineTo(point)
        area.lineTo(points[-1].x(), chart.bottom())
        area.lineTo(points[0].x(), chart.bottom())
        area.closeSubpath()

        gradient = QLinearGradient(0, chart.top(), 0, chart.bottom())
        gradient.setColorAt(0, QColor(89, 101, 242, 62))
        gradient.setColorAt(1, QColor(89, 101, 242, 4))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawPath(area)
        painter.setPen(QPen(CHART_BLUE, 2.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(line)

        for index, point in enumerate(points):
            if len(points) <= 30 or index == self._hover_index:
                painter.setPen(QPen(CHART_BLUE, 1.5))
                painter.setBrush(QColor("#ffffff"))
                radius = 5 if index == self._hover_index else 3.5
                painter.drawEllipse(point, radius, radius)

        if self._hover_index >= 0:
            _draw_tooltip(painter, chart, self.series, self._hover_index, points)

        painter.setPen(MUTED)
        for index, (label, _) in enumerate(self.series):
            if _should_draw_label(index, len(self.series)):
                x = chart.left() + chart.width() * index / max(1, len(self.series) - 1)
                painter.drawText(QRectF(x - 30, chart.bottom() + 8, 60, 18), Qt.AlignmentFlag.AlignCenter, label)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._hover_index = _hover_index(self, event.position().x(), top=62)
        if self._hover_index >= 0:
            label, value = self.series[self._hover_index]
            QToolTip.showText(
                self.mapToGlobal(event.position().toPoint() + QPoint(14, -18)),
                f"{label}\n{value:,} 次",
                self,
            )
        else:
            QToolTip.hideText()
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_index = -1
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)


def _draw_surface(painter: QPainter, rect) -> None:
    surface = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    painter.setPen(QPen(QColor("#e4eaf2"), 1))
    painter.setBrush(QColor("#ffffff"))
    painter.drawRoundedRect(surface, 16, 16)


def _plot_rect(rect, top: int = 52) -> QRectF:
    return QRectF(rect).adjusted(62, top, -22, -42)


def _draw_empty(painter: QPainter, chart: QRectF) -> None:
    painter.setPen(MUTED)
    painter.drawText(chart, Qt.AlignmentFlag.AlignCenter, "暂无数据")


def _draw_grid(painter: QPainter, chart: QRectF, max_value: int) -> None:
    for index in range(5):
        ratio = index / 4
        y = chart.top() + chart.height() * ratio
        painter.setPen(QPen(GRID, 1))
        painter.drawLine(QPointF(chart.left(), y), QPointF(chart.right(), y))
        value = int(max_value * (1 - ratio))
        painter.setPen(MUTED)
        painter.drawText(
            QRectF(0, y - 9, 52, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            _compact(value),
        )


def _compact(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}m"
    if value >= 1_000:
        return f"{value / 1_000:.1f}k"
    return str(value)


def _should_draw_label(index: int, count: int) -> bool:
    if count <= 12:
        return True
    step = 3 if count == 24 else max(1, count // 7)
    return index % step == 0 or index == count - 1


def _hover_index(widget: QWidget, x: float, top: int = 52) -> int:
    if not widget.series:
        return -1
    chart = _plot_rect(widget.rect(), top=top)
    if x < chart.left() or x > chart.right():
        return -1
    if len(widget.series) == 1:
        return 0
    position = (x - chart.left()) / chart.width() * (len(widget.series) - 1)
    index = round(position)
    return index if 0 <= index < len(widget.series) else -1


def _draw_tooltip(
    painter: QPainter,
    chart: QRectF,
    series: list[tuple[str, int]],
    index: int,
    points: list[QPointF] | None = None,
) -> None:
    if points:
        x = points[index].x()
    else:
        x = chart.left() + chart.width() * index / max(1, len(series) - 1)
    painter.setPen(QPen(QColor(89, 101, 242, 90), 1, Qt.PenStyle.DashLine))
    painter.drawLine(QPointF(x, chart.top()), QPointF(x, chart.bottom()))
