from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

from PySide6.QtCore import QEvent, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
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
from app.ui.widgets.common import Segmented, StatusDot, ThemedWidget, Toast, format_count, repolish


class PaperCanvas(ThemedWidget):
    """Warm paper surface with a subtle cached 16px dot-grid texture."""

    STEP = 16

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tile_key: tuple[str, bool] | None = None
        self._tile: QPixmap | None = None

    def _dot_tile(self) -> QPixmap:
        pal = self.pal
        key = (pal.bg, pal.muted, pal.dark)
        if self._tile is not None and self._tile_key == key:
            return self._tile
        tile = QPixmap(self.STEP, self.STEP)
        tile.fill(pal.c("bg"))
        dot = QColor(pal.muted)
        dot.setAlpha(28 if pal.dark else 42)
        painter = QPainter(tile)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(dot)
        painter.drawEllipse(self.STEP // 2 - 1, self.STEP // 2 - 1, 2, 2)
        painter.end()
        self._tile = tile
        self._tile_key = key
        return tile

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(event.rect(), QBrush(self._dot_tile()))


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
        self._today_total = 0
        self.setWindowTitle("KeyPulse")
        self.setWindowIcon(app_icon())
        self.resize(1240, 840)
        self.setMinimumSize(940, 660)

        root = PaperCanvas()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_topbar())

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
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.toast = Toast(root)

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

    def _build_topbar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(64)
        layout = QGridLayout(bar)
        layout.setContentsMargins(28, 10, 28, 10)
        layout.setHorizontalSpacing(12)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 0)
        layout.setColumnStretch(2, 1)

        # Left: brand + live clickable status pill
        left_wrap = QWidget()
        left_wrap.setObjectName("Transparent")
        left = QHBoxLayout(left_wrap)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(10)
        self.brand_mark = QLabel()
        self.brand_mark.setObjectName("BrandMark")
        self.brand_mark.setFixedSize(32, 32)
        self.brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.brand_mark)
        name = QLabel("KeyPulse")
        name.setObjectName("BrandName")
        left.addWidget(name)

        self.status_pill = QPushButton()
        self.status_pill.setObjectName("StatusPill")
        self.status_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.status_pill.clicked.connect(self.toggle_pause)
        left.addWidget(self.status_pill)
        left.addStretch(1)
        layout.addWidget(left_wrap, 0, 0)

        # Center: dead-centered floating editorial pill navigation
        pill = QFrame()
        pill.setObjectName("NavPill")
        pill_layout = QHBoxLayout(pill)
        pill_layout.setContentsMargins(4, 4, 4, 4)
        pill_layout.setSpacing(2)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}
        for key, text, _icon in NAV_ITEMS:
            button = QPushButton(text)
            button.setObjectName("NavPillBtn")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, k=key: self.show_page(k))
            self.nav_group.addButton(button)
            self.nav_buttons[key] = button
            pill_layout.addWidget(button)
        layout.addWidget(pill, 0, 1, Qt.AlignmentFlag.AlignCenter)

        # Right: scope switch + manual refresh
        right_wrap = QWidget()
        right_wrap.setObjectName("Transparent")
        right = QHBoxLayout(right_wrap)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(8)
        right.addStretch(1)
        self.scope_switch = Segmented(list(SCOPE_LABELS.items()), self._scope)
        self.scope_switch.changed.connect(self._on_scope_changed)
        right.addWidget(self.scope_switch)
        self.refresh_button = QPushButton()
        self.refresh_button.setObjectName("IconButton")
        self.refresh_button.setToolTip("立即刷新")
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_button.clicked.connect(self._manual_refresh)
        right.addWidget(self.refresh_button)
        layout.addWidget(right_wrap, 0, 2)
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
        self.refresh()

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
        self.status_pill.setProperty("paused", paused)
        repolish(self.status_pill)
        self._refresh_status_pill()

    def _refresh_status_pill(self) -> None:
        p = palette()
        paused = self.aggregator.paused
        dot_color = p.c("warn" if paused else "good")
        pixmap = QPixmap(12, 12)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        halo = QColor(dot_color)
        halo.setAlpha(65)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(0, 0, 12, 12)
        painter.setBrush(dot_color)
        painter.drawEllipse(3, 3, 6, 6)
        painter.end()
        from PySide6.QtGui import QIcon

        self.status_pill.setIcon(QIcon(pixmap))
        if paused:
            self.status_pill.setText("已暂停 · 点击继续")
            self.status_pill.setToolTip("暂停期间的按键不会被统计，点击恢复记录")
        else:
            self.status_pill.setText(f"记录中 · 今日 {format_count(self._today_total)}")
            self.status_pill.setToolTip(f"更新于 {datetime.now():%H:%M} · 点击暂停记录")

    def _on_theme_changed(self, _palette=None) -> None:
        p = palette()
        self.brand_mark.setPixmap(line_pixmap("pulse", p.on_accent, 18))
        self.refresh_button.setIcon(line_icon("refresh", p.text2, 15))
        self._refresh_status_pill()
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
            self._today_total = self.stats.today_brief()[0]
            self._sidebar_token = sidebar_token
        self._refresh_status_pill()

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
