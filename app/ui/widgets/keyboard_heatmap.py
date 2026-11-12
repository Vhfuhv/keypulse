from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QToolTip

from app.ui.widgets.calendar_heatmap import KEY_LIMITS, heat_level
from app.ui.widgets.common import ThemedWidget, compact_count, format_count, pixel_font


@dataclass(frozen=True)
class KeyBox:
    code: str
    label: str
    x: float
    y: float
    w: float = 1.0
    h: float = 1.0


def _letters(chars: str, prefix: str = "Key") -> list[tuple[str, str, float]]:
    return [(f"{prefix}{c}", c, 1.0) for c in chars]


# Standard ANSI tenkeyless layout in key units. ``None`` codes are gaps.
_ROWS: list[tuple[float, list[tuple[str | None, str, float]]]] = [
    (0.0, [("Escape", "Esc", 1), (None, "", 1), *[(f"F{i}", f"F{i}", 1) for i in range(1, 5)], (None, "", 0.5),
           *[(f"F{i}", f"F{i}", 1) for i in range(5, 9)], (None, "", 0.5),
           *[(f"F{i}", f"F{i}", 1) for i in range(9, 13)], (None, "", 0.5),
           ("PrintScreen", "PrtSc", 1), ("ScrollLock", "ScrLk", 1), ("Pause", "Pause", 1)]),
    (1.35, [("Backquote", "`", 1), *[(f"Digit{c}", c, 1) for c in "1234567890"], ("Minus", "-", 1), ("Equal", "=", 1),
            ("Backspace", "Backspace", 2), (None, "", 0.5), ("Insert", "Ins", 1), ("Home", "Home", 1), ("PageUp", "PgUp", 1)]),
    (2.35, [("Tab", "Tab", 1.5), *_letters("QWERTYUIOP"), ("BracketLeft", "[", 1), ("BracketRight", "]", 1),
            ("Backslash", "\\", 1.5), (None, "", 0.5), ("Delete", "Del", 1), ("End", "End", 1), ("PageDown", "PgDn", 1)]),
    (3.35, [("CapsLock", "Caps", 1.75), *_letters("ASDFGHJKL"), ("Semicolon", ";", 1), ("Quote", "'", 1), ("Enter", "Enter", 2.25)]),
    (4.35, [("ShiftLeft", "Shift", 2.25), *_letters("ZXCVBNM"), ("Comma", ",", 1), ("Period", ".", 1), ("Slash", "/", 1),
            ("ShiftRight", "Shift", 2.75), (None, "", 1.5), ("ArrowUp", "↑", 1)]),
    (5.35, [("ControlLeft", "Ctrl", 1.25), ("MetaLeft", "Win", 1.25), ("AltLeft", "Alt", 1.25), ("Space", "Space", 6.25),
            ("AltRight", "Alt", 1.25), ("MetaRight", "Win", 1.25), ("ContextMenu", "Menu", 1.25), ("ControlRight", "Ctrl", 1.25),
            (None, "", 0.5), ("ArrowLeft", "←", 1), ("ArrowDown", "↓", 1), ("ArrowRight", "→", 1)]),
]


def _build_layout() -> list[KeyBox]:
    keys: list[KeyBox] = []
    for y, row in _ROWS:
        x = 0.0
        for code, text, width in row:
            if code:
                keys.append(KeyBox(code, text, x, y, width))
            x += width
    return keys


LAYOUT_87: list[KeyBox] = _build_layout()
LAYOUT_CODES = frozenset(key.code for key in LAYOUT_87)
LAYOUT_W = max(key.x + key.w for key in LAYOUT_87)
LAYOUT_H = max(key.y + key.h for key in LAYOUT_87)
RIGHT_SIDE = {"ShiftRight", "ControlRight", "AltRight", "MetaRight"}


