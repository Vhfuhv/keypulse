from __future__ import annotations

import ctypes
import sqlite3
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from app.input.key_state import default_key_state
from app.input.keyboard_listener import KeyEventAggregator, KeyboardListener
from app.reminder import BreakReminder
from app.settings import autostart
from app.settings.config import ConfigManager, app_data_dir
from app.single_instance import SingleInstance, instance_running, notify_running_instance
from app.stats.service import StatsService
from app.storage.database import Database
from app.storage.repository import StatsRepository
from app.ui.icons import app_icon, set_windows_app_user_model_id
from app.ui.main_window import MainWindow
from app.ui.theme import init_theme
from app.ui.tray import TrayController


WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016
WM_POWERBROADCAST = 0x0218
PBT_APMRESUMESUSPEND = 0x0007
PBT_APMRESUMEAUTOMATIC = 0x0012


class _WinMSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("message", ctypes.c_uint),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", ctypes.c_ulong),
        ("pt_x", ctypes.c_long),
        ("pt_y", ctypes.c_long),
    ]


class WindowsSystemEventFilter(QAbstractNativeEventFilter):
    """Catch Windows logoff/shutdown and sleep-resume notifications."""

    def __init__(self, on_shutdown, on_resume) -> None:
        super().__init__()
        self._on_shutdown = on_shutdown
        self._on_resume = on_resume

    def nativeEventFilter(self, event_type, message):  # noqa: N802
        if event_type not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            return False, 0
        try:
            msg = _WinMSG.from_address(int(message))
        except Exception:
            return False, 0
        if msg.message == WM_QUERYENDSESSION or (msg.message == WM_ENDSESSION and msg.wParam):
            self._on_shutdown()
        elif msg.message == WM_POWERBROADCAST and msg.wParam in (PBT_APMRESUMEAUTOMATIC, PBT_APMRESUMESUSPEND):
            QTimer.singleShot(500, self._on_resume)
        return False, 0


