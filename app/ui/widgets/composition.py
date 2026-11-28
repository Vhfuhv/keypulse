from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath
from PySide6.QtWidgets import QToolTip

from app.ui.theme import Palette
from app.ui.widgets.common import ThemedWidget, format_count, pixel_font

# Accent strength for monochrome mode; 0 means a neutral grey.
WEIGHTS = (100, 72, 50, 32, 18, 0)
ASCENDING_WEIGHTS = (18, 42, 72, 100)


def category_color(pal: Palette, index: int, count: int = 6, ascending: bool = False) -> QColor:
    if ascending:
        if index >= count - 1:
            return pal.c("peak")
        idx = min(index, len(ASCENDING_WEIGHTS) - 1)
        weight = ASCENDING_WEIGHTS[idx]
        return pal.c("border_strong") if index == 0 else pal.accent_mix(weight)
    if pal.comp_colors:
        return QColor(pal.comp_colors[min(index, len(pal.comp_colors) - 1)])
    weight = WEIGHTS[min(index, len(WEIGHTS) - 1)]
    return pal.accent_mix(weight) if weight else pal.c("border_strong")


class CompositionBar(ThemedWidget):
    """Stacked bar of key categories with a one-row legend underneath."""

    BAR_H = 12
    LEGEND_TOP = 28

    def __init__(self, unit: str = "次", ascending: bool = False) -> None:
        super().__init__()
        self.unit = unit
        self._ascending = ascending
        self.items: list[tuple[str, int]] = []
        self._segments: list[tuple[QRectF, int]] = []
        self.setMouseTracking(True)
        self.setFixedHeight(self.LEGEND_TOP + 62)

    def set_items(self, items: list[tuple[str, int]]) -> None:
        self.items = list(items)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = float(self.width())
        total = sum(count for _, count in self.items)
        bar = QRectF(0, 0, width, self.BAR_H)
        clip = QPainterPath()
        clip.addRoundedRect(bar, self.BAR_H / 2, self.BAR_H / 2)
        painter.setPen(Qt.PenStyle.NoPen)
        self._segments = []
        if total:
            painter.save()
            painter.setClipPath(clip)
            visible = [(i, c) for i, (_, c) in enumerate(self.items) if c > 0]
            gap = 2.0
            usable = width - gap * (len(visible) - 1)
            x = 0.0
            for i, count in visible:
                w = usable * count / total
                rect = QRectF(x, 0, w, self.BAR_H)
                painter.setBrush(category_color(pal, i, len(self.items), self._ascending))
                painter.drawRect(rect)
                self._segments.append((rect, i))
                x += w + gap
            painter.restore()
        else:
            painter.setBrush(pal.c("surface3"))
            painter.drawPath(clip)

        columns = max(1, len(self.items))
        col_w = width / columns
        name_font = pixel_font(self.font(), 12)
        pct_font = pixel_font(self.font(), 18, QFont.Weight.DemiBold)
        y = self.LEGEND_TOP
        for i, (name, count) in enumerate(self.items):
            x = i * col_w
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(category_color(pal, i, len(self.items), self._ascending))
            painter.drawRoundedRect(QRectF(x, y + 3, 10, 10), 3, 3)
            painter.setFont(name_font)
            painter.setPen(pal.c("text2"))
            elided = QFontMetricsF(name_font).elidedText(name, Qt.TextElideMode.ElideRight, col_w - 24)
            painter.drawText(QRectF(x + 17, y, col_w - 20, 16), Qt.AlignmentFlag.AlignVCenter, elided)
            share = count / total * 100 if total else 0
            painter.setFont(pct_font)
            painter.setPen(pal.c("text"))
            painter.drawText(QRectF(x, y + 18, col_w, 26), Qt.AlignmentFlag.AlignVCenter, f"{share:.1f}%")
            painter.setFont(name_font)
            painter.setPen(pal.c("muted"))
            painter.drawText(QRectF(x, y + 44, col_w, 16), Qt.AlignmentFlag.AlignVCenter, f"{format_count(count)} {self.unit}")

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        total = sum(count for _, count in self.items)
        for rect, index in self._segments:
            if rect.contains(pos.x(), min(pos.y(), self.BAR_H / 2)) and pos.y() <= self.BAR_H + 4:
                name, count = self.items[index]
                QToolTip.showText(
                    self.mapToGlobal(pos.toPoint() + QPoint(14, 16)),
                    f"{name}\n{count / total * 100:.1f}% · {format_count(count)} {self.unit}",
                    self,
                )
                return
        QToolTip.hideText()
