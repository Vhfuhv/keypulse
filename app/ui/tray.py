from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


class TrayController(QObject):
    toggle_pause_requested = Signal()
    export_today_requested = Signal()
    quit_requested = Signal()

    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self.tray = QSystemTrayIcon()
        self.tray.setIcon(make_icon(False))
        self.tray.setToolTip("KeyPulse")

        self.menu = QMenu()
        self.open_action = QAction("打开主窗口")
        self.pause_action = QAction("暂停统计")
        self.total_action = QAction("今日按键数：0")
        self.top_action = QAction("今日最常用：-")
        self.export_action = QAction("导出今日数据")
        self.settings_action = QAction("设置")
        self.quit_action = QAction("退出")

        self.total_action.setEnabled(False)
        self.top_action.setEnabled(False)

        self.menu.addAction(self.open_action)
        self.menu.addAction(self.pause_action)
        self.menu.addSeparator()
        self.menu.addAction(self.total_action)
        self.menu.addAction(self.top_action)
        self.menu.addSeparator()
        self.menu.addAction(self.export_action)
        self.menu.addAction(self.settings_action)
        self.menu.addSeparator()
        self.menu.addAction(self.quit_action)

        self.tray.setContextMenu(self.menu)
        self.open_action.triggered.connect(self.show_window)
        self.settings_action.triggered.connect(self.show_settings)
        self.pause_action.triggered.connect(self.toggle_pause_requested)
        self.export_action.triggered.connect(self.export_today_requested)
        self.quit_action.triggered.connect(self.quit_requested)
        self.tray.activated.connect(self._activated)

    def show(self) -> None:
        self.tray.show()

    def hide(self) -> None:
        self.tray.hide()

    def set_paused(self, paused: bool) -> None:
        self.pause_action.setText("恢复统计" if paused else "暂停统计")
        self.tray.setIcon(make_icon(paused))

    def set_today_stats(self, total: int, top_key: tuple[str, int]) -> None:
        self.total_action.setText(f"今日按键数：{total}")
        self.top_action.setText(f"今日最常用：{top_key[0]} ({top_key[1]})")

    def show_window(self) -> None:
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def show_settings(self) -> None:
        self.show_window()
        self.window.show_settings_tab()

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_window()


def make_icon(paused: bool) -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(QColor("transparent"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#7a7f87" if paused else "#2563eb"))
    painter.setPen(QColor("#ffffff"))
    painter.drawRoundedRect(6, 6, 52, 52, 12, 12)
    painter.setPen(QColor("#ffffff"))
    painter.drawText(pixmap.rect(), 0x84, "K")
    painter.end()
    return QIcon(pixmap)
