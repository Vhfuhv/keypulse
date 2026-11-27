"""Hand balance and ten-finger ergonomic load visualization."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip

from app.stats.ergonomics import FingerLoad
from app.ui.theme import Palette
from app.ui.widgets.charts import top_rounded_bar
from app.ui.widgets.common import ThemedWidget, format_count, pixel_font


def _hand_color(pal: Palette, index: int) -> QColor:
    if index == 0:
        return pal.c("accent")
    if index == 1:
        return pal.c("border_strong")
    return pal.accent_mix(52)


class ErgonomicPanel(ThemedWidget):
    """Combined left/right hand balance bar and 9-column finger load chart."""

    BAR_H = 12
    LEGEND_Y = 22
    CHART_TOP = 64
    CHART_BOTTOM_PAD = 24

    def __init__(self) -> None:
        super().__init__()
        self._data: dict = {
            "hands": [("左手", 0), ("拇指 · 空格", 0), ("右手", 0)],
            "fingers": [],
            "busiest": None,
            "pinky_share": 0.0,
            "mapped_total": 0,
            "unmapped_total": 0,
        }
        self._hand_rects: list[tuple[QRectF, int]] = []
        self._finger_rects: list[tuple[QRectF, FingerLoad]] = []
        self._hover_finger = -1
        self.setMouseTracking(True)
        self.setFixedHeight(212)

    def set_data(self, data: dict) -> None:
        self._data = data
        self._hover_finger = -1
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = float(self.width())
        hands: list[tuple[str, int]] = self._data["hands"]
        fingers: list[FingerLoad] = self._data["fingers"]
        total = int(self._data["mapped_total"])

        # --- Top: Left / Thumb / Right hand balance bar ---
        bar_rect = QRectF(0, 0, width, self.BAR_H)
        clip = QPainterPath()
        clip.addRoundedRect(bar_rect, self.BAR_H / 2, self.BAR_H / 2)
        painter.setPen(Qt.PenStyle.NoPen)
        self._hand_rects = []
        if total > 0:
            painter.save()
            painter.setClipPath(clip)
            visible = [(i, count) for i, (_name, count) in enumerate(hands) if count > 0]
            gap = 2.0
            usable = max(0.0, width - gap * max(0, len(visible) - 1))
            x = 0.0
            for i, count in visible:
                w = usable * count / total
                rect = QRectF(x, 0, w, self.BAR_H)
                painter.setBrush(_hand_color(pal, i))
                painter.drawRect(rect)
                self._hand_rects.append((rect, i))
                x += w + gap
            painter.restore()
        else:
            painter.setBrush(pal.c("surface3"))
            painter.drawPath(clip)

        legend_font = pixel_font(self.font(), 12)
        bold_font = pixel_font(self.font(), 12, QFont.Weight.DemiBold)
        metrics = QFontMetricsF(legend_font)
        bold_m = QFontMetricsF(bold_font)
        lx = 0.0
        for i, (name, count) in enumerate(hands):
            share = (count / total * 100) if total else 0.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_hand_color(pal, i))
            painter.drawRoundedRect(QRectF(lx, self.LEGEND_Y + 4, 10, 10), 3, 3)
            lx += 15
            painter.setFont(legend_font)
            painter.setPen(pal.c("text2"))
            nw = metrics.horizontalAdvance(name)
            painter.drawText(QRectF(lx, self.LEGEND_Y, nw + 2, 18), Qt.AlignmentFlag.AlignVCenter, name)
            lx += nw + 6
            pct_text = f"{share:.1f}%"
            painter.setFont(bold_font)
            painter.setPen(pal.c("text"))
            pw = bold_m.horizontalAdvance(pct_text)
            painter.drawText(QRectF(lx, self.LEGEND_Y, pw + 2, 18), Qt.AlignmentFlag.AlignVCenter, pct_text)
            lx += pw + 22

        pinky_share = float(self._data.get("pinky_share", 0.0))
        if total > 0:
            note = f"双小指合计 {pinky_share * 100:.1f}%"
            note_w = metrics.horizontalAdvance(note) + 4
            if lx + note_w < width:
                painter.setFont(legend_font)
                painter.setPen(pal.c("warn") if pinky_share >= 0.28 else pal.c("muted"))
                painter.drawText(
                    QRectF(width - note_w, self.LEGEND_Y, note_w, 18),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    note,
                )

        # --- Bottom: Per-finger vertical bar chart ---
        self._finger_rects = []
        chart_h = float(self.height() - self.CHART_TOP - self.CHART_BOTTOM_PAD)
        baseline_y = self.CHART_TOP + chart_h
        painter.setPen(QPen(pal.c("border"), 1))
        painter.drawLine(QPointF(0, baseline_y), QPointF(width, baseline_y))

        if not fingers or total <= 0:
            painter.setFont(pixel_font(self.font(), 13))
            painter.setPen(pal.c("muted"))
            painter.drawText(QRectF(0, self.CHART_TOP, width, chart_h), Qt.AlignmentFlag.AlignCenter, "这段时间还没有可分析的按键记录")
            return

        n = len(fingers)
        slot = width / n
        bar_w = max(14.0, min(38.0, slot * 0.48))
        top_count = max(f.count for f in fingers) or 1
        busiest = self._data.get("busiest")
        busiest_code = busiest.code if busiest else None
        usable_h = max(12.0, chart_h - 22.0)

        # Subtle vertical dividers framing the center Thumb column.
        div_pen = QPen(pal.c("border"), 1, Qt.PenStyle.CustomDashLine)
        div_pen.setDashPattern([3, 4])
        painter.setPen(div_pen)
        for boundary in (4, 5):
            bx = slot * boundary
            painter.drawLine(QPointF(bx, self.CHART_TOP + 6), QPointF(bx, baseline_y - 2))

        for i, finger in enumerate(fingers):
            slot_rect = QRectF(slot * i, self.CHART_TOP, slot, chart_h + self.CHART_BOTTOM_PAD)
            self._finger_rects.append((slot_rect, finger))
            if i == self._hover_finger:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pal.accent_mix(7))
                painter.drawRoundedRect(QRectF(slot * i + 2, self.CHART_TOP, slot - 4, chart_h), 6, 6)

            x = slot * i + (slot - bar_w) / 2
            if finger.count > 0:
                h = max(4.0, usable_h * finger.count / top_count)
                if finger.code == busiest_code or i == self._hover_finger:
                    color = pal.c("accent")
                elif finger.hand == "thumb":
                    color = pal.c("border_strong")
                elif finger.hand == "left":
                    color = pal.accent_mix(74)
                else:
                    color = pal.accent_mix(50)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawPath(top_rounded_bar(x, baseline_y - h, bar_w, h, 4))

                painter.setFont(bold_font if finger.code == busiest_code else legend_font)
                painter.setPen(pal.c("accent_text") if finger.code == busiest_code else pal.c("text2"))
                painter.drawText(
                    QRectF(slot * i, baseline_y - h - 19, slot, 16),
                    Qt.AlignmentFlag.AlignCenter,
                    f"{finger.share * 100:.1f}%",
                )

            painter.setFont(legend_font)
            painter.setPen(pal.c("text") if finger.code == busiest_code else pal.c("muted"))
            painter.drawText(
                QRectF(slot * i, baseline_y + 5, slot, 18),
                Qt.AlignmentFlag.AlignCenter,
                finger.label,
            )

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        total = int(self._data["mapped_total"])
        if pos.y() <= self.BAR_H + 6 and total > 0:
            if self._hover_finger != -1:
                self._hover_finger = -1
                self.update()
            for rect, idx in self._hand_rects:
                if rect.contains(pos.x(), min(pos.y(), self.BAR_H / 2)):
                    name, count = self._data["hands"][idx]
                    QToolTip.showText(
                        self.mapToGlobal(pos.toPoint() + QPoint(14, 16)),
                        f"{name}\n{format_count(count)} 次 · {count / total * 100:.1f}%",
                        self,
                    )
                    return
            QToolTip.hideText()
            return

        hovered = -1
        for i, (rect, _finger) in enumerate(self._finger_rects):
            if rect.contains(pos):
                hovered = i
                break
        if hovered != self._hover_finger:
            self._hover_finger = hovered
            self.update()
        if hovered >= 0:
            finger = self._finger_rects[hovered][1]
            lines = [f"{finger.label}", f"{format_count(finger.count)} 次 · {finger.share * 100:.1f}%"]
            if finger.top_keys:
                top_desc = "、".join(f"{k} ({format_count(c)})" for k, c in finger.top_keys)
                lines.append(f"高频键：{top_desc}")
            QToolTip.showText(self.mapToGlobal(pos.toPoint() + QPoint(14, 16)), "\n".join(lines), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover_finger != -1:
            self._hover_finger = -1
            self.update()
        QToolTip.hideText()
        super().leaveEvent(event)
