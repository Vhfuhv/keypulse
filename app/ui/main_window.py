from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

from PySide6.QtCore import QEvent, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.input.keyboard_listener import KeyEventAggregator
from app.settings.config import ConfigManager
from app.stats.service import StatsService
from app.storage.database import Database
from app.storage.repository import StatsRepository, export_from_db_path
from app.ui.icons import app_icon, line_icon, line_pixmap
from app.ui.pages.analysis import AnalysisPage
from app.ui.pages.base import SCOPE_LABELS, WEEKDAYS, Page, scroll_wrap
from app.ui.pages.keys import KeysPage
from app.ui.pages.overview import OverviewPage
from app.ui.pages.settings import SettingsPage
from app.ui.theme import palette, theme
from app.ui.widgets.common import Segmented, StatusDot, Toast, format_count, repolish


NAV_ITEMS = [
    ("overview", "总览", "overview"),
    ("analysis", "分析", "analysis"),
    ("keys", "按键", "keyboard"),
    ("settings", "设置", "settings"),
]
SCOPED_PAGES = {"overview", "keys"}


class _ExportSignals(QObject):
    finished = Signal(str, str)  # target_name, error_message


class _ExportTask(QRunnable):
    def __init__(self, db_path: Path, kind: str, target: Path, start: str | None, end: str | None) -> None:
        super().__init__()
        self.db_path = db_path
        self.kind = kind
        self.target = target
        self.start = start
        self.end = end
        self.signals = _ExportSignals()

    def run(self) -> None:
        try:
            export_from_db_path(self.db_path, self.kind, self.target, self.start, self.end)
        except (OSError, sqlite3.Error) as exc:
            self.signals.finished.emit(self.target.name, str(exc))
            return
        self.signals.finished.emit(self.target.name, "")


