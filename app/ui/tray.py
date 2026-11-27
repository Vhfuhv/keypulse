from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app.ui.icons import app_icon, error_icon, paused_icon


class TrayController(QObject):
    toggle_pause_requested = Signal()
    export_today_requested = Signal()
    quit_requested = Signal()
    menu_about_to_show = Signal()

    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self._paused = False
        self._error: str | None = None
        self.tray = QSystemTrayIcon()
        self.tray.setIcon(app_icon())
        self.tray.setToolTip("KeyPulse")

        self.menu = QMenu()
        self.error_action = QAction("")
        self.error_action.setEnabled(False)
        self.error_action.setVisible(False)
        self.menu.addAction(self.error_action)
        self._error_sep = self.menu.addSeparator()
        self._error_sep.setVisible(False)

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
        self.menu.aboutToShow.connect(self.menu_about_to_show)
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
        self._paused = paused
        self.pause_action.setText("继续记录" if paused else "暂停记录")
        self._refresh_status()

    def set_error(self, message: str | None, notify: bool = False) -> None:
        prev = self._error
        self._error = message
        has_error = bool(message)
        self.error_action.setText(f"⚠ {message}" if has_error else "")
        self.error_action.setVisible(has_error)
        self._error_sep.setVisible(has_error)
        self._refresh_status()
        if notify and has_error and message != prev:
            self.notify("KeyPulse 运行异常", message, warning=True)

    def _refresh_status(self) -> None:
        if self._error:
            self.tray.setIcon(error_icon())
            self.tray.setToolTip(f"KeyPulse · 异常：{self._error}")
        elif self._paused:
            self.tray.setIcon(paused_icon())
            self.tray.setToolTip("KeyPulse · 已暂停记录")
        else:
            self.tray.setIcon(app_icon())
            self.tray.setToolTip("KeyPulse · 正在记录")

    def set_today_stats(self, total: int, top_key: tuple[str, int]) -> None:
        self.total_action.setText(f"今日按键数：{total:,}")
        self.top_action.setText(f"今日最常用：{top_key[0]} ({top_key[1]:,})")

    def notify(self, title: str, message: str, timeout_ms: int = 10_000, warning: bool = False) -> None:
        """Windows toast notification from the tray icon."""
        icon = QSystemTrayIcon.MessageIcon.Warning if warning else QSystemTrayIcon.MessageIcon.Information
        self.tray.showMessage(title, message, icon, timeout_ms)

    def show_window(self) -> None:
        state = self.window.windowState() & ~Qt.WindowState.WindowMinimized
        self.window.setWindowState(state | Qt.WindowState.WindowActive)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def show_settings(self) -> None:
        self.show_window()
        self.window.show_settings_tab()

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_window()
