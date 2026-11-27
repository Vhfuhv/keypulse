from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from app.settings.config import ConfigManager
from app.stats.service import StatsService
from app.ui.pages.base import SCOPE_LABELS, Page, day_label, weekday_label
from app.ui.theme import palette
from app.ui.widgets.charts import BarChart, Bucket, Sparkline
from app.ui.widgets.common import Card, IconLabel, KeyCaps, ThinBar, format_count, icon_chip, repolish
from app.ui.widgets.composition import CompositionBar
from app.ui.widgets.keyboard_heatmap import LAYOUTS
from app.ui.widgets.stat_cards import KpiCard


PREVIOUS_LABELS = {"today": "较昨日同时段", "week": "较上周同期", "month": "较上月同期", "year": "较去年同期"}
UNIT_LABELS = {"today": "按小时", "week": "按天", "month": "按天", "year": "按月"}


def build_buckets(scope: str, series: list[tuple[str, int]], now: datetime) -> list[Bucket]:
    """Attach axis labels and mark buckets that lie in the future."""
    buckets: list[Bucket] = []
    if scope == "today":
        for hour, (_, value) in enumerate(series):
            buckets.append(Bucket(
                f"{hour:02d}:00" if hour % 3 == 0 else "",
                f"今天 {hour:02d}:00 – {hour:02d}:59",
                None if hour > now.hour else value,
            ))
    elif scope in ("week", "month"):
        if scope == "week":
            start = (now - timedelta(days=now.weekday())).date()
        else:
            start = now.date().replace(day=1)
        for offset, (_, value) in enumerate(series):
            day = start + timedelta(days=offset)
            if scope == "week":
                short = weekday_label(day)
            else:
                short = f"{day.day}日" if day.day == 1 or day.day % 5 == 0 else ""
            buckets.append(Bucket(short, f"{day_label(day)} {weekday_label(day)}", None if day > now.date() else value))
    else:
        for index, (label, value) in enumerate(series):
            month = index + 1
            buckets.append(Bucket(label, f"{now.year} 年 {month} 月", None if month > now.month else value))
    return buckets


class HighlightRow(QFrame):
    """One line in the "之最" card; clicking it opens the matching detail page."""

    clicked = Signal(str)

    def __init__(self, icon: str, title: str, first: bool = False) -> None:
        super().__init__()
        self.setObjectName("HighlightRow")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setProperty("first", first)
        self.target = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 10, 8, 10)
        layout.setSpacing(12)
        layout.addWidget(icon_chip(icon))
        text = QVBoxLayout()
        text.setSpacing(5)
        self.title = QLabel(title)
        self.title.setObjectName("HighlightTitle")
        text.addWidget(self.title)
        value_row = QHBoxLayout()
        value_row.setSpacing(0)
        self.caps = KeyCaps()
        self.text = QLabel()
        self.text.setObjectName("HighlightValue")
        value_row.addWidget(self.caps)
        value_row.addWidget(self.text)
        value_row.addStretch(1)
        text.addLayout(value_row)
        layout.addLayout(text, 1)
        self.count = QLabel()
        self.count.setObjectName("HighlightCount")
        layout.addWidget(self.count)
        self.chevron = IconLabel("chevron", 14, "muted", box=14)
        self.chevron.setVisible(False)
        layout.addWidget(self.chevron)

    def set_keys(self, keys: str, count: str) -> None:
        self.caps.set_text(keys)
        self.caps.show()
        self.text.hide()
        self.count.setText(count)

    def set_text(self, text: str, count: str) -> None:
        self.text.setText(text)
        self.text.show()
        self.caps.hide()
        self.count.setText(count)

    def set_target(self, target: str) -> None:
        self.target = target
        self.setProperty("clickable", bool(target))
        self.setCursor(Qt.CursorShape.PointingHandCursor if target else Qt.CursorShape.ArrowCursor)
        repolish(self)

    def set_title(self, title: str) -> None:
        self.title.setText(title)

    def enterEvent(self, event) -> None:  # noqa: N802
        self.chevron.setVisible(bool(self.target))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.chevron.setVisible(False)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.target and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.target)
        super().mousePressEvent(event)


