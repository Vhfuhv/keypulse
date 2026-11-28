from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from app.settings.config import ConfigManager
from app.stats.service import StatsService
from app.ui.pages.base import SCOPE_LABELS, Page, day_label, small_unit, weekday_label
from app.ui.theme import palette, theme
from app.ui.widgets.charts import BarChart, Bucket, Sparkline
from app.ui.widgets.common import Card, Divider, IconLabel, KeyCaps, ThinBar, format_count, icon_chip, repolish
from app.ui.widgets.composition import CompositionBar
from app.ui.widgets.keyboard_heatmap import LAYOUTS


PREVIOUS_LABELS = {"today": "较昨日同时段", "week": "较上周同期", "month": "较上月同期", "year": "较去年同期"}
UNIT_LABELS = {"today": "按小时", "week": "按天", "month": "按天", "year": "按月"}
EYEBROW_PREFIX = {"today": "TODAY", "week": "THIS WEEK", "month": "THIS MONTH", "year": "THIS YEAR"}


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
        layout.setContentsMargins(8, 7, 8, 7)
        layout.setSpacing(10)
        layout.addWidget(icon_chip(icon))
        text = QVBoxLayout()
        text.setSpacing(3)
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

        # --- Hero Editorial Card: Big Count + Trend BarChart unified ---
        hero = Card()
        hero.body.setContentsMargins(24, 18, 24, 16)
        hero.body.setSpacing(0)
        hero_row = QHBoxLayout()
        hero_row.setSpacing(24)

        left = QVBoxLayout()
        left.setSpacing(6)
        self.hero_eyebrow = QLabel("TODAY")
        self.hero_eyebrow.setObjectName("Eyebrow")
        left.addWidget(self.hero_eyebrow)
        self.hero_total = QLabel("0")
        self.hero_total.setObjectName("HeroCount")
        left.addWidget(self.hero_total)

        delta_row = QHBoxLayout()
        delta_row.setSpacing(8)
        self.hero_delta = QLabel()
        self.hero_delta.setObjectName("Delta")
        self.hero_delta.hide()
        self.hero_prev = QLabel()
        self.hero_prev.setObjectName("Muted")
        delta_row.addWidget(self.hero_delta)
        delta_row.addWidget(self.hero_prev, 1)
        left.addLayout(delta_row)
        left.addSpacing(6)

        self.hero_active = QLabel()
        self.hero_active.setObjectName("RowDesc")
        self.hero_active.setWordWrap(True)
        left.addWidget(self.hero_active)
        left.addStretch(1)

        self.spark = Sparkline(width=220, height=36)
        left.addWidget(self.spark)
        hero_row.addLayout(left, 4)

        vdiv = QFrame()
        vdiv.setObjectName("VDivider")
        hero_row.addWidget(vdiv)

        right = QVBoxLayout()
        right.setSpacing(8)
        chart_header = QHBoxLayout()
        chart_header.setSpacing(10)
        self.trend_title = QLabel("输入节律")
        self.trend_title.setObjectName("CardTitle")
        self.trend_subtitle = QLabel()
        self.trend_subtitle.setObjectName("Muted")
        self.trend_peak_badge = QLabel()
        self.trend_peak_badge.setObjectName("Eyebrow")
        self.legend = QLabel()
        self.legend.setObjectName("Legend")
        chart_header.addWidget(self.trend_title)
        chart_header.addWidget(self.trend_subtitle)
        chart_header.addStretch(1)
        chart_header.addWidget(self.trend_peak_badge)
        chart_header.addSpacing(8)
        chart_header.addWidget(self.legend)
        right.addLayout(chart_header)

        self.chart = BarChart()
        self.chart.setMinimumHeight(186)
        self.chart.setMaximumHeight(210)
        right.addWidget(self.chart, 1)
        hero_row.addLayout(right, 8)

        hero.body.addLayout(hero_row)
        self.layout_.addWidget(hero)

        # --- Middle Tactile Trio ---
        trio = QHBoxLayout()
        trio.setSpacing(16)

        # Card 1: Top Keys & Combos (3D Keycaps)
        self.best_card = Card()
        self.best_card.body.setContentsMargins(18, 18, 18, 14)
        self.best_card.body.setSpacing(6)
        best_head = QHBoxLayout()
        best_head.setContentsMargins(6, 0, 6, 4)
        self.best_eyebrow = QLabel("TOP KEYS & COMBOS")
        self.best_eyebrow.setObjectName("Eyebrow")
        best_hint = QLabel("点击查看详情")
        best_hint.setObjectName("Muted")
        best_head.addWidget(self.best_eyebrow)
        best_head.addStretch(1)
        best_head.addWidget(best_hint)
        self.best_card.body.addLayout(best_head)
        self.top_key_row = HighlightRow("keyboard", "最常用按键", first=True)
        self.combo_row = HighlightRow("command", "最常用快捷键")
        self.symbol_row = HighlightRow("type", "最常输入符号")
        self.least_row = HighlightRow("trend-down", "最少使用按键")
        for row in (self.top_key_row, self.combo_row, self.symbol_row, self.least_row):
            row.clicked.connect(self.navigate)
            self.best_card.body.addWidget(row)
        self.best_card.body.addStretch(1)
        trio.addWidget(self.best_card, 5)

        # Card 2: Backspace Ratio & Peak Highlight
        self.delete_card = Card()
        self.delete_card.body.setContentsMargins(22, 18, 22, 16)
        self.delete_card.body.setSpacing(10)
        del_eye = QLabel("BACKSPACE RATIO")
        del_eye.setObjectName("Eyebrow")
        self.delete_card.body.addWidget(del_eye)
        del_val_row = QHBoxLayout()
        del_val_row.setSpacing(10)
        self.delete_big = QLabel("0.0%")
        self.delete_big.setObjectName("MetricBig")
        self.delete_health = QLabel()
        self.delete_health.setObjectName("Muted")
        del_val_row.addWidget(self.delete_big)
        del_val_row.addWidget(self.delete_health)
        del_val_row.addStretch(1)
        self.delete_card.body.addLayout(del_val_row)
        self.delete_bar = ThinBar()
        self.delete_card.body.addWidget(self.delete_bar)
        self.delete_sub = QLabel()
        self.delete_sub.setObjectName("Muted")
        self.delete_card.body.addWidget(self.delete_sub)
        self.delete_card.body.addSpacing(4)
        self.delete_card.body.addWidget(Divider())
        self.peak_row = HighlightRow("zap", "峰值时刻", first=True)
        self.peak_row.clicked.connect(self.navigate)
        self.delete_card.body.addWidget(self.peak_row)
        self.delete_card.body.addStretch(1)
        trio.addWidget(self.delete_card, 4)

        # Card 3: Streak & Keyboard Coverage
        self.streak_card = Card()
        self.streak_card.body.setContentsMargins(22, 18, 22, 16)
        self.streak_card.body.setSpacing(10)
        str_eye = QLabel("STREAK & COVERAGE")
        str_eye.setObjectName("Eyebrow")
        self.streak_card.body.addWidget(str_eye)
        self.streak_big = QLabel("—")
        self.streak_big.setObjectName("MetricBig")
        self.streak_big.setTextFormat(Qt.TextFormat.RichText)
        self.streak_card.body.addWidget(self.streak_big)
        self.streak_sub = QLabel()
        self.streak_sub.setObjectName("Muted")
        self.streak_card.body.addWidget(self.streak_sub)
        self.streak_card.body.addSpacing(4)
        self.streak_card.body.addWidget(Divider())
        cov_row = QHBoxLayout()
        self.coverage_big = QLabel("0 / 87")
        self.coverage_big.setObjectName("StatValue")
        self.coverage_big.setTextFormat(Qt.TextFormat.RichText)
        self.coverage_pct = QLabel("0%")
        self.coverage_pct.setObjectName("Eyebrow")
        cov_row.addWidget(self.coverage_big)
        cov_row.addStretch(1)
        cov_row.addWidget(self.coverage_pct)
        self.streak_card.body.addLayout(cov_row)
        self.coverage_bar = ThinBar()
        self.streak_card.body.addWidget(self.coverage_bar)
        self.streak_card.body.addStretch(1)
        links = QHBoxLayout()
        cal_link = QPushButton("年度日历 →")
        cal_link.setObjectName("LinkButton")
        cal_link.setCursor(Qt.CursorShape.PointingHandCursor)
        cal_link.clicked.connect(lambda: self.navigate.emit("analysis"))
        key_link = QPushButton("键盘热力图 →")
        key_link.setObjectName("LinkButton")
        key_link.setCursor(Qt.CursorShape.PointingHandCursor)
        key_link.clicked.connect(lambda: self.navigate.emit("keys"))
        links.addWidget(cal_link)
        links.addStretch(1)
        links.addWidget(key_link)
        self.streak_card.body.addLayout(links)
        trio.addWidget(self.streak_card, 4)

        self.layout_.addLayout(trio)

        # --- Bottom Multi-Color Composition Card ---
        details = QPushButton("查看按键详情 →")
        details.setObjectName("LinkButton")
        details.setCursor(Qt.CursorShape.PointingHandCursor)
        details.clicked.connect(lambda: self.navigate.emit("keys"))
        self.composition_card = Card("按键构成", "", right=details)
        self.composition = CompositionBar()
        self.composition_card.body.addWidget(self.composition)
        self.layout_.addWidget(self.composition_card)
        theme().changed.connect(self._update_legend)
        self._update_legend()

    def _update_legend(self, _palette=None) -> None:
        p = palette()
        self.legend.setText(
            f'<span style="color:{p.accent};">■</span>&nbsp;按键&nbsp;&nbsp;'
            f'<span style="color:{p.text2};">┄</span>&nbsp;均值'
        )

    def refresh(self, scope: str) -> None:
        now = datetime.now()
        label = SCOPE_LABELS[scope]
        summary = self.stats.summary(scope, now=now, include_peak=(scope == "today"))
        total = int(summary["total"])

        # Hero left
        date_tag = f"{now.month}月{now.day}日 {weekday_label(now)}" if scope == "today" else label
        self.hero_eyebrow.setText(f"{EYEBROW_PREFIX[scope]} · {date_tag}")
        self.hero_total.setText(format_count(total))
        previous = self.stats.previous_total(scope, now=now)
        if previous:
            change = (total - previous) / previous
            tone = "up" if change > 0.005 else "down" if change < -0.005 else "flat"
            arrow = "↑" if change > 0.005 else "↓" if change < -0.005 else "·"
            self.hero_delta.setText(f"{arrow} {change:+.1%}")
            self.hero_delta.setProperty("tone", tone)
            repolish(self.hero_delta)
            self.hero_delta.show()
            self.hero_prev.setText(PREVIOUS_LABELS[scope])
        else:
            self.hero_delta.hide()
            self.hero_prev.setText("暂无可对比的上一周期数据")

        minutes = int(summary["active_minutes"])
        if minutes >= 60:
            dur = f"{format_count(minutes // 60)} 小时 {minutes % 60} 分"
        else:
            dur = f"{minutes} 分钟"
        self.hero_active.setText(
            f"活跃 {dur} · 均速 {format_count(total / minutes)} 次/分" if minutes else "还没有活跃记录"
        )

        # Hero right chart
        series = self.stats.trend_counts(scope, now=now)
        buckets = build_buckets(scope, series, now)
        self.spark.set_values([b.value for b in buckets if b.value is not None])
        self.trend_subtitle.setText(f"{label} · {UNIT_LABELS[scope]}统计 · 悬停查看明细")
        best_bucket = max((b for b in buckets if b.value), key=lambda b: b.value or 0, default=None)
        self.trend_peak_badge.setText(
            f"PEAK {format_count(best_bucket.value)}" if best_bucket and best_bucket.value else ""
        )
        self._update_legend()
        self.chart.set_buckets(buckets)

        # Card 1: Top Keys & Combos
        self.best_eyebrow.setText(f"{label}之最 · TOP KEYS")
        self._set_keys(self.top_key_row, summary["top_key"], "keys")
        self._set_keys(self.combo_row, summary["top_combo"], "keys")
        self._set_keys(self.symbol_row, summary["top_symbol"], "keys")
        self._set_keys(self.least_row, summary["least_key"], "keys:least")

        # Card 2: Backspace ratio & peak
        rate = float(summary["delete_rate"])
        self.delete_big.setText(f"{rate * 100:.1f}%")
        if total == 0:
            self.delete_health.setText("暂无记录")
        elif rate < 0.10:
            self.delete_health.setText("健康区间 (<10%)")
        elif rate < 0.16:
            self.delete_health.setText("中等删改")
        else:
            self.delete_health.setText("删改偏高")
        self.delete_bar.set_value(rate * 4)
        self.delete_sub.setText(
            f"Backspace {format_count(summary['backspace'])} · Delete {format_count(summary['delete_count'])}"
        )
        self._refresh_peak(scope, summary)

        # Card 3: Streak & Coverage
        records = self.stats.streaks_and_records(now.date())
        cur_streak = records["current_streak"]
        max_streak = records["longest_streak"]
        if max_streak:
            self.streak_big.setText(small_unit(str(cur_streak), "天连续", 14))
            best_day = records["best_day"]
            best_hint = f" · 单日最高 {format_count(best_day[1])}" if best_day else ""
            self.streak_sub.setText(f"历史最长 {max_streak} 天{best_hint}")
        else:
            self.streak_big.setText("—")
            self.streak_sub.setText("开始输入后自动记录连续天数")

        counts = summary["heatmap"]
        layout_name = str(self.config.get("keyboard_layout", "87")) if self.config else "87"
        layout_keys = LAYOUTS.get(layout_name, LAYOUTS["87"])
        layout_codes = {k.code for k in layout_keys}
        used = sum(1 for code, count in counts.items() if code in layout_codes and count > 0)
        total_keys = len(layout_keys)
        cov_ratio = used / total_keys if total_keys else 0.0
        self.coverage_big.setText(small_unit(f"{used}", f"/ {total_keys} 键", 13))
        self.coverage_pct.setText(f"{cov_ratio * 100:.0f}%")
        self.coverage_bar.set_value(cov_ratio)

        # Bottom composition
        self.composition_card.set_subtitle(f"{label}各类按键占总次数的比例")
        self.composition.set_items(summary["kind_breakdown"])

    @staticmethod
    def _set_keys(row: HighlightRow, item: tuple[str, int], target: str) -> None:
        name, count = item
        has_data = bool(count) and bool(name)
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
