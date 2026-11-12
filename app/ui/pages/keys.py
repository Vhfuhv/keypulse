from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout

from app.stats.service import StatsService
from app.ui.pages.base import SCOPE_LABELS, Page, merge_by_label
from app.ui.widgets.common import Card, Segmented, format_count
from app.ui.widgets.keyboard_heatmap import LAYOUT_87, LAYOUT_CODES, HeatLegend, KeyboardHeatmap
from app.ui.widgets.rank_list import RankList, RankRow


class KeysPage(Page):
    def __init__(self, stats: StatsService) -> None:
        super().__init__()
        self.stats = stats
        self.order = "most"
        self.scope = "today"

        self.heat_card = Card("键盘热力图", "", right=HeatLegend())
        self.heatmap = KeyboardHeatmap()
        self.heat_card.body.addWidget(self.heatmap)
        self.layout_.addWidget(self.heat_card)

        row = QHBoxLayout()
        row.setSpacing(16)
        self.order_switch = Segmented([("most", "最常用"), ("least", "最少用")], self.order, small=True)
        self.order_switch.changed.connect(self.set_order)
        self.keys_card = Card("按键排行", "", right=self.order_switch)
        self.keys_list = RankList(label_width=110)
        self.unused_note = QLabel()
        self.unused_note.setObjectName("Note")
        self.unused_note.setWordWrap(True)
        self.keys_card.body.addWidget(self.keys_list)
        self.keys_card.body.addWidget(self.unused_note)
        self.keys_card.body.addStretch(1)

        self.combos_card = Card("快捷键排行", "同时按下的组合键次数")
        self.combos_list = RankList(label_width=160)
        self.combos_card.body.addWidget(self.combos_list)
        self.combos_card.body.addStretch(1)

        self.symbols_card = Card("符号推断", "根据 Shift + 数字/符号键推断，仅供参考")
        self.symbols_list = RankList(label_width=80)
        self.symbols_card.body.addWidget(self.symbols_list)
        self.symbols_card.body.addStretch(1)

        row.addWidget(self.keys_card, 1)
        right = QVBoxLayout()
        right.setSpacing(16)
        right.addWidget(self.combos_card)
        right.addWidget(self.symbols_card, 1)
        row.addLayout(right, 1)
        self.layout_.addLayout(row)
        self.layout_.addStretch(1)

    def set_order(self, order: str) -> None:
        self.order = order
        self.order_switch.set_value(order)
        self._refresh_keys()

    def refresh(self, scope: str) -> None:
        self.scope = scope
        label = SCOPE_LABELS[scope]
        counts = self.stats.heatmap_counts(scope)
        total = sum(counts.values())
        used = sum(1 for code, count in counts.items() if code in LAYOUT_CODES and count > 0)
        self.heat_card.set_subtitle(f"ANSI 87 · {label}共 {format_count(total)} 次 · 用到了 {used} 个键")
        self.heatmap.set_counts(counts)
        self._unused = len(LAYOUT_87) - used
        self._refresh_keys()
        self.combos_list.set_rows([RankRow(name, count, keycaps=True) for name, count in self.stats.top_combos(scope, 8)])
        self.symbols_list.set_rows([
            RankRow(symbol, count, keycaps=True, tip=f"符号 {symbol}") for symbol, count in self.stats.top_symbols(scope, 6)
        ])

    def _refresh_keys(self) -> None:
        label = SCOPE_LABELS[self.scope]
        merged = merge_by_label(self.stats.top_keys(self.scope, 500))
        if self.order == "most":
            rows = merged[:10]
            self.keys_card.set_subtitle(f"{label}使用最多的 10 个键")
        else:
            rows = list(reversed(merged))[:10]
            self.keys_card.set_subtitle("用过但次数最少的 10 个键")
        self.keys_list.set_rows([RankRow(name, count, keycaps=True) for name, count in rows])
        unused = getattr(self, "_unused", 0)
        show_note = self.order == "least" and bool(merged) and unused > 0
        self.unused_note.setText(f"另有 {unused} 个键{label}一次也没按过" if show_note else "")
        self.unused_note.setVisible(show_note)
