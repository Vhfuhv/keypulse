from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.stats.service import StatsService
from app.ui.pages.base import WEEKDAYS, Page, day_label, small_unit, weekday_label
from app.ui.widgets.calendar_heatmap import YearCalendar
from app.ui.widgets.common import Card, Segmented, format_count
from app.ui.widgets.punch_card import PunchCard
from app.ui.widgets.rank_list import RankList, RankRow


DAY_RANGES = [("week", "本周"), ("month", "本月"), ("year", "本年")]
PUNCH_RANGES = [("28", "近 4 周"), ("90", "近 3 个月"), ("year", "本年")]


class StatItem(QWidget):
    def __init__(self, title: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 2, 12, 6)
        layout.setSpacing(3)
        self.title = QLabel(title)
        self.title.setObjectName("StatTitle")
        self.value = QLabel("—")
        self.value.setObjectName("StatValue")
        layout.addWidget(self.title)
        layout.addWidget(self.value)

    def set_value(self, html: str) -> None:
        self.value.setText(html)


class VerticalDivider(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("VDivider")
        self.setFixedWidth(1)


def longest_streak(days: list[date]) -> int:
    best = run = 0
    previous: date | None = None
    for day in sorted(days):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        best = max(best, run)
        previous = day
    return best


class AnalysisPage(Page):
    def __init__(self, stats: StatsService) -> None:
        super().__init__()
        self.stats = stats
        self.day_range = "week"

        self.calendar_card = Card("年度输入日历", "每一格是一天，颜色越深当天按键越多")
        stats_row = QHBoxLayout()
        stats_row.setSpacing(0)
        self.total_item = StatItem("年度总计")
        self.days_item = StatItem("活跃天数 · 日均")
        self.streak_item = StatItem("最长连续记录")
        self.weekday_item = StatItem("最勤奋的一天")
        for index, item in enumerate((self.total_item, self.days_item, self.streak_item, self.weekday_item)):
            if index:
                stats_row.addWidget(VerticalDivider())
            else:
                item.layout().setContentsMargins(0, 2, 12, 6)
            stats_row.addWidget(item, 1)
        self.calendar_card.body.addLayout(stats_row)
        self.calendar = YearCalendar()
        self.calendar_card.body.addWidget(self.calendar)
        self.layout_.addWidget(self.calendar_card)

        self.punch_range = "28"
        self.punch_switch = Segmented(PUNCH_RANGES, self.punch_range, small=True)
        self.punch_switch.changed.connect(self._set_punch_range)
        self.punch_card = Card("输入时段分布", "", right=self.punch_switch)
        self.punch = PunchCard()
        self.punch_card.body.addWidget(self.punch)
        self.layout_.addWidget(self.punch_card)

        lists = QHBoxLayout()
        lists.setSpacing(16)
        self.range_switch = Segmented(DAY_RANGES, self.day_range, small=True)
        self.range_switch.changed.connect(self._set_day_range)
        self.days_card = Card("最活跃的日子", "", right=self.range_switch)
        self.days_list = RankList(label_width=170, badges=True, empty_text="这段时间还没有记录")
        self.days_card.body.addWidget(self.days_list)
        self.days_card.body.addStretch(1)
        lists.addWidget(self.days_card, 1)

        self.months_card = Card("月度对比", "")
        self.months_list = RankList(label_width=190, empty_text="今年还没有记录")
        self.months_card.body.addWidget(self.months_list)
        self.months_card.body.addStretch(1)
        lists.addWidget(self.months_card, 1)
        self.layout_.addLayout(lists)
        self.layout_.addStretch(1)

    def _set_day_range(self, value: str) -> None:
        self.day_range = value
        self._refresh_days()

    def _set_punch_range(self, value: str) -> None:
        self.punch_range = value
        self._refresh_punch()

    def _refresh_punch(self) -> None:
        days = None if self.punch_range == "year" else int(self.punch_range)
        self.punch.set_grid(self.stats.weekday_hour_counts(days))
        caption = dict(PUNCH_RANGES)[self.punch_range]
        peak = self.punch.peak()
        if peak:
            day, hour, _total = peak
            text = f"{caption} · 最常在{WEEKDAYS[day]} {hour:02d}:00 – {hour + 1:02d}:00 输入"
        else:
            text = f"{caption} · 还没有记录"
        self.punch_card.set_subtitle(text)

    def refresh(self, scope: str) -> None:
        today = date.today()
        year = today.year
        counts = self.stats.calendar_counts(year)
        first = self.stats.first_record_day()
        first_day = date.fromisoformat(first) if first else None
        self.calendar_card.set_title(f"{year} 年输入日历")
        self.calendar.set_data(year, counts, today, first_day)

        active = {date.fromisoformat(day): total for day, total in counts.items() if total > 0}
        total = sum(active.values())
        self.total_item.set_value(small_unit(format_count(total), "次"))
        if active:
            avg = total / len(active)
            self.days_item.set_value(f"{small_unit(str(len(active)), '天')}&nbsp;·&nbsp;{format_count(avg)}")
            self.streak_item.set_value(small_unit(str(longest_streak(list(active))), "天"))
            by_weekday: dict[int, list[int]] = {}
            for day, value in active.items():
                by_weekday.setdefault(day.weekday(), []).append(value)
            averages = {wd: sum(v) / len(v) for wd, v in by_weekday.items()}
            best = max(averages, key=averages.get)
            self.weekday_item.set_value(small_unit(WEEKDAYS[best], f"平均 {format_count(averages[best])} 次", 12))
        else:
            for item in (self.days_item, self.streak_item, self.weekday_item):
                item.set_value("—")

        self._refresh_days()
        self._refresh_punch()

        months = self.stats.month_stats(year)
        best_month = max(months, key=lambda m: m[1])[0] if months else None
        self.months_card.set_subtitle(f"{year} 年 · 按月份顺序，最高的月份高亮")
        self.months_list.set_rows([
            RankRow(
                f"{month} 月",
                month_total,
                sub=f"{days} 天 · 日均 {format_count(month_total / days)}",
                highlight=month == best_month,
                tip=f"{year} 年 {month} 月",
            )
            for month, month_total, days in months
        ])

    def _refresh_days(self) -> None:
        today = date.today()
        if self.day_range == "week":
            start = today - timedelta(days=today.weekday())
            caption = f"{day_label(start)} – {day_label(start + timedelta(days=6))}"
        elif self.day_range == "month":
            caption = f"{today.month} 月"
        else:
            caption = f"{today.year} 年"
        self.days_card.set_subtitle(f"{caption} · 按当天按键总数排行")
        rows = []
        for day, total in self.stats.top_day_dates(self.day_range, 8):
            rows.append(RankRow(
                day_label(day),
                total,
                sub=weekday_label(day),
                tag="今天" if day.date() == today else "",
                tip=f"{day_label(day)} {weekday_label(day)}",
            ))
        self.days_list.set_rows(rows)
