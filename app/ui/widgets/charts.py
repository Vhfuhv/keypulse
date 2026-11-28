from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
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
    PAD_L, PAD_R, PAD_T, PAD_B = 48, 16, 26, 28

    def __init__(self) -> None:
        super().__init__()
        self.buckets: list[Bucket] = []
        self._hover = -1
        self._pad_l = float(self.PAD_L)
        self.setMinimumHeight(240)
        self.setMouseTracking(True)

    def set_buckets(self, buckets: list[Bucket]) -> None:
        self.buckets = list(buckets)
        self._hover = -1
        self.update()

    def _compute_pad_l(self, axis_font: QFont, top: float) -> float:
        metrics = QFontMetricsF(axis_font)
        widest = max(metrics.horizontalAdvance(compact_count(top * i / 4)) for i in range(5))
        return max(float(self.PAD_L), widest + 14.0)

    def _plot(self) -> QRectF:
        w = max(0.0, self.width() - self._pad_l - self.PAD_R)
        h = max(0.0, self.height() - self.PAD_T - self.PAD_B)
        return QRectF(self._pad_l, self.PAD_T, w, h)

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        axis_font = pixel_font(self.font(), 12)
        painter.setFont(axis_font)
        values = [b.value or 0 for b in self.buckets]
        top = nice_max(max(values, default=0))
        self._pad_l = self._compute_pad_l(axis_font, top)
        plot = self._plot()
        if plot.width() <= 0 or plot.height() <= 0:
            return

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

        peak_rect: QRectF | None = None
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
            if i == peak:
                bar_color = pal.c("peak")
            elif i == self._hover:
                bar_color = pal.c("accent")
            else:
                bar_color = pal.accent_mix(58)
            painter.setBrush(bar_color)
            painter.drawPath(top_rounded_bar(x, plot.bottom() - h, bar_w, h, 4))
            if i == peak:
                peak_font = pixel_font(self.font(), 12, QFont.Weight.DemiBold)
                peak_text = format_count(bucket.value)
                peak_w = QFontMetricsF(peak_font).horizontalAdvance(peak_text) + 8.0
                px = max(plot.left(), min(plot.right() - peak_w, x + bar_w / 2 - peak_w / 2))
                py = max(2.0, plot.bottom() - h - 22)
                peak_rect = QRectF(px, py, peak_w, 18)
                painter.setPen(pal.c("peak_text"))
                painter.setFont(peak_font)
                painter.drawText(peak_rect, Qt.AlignmentFlag.AlignCenter, peak_text)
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
        avg_text = f"均值 {format_count(avg)}"
        avg_w = QFontMetricsF(axis_font).horizontalAdvance(avg_text) + 6.0
        avg_y = max(2.0, y - 20)
        avg_rect = QRectF(plot.right() - avg_w, avg_y, avg_w, 18)
        align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        # Avoid overlapping the peak label when peak is near the right edge or equals avg.
        if peak_rect is not None and avg_rect.intersects(peak_rect.adjusted(-6, -2, 6, 2)):
            avg_rect = QRectF(plot.left(), avg_y, avg_w, 18)
            align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            if avg_rect.intersects(peak_rect.adjusted(-6, -2, 6, 2)):
                avg_rect = QRectF(plot.right() - avg_w, min(plot.bottom() - 18, y + 3), avg_w, 18)
                align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        painter.drawText(avg_rect, align, avg_text)
        self._draw_x_labels(painter, plot)

    def _draw_x_labels(self, painter: QPainter, plot: QRectF) -> None:
        if not self.buckets:
            return
        painter.setPen(self.pal.c("muted"))
        metrics = QFontMetricsF(painter.font())
        slot = plot.width() / len(self.buckets)
        for i, bucket in enumerate(self.buckets):
            if bucket.short:
                w = max(32.0, metrics.horizontalAdvance(bucket.short) + 6.0)
                cx = plot.left() + slot * i + slot / 2
                lx = max(plot.left() - 6.0, min(self.width() - w - 2.0, cx - w / 2))
                painter.drawText(QRectF(lx, plot.bottom() + 6, w, 18), Qt.AlignmentFlag.AlignCenter, bucket.short)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        plot = self._plot()
        pos = event.position()
        index = -1
        if self.buckets and plot.width() > 0 and plot.contains(pos):
            index = min(len(self.buckets) - 1, max(0, int((pos.x() - plot.left()) / (plot.width() / len(self.buckets)))))
        if index != self._hover:
            self._hover = index
            self.update()
        if index >= 0:
            bucket = self.buckets[index]
            value = "尚未到来" if bucket.value is None else f"{format_count(bucket.value)} 次"
            QToolTip.showText(self.mapToGlobal(pos.toPoint() + QPoint(14, 16)), f"{bucket.full}\n{value}", self)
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
        peak = max(self.values)
        if peak <= 0:
            painter.setPen(QPen(pal.c("border_strong"), 1.2))
            painter.drawLine(QPointF(0, h - 2), QPointF(w, h - 2))
            return
        step = w / (len(self.values) - 1)
        points = [QPointF(i * step, h - 2 - (v / peak) * (h - 4)) for i, v in enumerate(self.values)]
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
