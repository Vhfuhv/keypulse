from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip

from app.ui.widgets.common import ThemedWidget, compact_count, format_count, pixel_font


@dataclass(frozen=True)
class Bucket:
    short: str  # x-axis label; empty to skip
    full: str  # tooltip title
    value: int | None  # None = still in the future


def nice_max(value: float) -> float:
    if value <= 0:
        return 4
    power = 10 ** math.floor(math.log10(value))
    for factor in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if factor * power >= value:
            return factor * power
    return 10 * power


def top_rounded_bar(x: float, y: float, w: float, h: float, r: float) -> QPainterPath:
    r = min(r, w / 2, h)
    path = QPainterPath(QPointF(x, y + h))
    path.lineTo(x, y + r)
    path.quadTo(x, y, x + r, y)
    path.lineTo(x + w - r, y)
    path.quadTo(x + w, y, x + w, y + r)
    path.lineTo(x + w, y + h)
    path.closeSubpath()
    return path


class BarChart(ThemedWidget):
    PAD_L, PAD_R, PAD_T, PAD_B = 48, 6, 26, 28

    def __init__(self) -> None:
        super().__init__()
        self.buckets: list[Bucket] = []
        self._hover = -1
        self.setMinimumHeight(240)
        self.setMouseTracking(True)

    def set_buckets(self, buckets: list[Bucket]) -> None:
        self.buckets = list(buckets)
        self._hover = -1
        self.update()

    def _plot(self) -> QRectF:
        return QRectF(self.PAD_L, self.PAD_T, self.width() - self.PAD_L - self.PAD_R, self.height() - self.PAD_T - self.PAD_B)

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        axis_font = pixel_font(self.font(), 12)
        painter.setFont(axis_font)
        plot = self._plot()
        values = [b.value or 0 for b in self.buckets]
        top = nice_max(max(values, default=0))

        for i in range(5):
            y = plot.bottom() - plot.height() * i / 4
            if i == 0:
                painter.setPen(QPen(pal.c("border_strong"), 1))
            else:
                pen = QPen(pal.c("border"), 1, Qt.PenStyle.CustomDashLine)
                pen.setDashPattern([3, 4])
                painter.setPen(pen)
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(pal.c("muted"))
            painter.drawText(
                QRectF(0, y - 9, plot.left() - 10, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                compact_count(top * i / 4),
            )

        if not self.buckets or not any(values):
            painter.setPen(pal.c("muted"))
            painter.drawText(plot, Qt.AlignmentFlag.AlignCenter, "这段时间还没有按键记录")
            self._draw_x_labels(painter, plot)
            return

        n = len(self.buckets)
        slot = plot.width() / n
        bar_w = max(4.0, min(30.0, slot * 0.6))
        peak = max(range(n), key=lambda i: values[i])

        if 0 <= self._hover < n:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(pal.accent_mix(7))
            painter.drawRoundedRect(QRectF(plot.left() + slot * self._hover, plot.top(), slot, plot.height()), 4, 4)

        for i, bucket in enumerate(self.buckets):
            x = plot.left() + slot * i + (slot - bar_w) / 2
            painter.setPen(Qt.PenStyle.NoPen)
            if bucket.value is None:
                painter.setBrush(pal.c("border_strong"))
                painter.drawRoundedRect(QRectF(x, plot.bottom() - 2, bar_w, 2), 1, 1)
                continue
            if bucket.value <= 0:
                continue
            h = max(2.0, plot.height() * bucket.value / top)
            strong = i in (peak, self._hover)
            painter.setBrush(pal.c("accent") if strong else pal.accent_mix(72))
            painter.drawPath(top_rounded_bar(x, plot.bottom() - h, bar_w, h, 4))
            if i == peak:
                painter.setPen(pal.c("accent_text"))
                painter.setFont(pixel_font(self.font(), 12, QFont.Weight.DemiBold))
                painter.drawText(
                    QRectF(x + bar_w / 2 - 50, plot.bottom() - h - 22, 100, 18),
                    Qt.AlignmentFlag.AlignCenter,
                    format_count(bucket.value),
                )
                painter.setFont(axis_font)

        active = [v for v in values if v > 0]
        avg = sum(active) / len(active)
        y = plot.bottom() - plot.height() * avg / top
        avg_color = QColor(pal.text2)
        avg_color.setAlpha(150)
        pen = QPen(avg_color, 1, Qt.PenStyle.CustomDashLine)
        pen.setDashPattern([4, 4])
        painter.setPen(pen)
        painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        painter.setPen(avg_color)
        painter.drawText(
            QRectF(plot.right() - 160, y - 20, 160, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"均值 {format_count(avg)}",
        )
        self._draw_x_labels(painter, plot)

    def _draw_x_labels(self, painter: QPainter, plot: QRectF) -> None:
        if not self.buckets:
            return
        painter.setPen(self.pal.c("muted"))
        slot = plot.width() / len(self.buckets)
        for i, bucket in enumerate(self.buckets):
            if bucket.short:
                cx = plot.left() + slot * i + slot / 2
                painter.drawText(QRectF(cx - 30, plot.bottom() + 6, 60, 18), Qt.AlignmentFlag.AlignCenter, bucket.short)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        plot = self._plot()
        x = event.position().x()
        index = -1
        if self.buckets and plot.left() <= x <= plot.right():
            index = min(len(self.buckets) - 1, int((x - plot.left()) / (plot.width() / len(self.buckets))))
        if index != self._hover:
            self._hover = index
            self.update()
        if index >= 0:
            bucket = self.buckets[index]
            value = "尚未到来" if bucket.value is None else f"{format_count(bucket.value)} 次"
            QToolTip.showText(self.mapToGlobal(event.position().toPoint() + QPoint(14, 16)), f"{bucket.full}\n{value}", self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = -1
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)


class Sparkline(ThemedWidget):
    """Tiny trend line; shrinks (and eventually hides) in narrow cards."""

    def __init__(self, width: int = 92, height: int = 34) -> None:
        super().__init__()
        self.values: list[int] = []
        self.setFixedHeight(height)
        self.setMaximumWidth(width)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.maximumWidth(), self.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, self.height())

    def set_values(self, values: list[int]) -> None:
        self.values = list(values)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if len(self.values) < 2 or self.width() < 40:
            return
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        top = max(self.values) or 1
        step = w / (len(self.values) - 1)
        points = [QPointF(i * step, h - 2 - (v / top) * (h - 4)) for i, v in enumerate(self.values)]
        fill = QColor(pal.accent)
        fill.setAlpha(36)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPolygon(QPolygonF([QPointF(0, h), *points, QPointF(w, h)]))
        pen = QPen(pal.c("accent"), 1.6)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(QPolygonF(points))
