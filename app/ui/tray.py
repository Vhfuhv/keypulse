from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app.ui.icons import app_icon, paused_icon


class TrayController(QObject):
    toggle_pause_requested = Signal()
    export_today_requested = Signal()
    quit_requested = Signal()

    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self.tray = QSystemTrayIcon()
        self.tray.setIcon(app_icon())
        self.tray.setToolTip("KeyPulse")

        self.menu = QMenu()
        self.open_action = QAction("打开主窗口")
        self.pause_action = QAction("暂停记录")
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
        self.pause_action.setText("继续记录" if paused else "暂停记录")
        self.tray.setIcon(paused_icon() if paused else app_icon())
        self.tray.setToolTip("KeyPulse · 已暂停记录" if paused else "KeyPulse · 正在记录")

    def set_today_stats(self, total: int, top_key: tuple[str, int]) -> None:
        self.total_action.setText(f"今日按键数：{total:,}")
        self.top_action.setText(f"今日最常用：{top_key[0]} ({top_key[1]:,})")

    def notify(self, title: str, message: str, timeout_ms: int = 10_000) -> None:
        """Windows toast notification from the tray icon."""
        self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, timeout_ms)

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