class KeyPulseController(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self._quitting = False
        self._db_error: str | None = None
        self._listener_error: str | None = None
        self._native_filter: WindowsSystemEventFilter | None = None

        self.config = ConfigManager()
        self.theme = init_theme(self.config)
        self.database = Database(self.config.database_path)
        self.repo = StatsRepository(self.database.conn, self.database.lock)
        self.stats = StatsService(self.repo)
        self.aggregator = KeyEventAggregator(default_key_state())
        self.aggregator.set_paused(bool(self.config.get("start_paused", False)))
        self.listener = KeyboardListener(self.aggregator)
        self.window = MainWindow(self.config, self.repo, self.stats, self.aggregator, database=self.database)
        self.tray = TrayController(self.window)
        self.reminder = BreakReminder(self.aggregator, self.config)

        self.window.pause_changed.connect(self.tray.set_paused)
        self.window.export_today_requested.connect(self.window.export_today)
        self.window.flush_requested.connect(self.flush)
        self.window.close_hidden_hint.connect(
            lambda: self.tray.notify("KeyPulse", "窗口已隐藏到系统托盘，统计仍会继续。", timeout_ms=5000)
        )
        self.window.quit_requested.connect(self.quit)
        self.window.reminder_settings_changed.connect(self.reminder.apply_settings)
        self.window.reminder_preview_requested.connect(lambda: self.remind_break(int(self.config.get("break_work_minutes", 50))))
        self.tray.toggle_pause_requested.connect(self.window.toggle_pause)
        self.tray.export_today_requested.connect(self.window.export_today)
        self.tray.menu_about_to_show.connect(self.update_tray)
        self.tray.quit_requested.connect(self.quit)
        self.reminder.due.connect(self.remind_break)

        self.app.commitDataRequest.connect(self._on_commit_data)
        self.app.aboutToQuit.connect(self.quit)

        self.flush_timer = QTimer(self)
        self.flush_timer.setInterval(10_000)
        self.flush_timer.timeout.connect(self.flush)

        self.cleanup_timer = QTimer(self)
        self.cleanup_timer.setInterval(60 * 60 * 1000)
        self.cleanup_timer.timeout.connect(self.cleanup)

        self.health_timer = QTimer(self)
        self.health_timer.setInterval(30_000)
        self.health_timer.timeout.connect(self._check_listener_health)

    def start(self, show_window: bool = True) -> None:
        QApplication.setQuitOnLastWindowClosed(False)
        if sys.platform == "win32" and self._native_filter is None:
            self._native_filter = WindowsSystemEventFilter(self.prepare_shutdown, self.on_system_resume)
            self.app.installNativeEventFilter(self._native_filter)
        self.cleanup()
        self._start_listener()
        self.flush_timer.start()
        self.cleanup_timer.start()
        self.health_timer.start()
        if show_window:
            self.window.show()
        self.tray.show()
        self.tray.set_paused(self.aggregator.paused)
        self.update_tray()
        if self.database.recovered_from is not None:
            msg = f"检测到原数据库已损坏，已备份至 {self.database.recovered_from.name} 并重建空库。"
            self.tray.notify("KeyPulse 数据库已恢复", msg, warning=True)
            if show_window:
                self.window.show_status_message(msg, 6000)
        try:
            autostart.sync(bool(self.config.get("autostart_tray_only", True)))
        except OSError:
            pass

    def _start_listener(self) -> None:
        try:
            self.listener.start()
            self._set_listener_error(None)
        except Exception as exc:
            self._set_listener_error(f"键盘监听启动失败：{exc}", notify=True)

    def _check_listener_health(self) -> None:
        if self._quitting or self.listener.is_alive():
            return
        try:
            self.listener.restart()
            if self.listener.is_alive():
                self._set_listener_error(None)
            else:
                self._set_listener_error("键盘监听已中断，请重启应用", notify=True)
        except Exception as exc:
            self._set_listener_error(f"键盘监听重连失败：{exc}", notify=True)

    def on_system_resume(self) -> None:
        """Reset stuck key state and re-hook keyboard after sleep/hibernate."""
        if self._quitting:
            return
        try:
            self.listener.restart()
            self._set_listener_error(None)
        except Exception as exc:
            self._set_listener_error(f"系统唤醒后重建监听失败：{exc}", notify=True)

    def _set_db_error(self, message: str | None, notify: bool = False) -> None:
        self._db_error = message
        self._sync_tray_error(notify=notify)

    def _set_listener_error(self, message: str | None, notify: bool = False) -> None:
        self._listener_error = message
        self._sync_tray_error(notify=notify)

    def _sync_tray_error(self, notify: bool = False) -> None:
        active = self._db_error or self._listener_error
        self.tray.set_error(active, notify=notify)

    def remind_break(self, minutes: int) -> None:
        self.tray.notify(
            "该休息一下了",
            f"你已经连续输入约 {minutes} 分钟。起来活动一下，看看远处，让手腕和眼睛放松几分钟吧。",
        )

    def flush(self) -> None:
        counts = self.aggregator.drain()
        if not (counts.keys or counts.combos or counts.symbols):
            return
        try:
            self.repo.add_buffered_counts(
                [
                    (minute, code, label, kind, count)
                    for (minute, code, label, kind), count in counts.keys.items()
                ],
                [
                    (minute, combo, count)
                    for (minute, combo), count in counts.combos.items()
                ],
                [
                    (minute, symbol, count)
                    for (minute, symbol), count in counts.symbols.items()
                ],
            )
        except sqlite3.Error as exc:
            self.aggregator.restore(counts)
            self._set_db_error(f"数据库写入失败：{exc}", notify=True)
            if self.window.isVisible():
                self.window.show_status_message(f"数据库写入失败：{exc}")
            return
        if self._db_error is not None:
            self._set_db_error(None)
        self.window.refresh()  # no-op while the window is hidden

    def cleanup(self) -> None:
        try:
            days = int(self.config.get("retention_days", 365))
            self.stats.cleanup_retention(days)
        except (sqlite3.Error, ValueError, TypeError) as exc:
            self._set_db_error(f"过期数据清理失败：{exc}", notify=False)

    def update_tray(self) -> None:
        try:
            total, top_key = self.stats.today_brief()
            self.tray.set_today_stats(total, top_key)
        except sqlite3.Error as exc:
            self._set_db_error(f"读取统计失败：{exc}", notify=False)

    def _on_commit_data(self, _manager) -> None:
        self.prepare_shutdown()

    def prepare_shutdown(self) -> None:
        """Idempotently stop input, flush data, and release resources for OS shutdown."""
        if self._quitting:
            return
        self._quitting = True
        self.window.force_quit = True
        self.flush_timer.stop()
        self.cleanup_timer.stop()
        self.health_timer.stop()
        self.reminder.timer.stop()
        self.listener.stop()
        self.flush()
        self.tray.hide()
        if self._native_filter is not None:
            self.app.removeNativeEventFilter(self._native_filter)
            self._native_filter = None
        self.database.close()

    def quit(self) -> None:
        self.prepare_shutdown()
        self.app.quit()


def main() -> int:
    set_windows_app_user_model_id()
    app = QApplication(sys.argv)
    app.setApplicationName("KeyPulse")
    app.setWindowIcon(app_icon())
    # Fusion renders style sheets consistently; the theme supplies all colours.
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei"])
    font.setPixelSize(13)
    app.setFont(font)

    tray_only = autostart.TRAY_FLAG in sys.argv[1:]
    instance = SingleInstance(app_data_dir() / "keypulse.lock")
    if instance_running() or not instance.acquire():
        # A sign-in launch should never pop up the window of a running copy.
        if not tray_only and not notify_running_instance():
            QMessageBox.information(None, "KeyPulse", "KeyPulse 已在运行，请在系统托盘中打开。")
        return 0

    controller = KeyPulseController(app)
    instance.activation_requested.connect(controller.tray.show_window)
    controller.start(show_window=not tray_only)
    try:
        return app.exec()
    finally:
        controller.prepare_shutdown()
        instance.release()


if __name__ == "__main__":
    raise SystemExit(main())