class KeyboardHeatmap(ThemedWidget):
    PAD = 2.0

    def __init__(self) -> None:
        super().__init__()
        self.counts: dict[str, int] = {}
        self._hover_code: str | None = None
        self.setMouseTracking(True)
        self.setMinimumWidth(560)
        self._sync_height()

    def set_counts(self, counts: dict[str, int]) -> None:
        self.counts = {str(code): int(count) for code, count in counts.items()}
        self.update()

    def _unit(self) -> float:
        return self.width() / LAYOUT_W

    def _sync_height(self) -> None:
        height = int(self._unit() * LAYOUT_H) + 1
        if self.height() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_height()

    def _key_rect(self, key: KeyBox) -> QRectF:
        unit = self._unit()
        return QRectF(key.x * unit + self.PAD, key.y * unit + self.PAD, key.w * unit - self.PAD * 2, key.h * unit - self.PAD * 2)

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        unit = self._unit()
        top = max((self.counts.get(k.code, 0) for k in LAYOUT_87), default=0)
        show_counts = unit >= 44
        label_font = pixel_font(self.font(), 12, QFont.Weight.DemiBold)
        idle_font = pixel_font(self.font(), 12)
        count_font = pixel_font(self.font(), 12)
        radius = max(4.0, min(7.0, unit * 0.13))

        for key in LAYOUT_87:
            rect = self._key_rect(key)
            count = self.counts.get(key.code, 0)
            level = heat_level(count, top, KEY_LIMITS)
            if level == 0:
                painter.setPen(QPen(pal.c("border"), 1))
                painter.setBrush(pal.c("surface2"))
                painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pal.heat(level))
                painter.drawRoundedRect(rect, radius, radius)
            if key.code == self._hover_code:
                painter.setPen(QPen(pal.c("text"), 2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect.adjusted(-1.5, -1.5, 1.5, 1.5), radius + 1, radius + 1)

            painter.setPen(pal.heat_text(level))
            painter.setFont(label_font if level else idle_font)
            inner = rect.adjusted(7, 5, -7, -5)
            if show_counts:
                painter.drawText(inner, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, key.label)
                if count:
                    color = QColor(pal.heat_text(level))
                    color.setAlpha(190)
                    painter.setPen(color)
                    painter.setFont(count_font)
                    painter.drawText(inner, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, compact_count(count))
            else:
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, key.label)

    def _key_at(self, x: float, y: float) -> KeyBox | None:
        for key in LAYOUT_87:
            if self._key_rect(key).contains(x, y):
                return key
        return None

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        key = self._key_at(event.position().x(), event.position().y())
        code = key.code if key else None
        if code != self._hover_code:
            self._hover_code = code
            self.update()
        if key:
            count = self.counts.get(key.code, 0)
            total = sum(self.counts.values()) or 1
            side = "（右）" if key.code in RIGHT_SIDE else ""
            QToolTip.showText(
                self.mapToGlobal(event.position().toPoint() + QPoint(14, 16)),
                f"{key.label}{side}\n{format_count(count)} 次 · {count / total * 100:.1f}%",
                self,
            )
        else:
            QToolTip.hideText()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_code = None
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)


class HeatLegend(ThemedWidget):
    """"少 ▢▢▢▢▢▢ 多" legend for the heat ramp."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(6 * 20 + 44, 18)

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(pixel_font(self.font(), 12))
        painter.setPen(pal.c("muted"))
        painter.drawText(QRectF(0, 0, 18, 18), Qt.AlignmentFlag.AlignCenter, "少")
        for level in range(6):
            rect = QRectF(22 + level * 20, 3, 16, 12)
            if level == 0:
                painter.setPen(QPen(pal.c("border"), 1))
                painter.setBrush(pal.c("surface2"))
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pal.heat(level))
            painter.drawRoundedRect(rect, 3, 3)
        painter.setPen(pal.c("muted"))
        painter.drawText(QRectF(22 + 6 * 20, 0, 20, 18), Qt.AlignmentFlag.AlignCenter, "多")
