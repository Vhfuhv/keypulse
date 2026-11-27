from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QToolTip

from app.stats.ergonomics import finger_for_key, finger_label
from app.ui.theme import _best_ink, mix
from app.ui.widgets.calendar_heatmap import KEY_LIMITS, heat_level
from app.ui.widgets.common import ThemedWidget, compact_count, format_count, pixel_font

# Soft per-finger hues used when the keyboard view is switched to "finger" mode.
FINGER_ZONE_COLORS = {
    "L5": "#E5484D",
    "L4": "#DD6B20",
    "L3": "#C99A06",
    "L2": "#16A34A",
    "THUMB": "#64748B",
    "R2": "#0E9484",
    "R3": "#3B6CF6",
    "R4": "#6556E8",
    "R5": "#D6336C",
}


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


def format_key_count(count: int, compact: bool) -> str:
    """Format per-key count cleanly without turning millions into '1200k'."""
    if count >= 1_000_000:
        return compact_count(count)
    if compact and count >= 1000:
        return f"{count / 1000:.1f}k".replace(".0k", "k")
    return compact_count(count)


class KeyboardHeatmap(ThemedWidget):
    PAD = 2.0

    def __init__(self, layout: str = "87") -> None:
        super().__init__()
        self.counts: dict[str, int] = {}
        self._total = 0
        self._hover_code: str | None = None
        self.mode = "heat"  # "heat" | "finger"
        self.keys = LAYOUTS.get(layout, LAYOUT_87)
        self._layout_w, self._layout_h = layout_size(self.keys)
        self._unit_val = 1.0
        self._rects: dict[str, QRectF] = {}
        self.setMouseTracking(True)
        self.setMinimumWidth(560)
        self._rebuild_geometry()

    def set_mode(self, mode: str) -> None:
        if mode in ("heat", "finger") and mode != self.mode:
            self.mode = mode
            self.update()

    def set_layout(self, layout: str) -> None:
        self.keys = LAYOUTS.get(layout, LAYOUT_87)
        self._layout_w, self._layout_h = layout_size(self.keys)
        self._hover_code = None
        self._rebuild_geometry()
        self.update()

    def set_counts(self, counts: dict[str, int]) -> None:
        self.counts = {str(code): int(count) for code, count in counts.items()}
        self._total = sum(self.counts.values())
        self.update()

    def _rebuild_geometry(self) -> None:
        self._unit_val = max(1.0, self.width() / self._layout_w)
        height = int(self._unit_val * self._layout_h) + 2
        if self.height() != height:
            self.setFixedHeight(height)
        unit = self._unit_val
        pad = self.PAD
        self._rects = {
            key.code: QRectF(
                key.x * unit + pad,
                key.y * unit + pad,
                key.w * unit - pad * 2,
                key.h * unit - pad * 2,
            )
            for key in self.keys
        }

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._rebuild_geometry()

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = self.pal
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        unit = self._unit_val
        top = max((self.counts.get(k.code, 0) for k in self.keys), default=0)
        show_counts = unit >= 48
        compact = unit < 56  # narrow keys: 1,606 -> 1.6k
        label_font = pixel_font(self.font(), 12, QFont.Weight.DemiBold)
        idle_font = pixel_font(self.font(), 12)
        count_font = pixel_font(self.font(), 11 if unit < 56 else 12)
        radius = max(4.0, min(7.0, unit * 0.13))
        hover_rect: QRectF | None = None

        for key in self.keys:
            rect = self._rects[key.code]
            count = self.counts.get(key.code, 0)
            level = heat_level(count, top, KEY_LIMITS)
            if self.mode == "finger":
                zone = finger_for_key(key.code)
                base_hex = FINGER_ZONE_COLORS.get(zone or "", pal.border_strong)
                strength = (0.28 + 0.12 * level) if count else (0.18 if pal.dark else 0.14)
                bg = mix(base_hex, pal.surface, strength)
                painter.setPen(QPen(mix(base_hex, pal.border, 0.45), 1))
                painter.setBrush(bg)
                painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
                text_color = QColor(_best_ink(bg))
            elif level == 0:
                painter.setPen(QPen(pal.c("border"), 1))
                painter.setBrush(pal.c("surface2"))
                painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
                text_color = pal.heat_text(0)
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pal.heat(level))
                painter.drawRoundedRect(rect, radius, radius)
                text_color = pal.heat_text(level)
            if key.code == self._hover_code:
                hover_rect = rect

            painter.setPen(text_color)
            painter.setFont(self._fitted(label_font if (level or self.mode == "finger") else idle_font, key.label, rect.width() - 10, min_px=10))
            inner = rect.adjusted(6, 4, -6, -4)
            if show_counts:
                painter.drawText(inner, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, key.label)
                if count:
                    color = QColor(text_color)
                    color.setAlpha(205)
                    painter.setPen(color)
                    text = format_key_count(count, compact)
                    painter.setFont(self._fitted(count_font, text, inner.width(), min_px=9))
                    painter.drawText(inner, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, text)
            else:
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, key.label)

        # Draw hover outline on top of all keys so neighbors never occlude it.
        if hover_rect is not None:
            painter.setPen(QPen(pal.c("text"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(hover_rect.adjusted(-1.0, -1.0, 1.0, 1.0), radius + 1, radius + 1)

    @staticmethod
    def _fitted(font: QFont, text: str, width: float, min_px: int = 10) -> QFont:
        """Shrink font size down to ``min_px`` so text fits narrow keys."""
        fitted = QFont(font)
        size = font.pixelSize()
        while size > min_px and QFontMetricsF(fitted).horizontalAdvance(text) > width:
            size -= 1
            fitted.setPixelSize(size)
        return fitted

    def _key_at(self, x: float, y: float) -> KeyBox | None:
        for key in self.keys:
            if self._rects[key.code].contains(x, y):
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
            total = self._total or 1
            side = "（右）" if key.code in RIGHT_SIDE else ""
            finger = finger_label(key.code)
            finger_prefix = f"{finger} · " if finger else ""
            QToolTip.showText(
                self.mapToGlobal(event.position().toPoint() + QPoint(14, 16)),
                f"{key.tip or key.label}{side}\n{finger_prefix}{format_count(count)} 次 · {count / total * 100:.1f}%",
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
