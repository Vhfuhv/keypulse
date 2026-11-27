"""Lightweight modal showing 24h trend and top keys/combos for a single day."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from app.ui.pages.base import WEEKDAYS, small_unit
from app.ui.widgets.charts import BarChart, Bucket
from app.ui.widgets.common import Card, format_count
from app.ui.widgets.rank_list import RankList, RankRow


class DayDetailDialog(QDialog):
    def __init__(self, detail: dict, parent=None) -> None:
        super().__init__(parent)
        day: date = detail["day"]
        self.setWindowTitle(f"{day.year} 年 {day.month} 月 {day.day} 日 · 输入详情")
        self.resize(740, 560)
        self.setMinimumSize(620, 480)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        # Header + summary metrics
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(f"{day.year} 年 {day.month} 月 {day.day} 日 {WEEKDAYS[day.weekday()]}")
        title.setObjectName("PageTitle")
        total = int(detail["total"])
        minutes = int(detail["active_minutes"])
        peak_min, peak_cnt = detail["peak_minute"]
        avg_kpm = format_count(total / minutes) if minutes else "0"
        peak_desc = f"峰值 {str(peak_min)[11:16]} ({format_count(peak_cnt)} 次/分)" if peak_cnt else "无峰值记录"
        subtitle = QLabel(f"共 {format_count(total)} 次 · 活跃 {format_count(minutes)} 分钟 · 平均 {avg_kpm} 次/分 · {peak_desc}")
        subtitle.setObjectName("PageSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        close_btn = QPushButton("关闭")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        header.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        # 24-hour trend chart
        chart_card = Card("全天输入分布", "按小时统计 · 悬停查看明细")
        chart = BarChart()
        chart.setMinimumHeight(210)
        buckets = [
            Bucket(
                f"{hour:02d}:00" if hour % 3 == 0 else "",
                f"{day.month}月{day.day}日 {hour:02d}:00 – {hour:02d}:59",
                value,
            )
            for hour, (_, value) in enumerate(detail["hourly"])
        ]
        chart.set_buckets(buckets)
        chart_card.body.addWidget(chart)
        root.addWidget(chart_card, 1)

        # Top 5 keys & combos
        bottom = QHBoxLayout()
        bottom.setSpacing(14)
        keys_card = Card("当天最常用按键", "Top 5")
        keys_list = RankList(label_width=110, empty_text="当天没有按键记录")
        keys_list.set_rows([RankRow(name, count, keycaps=True) for name, count in detail["top_keys"]])
        keys_card.body.addWidget(keys_list)
        keys_card.body.addStretch(1)
        bottom.addWidget(keys_card, 1)

        combos_card = Card("当天最常用快捷键", "Top 5")
        combos_list = RankList(label_width=150, empty_text="当天没有快捷键记录")
        combos_list.set_rows([RankRow(name, count, keycaps=True) for name, count in detail["top_combos"]])
        combos_card.body.addWidget(combos_list)
        combos_card.body.addStretch(1)
        bottom.addWidget(combos_card, 1)
        root.addLayout(bottom)
