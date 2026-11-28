"""Small reusable widgets that follow the current theme."""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.ui.icons import line_pixmap
from app.ui.theme import Palette, palette, theme


ARROW_LABELS = {"Up": "↑", "Down": "↓", "Left": "←", "Right": "→"}


def format_count(value: int | float) -> str:
    return f"{int(round(value)):,}"


def compact_count(value: float) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}m".replace(".0m", "m")
    if value >= 10_000:
        return f"{value / 1_000:.1f}k".replace(".0k", "k")
    return format_count(value)


def split_combo(name: str) -> list[str]:
    """Split ``Ctrl+Shift+F`` into keys; a literal ``+`` key survives (``Ctrl++``)."""
    if not name or name == "-":
        return []
    return [ARROW_LABELS.get(part, part) for part in re.split(r"\+(?=.)", name)]


def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def pixel_font(base: QFont, size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont(base)
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


def keycap_font(base: QFont) -> QFont:
    font = pixel_font(base, 12, QFont.Weight.DemiBold)
    font.setFamilies(["Cascadia Mono", "Consolas", *base.families()])
    return font


KEYCAP_H = 24.0
KEYCAP_PAD = 7.0
KEYCAP_GAP = 14.0  # room for the "+" between keys


def keycaps_width(parts: list[str], font: QFont) -> float:
    metrics = QFontMetricsF(font)
    widths = [max(KEYCAP_H, metrics.horizontalAdvance(part) + KEYCAP_PAD * 2) for part in parts]
    return sum(widths) + KEYCAP_GAP * max(0, len(parts) - 1)


def draw_keycaps(painter: QPainter, x: float, center_y: float, parts: list[str], pal: Palette, font: QFont) -> float:
    """Paint tactile 3D mechanical keycaps like ``[Ctrl] + [C]``."""
    metrics = QFontMetricsF(font)
    top = center_y - KEYCAP_H / 2
    for index, part in enumerate(parts):
        if index:
            painter.setPen(pal.c("muted"))
            painter.setFont(pixel_font(font, 12))
            painter.drawText(QRectF(x, top, KEYCAP_GAP, KEYCAP_H), Qt.AlignmentFlag.AlignCenter, "+")
            x += KEYCAP_GAP
        width = max(KEYCAP_H, metrics.horizontalAdvance(part) + KEYCAP_PAD * 2)
        outer = QRectF(x + 0.5, top + 0.5, width - 1, KEYCAP_H - 1)
        # Mechanical keycap 3D bottom lip + crisp top face
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pal.c("border_strong"))
        painter.drawRoundedRect(outer.adjusted(0, 1, 0, 1), 6, 6)
        painter.setPen(QPen(pal.c("border_strong"), 1))
        painter.setBrush(pal.c("surface"))
        face = outer.adjusted(0, 0, 0, -1.5)
        painter.drawRoundedRect(face, 5.5, 5.5)
        painter.setPen(pal.c("text"))
        painter.setFont(font)
        painter.drawText(face, Qt.AlignmentFlag.AlignCenter, part)
        x += width
    return x


class ThemedWidget(QWidget):
    """Custom-painted widget that repaints when the theme changes."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        theme().changed.connect(self._on_theme_changed)

    @property
    def pal(self) -> Palette:
        return palette()

    def _on_theme_changed(self, _palette) -> None:
        self.update()


class Card(QFrame):
    """Rounded surface with an optional title row."""

    def __init__(self, title: str = "", subtitle: str = "", right: QWidget | None = None) -> None:
        super().__init__()
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(20, 18, 20, 18)
        self.body.setSpacing(14)
        self.title_label: QLabel | None = None
        self.subtitle_label: QLabel | None = None
        self.header: QHBoxLayout | None = None
        if title:
            header = QHBoxLayout()
            self.header = header
            header.setSpacing(12)
            text = QVBoxLayout()
            text.setSpacing(3)
            self.title_label = QLabel(title)
            self.title_label.setObjectName("CardTitle")
            text.addWidget(self.title_label)
            self.subtitle_label = QLabel(subtitle)
            self.subtitle_label.setObjectName("CardSubtitle")
            self.subtitle_label.setWordWrap(True)
            self.subtitle_label.setVisible(bool(subtitle))
            text.addWidget(self.subtitle_label)
            header.addLayout(text, 1)
            if right is not None:
                header.addWidget(right, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
            self.body.addLayout(header)

    def set_title(self, title: str) -> None:
        if self.title_label:
            self.title_label.setText(title)

    def set_subtitle(self, subtitle: str) -> None:
        if self.subtitle_label:
            self.subtitle_label.setText(subtitle)
            self.subtitle_label.setVisible(bool(subtitle))


class Segmented(QFrame):
    """Pill-shaped single-choice control."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], value: str | None = None, small: bool = False) -> None:
        super().__init__()
        self.setObjectName("Segmented")
        if small:
            self.setProperty("size", "sm")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        self._current: str | None = None
        for key, label in options:
            button = QPushButton(label)
            button.setObjectName("SegButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, k=key: self._select(k))
            self.group.addButton(button)
            self.buttons[key] = button
            layout.addWidget(button)
        self.set_value(value or options[0][0])
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def _select(self, key: str) -> None:
        if key == self._current:
            return
        self._current = key
        self.changed.emit(key)

    def set_value(self, key: str) -> None:
        if key in self.buttons:
            self._current = key
            self.buttons[key].setChecked(True)

    def value(self) -> str:
        for key, button in self.buttons.items():
            if button.isChecked():
                return key
        return next(iter(self.buttons))


class ToggleSwitch(QAbstractButton):
    def __init__(self, checked: bool = False) -> None:
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 24)
        theme().changed.connect(self._on_theme_changed)

    def _on_theme_changed(self, _palette=None) -> None:
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(40, 24)

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(1, 2, 38, 20)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pal.c("accent") if self.isChecked() else pal.c("border_strong"))
        painter.drawRoundedRect(track, 10, 10)
        knob_x = track.right() - 18 if self.isChecked() else track.left() + 2
        painter.setBrush(pal.c("on_accent") if self.isChecked() else pal.c("surface"))
        painter.drawEllipse(QRectF(knob_x, track.top() + 2, 16, 16))


