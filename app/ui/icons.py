from __future__ import annotations

import ctypes
from pathlib import Path
import sys

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


ICON_PATH = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "icon.png"

# Line icons (24x24 viewBox, stroke-based) used across the dashboard.
LINE_ICONS = {
    "pulse": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "overview": '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/>'
    '<rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    "analysis": '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
    "keyboard": '<rect x="2" y="5" width="20" height="14" rx="2"/>'
    '<path d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M8 13h.01M12 13h.01M16 13h.01M7 16h10"/>',
    "settings": '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
    "refresh": '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/>'
    '<path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
    "pause": '<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>',
    "play": '<path d="M6 4l14 8-14 8z"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M7 10l5 5 5-5"/><path d="M12 15V3"/>',
    "folder": '<path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.7-.9l-.8-1.2A2 2 0 0 0 7.9 3H4'
    'a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2z"/>',
    "power": '<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "layers": '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>',
    "delete": '<path d="M20 5H9l-7 7 7 7h11a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2Z"/><path d="m17 9-5 6M12 9l5 6"/>',
    "hash": '<path d="M4 9h16M4 15h16M10 3 8 21M16 3l-2 18"/>',
    "zap": '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
    "command": '<path d="M15 6v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3V6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3"/>',
    "type": '<path d="M4 7V4h16v3M9 20h6M12 4v16"/>',
    "trend-down": '<path d="m22 17-8.5-8.5-5 5L2 7"/><path d="M16 17h6v-6"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "chevron": '<path d="m9 18 6-6-6-6"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
}


def app_icon() -> QIcon:
    """Load the shared application icon used by the window and tray."""
    return QIcon(str(ICON_PATH)) if ICON_PATH.exists() else QIcon()


def paused_icon() -> QIcon:
    """The app icon with an amber pause badge in the bottom-right corner."""
    base = app_icon()
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not base.isNull():
            painter.drawPixmap(0, 0, base.pixmap(size, size))
        badge = size * 0.62
        rect = QRectF(size - badge, size - badge, badge, badge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(rect)
        painter.setBrush(QColor("#F59E0B"))
        painter.drawEllipse(rect.adjusted(badge * 0.09, badge * 0.09, -badge * 0.09, -badge * 0.09))
        painter.setBrush(QColor("#FFFFFF"))
        bar_w, bar_h = badge * 0.14, badge * 0.42
        cx, cy = rect.center().x(), rect.center().y()
        painter.drawRect(QRectF(cx - bar_w * 1.6, cy - bar_h / 2, bar_w, bar_h))
        painter.drawRect(QRectF(cx + bar_w * 0.6, cy - bar_h / 2, bar_w, bar_h))
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def error_icon() -> QIcon:
    """The app icon with a red alert badge in the bottom-right corner."""
    base = app_icon()
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not base.isNull():
            painter.drawPixmap(0, 0, base.pixmap(size, size))
        badge = size * 0.62
        rect = QRectF(size - badge, size - badge, badge, badge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(rect)
        painter.setBrush(QColor("#DC2626"))
        painter.drawEllipse(rect.adjusted(badge * 0.09, badge * 0.09, -badge * 0.09, -badge * 0.09))
        painter.setBrush(QColor("#FFFFFF"))
        cx, cy = rect.center().x(), rect.center().y()
        bar_w = max(1.4, badge * 0.14)
        bar_h = badge * 0.32
        painter.drawRoundedRect(QRectF(cx - bar_w / 2, cy - bar_h * 0.9, bar_w, bar_h), bar_w / 2, bar_w / 2)
        dot = max(1.5, badge * 0.14)
        painter.drawEllipse(QRectF(cx - dot / 2, cy + bar_h * 0.35, dot, dot))
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def line_pixmap(name: str, color: str | QColor, size: int = 18, stroke: float = 1.8) -> QPixmap:
    """Render a line icon. Drawn at 3x so it stays sharp on high-DPI screens."""
    scale = 3
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{QColor(color).name()}" stroke-width="{stroke}" stroke-linecap="round" '
        f'stroke-linejoin="round">{LINE_ICONS[name]}</svg>'
    )
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter, QRectF(0, 0, size * scale, size * scale))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def line_icon(name: str, color: str | QColor, size: int = 18, checked_color: str | QColor | None = None) -> QIcon:
    icon = QIcon()
    icon.addPixmap(line_pixmap(name, color, size), QIcon.Mode.Normal, QIcon.State.Off)
    if checked_color is not None:
        icon.addPixmap(line_pixmap(name, checked_color, size), QIcon.Mode.Normal, QIcon.State.On)
    return icon


def set_windows_app_user_model_id() -> None:
    """Give Windows taskbar buttons an identity independent of python.exe."""
    if sys.platform != "win32":
        return
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        set_app_id = shell32.SetCurrentProcessExplicitAppUserModelID
        set_app_id.argtypes = [ctypes.c_wchar_p]
        set_app_id.restype = ctypes.c_long
        set_app_id("KeyPulse.Desktop")
    except (AttributeError, OSError):
        pass
