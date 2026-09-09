from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QMainWindow,
)

from app.input.keyboard_listener import KeyEventAggregator
from app.settings.config import ConfigManager
from app.stats.service import StatsService
from app.storage.repository import StatsRepository
from app.ui.widgets.charts import LineChart
from app.ui.widgets.keyboard_heatmap import KeyboardHeatmap
from app.ui.widgets.stat_cards import StatCard, StatGrid


SCOPE_LABELS = {
    "today": "今日",
    "week": "本周",
    "month": "本月",
    "all": "全部",
}

TYPE_LABELS = {
    "letter": "字母",
    "number": "数字",
    "function": "功能键",
    "navigation": "导航键",
    "modifier": "修饰键",
    "symbol": "符号",
    "numpad": "数字键盘",
    "unknown": "其他",
}


class MainWindow(QMainWindow):
    pause_changed = Signal(bool)
    export_today_requested = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        config: ConfigManager,
        repo: StatsRepository,
        stats: StatsService,
        aggregator: KeyEventAggregator,
    ) -> None:
        super().__init__()
        self.config = config
        self.repo = repo
        self.stats = stats
        self.aggregator = aggregator
        self.force_quit = False
        self.setWindowTitle("KeyPulse · 按键统计")
        self.resize(1280, 860)
        self.setMinimumSize(980, 680)

        root = QWidget()
        root.setObjectName("WindowRoot")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(18)

        layout.addWidget(self._build_topbar())

        self.tabs = QTabWidget()
        self.tabs.setObjectName("MainTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(False)
        self.overview_tab = self._build_overview_tab()
        self.trends_tab = self._build_trends_tab()
        self.keys_tab = self._build_keys_tab()
        self.settings_tab = self._build_settings_tab()
        self.tabs.addTab(self.overview_tab, "总览")
        self.tabs.addTab(self.trends_tab, "趋势")
        self.tabs.addTab(self.keys_tab, "按键")
        self.tabs.addTab(self.settings_tab, "设置")
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(root)

        self.scope_box.currentIndexChanged.connect(self.refresh)
        self.refresh_button.clicked.connect(self.refresh)
        self.pause_button.clicked.connect(self.toggle_pause)

        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(5000)
        self.refresh_timer.timeout.connect(self.refresh)
        self.refresh_timer.start()

        self.setStyleSheet(STYLE)
        self.update_pause_ui()
        self.refresh()

    def _build_topbar(self) -> QWidget:
        topbar = QFrame()
        topbar.setObjectName("Topbar")
        layout = QHBoxLayout(topbar)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(12)

        mark = QLabel("K")
        mark.setObjectName("BrandMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(42, 42)
        layout.addWidget(mark)

        brand = QVBoxLayout()
        brand.setSpacing(1)
        title = QLabel("KeyPulse")
        title.setObjectName("AppTitle")
        caption = QLabel("LOCAL INPUT ANALYTICS")
        caption.setObjectName("AppCaption")
        brand.addWidget(title)
        brand.addWidget(caption)
        layout.addLayout(brand)

        self.status_label = QLabel()
        self.status_label.setObjectName("StatusPill")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status_label)
        layout.addStretch()

        range_label = QLabel("统计范围")
        range_label.setObjectName("ToolbarLabel")
        layout.addWidget(range_label)
        self.scope_box = QComboBox()
        self.scope_box.setObjectName("ScopeBox")
        self.scope_box.setMinimumWidth(98)
        for key, label in SCOPE_LABELS.items():
            self.scope_box.addItem(label, key)
        layout.addWidget(self.scope_box)

        self.pause_button = QPushButton("暂停统计")
        self.pause_button.setObjectName("SecondaryButton")
        self.pause_button.setMinimumWidth(108)
        layout.addWidget(self.pause_button)

        self.refresh_button = QPushButton("刷新数据")
        self.refresh_button.setObjectName("PrimaryButton")
        self.refresh_button.setMinimumWidth(100)
        layout.addWidget(self.refresh_button)
        return topbar

    def scope(self) -> str:
        return self.scope_box.currentData()

    def show_settings_tab(self) -> None:
        self.tabs.setCurrentWidget(self.settings_tab)

    def show_status_message(self, message: str, timeout_ms: int = 5000) -> None:
        self.statusBar().showMessage(message, timeout_ms)

    def toggle_pause(self) -> None:
        self.aggregator.set_paused(not self.aggregator.paused)
        self.config.set("start_paused", self.aggregator.paused)
        self.update_pause_ui()
        self.pause_changed.emit(self.aggregator.paused)
        self.show_status_message("已暂停按键统计" if self.aggregator.paused else "已恢复按键统计")

    def update_pause_ui(self) -> None:
        paused = self.aggregator.paused
        self.status_label.setText("●  已暂停" if paused else "●  正在记录")
        self.status_label.setProperty("paused", paused)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        self.pause_button.setText("恢复统计" if paused else "暂停统计")

    def refresh(self) -> None:
        scope = self.scope()
        summary = self.stats.summary(scope)
        scope_label = SCOPE_LABELS[scope]

        self.hero_title.setText(f"{scope_label}的输入节奏")
        self.hero_total.setText(_format_count(summary["total"]))
        self.hero_scope.setText(f"{scope_label} · {_period_caption(scope)}")
        self.hero_description.setText(
            "统计结果仅保留在本机，并按分钟聚合保存。"
            if not self.aggregator.paused
            else "统计已暂停，恢复后会继续记录新的按键频次。"
        )

        self.total_card.set_values(_format_count(summary["total"]), scope_label)
        self.top_key_card.set_values(summary["top_key"][0], f"{_format_count(summary['top_key'][1])} 次")
        self.least_key_card.set_values(summary["least_key"][0], f"{_format_count(summary['least_key'][1])} 次")
        self.active_card.set_values(_format_count(summary["active_minutes"]), "有记录的分钟")
        self.unique_card.set_values(_format_count(summary["unique_keys"]), "出现过的按键种类")
        self.combo_card.set_values(summary["top_combo"][0], f"{_format_count(summary['top_combo'][1])} 次")
        self.symbol_card.set_values(summary["top_symbol"][0], f"{_format_count(summary['top_symbol'][1])} 次 · 推断")
        self.delete_card.set_values(f"{summary['delete_rate']:.1%}", "Backspace / 总按键")
        self.peak_card.set_values(_format_count(summary["peak_minute"][1]), _short_minute(summary["peak_minute"][0]))

        self.hour_chart.set_subtitle(f"{scope_label} · 24 小时分布")
        self.hour_chart.set_series(self.stats.hourly_counts(scope))
        day7 = self.stats.daily_counts(7)
        day30 = self.stats.daily_counts(30)
        self.day7_chart.set_series(day7)
        self.day30_chart.set_series(day30)
        self.day7_chart.set_subtitle("最近 7 天 · 鼠标悬停查看具体数值")
        self.day30_chart.set_subtitle("最近 30 天 · 鼠标悬停查看具体数值")

        self.trend_7_card.set_values(_format_count(sum(value for _, value in day7)), "最近 7 天")
        self.trend_30_card.set_values(_format_count(sum(value for _, value in day30)), "最近 30 天")
        average = round(sum(value for _, value in day30) / 30) if day30 else 0
        self.trend_average_card.set_values(_format_count(average), "最近 30 天日均")
        self.trend_active_card.set_values(
            f"{sum(value > 0 for _, value in day30)} 天",
            "最近 30 天有记录",
        )

        self.heatmap.set_counts(self.stats.heatmap_counts(scope))
        self._fill_list(self.top_keys_list, self.stats.top_keys(scope, 20))
        self._fill_list(self.least_keys_list, self.stats.least_keys(scope, 20))
        self._fill_list(self.combos_list, self.stats.top_combos(scope, 20))
        self._fill_list(self.symbols_list, self.stats.top_symbols(scope, 20))

        insight_rows = [
            ("活跃分钟", f"{_format_count(summary['active_minutes'])} 分钟"),
            ("按键种类", f"{_format_count(summary['unique_keys'])} 种"),
            ("快捷键触发", f"{_format_count(summary['combo_total'])} 次"),
            ("符号推断", f"{_format_count(summary['symbol_total'])} 次"),
            ("峰值分钟", _short_minute(summary["peak_minute"][0])),
        ]
        self._fill_list(self.insights_list, insight_rows, numbered=False)
        category_rows = [
            (TYPE_LABELS.get(kind, kind), count)
            for kind, count in self.stats.type_counts(scope)
        ]
        self._fill_list(self.category_list, category_rows, numbered=False)
        self.range_hint.setText(f"当前查看：{scope_label} · {_period_caption(scope)}")

    def _build_overview_tab(self) -> QWidget:
        content = QWidget()
        content.setObjectName("Page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 2, 0, 20)
        layout.setSpacing(16)

        layout.addLayout(_heading("OVERVIEW", "你的输入仪表盘", "把按键频次、活跃节奏和快捷键习惯集中在一个视图里。"))

        hero = QFrame()
        hero.setObjectName("HeroCard")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(26, 23, 26, 23)
        hero_layout.setSpacing(20)
        hero_copy = QVBoxLayout()
        hero_copy.setSpacing(4)
        eyebrow = QLabel("REAL-TIME RHYTHM")
        eyebrow.setObjectName("HeroEyebrow")
        self.hero_title = QLabel("今日的输入节奏")
        self.hero_title.setObjectName("HeroTitle")
        self.hero_description = QLabel()
        self.hero_description.setObjectName("HeroDescription")
        self.hero_description.setWordWrap(True)
        hero_copy.addWidget(eyebrow)
        hero_copy.addWidget(self.hero_title)
        hero_copy.addWidget(self.hero_description)
        hero_layout.addLayout(hero_copy, 1)

        hero_value = QVBoxLayout()
        hero_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.hero_total = QLabel("0")
        self.hero_total.setObjectName("HeroTotal")
        self.hero_total.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.hero_scope = QLabel("今日 · 实时")
        self.hero_scope.setObjectName("HeroScope")
        self.hero_scope.setAlignment(Qt.AlignmentFlag.AlignRight)
        hero_value.addWidget(self.hero_total)
        hero_value.addWidget(self.hero_scope)
        hero_layout.addLayout(hero_value)
        layout.addWidget(hero)

        self.total_card = StatCard("总按键数")
        self.top_key_card = StatCard("最常用按键")
        self.active_card = StatCard("活跃分钟")
        self.unique_card = StatCard("按键种类")
        layout.addWidget(StatGrid([self.total_card, self.top_key_card, self.active_card, self.unique_card]))

        self.combo_card = StatCard("最常用快捷键")
        self.symbol_card = StatCard("特殊符号推断")
        self.delete_card = StatCard("删除率")
        self.peak_card = StatCard("峰值分钟")
        self.least_key_card = StatCard("最少使用按键")
        layout.addWidget(StatGrid([
            self.combo_card,
            self.symbol_card,
            self.delete_card,
            self.peak_card,
            self.least_key_card,
        ]))

        activity_row = QHBoxLayout()
        activity_row.setSpacing(16)
        self.hour_chart = LineChart("按小时输入趋势", "")
        activity_row.addWidget(self.hour_chart, 7)

        insight_panel = QFrame()
        insight_panel.setObjectName("Panel")
        insight_layout = QVBoxLayout(insight_panel)
        insight_layout.setContentsMargins(20, 17, 20, 16)
        insight_layout.setSpacing(9)
        insight_layout.addLayout(_panel_header("本段摘要", "把关键变化浓缩成几行"))
        self.insights_list = _list_widget()
        insight_layout.addWidget(self.insights_list, 1)
        activity_row.addWidget(insight_panel, 3)
        layout.addLayout(activity_row)

        lower_row = QHBoxLayout()
        lower_row.setSpacing(16)
        category_panel = QFrame()
        category_panel.setObjectName("Panel")
        category_layout = QVBoxLayout(category_panel)
        category_layout.setContentsMargins(20, 17, 20, 16)
        category_layout.addLayout(_panel_header("按键构成", "不同类型按键的使用量"))
        self.category_list = _list_widget()
        category_layout.addWidget(self.category_list)
        lower_row.addWidget(category_panel)

        note_panel = QFrame()
        note_panel.setObjectName("Panel")
        note_layout = QVBoxLayout(note_panel)
        note_layout.setContentsMargins(20, 17, 20, 16)
        note_layout.addLayout(_panel_header("隐私提示", "KeyPulse 只关心频次，不读取内容"))
        note = QLabel(
            "所有数据都在本机按分钟聚合。不会保存输入文本、窗口标题、应用名称、网页标题或剪贴板内容。"
        )
        note.setObjectName("PanelDescription")
        note.setWordWrap(True)
        note_layout.addWidget(note)
        note_layout.addStretch()
        lower_row.addWidget(note_panel)
        layout.addLayout(lower_row)
        layout.addStretch()
        return _scroll_wrap(content)

    def _build_trends_tab(self) -> QWidget:
        content = QWidget()
        content.setObjectName("Page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 2, 0, 20)
        layout.setSpacing(16)
        layout.addLayout(_heading("TRENDS", "输入节奏趋势", "观察最近几天的活跃程度，发现自己的高峰时段。"))

        self.range_hint = QLabel()
        self.range_hint.setObjectName("RangeHint")
        layout.addWidget(self.range_hint)

        self.trend_7_card = StatCard("7 天总量")
        self.trend_30_card = StatCard("30 天总量")
        self.trend_average_card = StatCard("日均按键")
        self.trend_active_card = StatCard("活跃天数")
        layout.addWidget(StatGrid([
            self.trend_7_card,
            self.trend_30_card,
            self.trend_average_card,
            self.trend_active_card,
        ]))

        charts = QHBoxLayout()
        charts.setSpacing(16)
        self.day7_chart = LineChart("最近 7 天总量趋势")
        self.day30_chart = LineChart("最近 30 天总量趋势")
        charts.addWidget(self.day7_chart, 1)
        charts.addWidget(self.day30_chart, 1)
        layout.addLayout(charts)

        tip = QFrame()
        tip.setObjectName("SoftCallout")
        tip_layout = QHBoxLayout(tip)
        tip_layout.setContentsMargins(18, 13, 18, 13)
        tip_label = QLabel("提示")
        tip_label.setObjectName("CalloutLabel")
        tip_text = QLabel("图表支持悬停查看单日数值；没有按键的日期也会保留在时间轴上。")
        tip_text.setObjectName("CalloutText")
        tip_layout.addWidget(tip_label)
        tip_layout.addWidget(tip_text)
        tip_layout.addStretch()
        layout.addWidget(tip)
        layout.addStretch()
        return _scroll_wrap(content)

    def _build_keys_tab(self) -> QWidget:
        content = QWidget()
        content.setObjectName("Page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 2, 0, 20)
        layout.setSpacing(16)
        layout.addLayout(_heading("KEYS", "按键使用地图", "从键盘热力图到排行，快速找到最常用和最少用的按键。"))

        self.heatmap = KeyboardHeatmap()
        self.heatmap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.heatmap)

        lists = QGridLayout()
        lists.setHorizontalSpacing(16)
        lists.setVerticalSpacing(16)
        top_panel, self.top_keys_list = self._make_list_panel("高频按键", "当前范围内最常使用的 20 个按键")
        least_panel, self.least_keys_list = self._make_list_panel("低频按键", "出现过但使用次数较少的按键")
        combo_panel, self.combos_list = self._make_list_panel("快捷键排行", "按下修饰键组合的次数")
        symbol_panel, self.symbols_list = self._make_list_panel("符号推断", "基于 Shift + 数字/符号键的娱乐统计")
        lists.addWidget(top_panel, 0, 0)
        lists.addWidget(least_panel, 0, 1)
        lists.addWidget(combo_panel, 1, 0)
        lists.addWidget(symbol_panel, 1, 1)
        lists.setColumnStretch(0, 1)
        lists.setColumnStretch(1, 1)
        layout.addLayout(lists)
        layout.addStretch()
        return _scroll_wrap(content)

    def _make_list_panel(self, title: str, subtitle: str) -> tuple[QFrame, QListWidget]:
        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setMinimumHeight(254)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 17, 20, 16)
        layout.setSpacing(9)
        layout.addLayout(_panel_header(title, subtitle))
        widget = _list_widget()
        layout.addWidget(widget, 1)
        return panel, widget

    def _build_settings_tab(self) -> QWidget:
        content = QWidget()
        content.setObjectName("Page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 2, 0, 20)
        layout.setSpacing(16)
        layout.addLayout(_heading("SETTINGS", "偏好与数据管理", "控制统计状态、数据保留和本地导出。"))

        privacy = QFrame()
        privacy.setObjectName("PrivacyCard")
        privacy_layout = QHBoxLayout(privacy)
        privacy_layout.setContentsMargins(20, 17, 20, 17)
        privacy_layout.setSpacing(14)
        privacy_mark = QLabel("i")
        privacy_mark.setObjectName("InfoMark")
        privacy_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        privacy_mark.setFixedSize(28, 28)
        privacy_layout.addWidget(privacy_mark, 0, Qt.AlignmentFlag.AlignTop)
        privacy_copy = QVBoxLayout()
        privacy_copy.setSpacing(3)
        privacy_title = QLabel("本地优先，默认克制")
        privacy_title.setObjectName("PrivacyTitle")
        privacy_text = QLabel(
            "只保存按分钟聚合的按键频次、快捷键频次和有限符号推断；不保存实际输入文本、窗口标题、应用名称或剪贴板。"
        )
        privacy_text.setObjectName("PanelDescription")
        privacy_text.setWordWrap(True)
        privacy_copy.addWidget(privacy_title)
        privacy_copy.addWidget(privacy_text)
        privacy_layout.addLayout(privacy_copy, 1)
        layout.addWidget(privacy)

        preference_panel = QFrame()
        preference_panel.setObjectName("Panel")
        preference_layout = QVBoxLayout(preference_panel)
        preference_layout.setContentsMargins(20, 18, 20, 18)
        preference_layout.setSpacing(14)
        preference_layout.addLayout(_panel_header("统计偏好", "数据清理只会作用于已保存的分钟聚合记录"))
        retention_row = QHBoxLayout()
        retention_copy = QVBoxLayout()
        retention_copy.setSpacing(2)
        retention_title = QLabel("数据保留周期")
        retention_title.setObjectName("SettingTitle")
        retention_desc = QLabel("超过周期的历史数据会自动清理")
        retention_desc.setObjectName("SettingDescription")
        retention_copy.addWidget(retention_title)
        retention_copy.addWidget(retention_desc)
        retention_row.addLayout(retention_copy)
        retention_row.addStretch()
        self.retention_box = QComboBox()
        self.retention_box.setObjectName("SettingsCombo")
        for label, days in (("90 天", 90), ("180 天", 180), ("1 年", 365), ("永久保留", 0)):
            self.retention_box.addItem(label, days)
        current = int(self.config.get("retention_days", 365))
        index = self.retention_box.findData(current)
        self.retention_box.setCurrentIndex(index if index >= 0 else 2)
        self.retention_box.currentIndexChanged.connect(self._save_retention)
        retention_row.addWidget(self.retention_box)
        preference_layout.addLayout(retention_row)
        layout.addWidget(preference_panel)

        export_panel = QFrame()
        export_panel.setObjectName("Panel")
        export_layout = QVBoxLayout(export_panel)
        export_layout.setContentsMargins(20, 18, 20, 18)
        export_layout.setSpacing(12)
        export_layout.addLayout(_panel_header("导出数据", "导出的文件只包含当前范围内的聚合统计"))
        export_row = QHBoxLayout()
        csv_button = QPushButton("导出当前范围 CSV")
        csv_button.setObjectName("SecondaryButton")
        json_button = QPushButton("导出当前范围 JSON")
        json_button.setObjectName("SecondaryButton")
        today_button = QPushButton("导出今日 CSV")
        today_button.setObjectName("SecondaryButton")
        today_json_button = QPushButton("导出今日 JSON")
        today_json_button.setObjectName("SecondaryButton")
        csv_button.clicked.connect(lambda: self.export_current("csv"))
        json_button.clicked.connect(lambda: self.export_current("json"))
        today_button.clicked.connect(self.export_today_requested)
        today_json_button.clicked.connect(self.export_today_json)
        export_row.addWidget(csv_button)
        export_row.addWidget(json_button)
        export_row.addWidget(today_button)
        export_row.addWidget(today_json_button)
        export_row.addStretch()
        export_layout.addLayout(export_row)
        layout.addWidget(export_panel)

        danger_panel = QFrame()
        danger_panel.setObjectName("Panel")
        danger_layout = QHBoxLayout(danger_panel)
        danger_layout.setContentsMargins(20, 16, 20, 16)
        danger_copy = QVBoxLayout()
        danger_copy.setSpacing(2)
        danger_title = QLabel("危险操作")
        danger_title.setObjectName("SettingTitle")
        danger_desc = QLabel("清空后无法恢复，请先导出需要保留的数据。")
        danger_desc.setObjectName("SettingDescription")
        danger_copy.addWidget(danger_title)
        danger_copy.addWidget(danger_desc)
        danger_layout.addLayout(danger_copy)
        danger_layout.addStretch()
        clear_today = QPushButton("清空今日数据")
        clear_today.setObjectName("DangerButton")
        clear_all = QPushButton("清空全部数据")
        clear_all.setObjectName("DangerButton")
        clear_today.clicked.connect(self.clear_today)
        clear_all.clicked.connect(self.clear_all)
        danger_layout.addWidget(clear_today)
        danger_layout.addWidget(clear_all)
        layout.addWidget(danger_panel)

        about_panel = QFrame()
        about_panel.setObjectName("Panel")
        about_layout = QVBoxLayout(about_panel)
        about_layout.setContentsMargins(20, 17, 20, 17)
        about_layout.setSpacing(5)
        about_layout.addLayout(_panel_header("关于 KeyPulse", "轻量、离线、只记录频次"))
        database_label = QLabel(f"数据文件：{self.config.database_path}")
        database_label.setObjectName("SettingDescription")
        database_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        about_layout.addWidget(database_label)
        version_label = QLabel("KeyPulse 1.0 · Windows · PySide6 + SQLite")
        version_label.setObjectName("SettingDescription")
        about_layout.addWidget(version_label)
        layout.addWidget(about_panel)

        quit_button = QPushButton("退出程序")
        quit_button.setObjectName("SecondaryButton")
        quit_button.setMaximumWidth(130)
        quit_button.clicked.connect(self.quit_requested)
        layout.addWidget(quit_button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        return _scroll_wrap(content)

    def _save_retention(self) -> None:
        days = int(self.retention_box.currentData() or 0)
        self.config.set("retention_days", days)
        self.stats.cleanup_retention(days)
        self.show_status_message("数据保留周期已更新")

    def export_current(self, kind: str) -> None:
        period = self.stats.period(self.scope())
        suffix = "csv" if kind == "csv" else "json"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出数据",
            f"keypulse-{self.scope()}.{suffix}",
            f"{suffix.upper()} 文件 (*.{suffix})",
        )
        if not path:
            return
        target = Path(path)
        if target.suffix.lower() != f".{suffix}":
            target = target.with_suffix(f".{suffix}")
        try:
            if kind == "csv":
                self.repo.export_csv(target, period.start, period.end)
            else:
                self.repo.export_json(target, period.start, period.end)
        except OSError as exc:
            QMessageBox.warning(self, "导出失败", f"无法写入文件：{exc}")
            return
        self.show_status_message(f"已导出 {target.name}")

    def export_today(self) -> None:
        self._export_today("csv")

    def export_today_json(self) -> None:
        self._export_today("json")

    def _export_today(self, kind: str) -> None:
        period = self.stats.period("today")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出今日数据",
            f"keypulse-today.{kind}",
            f"{kind.upper()} 文件 (*.{kind})",
        )
        if not path:
            return
        target = Path(path)
        if target.suffix.lower() != f".{kind}":
            target = target.with_suffix(f".{kind}")
        try:
            if kind == "csv":
                self.repo.export_csv(target, period.start, period.end)
            else:
                self.repo.export_json(target, period.start, period.end)
        except OSError as exc:
            QMessageBox.warning(self, "导出失败", f"无法写入文件：{exc}")
            return
        self.show_status_message(f"已导出 {target.name}")

    def clear_today(self) -> None:
        if QMessageBox.question(self, "确认清空", "确定清空今日数据？此操作不可撤销。") != QMessageBox.StandardButton.Yes:
            return
        self.aggregator.drain()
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

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.force_quit:
            event.accept()
            return
        event.ignore()
        self.hide()
        if not self.config.get("close_hint_seen", False):
            QMessageBox.information(self, "KeyPulse", "窗口已隐藏到系统托盘，统计仍会继续。")
            self.config.set("close_hint_seen", True)

    @staticmethod
    def _fill_list(widget: QListWidget, rows: list[tuple[str, int | str]], numbered: bool = True) -> None:
        widget.setUpdatesEnabled(False)
        widget.clear()
        if not rows:
            empty = QListWidgetItem("暂无数据")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            widget.addItem(empty)
        else:
            for index, (name, count) in enumerate(rows, 1):
                prefix = f"{index:02d}   " if numbered else ""
                value = f"{_format_count(count)} 次" if isinstance(count, int) else str(count)
                widget.addItem(f"{prefix}{name}   ·   {value}")
        widget.scrollToTop()
        widget.setUpdatesEnabled(True)


def _heading(kicker: str, title: str, description: str) -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setSpacing(2)
    kicker_label = QLabel(kicker)
    kicker_label.setObjectName("SectionKicker")
    title_label = QLabel(title)
    title_label.setObjectName("SectionTitle")
    description_label = QLabel(description)
    description_label.setObjectName("SectionDescription")
    layout.addWidget(kicker_label)
    layout.addWidget(title_label)
    layout.addWidget(description_label)
    return layout


def _panel_header(title: str, subtitle: str) -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setSpacing(2)
    title_label = QLabel(title)
    title_label.setObjectName("PanelTitle")
    subtitle_label = QLabel(subtitle)
    subtitle_label.setObjectName("PanelDescription")
    subtitle_label.setWordWrap(True)
    layout.addWidget(title_label)
    layout.addWidget(subtitle_label)
    return layout


def _list_widget() -> QListWidget:
    widget = QListWidget()
    widget.setObjectName("RankList")
    widget.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    widget.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    widget.setMinimumHeight(120)
    return widget


def _scroll_wrap(content: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setObjectName("PageScroll")
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(content)
    return scroll


def _format_count(value: int) -> str:
    return f"{int(value):,}"


def _short_minute(value: str) -> str:
    if not value or value == "-":
        return "暂无峰值记录"
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").strftime("%m月%d日 %H:%M")
    except ValueError:
        return value


def _period_caption(scope: str) -> str:
    now = datetime.now()
    if scope == "today":
        return now.strftime("%Y年%m月%d日")
    if scope == "week":
        start = now - timedelta(days=now.weekday())
        return f"{start:%m月%d日} 起"
    if scope == "month":
        return now.strftime("%Y年%m月")
    return "全部历史"


STYLE = """
QWidget {
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
    color: #132238;
}
QMainWindow, QWidget#WindowRoot, QScrollArea, QScrollArea > QWidget > QWidget {
    background: #f4f6fb;
}
QFrame#Topbar {
    background: #ffffff;
    border: 1px solid #e4eaf2;
    border-radius: 16px;
}
QLabel#BrandMark {
    background: #5965f2;
    color: #ffffff;
    border-radius: 12px;
    font-size: 20px;
    font-weight: 800;
}
QLabel#AppTitle {
    font-size: 20px;
    font-weight: 800;
    letter-spacing: 0.3px;
}
QLabel#AppCaption, QLabel#SectionKicker, QLabel#HeroEyebrow {
    color: #8a96a9;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1.5px;
}
QLabel#StatusPill {
    background: #e9f8f2;
    color: #17866f;
    border: 1px solid #c7eee2;
    border-radius: 13px;
    padding: 5px 11px;
    font-weight: 700;
}
QLabel#StatusPill[paused="true"] {
    background: #fff4e6;
    color: #ad6a14;
    border-color: #f6d7a6;
}
QLabel#ToolbarLabel, QLabel#RangeHint {
    color: #8290a5;
}
QLabel#SectionTitle {
    color: #132238;
    font-size: 25px;
    font-weight: 800;
}
QLabel#SectionDescription {
    color: #8290a5;
    font-size: 13px;
}
QLabel#HeroTitle {
    color: #ffffff;
    font-size: 24px;
    font-weight: 800;
}
QLabel#HeroDescription, QLabel#HeroScope {
    color: #d5dcff;
}
QLabel#HeroTotal {
    color: #ffffff;
    font-size: 38px;
    font-weight: 800;
}
QFrame#HeroCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #414fd0, stop:0.62 #5965f2, stop:1 #7775ed);
    border: 0;
    border-radius: 18px;
}
QFrame#StatCard, QFrame#Panel, QFrame#PrivacyCard {
    background: #ffffff;
    border: 1px solid #e4eaf2;
    border-radius: 16px;
}
QLabel#StatTitle {
    color: #8290a5;
    font-size: 12px;
    font-weight: 600;
}
QLabel#StatValue {
    color: #132238;
    font-size: 25px;
    font-weight: 800;
}
QLabel#StatSubtitle {
    color: #99a4b5;
    font-size: 11px;
}
QLabel#PanelTitle {
    color: #132238;
    font-size: 15px;
    font-weight: 800;
}
QLabel#PanelDescription, QLabel#SettingDescription {
    color: #8290a5;
    font-size: 11px;
}
QTabWidget#MainTabs::pane {
    border: 0;
    top: 0;
}
QTabBar::tab {
    color: #8290a5;
    background: transparent;
    border: 0;
    padding: 8px 18px 12px;
    margin-right: 6px;
    font-weight: 700;
}
QTabBar::tab:hover {
    color: #5965f2;
}
QTabBar::tab:selected {
    color: #5965f2;
    border-bottom: 3px solid #5965f2;
}
QPushButton, QComboBox {
    min-height: 32px;
    padding: 4px 12px;
    border: 1px solid #d8e0eb;
    border-radius: 8px;
    background: #ffffff;
    color: #31415b;
    font-weight: 600;
}
QPushButton:hover, QComboBox:hover {
    background: #f2f4ff;
    border-color: #aeb8f9;
}
QPushButton:pressed {
    background: #e6e9ff;
}
QPushButton#PrimaryButton {
    background: #5965f2;
    border-color: #5965f2;
    color: #ffffff;
}
QPushButton#PrimaryButton:hover {
    background: #4b58e2;
    border-color: #4b58e2;
}
QPushButton#SecondaryButton {
    background: #ffffff;
}
QPushButton#DangerButton {
    color: #c94e5a;
    border-color: #f0c7cc;
    background: #fff8f8;
}
QPushButton#DangerButton:hover {
    background: #fff0f1;
    border-color: #eaa9b0;
}
QComboBox::drop-down {
    border: 0;
    width: 24px;
}
QComboBox QAbstractItemView {
    background: #ffffff;
    border: 1px solid #d8e0eb;
    selection-background-color: #e9ecff;
    selection-color: #132238;
}
QListWidget#RankList {
    background: #f8faff;
    border: 1px solid #edf0f6;
    border-radius: 10px;
    outline: 0;
    padding: 3px;
}
QListWidget#RankList::item {
    color: #43536b;
    padding: 7px 10px;
    border-bottom: 1px solid #edf0f6;
}
QListWidget#RankList::item:last {
    border-bottom: 0;
}
QListWidget#RankList::item:hover {
    background: #eef1ff;
    color: #3948cf;
}
QFrame#PrivacyCard {
    background: #eef8f6;
    border-color: #d4eee8;
}
QLabel#InfoMark {
    background: #18b89d;
    color: #ffffff;
    border-radius: 14px;
    font-size: 16px;
    font-weight: 800;
}
QLabel#PrivacyTitle, QLabel#SettingTitle {
    color: #132238;
    font-size: 14px;
    font-weight: 800;
}
QFrame#SoftCallout {
    background: #f0f1ff;
    border: 1px solid #dfe2ff;
    border-radius: 10px;
}
QLabel#CalloutLabel {
    color: #5965f2;
    font-weight: 800;
}
QLabel#CalloutText {
    color: #6674a4;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 0 4px 0;
}
QScrollBar::handle:vertical {
    background: #ccd4e1;
    min-height: 30px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #aeb9cc;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
    border: 0;
}
QStatusBar {
    color: #8290a5;
    background: transparent;
}
"""
