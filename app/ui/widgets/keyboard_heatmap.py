from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget


@dataclass(frozen=True)
class KeyBox:
    code: str
    label: str
    x: float
    y: float
    w: float = 1.0
    h: float = 1.0


LAYOUT_87: list[KeyBox] = [
    KeyBox("Escape", "Esc", 0, 0),
    *[KeyBox(f"F{i}", f"F{i}", 1.8 + i - 1, 0) for i in range(1, 13)],
    KeyBox("Backquote", "`", 0, 1.4),
    *[KeyBox(f"Digit{i}", str(i), i, 1.4) for i in range(1, 10)],
    KeyBox("Digit0", "0", 10, 1.4),
    KeyBox("Minus", "-", 11, 1.4),
    KeyBox("Equal", "=", 12, 1.4),
    KeyBox("Backspace", "Backspace", 13, 1.4, 2),
    KeyBox("Tab", "Tab", 0, 2.4, 1.5),
    *[KeyBox(f"Key{c}", c, 1.5 + i, 2.4) for i, c in enumerate("QWERTYUIOP")],
    KeyBox("BracketLeft", "[", 11.5, 2.4),
    KeyBox("BracketRight", "]", 12.5, 2.4),
    KeyBox("Backslash", "\\", 13.5, 2.4, 1.5),
    KeyBox("CapsLock", "Caps", 0, 3.4, 1.8),
    *[KeyBox(f"Key{c}", c, 1.8 + i, 3.4) for i, c in enumerate("ASDFGHJKL")],
    KeyBox("Semicolon", ";", 10.8, 3.4),
    KeyBox("Quote", "'", 11.8, 3.4),
    KeyBox("Enter", "Enter", 12.8, 3.4, 2.2),
    KeyBox("ShiftLeft", "Shift", 0, 4.4, 2.2),
    *[KeyBox(f"Key{c}", c, 2.2 + i, 4.4) for i, c in enumerate("ZXCVBNM")],
    KeyBox("Comma", ",", 9.2, 4.4),
    KeyBox("Period", ".", 10.2, 4.4),
    KeyBox("Slash", "/", 11.2, 4.4),
    KeyBox("ShiftRight", "Shift", 12.2, 4.4, 2.8),
    KeyBox("ControlLeft", "Ctrl", 0, 5.4, 1.4),
    KeyBox("MetaLeft", "Win", 1.4, 5.4, 1.3),
    KeyBox("AltLeft", "Alt", 2.7, 5.4, 1.3),
    KeyBox("Space", "Space", 4.0, 5.4, 6.0),
    KeyBox("AltRight", "Alt", 10.0, 5.4, 1.3),
    KeyBox("MetaRight", "Win", 11.3, 5.4, 1.3),
    KeyBox("ContextMenu", "Menu", 12.6, 5.4, 1.3),
    KeyBox("ControlRight", "Ctrl", 13.9, 5.4, 1.1),
    KeyBox("Insert", "Ins", 15.5, 1.4),
    KeyBox("Home", "Home", 16.5, 1.4),
    KeyBox("PageUp", "PgUp", 17.5, 1.4),
    KeyBox("Delete", "Del", 15.5, 2.4),
    KeyBox("End", "End", 16.5, 2.4),
    KeyBox("PageDown", "PgDn", 17.5, 2.4),
    KeyBox("ArrowUp", "Up", 16.5, 4.4),
    KeyBox("ArrowLeft", "Left", 15.5, 5.4),
    KeyBox("ArrowDown", "Down", 16.5, 5.4),
    KeyBox("ArrowRight", "Right", 17.5, 5.4),
]