class OverviewPage(Page):
    def __init__(self, stats: StatsService, config: ConfigManager | None = None) -> None:
        super().__init__()
        self.stats = stats
        self.config = config

        kpis = QHBoxLayout()
        kpis.setSpacing(16)
        self.spark = Sparkline()
        self.total_card = KpiCard("hash", "总按键数", right=self.spark)
        self.active_card = KpiCard("clock", "活跃时长")
        self.kinds_card = KpiCard("layers", "按键种类")
        self.delete_card = KpiCard("delete", "删除率")
        self.delete_bar = ThinBar()
        self.delete_card.extra.addWidget(self.delete_bar)
        for card in (self.total_card, self.active_card, self.kinds_card, self.delete_card):
            kpis.addWidget(card, 1)
        self.layout_.addLayout(kpis)

        middle = QHBoxLayout()
        middle.setSpacing(16)
        self.legend = QLabel()
        self.legend.setObjectName("Legend")
        self.trend_card = Card("输入趋势", "", right=self.legend)
        self.chart = BarChart()
        self.chart.setMinimumHeight(270)
        self.trend_card.body.addWidget(self.chart, 1)
        middle.addWidget(self.trend_card, 2)

        self.best_card = Card("今日之最", "点击条目查看详情")
        self.best_card.body.setContentsMargins(12, 18, 12, 10)
        self.best_card.body.setSpacing(6)
        self.best_card.header.setContentsMargins(8, 0, 8, 4)
        self.top_key_row = HighlightRow("keyboard", "最常用按键", first=True)
        self.peak_row = HighlightRow("zap", "峰值时刻")
        self.combo_row = HighlightRow("command", "最常用快捷键")
        self.symbol_row = HighlightRow("type", "最常输入的符号")
        self.least_row = HighlightRow("trend-down", "最少使用按键")
        rows = QVBoxLayout()
        rows.setSpacing(0)
        for row in (self.top_key_row, self.peak_row, self.combo_row, self.symbol_row, self.least_row):
            row.clicked.connect(self.navigate)
            rows.addWidget(row)
        rows.addStretch(1)
        self.best_card.body.addLayout(rows, 1)
        middle.addWidget(self.best_card, 1)
        self.layout_.addLayout(middle, 1)

        details = QPushButton("查看按键详情 →")
        details.setObjectName("LinkButton")
        details.setCursor(Qt.CursorShape.PointingHandCursor)
        details.clicked.connect(lambda: self.navigate.emit("keys"))
        self.composition_card = Card("按键构成", "", right=details)
        self.composition = CompositionBar()
        self.composition_card.body.addWidget(self.composition)
        self.layout_.addWidget(self.composition_card)

    def refresh(self, scope: str) -> None:
        now = datetime.now()
        label = SCOPE_LABELS[scope]
        summary = self.stats.summary(scope, now=now, include_peak=(scope == "today"))
        total = int(summary["total"])

        self.total_card.set_value(format_count(total))
        previous = self.stats.previous_total(scope, now=now)
        if previous:
            change = (total - previous) / previous
            tone = "up" if change > 0.005 else "down" if change < -0.005 else "flat"
            self.total_card.set_delta(f"{change:+.1%}", tone)
            self.total_card.set_foot(PREVIOUS_LABELS[scope])
        else:
            self.total_card.set_delta(None)
            self.total_card.set_foot("暂无可对比的上一周期数据")

        buckets = build_buckets(scope, self.stats.trend_counts(scope, now=now), now)
        self.spark.set_values([b.value for b in buckets if b.value is not None])

        minutes = int(summary["active_minutes"])
        if minutes >= 60:
            self.active_card.set_parts([(format_count(minutes // 60), "小时"), (str(minutes % 60), "分")])
        else:
            self.active_card.set_parts([(str(minutes), "分钟")])
        self.active_card.set_foot(
            f"{format_count(minutes)} 个活跃分钟 · 平均 {format_count(total / minutes)} 次/分" if minutes else "还没有活跃记录"
        )

        counts = summary["heatmap"]
        layout_name = str(self.config.get("keyboard_layout", "87")) if self.config else "87"
        layout_keys = LAYOUTS.get(layout_name, LAYOUTS["87"])
        layout_codes = {k.code for k in layout_keys}
        used = sum(1 for code, count in counts.items() if code in layout_codes and count > 0)
        layout_label = "全尺寸 104" if layout_name == "104" else "主键盘 87"
        self.kinds_card.set_value(str(summary["unique_keys"]), "种")
        self.kinds_card.set_foot(f"{layout_label} 个键中用到了 {used} 个")

        rate = float(summary["delete_rate"])
        self.delete_card.set_value(f"{rate * 100:.1f}", "%")
        self.delete_card.set_foot(f"Backspace {format_count(summary['backspace'])} · Delete {format_count(summary['delete_count'])}")
        self.delete_bar.set_value(rate * 4)

        p = palette()
        self.legend.setText(
            f'<span style="color:{p.accent};">■</span>&nbsp;按键次数&nbsp;&nbsp;&nbsp;'
            f'<span style="color:{p.text2};">┄</span>&nbsp;活跃均值'
        )
        self.trend_card.set_subtitle(f"{label} · {UNIT_LABELS[scope]}统计 · 悬停查看明细")
        self.chart.set_buckets(buckets)

        self.best_card.set_title(f"{label}之最")
        self._set_keys(self.top_key_row, summary["top_key"], "keys")
        self._refresh_peak(scope, summary)
        self._set_keys(self.combo_row, summary["top_combo"], "keys")
        self._set_keys(self.symbol_row, summary["top_symbol"], "keys")
        self._set_keys(self.least_row, summary["least_key"], "keys:least")

        self.composition_card.set_subtitle(f"{label}各类按键占总次数的比例")
        self.composition.set_items(summary["kind_breakdown"])

    @staticmethod
    def _set_keys(row: HighlightRow, item: tuple[str, int], target: str) -> None:
        name, count = item
        has_data = bool(count) and name != "-"
        row.set_keys(name if has_data else "", f"{format_count(count)} 次" if has_data else "")
        row.set_target(target if has_data else "")

    def _refresh_peak(self, scope: str, summary: dict) -> None:
        row = self.peak_row
        if scope == "today":
            row.set_title("峰值时刻")
            minute, count = summary["peak_minute"]
            if count:
                row.set_text(str(minute)[11:16], f"{format_count(count)} 次/分")
            else:
                row.set_text("—", "")
            row.set_target("")
        elif scope in ("week", "month"):
            row.set_title("最活跃的一天")
            top = self.stats.top_day_dates(scope, 1)
            if top:
                day, count = top[0]
                row.set_text(f"{day_label(day)} {weekday_label(day)}", f"{format_count(count)} 次")
            else:
                row.set_text("—", "")
            row.set_target("analysis" if top else "")
        else:
            row.set_title("最活跃的月份")
            top = self.stats.top_months(1)
            if top:
                row.set_text(top[0][0], f"{format_count(top[0][1])} 次")
            else:
                row.set_text("—", "")
            row.set_target("analysis" if top else "")
