from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.settings.config import ConfigManager
from app.stats.ergonomics import ergonomic_breakdown
from app.stats.service import StatsService
from app.ui.pages.base import SCOPE_LABELS, Page
from app.ui.widgets.common import Card, Segmented, format_count
from app.ui.widgets.ergonomics import ErgonomicPanel
from app.ui.widgets.keyboard_heatmap import LAYOUTS, HeatLegend, KeyboardHeatmap
from app.ui.widgets.rank_list import RankList, RankRow


LAYOUT_NAMES = {"87": "ANSI 87", "104": "全尺寸 104"}


class KeysPage(Page):
    def __init__(self, stats: StatsService, config: ConfigManager | None = None) -> None:
        super().__init__()
        self.stats = stats
        self.config = config
        self.order = "most"
        self.scope = "today"
        self._unused = 0
        self._counts: dict[str, int] = {}
        layout = str(config.get("keyboard_layout", "87")) if config else "87"
        self.layout_name = layout if layout in LAYOUTS else "87"

        header = QWidget()
        header.setObjectName("Transparent")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)
        self.heat_legend = HeatLegend()
        header_layout.addWidget(self.heat_legend)
        self.mode_switch = Segmented([("heat", "热度"), ("finger", "指法")], "heat", small=True)
        self.mode_switch.changed.connect(self.set_heatmap_mode)
        header_layout.addWidget(self.mode_switch)
        self.layout_switch = Segmented([("87", "87 键"), ("104", "104 键")], self.layout_name, small=True)
        self.layout_switch.changed.connect(self.set_keyboard_layout)
        header_layout.addWidget(self.layout_switch)
        self.heat_card = Card("键盘热力图", "", right=header)
        self.heatmap = KeyboardHeatmap(self.layout_name)
        self.heat_card.body.addWidget(self.heatmap)
        self.layout_.addWidget(self.heat_card)

        self.ergo_card = Card("左右手与手指负荷", "按标准盲打指法估算，仅供参考")
        self.ergo_panel = ErgonomicPanel()
        self.ergo_card.body.addWidget(self.ergo_panel)
        self.layout_.addWidget(self.ergo_card)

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

    def set_heatmap_mode(self, mode: str) -> None:
        self.heatmap.set_mode(mode)
        self.heat_legend.setVisible(mode == "heat")

    def set_keyboard_layout(self, name: str) -> None:
        if name not in LAYOUTS or name == self.layout_name:
            return
        self.layout_name = name
        self.layout_switch.set_value(name)
        if self.config:
            self.config.set("keyboard_layout", name)
        self.heatmap.set_layout(name)
        self._apply_heatmap_counts()

    def _apply_heatmap_counts(self) -> None:
        label = SCOPE_LABELS[self.scope]
        keys = LAYOUTS[self.layout_name]
        codes = {key.code for key in keys}
        total = sum(self._counts.values())
        used = sum(1 for code, count in self._counts.items() if code in codes and count > 0)
        self.heat_card.set_subtitle(
            f"{LAYOUT_NAMES[self.layout_name]} · {label}共 {format_count(total)} 次 · 用到了 {used} 个键"
        )
        self.heatmap.set_counts(self._counts)
        ergo = ergonomic_breakdown(self._counts)
        self.ergo_panel.set_data(ergo)
        busiest = ergo["busiest"]
        if busiest:
            self.ergo_card.set_subtitle(
                f"按标准盲打指法估算，仅供参考 · 最高负荷：{busiest.label} ({busiest.share * 100:.1f}%)"
            )
        else:
            self.ergo_card.set_subtitle("按标准盲打指法估算，仅供参考")
        self._unused = len(keys) - used
        show_note = self.order == "least" and bool(self.keys_list.rows) and self._unused > 0
        self.unused_note.setText(f"另有 {self._unused} 个键{label}一次也没按过" if show_note else "")
        self.unused_note.setVisible(show_note)

    def refresh(self, scope: str) -> None:
        self.scope = scope
        self._counts = self.stats.heatmap_counts(scope)
        self._apply_heatmap_counts()
        self._refresh_keys()
        self.combos_list.set_rows([RankRow(name, count, keycaps=True) for name, count in self.stats.top_combos(scope, 8)])
        self.symbols_list.set_rows([
            RankRow(symbol, count, keycaps=True, tip=f"符号 {symbol}") for symbol, count in self.stats.top_symbols(scope, 6)
        ])

    def _refresh_keys(self) -> None:
        label = SCOPE_LABELS[self.scope]
        if self.order == "most":
            rows = self.stats.top_keys(self.scope, 10)
            self.keys_card.set_subtitle(f"{label}使用最多的 10 个键")
        else:
            rows = self.stats.least_keys(self.scope, 10)
            self.keys_card.set_subtitle("用过但次数最少的 10 个键")
        self.keys_list.set_rows([RankRow(name, count, keycaps=True) for name, count in rows])
        show_note = self.order == "least" and bool(rows) and self._unused > 0
        self.unused_note.setText(f"另有 {self._unused} 个键{label}一次也没按过" if show_note else "")
        self.unused_note.setVisible(show_note)