class KeyboardHeatmap(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.counts: dict[str, int] = {}
        self._hover_code: str | None = None
        self.setObjectName("Heatmap")
        self.setMinimumHeight(380)
        self.setMouseTracking(True)

    def set_counts(self, counts: dict[str, int]) -> None:
        self.counts = {str(code): int(count) for code, count in counts.items()}
        self._hover_code = None
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        surface = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor("#e4eaf2"), 1))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(surface, 16, 16)

        painter.setPen(QColor("#132238"))
        painter.drawText(QRectF(22, 15, self.width() - 44, 22), "ANSI 87 键盘热力图")
        painter.setPen(QColor("#8290a5"))
        painter.drawText(QRectF(22, 36, self.width() - 44, 18), "颜色越深，代表该按键在当前范围内使用越频繁")

        margin_x = 22
        top = 62
        bottom = 34
        max_x = max(key.x + key.w for key in LAYOUT_87)
        max_y = max(key.y + key.h for key in LAYOUT_87)
        unit = min(
            (self.width() - margin_x * 2) / max_x,
            (self.height() - top - bottom) / max_y,
        )
        max_count = max(self.counts.values(), default=0) or 1

        for key in LAYOUT_87:
            rect = self._key_rect(key, unit, margin_x, top)
            count = self.counts.get(key.code, 0)
            ratio = count / max_count
            color = heat_color(ratio)
            hovered = self._hover_code == key.code
            painter.setPen(QPen(QColor("#5965f2" if hovered else "#d5ddea"), 2 if hovered else 1))
            painter.setBrush(color)
            painter.drawRoundedRect(rect, 6, 6)

            label_font = QFont(painter.font())
            label_font.setPointSize(8 if rect.width() < 42 else 9)
            label_font.setBold(True)
            painter.setFont(label_font)
            painter.setPen(QColor("#ffffff" if ratio > 0.62 else "#24344d"))
            label_rect = rect.adjusted(2, 2, -2, -rect.height() * 0.42)
            painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, key.label)

            if count:
                count_font = QFont(painter.font())
                count_font.setPointSize(7)
                count_font.setBold(False)
                painter.setFont(count_font)
                painter.setPen(QColor("#e7edff" if ratio > 0.62 else "#60708a"))
                count_rect = rect.adjusted(2, rect.height() * 0.52, -2, -3)
                painter.drawText(count_rect, Qt.AlignmentFlag.AlignCenter, _compact(count))

        self._draw_legend(painter)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        code = self._key_at(event.position().x(), event.position().y())
        self._hover_code = code
        if code:
            key = next(item for item in LAYOUT_87 if item.code == code)
            QToolTip.showText(
                self.mapToGlobal(event.position().toPoint() + QPoint(14, -18)),
                f"{key.label} · {self.counts.get(code, 0):,} 次",
                self,
            )
        else:
            QToolTip.hideText()
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_code = None
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)

    @staticmethod
    def _key_rect(key: KeyBox, unit: float, margin_x: float, top: float) -> QRectF:
        return QRectF(
            margin_x + key.x * unit,
            top + key.y * unit,
            max(4.0, key.w * unit - 4),
            max(4.0, key.h * unit - 4),
        )

    def _key_at(self, x: float, y: float) -> str | None:
        margin_x = 22
        top = 62
        max_x = max(key.x + key.w for key in LAYOUT_87)
        max_y = max(key.y + key.h for key in LAYOUT_87)
        unit = min(
            (self.width() - margin_x * 2) / max_x,
            (self.height() - top - 34) / max_y,
        )
        for key in LAYOUT_87:
            if self._key_rect(key, unit, margin_x, top).contains(x, y):
                return key.code
        return None

    def _draw_legend(self, painter: QPainter) -> None:
        y = self.height() - 22
        painter.setPen(QColor("#8290a5"))
        painter.drawText(QRectF(22, y - 2, 54, 18), "使用频率")
        for index, color in enumerate((0.0, 0.25, 0.5, 0.75, 1.0)):
            x = 84 + index * 19
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(heat_color(color))
            painter.drawRoundedRect(QRectF(x, y, 14, 14), 3, 3)


def heat_color(ratio: float) -> QColor:
    if ratio <= 0:
        return QColor("#f5f7fb")
    ratio = min(1.0, max(0.0, ratio))
    start = QColor("#e8ecff")
    end = QColor("#5965f2")
    return QColor(
        int(start.red() + (end.red() - start.red()) * ratio),
        int(start.green() + (end.green() - start.green()) * ratio),
        int(start.blue() + (end.blue() - start.blue()) * ratio),
    )


def _compact(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}m"
    if value >= 1_000:
        return f"{value / 1_000:.1f}k"
    return str(value)
