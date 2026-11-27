from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QToolTip

from app.ui.widgets.common import (
    ThemedWidget,
    draw_keycaps,
    format_count,
    keycap_font,
    keycaps_width,
    pixel_font,
    split_combo,
)


@dataclass(frozen=True)
class RankRow:
    label: str
    value: int
    keycaps: bool = False  # draw the label as keycaps ([Ctrl] + [C])
    sub: str = ""  # muted text after the label
    tag: str = ""  # small accent pill, e.g. "今天"
    highlight: bool = False  # which bar gets the full accent; defaults to the first row
    tip: str = ""


class RankList(ThemedWidget):
    """Ranking rows: number or badge, label, proportional bar, value."""

    row_clicked = Signal(int)

    ROW_H = 34
    RANK_W = 22
    VALUE_W = 64
    GAP = 12

    def __init__(
        self,
        label_width: int = 96,
        badges: bool = False,
        empty_text: str = "暂无数据",
        clickable: bool = False,
    ) -> None:
        super().__init__()
        self.label_width = label_width
        self.badges = badges
        self.empty_text = empty_text
        self.clickable = clickable
        self.rows: list[RankRow] = []
        self._hover = -1
        self.setMouseTracking(True)
        self.set_rows([])

    def set_rows(self, rows: list[RankRow]) -> None:
        self.rows = list(rows)
        self._hover = -1
        self.setFixedHeight(len(self.rows) * self.ROW_H if self.rows else 64)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = self.font()
        if not self.rows:
            painter.setPen(pal.c("muted"))
            painter.setFont(pixel_font(base, 13))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.empty_text)
            return

        top_value = max(row.value for row in self.rows) or 1
        highlight = next((i for i, row in enumerate(self.rows) if row.highlight), 0)
        width = self.width()
        text_font = pixel_font(base, 13)
        small_font = pixel_font(base, 12)
        bold_small = pixel_font(base, 12, QFont.Weight.DemiBold)
        caps_font = keycap_font(base)
        text_m = QFontMetricsF(text_font)
        small_m = QFontMetricsF(small_font)
        bold_m = QFontMetricsF(bold_small)
        value_w = max(float(self.VALUE_W), max(text_m.horizontalAdvance(format_count(r.value)) for r in self.rows) + 8.0)
        label_w = min(self.label_width, self._needed_label_width(text_font, small_font, bold_small, caps_font))
        # Never let the label push the bar below ~40px in narrow cards.
        label_w = max(40.0, min(label_w, width - self.RANK_W - value_w - self.GAP * 3 - 40))
        label_x = self.RANK_W + self.GAP
        bar_x = label_x + label_w + self.GAP
        bar_w = max(16.0, width - value_w - self.GAP - bar_x)

        for i, row in enumerate(self.rows):
            y = i * self.ROW_H
            cy = y + self.ROW_H / 2
            if i == self._hover:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pal.c("surface2"))
                painter.drawRoundedRect(QRectF(0, y + 1, width, self.ROW_H - 2), 6, 6)

            rank_rect = QRectF(0, cy - 11, self.RANK_W, 22)
            if self.badges:
                top3 = i < 3
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pal.c("accent_soft" if top3 else "surface3"))
                painter.drawRoundedRect(rank_rect, 6, 6)
                painter.setPen(pal.c("accent_text" if top3 else "text2"))
                painter.setFont(bold_small)
                painter.drawText(rank_rect, Qt.AlignmentFlag.AlignCenter, str(i + 1))
            else:
                painter.setPen(pal.c("muted"))
                painter.setFont(small_font)
                painter.drawText(rank_rect, Qt.AlignmentFlag.AlignCenter, f"{i + 1:02d}")

            painter.save()
            painter.setClipRect(QRectF(label_x, y, label_w, self.ROW_H))
            x = float(label_x)
            right_edge = label_x + label_w
            if row.keycaps:
                x = draw_keycaps(painter, x, cy, split_combo(row.label), pal, caps_font)
            else:
                painter.setPen(pal.c("text"))
                painter.setFont(text_font)
                shown = text_m.elidedText(row.label, Qt.TextElideMode.ElideRight, max(0.0, right_edge - x))
                painter.drawText(QRectF(x, y, max(0.0, right_edge - x), self.ROW_H), Qt.AlignmentFlag.AlignVCenter, shown)
                x += text_m.horizontalAdvance(shown)
            if row.sub and x + 6 < right_edge:
                painter.setPen(pal.c("muted"))
                painter.setFont(small_font)
                avail = max(0.0, right_edge - (x + 6))
                sub_shown = small_m.elidedText(row.sub, Qt.TextElideMode.ElideRight, avail)
                painter.drawText(QRectF(x + 6, y, avail, self.ROW_H), Qt.AlignmentFlag.AlignVCenter, sub_shown)
                x += 6 + small_m.horizontalAdvance(sub_shown)
            if row.tag and x + 6 < right_edge:
                tag_w = bold_m.horizontalAdvance(row.tag) + 12
                tag_rect = QRectF(x + 6, cy - 10, tag_w, 20)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pal.c("accent_soft"))
                painter.drawRoundedRect(tag_rect, 5, 5)
                painter.setPen(pal.c("accent_text"))
                painter.setFont(bold_small)
                painter.drawText(tag_rect, Qt.AlignmentFlag.AlignCenter, row.tag)
            painter.restore()

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(pal.c("surface3"))
            painter.drawRoundedRect(QRectF(bar_x, cy - 3, bar_w, 6), 3, 3)
            if row.value > 0:
                fill = max(6.0, bar_w * row.value / top_value)
                painter.setBrush(pal.c("accent") if i == highlight else pal.accent_mix(55))
                painter.drawRoundedRect(QRectF(bar_x, cy - 3, fill, 6), 3, 3)

            painter.setPen(pal.c("text2"))
            painter.setFont(text_font)
            painter.drawText(
                QRectF(width - value_w, y, value_w, self.ROW_H),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                format_count(row.value),
            )

    def _needed_label_width(self, text_font: QFont, small_font: QFont, bold_small: QFont, caps_font: QFont) -> float:
        text_m, small_m, bold_m = QFontMetricsF(text_font), QFontMetricsF(small_font), QFontMetricsF(bold_small)
        widest = 0.0
        for row in self.rows:
            if row.keycaps:
                w = keycaps_width(split_combo(row.label), caps_font)
            else:
                w = text_m.horizontalAdvance(row.label)
            if row.sub:
                w += 6 + small_m.horizontalAdvance(row.sub)
            if row.tag:
                w += 6 + bold_m.horizontalAdvance(row.tag) + 12
            widest = max(widest, w)
        return widest + 2

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        index = int(event.position().y() // self.ROW_H)
        index = index if 0 <= index < len(self.rows) else -1
        if index != self._hover:
            self._hover = index
            self.update()
        if self.clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor if index >= 0 else Qt.CursorShape.ArrowCursor)
        if index >= 0:
            row = self.rows[index]
            title = row.tip or (f"{row.label} {row.sub}".strip())
            hint = "\n点击查看当天详情" if self.clickable else ""
            QToolTip.showText(
                self.mapToGlobal(event.position().toPoint() + QPoint(14, 16)),
                f"{title}\n{format_count(row.value)} 次{hint}",
                self,
            )
        else:
            QToolTip.hideText()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.clickable and event.button() == Qt.MouseButton.LeftButton:
            index = int(event.position().y() // self.ROW_H)
            if 0 <= index < len(self.rows):
                self.row_clicked.emit(index)
        super().mousePressEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = -1
        if self.clickable:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)
