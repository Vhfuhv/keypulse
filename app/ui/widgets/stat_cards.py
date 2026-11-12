from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.ui.theme import palette
from app.ui.widgets.common import icon_chip, repolish


class KpiCard(QFrame):
    """Headline number with an icon, a caption row and optional extras."""

    def __init__(self, icon: str, title: str, right: QWidget | None = None) -> None:
        super().__init__()
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(0)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(icon_chip(icon))
        self.title = QLabel(title)
        self.title.setObjectName("KpiLabel")
        top.addWidget(self.title)
        top.addStretch(1)
        if right is not None:
            top.addWidget(right, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)
        layout.addSpacing(12)

        self.value = QLabel("0")
        self.value.setObjectName("KpiValue")
        self.value.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.value)
        layout.addSpacing(6)

        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.delta = QLabel()
        self.delta.setObjectName("Delta")
        self.delta.hide()
        foot.addWidget(self.delta)
        self.foot = QLabel()
        self.foot.setObjectName("KpiFoot")
        self.foot.setWordWrap(True)
        foot.addWidget(self.foot, 1)
        layout.addLayout(foot)
        self.extra = QVBoxLayout()
        self.extra.setContentsMargins(0, 10, 0, 0)
        layout.addLayout(self.extra)
        layout.addStretch(1)

    def set_value(self, value: str, unit: str = "") -> None:
        """``unit`` is rendered smaller next to the number, e.g. 8.9 %."""
        if unit:
            p = palette()
            value = f'{value}<span style="font-size:14px; font-weight:500; color:{p.text2};">&nbsp;{unit}</span>'
        self.value.setText(value)

    def set_parts(self, parts: list[tuple[str, str]]) -> None:
        """Mixed big/small text, e.g. [("2", "小时"), ("14", "分")]."""
        p = palette()
        html = "".join(
            f'{big}<span style="font-size:14px; font-weight:500; color:{p.text2};">&nbsp;{small}&nbsp;</span>'
            for big, small in parts
        )
        self.value.setText(html)

    def set_foot(self, text: str) -> None:
        self.foot.setText(text)

    def set_delta(self, text: str | None, tone: str = "flat") -> None:
        if text is None:
            self.delta.hide()
            return
        self.delta.setText(text)
        self.delta.setProperty("tone", tone)
        repolish(self.delta)
        self.delta.show()