class MainWindow(QMainWindow):
    pause_changed = Signal(bool)
    export_today_requested = Signal()
    flush_requested = Signal()
    close_hidden_hint = Signal()
    quit_requested = Signal()
    reminder_settings_changed = Signal()
    reminder_preview_requested = Signal()

    def __init__(
        self,
        config: ConfigManager,
        repo: StatsRepository,
        stats: StatsService,
        aggregator: KeyEventAggregator,
        database: Database | None = None,
    ) -> None:
        super().__init__()
        self.config = config
        self.repo = repo
        self.stats = stats
        self.aggregator = aggregator
        self.database = database
        self.force_quit = False
        self._scope = "today"
        self._active_export: _ExportTask | None = None
        self._rendered_token: dict[str, tuple[int, str, str]] = {}
        self._sidebar_token: tuple[int, str] | None = None
        self.setWindowTitle("KeyPulse")
        self.setWindowIcon(app_icon())
        self.resize(1280, 860)
        self.setMinimumSize(1000, 680)

        root = QWidget()
        root.setObjectName("WindowRoot")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())

        main = QWidget()
        main.setObjectName("WindowRoot")
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        main_layout.addWidget(self._build_pagebar())

        self.overview_page = OverviewPage(stats, config)
        self.analysis_page = AnalysisPage(stats)
        self.keys_page = KeysPage(stats, config)
        self.settings_page = SettingsPage(config)
        self.pages: dict[str, Page] = {
            "overview": self.overview_page,
            "analysis": self.analysis_page,
            "keys": self.keys_page,
            "settings": self.settings_page,
        }
        self.stack = QStackedWidget()
        self.stack.setObjectName("Pages")
        self._page_index: dict[str, int] = {}
        for key, page in self.pages.items():
            page.navigate.connect(self.navigate)
            self._page_index[key] = self.stack.addWidget(scroll_wrap(page))
        main_layout.addWidget(self.stack, 1)
        layout.addWidget(main, 1)
        self.setCentralWidget(root)
        self.toast = Toast(main)

        self.settings_page.export_requested.connect(self.export_current)
        self.settings_page.backup_requested.connect(self.backup_database)
        self.settings_page.import_requested.connect(self.import_json_data)
        self.settings_page.clear_today_requested.connect(self.clear_today)
        self.settings_page.clear_all_requested.connect(self.clear_all)
        self.settings_page.quit_requested.connect(self.quit_requested)
        self.settings_page.retention_changed.connect(self._save_retention)
        self.settings_page.reminder_settings_changed.connect(self.reminder_settings_changed)
        self.settings_page.reminder_preview_requested.connect(self.reminder_preview_requested)

        theme().changed.connect(self._on_theme_changed)
        self._on_theme_changed()
        self.show_page("overview")
        self.update_pause_ui()

    # ------------------------------------------------------------------ layout

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(216)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 18, 12, 14)
        layout.setSpacing(2)

        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 8, 22)
        brand.setSpacing(10)
        self.brand_mark = QLabel()
        self.brand_mark.setObjectName("BrandMark")
        self.brand_mark.setFixedSize(34, 34)
        self.brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.addWidget(self.brand_mark)
        names = QVBoxLayout()
        names.setSpacing(0)
        name = QLabel("KeyPulse")
        name.setObjectName("BrandName")
        tagline = QLabel("本地输入统计")
        tagline.setObjectName("BrandTagline")
        names.addWidget(name)
        names.addWidget(tagline)
        brand.addLayout(names, 1)
        layout.addLayout(brand)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}
        for key, text, _icon in NAV_ITEMS:
            button = QPushButton(f"  {text}")
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, k=key: self.show_page(k))
            self.nav_group.addButton(button)
            self.nav_buttons[key] = button
            layout.addWidget(button)
        layout.addStretch(1)

        card = QFrame()
        card.setObjectName("StatusCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        card_layout.setSpacing(0)
        status = QHBoxLayout()
        status.setSpacing(6)
        self.status_dot = StatusDot()
        self.status_label = QLabel()
        self.status_label.setObjectName("StatusText")
        status.addWidget(self.status_dot)
        status.addWidget(self.status_label, 1)
        card_layout.addLayout(status)
        card_layout.addSpacing(8)
        self.status_count = QLabel("0")
        self.status_count.setObjectName("StatusCount")
        card_layout.addWidget(self.status_count)
        self.status_sub = QLabel()
        self.status_sub.setObjectName("Muted")
        self.status_sub.setWordWrap(True)
        card_layout.addWidget(self.status_sub)
        card_layout.addSpacing(12)
        self.pause_button = QPushButton()
        self.pause_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause_button.clicked.connect(self.toggle_pause)
        card_layout.addWidget(self.pause_button)
        layout.addWidget(card)
        return sidebar

    def _build_pagebar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("WindowRoot")
        bar.setFixedHeight(76)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(28, 4, 28, 0)
        layout.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addStretch(1)
        self.page_title = QLabel()
        self.page_title.setObjectName("PageTitle")
        self.page_subtitle = QLabel()
        self.page_subtitle.setObjectName("PageSubtitle")
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_subtitle)
        titles.addStretch(1)
        layout.addLayout(titles, 1)
        self.scope_switch = Segmented(list(SCOPE_LABELS.items()), self._scope)
        self.scope_switch.changed.connect(self._on_scope_changed)
        layout.addWidget(self.scope_switch)
        self.refresh_button = QPushButton()
        self.refresh_button.setObjectName("IconButton")
        self.refresh_button.setToolTip("立即刷新")
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_button.clicked.connect(self._manual_refresh)
        layout.addWidget(self.refresh_button)
        return bar

    # --------------------------------------------------------------- behaviour

    def current_page_key(self) -> str:
        index = self.stack.currentIndex()
        return next((key for key, i in self._page_index.items() if i == index), "overview")

    def show_page(self, key: str) -> None:
        already = self.current_page_key() == key and self.nav_buttons[key].isChecked()
        self.nav_buttons[key].setChecked(True)
        self.stack.setCurrentIndex(self._page_index[key])
        if not already:
            self.stack.currentWidget().verticalScrollBar().setValue(0)
        scoped = key in SCOPED_PAGES
        self.scope_switch.setVisible(scoped)
        self.refresh_button.setVisible(scoped or key == "analysis")
        self._update_titles()
        self.refresh()

    def navigate(self, target: str) -> None:
        """Targets look like ``keys`` or ``keys:least``."""
        page, _, option = target.partition(":")
        if page == "keys":
            self.keys_page.order = "least" if option == "least" else "most"
            self.keys_page.order_switch.set_value(self.keys_page.order)
        if page in self.pages:
            self.show_page(page)

    def show_settings_tab(self) -> None:
        self.show_page("settings")

    def scope(self) -> str:
        return self._scope

    def _on_scope_changed(self, scope: str) -> None:
        self._scope = scope
        self._update_titles()
        self.refresh()

    def _update_titles(self) -> None:
        key = self.current_page_key()
        now = datetime.now()
        label = SCOPE_LABELS[self._scope]
        subtitles = {
            "overview": f"{now.month}月{now.day}日 {WEEKDAYS[now.weekday()]} · 每 10 秒自动更新",
            "analysis": "长期输入趋势与排行",
            "keys": f"{label}的按键分布、快捷键与符号",
            "settings": "记录偏好、数据与隐私",
        }
        self.page_title.setText(dict((k, t) for k, t, _ in NAV_ITEMS)[key])
        self.page_subtitle.setText(subtitles[key])

    def _manual_refresh(self) -> None:
        self.flush_requested.emit()
        self.refresh(force=True)
        self.show_status_message("数据已刷新")

    def show_status_message(self, message: str, timeout_ms: int = 2400) -> None:
        self.toast.show_message(message, timeout_ms)

    def toggle_pause(self) -> None:
        self.aggregator.set_paused(not self.aggregator.paused)
        self.update_pause_ui()
        self.pause_changed.emit(self.aggregator.paused)
        self.show_status_message("已暂停记录" if self.aggregator.paused else "已继续记录")

    def update_pause_ui(self) -> None:
        paused = self.aggregator.paused
        self.status_dot.set_paused(paused)
        self.status_label.setText("已暂停记录" if paused else "正在记录")
        self.status_label.setProperty("paused", paused)
        repolish(self.status_label)
        self.pause_button.setText(" 继续记录" if paused else " 暂停记录")
        self.pause_button.setObjectName("PrimaryButton" if paused else "")
        repolish(self.pause_button)
        self._update_status_sub()
        self._update_pause_icon()

    def _update_status_sub(self) -> None:
        if self.aggregator.paused:
            self.status_sub.setText("暂停期间的按键不会被统计")
        else:
            self.status_sub.setText(f"今日按键 · 更新于 {datetime.now():%H:%M}")

    def _update_pause_icon(self) -> None:
        p = palette()
        paused = self.aggregator.paused
        self.pause_button.setIcon(line_icon("play" if paused else "pause", p.on_accent if paused else p.text, 14))

    def _on_theme_changed(self, _palette=None) -> None:
        p = palette()
        self.brand_mark.setPixmap(line_pixmap("pulse", p.on_accent, 19))
        for key, _text, icon in NAV_ITEMS:
            self.nav_buttons[key].setIcon(line_icon(icon, p.text2, 18, checked_color=p.accent_text))
        self.refresh_button.setIcon(line_icon("refresh", p.text2, 16))
        self._update_pause_icon()
        self._rendered_token.clear()
        self.refresh(force=True)  # rich-text labels embed colours

    def refresh(self, force: bool = False) -> None:
        """Refresh only what the user can currently see, skipping redundant SQL."""
        if not self.isVisible() or self.isMinimized():
            return  # showEvent / changeEvent refresh again when it becomes visible
        rev = self.repo.revision
        today_key = datetime.now().strftime("%Y-%m-%d")
        sidebar_token = (rev, today_key)
        if force or self._sidebar_token != sidebar_token:
            if self._sidebar_token and self._sidebar_token[1] != today_key:
                self._update_titles()
            self.status_count.setText(format_count(self.stats.today_brief()[0]))
            self._sidebar_token = sidebar_token
        self._update_status_sub()

        key = self.current_page_key()
        layout_name = str(self.config.get("keyboard_layout", "87"))
        page_token = (rev, self._scope, f"{today_key}:{layout_name}")
        if force or key == "settings" or self._rendered_token.get(key) != page_token:
            self.pages[key].refresh(self._scope)
            self._rendered_token[key] = page_token

    # ------------------------------------------------------------- data tasks

    def _save_retention(self, days: int) -> None:
        self.config.set("retention_days", days)
        self.stats.cleanup_retention(days)
        self.refresh()
        self.show_status_message("数据保留时长已更新")

    def export_current(self, kind: str = "csv", scope: str | None = None) -> None:
        scope = scope or self._scope
        self._export(kind, scope, "导出数据", f"keypulse-{scope}")

    def export_today(self) -> None:
        self._export("csv", "today", "导出今日数据", "keypulse-today")

    def export_today_json(self) -> None:
        self._export("json", "today", "导出今日数据", "keypulse-today")

    def _export(self, kind: str, scope: str, title: str, stem: str) -> None:
        if self._active_export is not None:
            self.show_status_message("正在导出，请稍候…")
            return
        suffix = "json" if kind == "json" else "csv"
        period = self.stats.period(scope)
        path, _ = QFileDialog.getSaveFileName(self, title, f"{stem}.{suffix}", f"{suffix.upper()} 文件 (*.{suffix})")
        if not path:
            return
        target = Path(path)
        if target.suffix.lower() != f".{suffix}":
            target = target.with_suffix(f".{suffix}")
        self.flush_requested.emit()
        db_path = self.database.path if self.database is not None else self.config.database_path
        worker = _ExportTask(db_path, suffix, target, period.start, period.end)
        worker.signals.finished.connect(self._on_export_finished)
        self._active_export = worker
        self.settings_page.set_exporting(True)
        self.show_status_message("正在导出数据…")
        QThreadPool.globalInstance().start(worker)

    def _on_export_finished(self, target_name: str, error: str) -> None:
        self._active_export = None
        self.settings_page.set_exporting(False)
        if error:
            QMessageBox.warning(self, "导出失败", f"无法导出文件：{error}")
            return
        self.show_status_message(f"已导出 {target_name}")

    def backup_database(self) -> None:
        if self.database is None:
            QMessageBox.warning(self, "备份失败", "当前未连接数据库实例。")
            return
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "备份数据库",
            f"keypulse-backup-{stamp}.sqlite3",
            "SQLite 数据库 (*.sqlite3)",
        )
        if not path:
            return
        target = Path(path)
        if target.suffix.lower() != ".sqlite3":
            target = target.with_suffix(".sqlite3")
        self.flush_requested.emit()
        try:
            self.database.backup_to(target)
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "备份失败", f"无法创建数据库备份：{exc}")
            return
        self.show_status_message(f"已备份至 {target.name}")

    def import_json_data(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入 JSON 数据", "", "JSON 文件 (*.json)")
        if not path:
            return
        answer = QMessageBox.question(
            self,
            "确认导入",
            "将所选 JSON 文件中的记录合并到当前数据库？（不会删除已有记录）",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.flush_requested.emit()
        try:
            imported = self.repo.import_json(Path(path), mode="merge")
        except (OSError, ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "导入失败", f"无法导入文件：{exc}")
            return
        self.refresh()
        self.show_status_message(f"已合并导入 {imported:,} 条记录")

    def clear_today(self) -> None:
        if QMessageBox.question(self, "确认清空", "确定清空今日数据？此操作不可撤销。") != QMessageBox.StandardButton.Yes:
            return
        self.flush_requested.emit()
        start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        self.repo.clear_today(start.strftime("%Y-%m-%d %H:%M:00"), end.strftime("%Y-%m-%d %H:%M:00"))
        self.refresh()
        self.show_status_message("今日数据已清空")

    def clear_all(self) -> None:
        if QMessageBox.question(self, "确认清空", "确定清空全部数据？此操作不可撤销。") != QMessageBox.StandardButton.Yes:
            return
        self.aggregator.drain()
        self.repo.clear_all()
        self.refresh()
        self.show_status_message("全部数据已清空")

    # ------------------------------------------------------------ window events

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._update_titles()
        self.refresh()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and not self.isMinimized():
            self.refresh()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.force_quit:
            event.accept()
            return
        event.ignore()
        if not self.config.get("close_to_tray", True):
            self.quit_requested.emit()
            return
        self.hide()
        if not self.config.get("close_hint_seen", False):
            self.close_hidden_hint.emit()
            self.config.set("close_hint_seen", True)
