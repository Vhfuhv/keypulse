from __future__ import annotations

import sqlite3
import sys

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from app.input.key_state import default_key_state
from app.input.keyboard_listener import KeyEventAggregator, KeyboardListener
from app.settings.config import ConfigManager, app_data_dir
from app.single_instance import SingleInstance, notify_running_instance
from app.stats.service import StatsService
from app.storage.database import Database
from app.storage.repository import StatsRepository
from app.ui.icons import app_icon, set_windows_app_user_model_id
from app.ui.main_window import MainWindow
from app.ui.theme import init_theme
from app.ui.tray import TrayController


class KeyPulseController(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self._quitting = False
        self.config = ConfigManager()
        self.theme = init_theme(self.config)
        self.database = Database(self.config.database_path)
        self.repo = StatsRepository(self.database.conn)
        self.stats = StatsService(self.repo)
        self.aggregator = KeyEventAggregator(default_key_state())
        self.aggregator.set_paused(bool(self.config.get("start_paused", False)))
        self.listener = KeyboardListener(self.aggregator)
        self.window = MainWindow(self.config, self.repo, self.stats, self.aggregator)
        self.tray = TrayController(self.window)

        self.window.pause_changed.connect(self.tray.set_paused)
        self.window.export_today_requested.connect(self.window.export_today)
        self.window.quit_requested.connect(self.quit)
        self.tray.toggle_pause_requested.connect(self.window.toggle_pause)
        self.tray.export_today_requested.connect(self.window.export_today)
        self.tray.quit_requested.connect(self.quit)

        self.flush_timer = QTimer(self)
        self.flush_timer.setInterval(10_000)
        self.flush_timer.timeout.connect(self.flush)

        self.cleanup_timer = QTimer(self)
        self.cleanup_timer.setInterval(60 * 60 * 1000)
        self.cleanup_timer.timeout.connect(self.cleanup)

    def start(self) -> None:
        QApplication.setQuitOnLastWindowClosed(False)
        self.cleanup()
        self.listener.start()
        self.flush_timer.start()
        self.cleanup_timer.start()
        self.window.show()
        self.tray.show()
        self.tray.set_paused(self.aggregator.paused)
        self.update_tray()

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
            self.window.show_status_message(f"数据库写入失败：{exc}")
            return
        self.window.refresh()  # no-op while the window is hidden
        self.update_tray()

    def cleanup(self) -> None:
        days = int(self.config.get("retention_days", 365))
        self.stats.cleanup_retention(days)

    def update_tray(self) -> None:
        total, top_key = self.stats.today_brief()
        self.tray.set_today_stats(total, top_key)

    def quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self.window.force_quit = True
        self.listener.stop()
        self.flush()
        self.tray.hide()
        self.database.close()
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

    instance = SingleInstance(app_data_dir() / "keypulse.lock")
    if not instance.acquire():
        if not notify_running_instance():
            QMessageBox.information(None, "KeyPulse", "KeyPulse 已在运行，请在系统托盘中打开。")
        return 0

    controller = KeyPulseController(app)
    instance.activation_requested.connect(controller.tray.show_window)
    controller.start()
    try:
        return app.exec()
    finally:
        instance.release()


if __name__ == "__main__":
    raise SystemExit(main())