class ComboBox(QComboBox):
    """QComboBox with a theme-coloured chevron (style sheets cannot recolour the arrow)."""

    def __init__(self) -> None:
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(palette().c("muted"), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        cx, cy = self.width() - 16, self.height() / 2
        path = QPainterPath(QPointF(cx - 4, cy - 2))
        path.lineTo(cx, cy + 2)
        path.lineTo(cx + 4, cy - 2)
        painter.drawPath(path)


class IconLabel(QLabel):
    """A line icon that re-colours itself with the theme."""

    def __init__(self, name: str, size: int = 14, color_role: str = "text2", box: int = 0) -> None:
        super().__init__()
        self._name, self._size, self._role = name, size, color_role
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if box:
            self.setFixedSize(box, box)
        theme().changed.connect(self._on_theme_changed)
        self._render()

    def _on_theme_changed(self, _palette=None) -> None:
        self._render()

    def set_icon(self, name: str, color_role: str | None = None) -> None:
        self._name = name
        if color_role:
            self._role = color_role
        self._render()

    def _render(self) -> None:
        self.setPixmap(line_pixmap(self._name, palette().c(self._role), self._size))


def icon_chip(name: str) -> IconLabel:
    chip = IconLabel(name, 14, "text2", box=28)
    chip.setObjectName("IconChip")
    return chip


class Divider(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Divider")
        self.setFrameShape(QFrame.Shape.NoFrame)


class KeyCaps(ThemedWidget):
    """Shows a key or shortcut as keycaps, e.g. [Shift] + [Enter]."""

    def __init__(self, text: str = "") -> None:
        super().__init__()
        self._parts: list[str] = []
        self.setFixedHeight(int(KEYCAP_H) + 2)
        self.set_text(text)

    def set_text(self, text: str) -> None:
        self._parts = split_combo(text)
        width = keycaps_width(self._parts, keycap_font(self.font())) if self._parts else 14
        self.setFixedWidth(int(width) + 2)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._parts:
            painter.setPen(self.pal.c("muted"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter, "—")
            return
        draw_keycaps(painter, 0, self.height() / 2, self._parts, self.pal, keycap_font(self.font()))


class ThinBar(ThemedWidget):
    def __init__(self) -> None:
        super().__init__()
        self._value = 0.0
        self.setFixedHeight(6)

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(1.0, value))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        rect = QRectF(self.rect())
        painter.setBrush(self.pal.c("surface3"))
        painter.drawRoundedRect(rect, 3, 3)
        if self._value > 0:
            painter.setBrush(self.pal.c("accent"))
            painter.drawRoundedRect(QRectF(0, 0, max(6.0, rect.width() * self._value), rect.height()), 3, 3)


class StatusDot(ThemedWidget):
    def __init__(self) -> None:
        super().__init__()
        self.paused = False
        self.setFixedSize(16, 16)

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.pal.c("warn" if self.paused else "good")
        halo = QColor(color)
        halo.setAlpha(60)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QRectF(1, 1, 14, 14))
        painter.setBrush(color)
        painter.drawEllipse(QRectF(4, 4, 8, 8))


class Toast(QLabel):
    """Short-lived message shown at the bottom centre of its parent."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        parent.installEventFilter(self)

    def show_message(self, text: str, timeout_ms: int = 2200) -> None:
        self.setText(text)
        self.adjustSize()
        self._place()
        self.show()
        self.raise_()
        self._timer.start(timeout_ms)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.parent() and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False

    def _place(self) -> None:
        parent = self.parentWidget()
        self.move((parent.width() - self.width()) // 2, parent.height() - self.height() - 28)


def hbox(*widgets, spacing: int = 8, margins: tuple[int, int, int, int] = (0, 0, 0, 0)) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    for widget in widgets:
        if widget is None:
            layout.addStretch(1)
        elif isinstance(widget, int):
            layout.addSpacing(widget)
        else:
            layout.addWidget(widget)
    return layout


def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget
