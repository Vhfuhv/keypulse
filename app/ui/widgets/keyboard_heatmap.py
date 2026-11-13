from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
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
    tip: str = ""  # tooltip name when the printed label is ambiguous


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

_NX = 19.0  # numpad block starts half a unit right of the navigation cluster
NUMPAD_KEYS: list[KeyBox] = [
    KeyBox("NumLock", "Num", _NX, 1.35, tip="Num Lock"),
    KeyBox("NumpadDivide", "/", _NX + 1, 1.35, tip="Num /"),
    KeyBox("NumpadMultiply", "*", _NX + 2, 1.35, tip="Num *"),
    KeyBox("NumpadSubtract", "-", _NX + 3, 1.35, tip="Num -"),
    *[KeyBox(f"Numpad{n}", str(n), _NX + i, 2.35, tip=f"Num {n}") for i, n in enumerate((7, 8, 9))],
    KeyBox("NumpadAdd", "+", _NX + 3, 2.35, 1, 2, tip="Num +"),
    *[KeyBox(f"Numpad{n}", str(n), _NX + i, 3.35, tip=f"Num {n}") for i, n in enumerate((4, 5, 6))],
    *[KeyBox(f"Numpad{n}", str(n), _NX + i, 4.35, tip=f"Num {n}") for i, n in enumerate((1, 2, 3))],
    KeyBox("NumpadEnter", "Enter", _NX + 3, 4.35, 1, 2, tip="Num Enter"),
    KeyBox("Numpad0", "0", _NX, 5.35, 2, tip="Num 0"),
    KeyBox("NumpadDecimal", ".", _NX + 2, 5.35, tip="Num ."),
]
LAYOUT_104: list[KeyBox] = LAYOUT_87 + NUMPAD_KEYS
LAYOUTS = {"87": LAYOUT_87, "104": LAYOUT_104}
RIGHT_SIDE = {"ShiftRight", "ControlRight", "AltRight", "MetaRight"}


def layout_size(keys: list[KeyBox]) -> tuple[float, float]:
    return max(k.x + k.w for k in keys), max(k.y + k.h for k in keys)


class KeyboardHeatmap(ThemedWidget):
    PAD = 2.0

    def __init__(self, layout: str = "87") -> None:
        super().__init__()
        self.counts: dict[str, int] = {}
        self._hover_code: str | None = None
        self.keys = LAYOUTS.get(layout, LAYOUT_87)
        self.setMouseTracking(True)
        self.setMinimumWidth(560)
        self._sync_height()

    def set_layout(self, layout: str) -> None:
        self.keys = LAYOUTS.get(layout, LAYOUT_87)
        self._hover_code = None
        self._sync_height()
        self.update()

    def set_counts(self, counts: dict[str, int]) -> None:
        self.counts = {str(code): int(count) for code, count in counts.items()}
        self.update()

    def _unit(self) -> float:
        return self.width() / layout_size(self.keys)[0]

    def _sync_height(self) -> None:
        height = int(self._unit() * layout_size(self.keys)[1]) + 1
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
        top = max((self.counts.get(k.code, 0) for k in self.keys), default=0)
        show_counts = unit >= 40
        compact = unit < 54  # narrow keys: 1,606 -> 1.6k
        label_font = pixel_font(self.font(), 12, QFont.Weight.DemiBold)
        idle_font = pixel_font(self.font(), 12)
        count_font = pixel_font(self.font(), 12)
        radius = max(4.0, min(7.0, unit * 0.13))

        for key in self.keys:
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
            painter.setFont(self._fitted(label_font if level else idle_font, key.label, rect.width() - 10))
            inner = rect.adjusted(6, 5, -6, -5)
            if show_counts:
                painter.drawText(inner, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, key.label)
                if count:
                    color = QColor(pal.heat_text(level))
                    color.setAlpha(190)
                    painter.setPen(color)
                    painter.setFont(count_font)
                    text = f"{count / 1000:.1f}k".replace(".0k", "k") if compact and count >= 1000 else compact_count(count)
                    painter.drawText(inner, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, text)
            else:
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, key.label)

    @staticmethod
    def _fitted(font: QFont, text: str, width: float) -> QFont:
        """Shrink the label font (down to 10px) so long names fit narrow keys."""
        fitted = QFont(font)
        size = font.pixelSize()
        while size > 10 and QFontMetricsF(fitted).horizontalAdvance(text) > width:
            size -= 1
            fitted.setPixelSize(size)
        return fitted

    def _key_at(self, x: float, y: float) -> KeyBox | None:
        for key in self.keys:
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
                f"{key.tip or key.label}{side}\n{format_count(count)} 次 · {count / total * 100:.1f}%",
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
