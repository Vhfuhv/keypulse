from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QConicalGradient, QDesktopServices, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QColorDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.settings import autostart
from app.settings.config import ConfigManager
from app.ui.icons import line_icon
from app.ui.pages.base import SCOPE_LABELS, Page
from app.ui.theme import ACCENT_PRESETS, THEME_SCHEMES, SchemeSpec, mix, palette, theme
from app.ui.widgets.common import ComboBox, Divider, IconLabel, Segmented, ToggleSwitch, pixel_font, repolish


RETENTION_OPTIONS = [("3 个月", 90), ("6 个月", 180), ("1 年", 365), ("2 年", 730), ("永久保留", 0)]
THEME_OPTIONS = [("light", "浅色"), ("dark", "深色"), ("system", "跟随系统")]
WORK_OPTIONS = [25, 30, 40, 45, 50, 60, 75, 90, 120]
REST_OPTIONS = [2, 3, 5, 10, 15]


class SchemeCard(QAbstractButton):
    """Tactile mini-preview button for one of the four built-in colour schemes."""

    def __init__(self, spec: SchemeSpec) -> None:
        super().__init__()
        self.spec = spec
        self.setCheckable(True)
        self.setFixedHeight(78)
        self.setMinimumWidth(130)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{spec.name}\n{spec.subtitle}")
        theme().changed.connect(self._on_theme_changed)

    def _on_theme_changed(self, _palette=None) -> None:
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = palette()
        spec = self.spec
        base = spec.dark if pal.dark else spec.light
        accent = QColor(spec.dark_accent if pal.dark else spec.default_accent)
        peak = QColor((spec.peak_dark if pal.dark else spec.peak_light) or accent.name())
        surface = QColor(base["surface"])
        bg = QColor(base["bg"])

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(1.5, 1.5, self.width() - 3.0, self.height() - 3.0)
        border_pen = QPen(pal.c("text"), 2.0) if self.isChecked() else QPen(QColor(base["border_strong"]), 1.0)
        painter.setPen(border_pen)
        painter.setBrush(bg)
        painter.drawRoundedRect(outer, 11, 11)

        # Mini card preview strip at top
        preview = QRectF(9, 9, self.width() - 18, 26)
        painter.setPen(QPen(QColor(base["border"]), 1))
        painter.setBrush(surface)
        painter.drawRoundedRect(preview, 6, 6)

        # Mini brand mark + two faint lines on the left
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawRoundedRect(QRectF(preview.left() + 6, preview.top() + 7, 12, 12), 3.5, 3.5)
        painter.setBrush(QColor(base["border_strong"]))
        painter.drawRoundedRect(QRectF(preview.left() + 23, preview.top() + 9, 26, 3), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(preview.left() + 23, preview.top() + 14.5, 18, 2.5), 1.25, 1.25)

        # Mini 4-bar chart on the right (tallest bar uses scheme peak colour)
        soft_bar = mix(accent, surface, 0.48)
        heights = (6.0, 10.0, 15.0, 8.5)
        bar_w = 5.0
        gap = 3.0
        start_x = preview.right() - 7 - len(heights) * bar_w - (len(heights) - 1) * gap
        base_y = preview.bottom() - 5
        for idx, bh in enumerate(heights):
            painter.setBrush(peak if idx == 2 else soft_bar)
            painter.drawRoundedRect(QRectF(start_x + idx * (bar_w + gap), base_y - bh, bar_w, bh), 1.5, 1.5)

        # Title + subtitle
        title_font = pixel_font(self.font(), 12, QFont.Weight.DemiBold)
        sub_font = pixel_font(self.font(), 10)
        painter.setFont(title_font)
        painter.setPen(QColor(base["text"]))
        text_w = self.width() - 20
        painter.drawText(QRectF(10, 40, text_w, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, spec.name)

        painter.setFont(sub_font)
        painter.setPen(QColor(base["muted"]))
        elided_sub = QFontMetricsF(sub_font).elidedText(spec.subtitle, Qt.TextElideMode.ElideRight, text_w)
        painter.drawText(QRectF(10, 56, text_w, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided_sub)


class AccentSwatch(QAbstractButton):
    """Round colour button; ``color=None`` is the custom-colour picker."""

    def __init__(self, color: str | None, name: str) -> None:
        super().__init__()
        self.color = color
        self.setCheckable(True)
        self.setFixedSize(30, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{name}\n{color}" if color else "自定义颜色")
        theme().changed.connect(self._on_theme_changed)

    def _on_theme_changed(self, _palette=None) -> None:
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        pal = palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        if self.isChecked():
            painter.setPen(QPen(pal.c("text"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, 13, 13)
        painter.setPen(Qt.PenStyle.NoPen)
        if self.color:
            painter.setPen(QPen(pal.c("border_strong"), 1))
            painter.setBrush(QColor(self.color))
            painter.drawEllipse(center, 9.5, 9.5)
            return
        gradient = QConicalGradient(center, 90)
        for stop, color in enumerate(("#F43F5E", "#F59E0B", "#EAB308", "#22C55E", "#06B6D4", "#3B82F6", "#8B5CF6", "#F43F5E")):
            gradient.setColorAt(stop / 7, QColor(color))
        painter.setBrush(gradient)
        painter.drawEllipse(center, 10, 10)
        painter.setBrush(QColor(pal.accent_base) if self.isChecked() else pal.c("surface"))
        painter.drawEllipse(center, 6.5, 6.5)
        if not self.isChecked():
            painter.setPen(QPen(pal.c("text"), 1.5))
            painter.drawLine(QPointF(center.x() - 3, center.y()), QPointF(center.x() + 3, center.y()))
            painter.drawLine(QPointF(center.x(), center.y() - 3), QPointF(center.x(), center.y() + 3))


class SettingsSection(QFrame):
    def __init__(self, title: str, danger: bool = False) -> None:
        super().__init__()
        self.setObjectName("Card")
        if danger:
            self.setProperty("danger", True)
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(20, 6, 20, 6)
        self.layout_.setSpacing(0)
        heading = QLabel(title)
        heading.setObjectName("SectionLabel")
        if danger:
            heading.setProperty("danger", True)
        heading.setContentsMargins(0, 10, 0, 4)
        self.layout_.addWidget(heading)
        self._rows = 0

    def add_row(self, title: str, description: str, *controls: QWidget, extra: QWidget | None = None) -> QWidget:
        if self._rows:
            self.layout_.addWidget(Divider())
        self._rows += 1
        row = QWidget()
        row.setObjectName("Transparent")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 14, 0, 14)
        layout.setSpacing(16)
        text = QVBoxLayout()
        text.setSpacing(3)
        title_label = QLabel(title)
        title_label.setObjectName("RowTitle")
        text.addWidget(title_label)
        if description:
            desc = QLabel(description)
            desc.setObjectName("RowDesc")
            desc.setWordWrap(True)
            text.addWidget(desc)
        if extra is not None:
            text.addSpacing(6)
            text.addWidget(extra)
        layout.addLayout(text, 1)
        for control in controls:
            layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        self.layout_.addWidget(row)
        return row


class SettingsPage(Page):
    export_requested = Signal(str, str)  # kind, scope
    backup_requested = Signal()
    import_requested = Signal()
    clear_today_requested = Signal()
    clear_all_requested = Signal()
    quit_requested = Signal()
    retention_changed = Signal(int)
    reminder_settings_changed = Signal()
    reminder_preview_requested = Signal()

    def __init__(self, config: ConfigManager) -> None:
        super().__init__()
        self.config = config
        column = QVBoxLayout()
        column.setSpacing(16)

        note = QFrame()
        note.setObjectName("PrivacyNote")
        note_layout = QHBoxLayout(note)
        note_layout.setContentsMargins(16, 14, 16, 14)
        note_layout.setSpacing(12)
        note_layout.addWidget(IconLabel("shield", 20, "good"), 0, Qt.AlignmentFlag.AlignTop)
        note_text = QVBoxLayout()
        note_text.setSpacing(3)
        note_title = QLabel("数据只保存在这台电脑上")
        note_title.setObjectName("NoteTitle")
        note_body = QLabel("KeyPulse 只记录按分钟汇总的按键次数、快捷键次数和少量符号推断；不记录输入的文字、窗口标题、应用名称或剪贴板内容。")
        note_body.setObjectName("NoteText")
        note_body.setWordWrap(True)
        note_text.addWidget(note_title)
        note_text.addWidget(note_body)
        note_layout.addLayout(note_text, 1)
        column.addWidget(note)

        record = SettingsSection("记录")
        self.auto_start = ToggleSwitch(not bool(config.get("start_paused", False)))
        self.auto_start.toggled.connect(lambda on: config.set("start_paused", not on))
        record.add_row("启动后自动开始记录", "关闭后，软件启动时处于暂停状态", self.auto_start)
        self.retention = ComboBox()
        for text, days in RETENTION_OPTIONS:
            self.retention.addItem(text, days)
        index = self.retention.findData(int(config.get("retention_days", 365)))
        self.retention.setCurrentIndex(index if index >= 0 else 2)
        self.retention.currentIndexChanged.connect(lambda _i: self.retention_changed.emit(int(self.retention.currentData())))
        record.add_row("数据保留时长", "超过这个时长的记录会被自动清理", self.retention)
        column.addWidget(record)

        startup = SettingsSection("启动与托盘")
        self.login_start = ToggleSwitch(autostart.is_enabled())
        self.login_start.toggled.connect(self._set_login_start)
        self.login_tray_only = ToggleSwitch(bool(config.get("autostart_tray_only", True)))
        self.login_tray_only.toggled.connect(self._set_login_tray_only)
        self.login_tray_only.setEnabled(self.login_start.isChecked())
        if autostart.supported():
            startup.add_row("开机时自动启动", "登录 Windows 后自动运行 KeyPulse，不需要管理员权限", self.login_start)
            startup.add_row("开机启动时不打开窗口", "只在系统托盘里安静运行，需要时再点托盘图标打开", self.login_tray_only)
        self.close_to_tray = ToggleSwitch(bool(config.get("close_to_tray", True)))
        self.close_to_tray.toggled.connect(lambda on: config.set("close_to_tray", on))
        startup.add_row("关闭窗口时最小化到托盘", "在后台继续记录，可从系统托盘重新打开；关闭后点 ✕ 会直接退出", self.close_to_tray)
        column.addWidget(startup)

        rest = SettingsSection("休息提醒")
        self.break_switch = ToggleSwitch(bool(config.get("break_reminder", True)))
        self.break_switch.toggled.connect(lambda on: self._save_break("break_reminder", on))
        rest.add_row("连续输入时提醒我休息", "通过系统通知提醒，不会打断正在进行的输入", self.break_switch)
        self.work_minutes = self._minutes_combo(WORK_OPTIONS, int(config.get("break_work_minutes", 50)))
        self.work_minutes.currentIndexChanged.connect(
            lambda _i: self._save_break("break_work_minutes", int(self.work_minutes.currentData()))
        )
        rest.add_row("连续输入多久后提醒", "持续输入达到这个时长时发出提醒；继续输入会按同样间隔再次提醒", self.work_minutes)
        self.rest_minutes = self._minutes_combo(REST_OPTIONS, int(config.get("break_rest_minutes", 5)))
        self.rest_minutes.currentIndexChanged.connect(
            lambda _i: self._save_break("break_rest_minutes", int(self.rest_minutes.currentData()))
        )
        preview = QPushButton("预览提醒")
        preview.setCursor(Qt.CursorShape.PointingHandCursor)
        preview.clicked.connect(self.reminder_preview_requested)
        self.preview_button = preview
        self._sync_break_controls()
        rest.add_row("停顿多久算休息过", "中途停下超过这个时长，连续输入时间会重新计算", self.rest_minutes)
        rest.add_row("试一试", "立即弹出一条提醒，看看效果", preview)
        column.addWidget(rest)

        look = SettingsSection("外观")
        self.theme_switch = Segmented(THEME_OPTIONS, theme().mode)
        self.theme_switch.changed.connect(theme().set_mode)
        look.add_row("主题", "跟随系统会根据 Windows 的深色/浅色模式自动切换", self.theme_switch)

        scheme_row = QWidget()
        scheme_row.setObjectName("Transparent")
        scheme_layout = QHBoxLayout(scheme_row)
        scheme_layout.setContentsMargins(0, 2, 0, 2)
        scheme_layout.setSpacing(10)
        self.scheme_cards: list[SchemeCard] = []
        for spec in THEME_SCHEMES:
            card = SchemeCard(spec)
            card.clicked.connect(lambda _c=False, sid=spec.id: theme().set_scheme(sid))
            self.scheme_cards.append(card)
            scheme_layout.addWidget(card, 1)
        look.add_row("配色方案", "四套内置低饱和主题，切换时会同步纸面底色、构成条与默认主色", extra=scheme_row)

        swatch_row = QWidget()
        swatch_row.setObjectName("Transparent")
        swatch_layout = QHBoxLayout(swatch_row)
        swatch_layout.setContentsMargins(0, 0, 0, 0)
        swatch_layout.setSpacing(4)
        self.swatches: list[AccentSwatch] = []
        for color, name in ACCENT_PRESETS:
            swatch = AccentSwatch(color, name)
            swatch.clicked.connect(lambda _c=False, value=color: theme().set_accent(value))
            self.swatches.append(swatch)
            swatch_layout.addWidget(swatch)
        self.custom_swatch = AccentSwatch(None, "自定义")
        self.custom_swatch.clicked.connect(self._pick_custom_accent)
        swatch_layout.addWidget(self.custom_swatch)
        swatch_layout.addSpacing(10)
        self.hex_label = QLabel()
        self.hex_label.setObjectName("Hex")
        swatch_layout.addWidget(self.hex_label)
        swatch_layout.addStretch(1)
        look.add_row("强调色", "可在当前配色方案上单独微调主色；深色模式会自动提亮以保证清晰可读", extra=swatch_row)
        column.addWidget(look)

        data = SettingsSection("数据")
        self.export_scope = ComboBox()
        for key, text in (*SCOPE_LABELS.items(), ("all", "全部")):
            self.export_scope.addItem(text, key)
        self.export_format = Segmented([("csv", "CSV"), ("json", "JSON")], "csv")
        export_button = QPushButton(" 导出")
        export_button.setObjectName("PrimaryButton")
        export_button.setCursor(Qt.CursorShape.PointingHandCursor)
        export_button.clicked.connect(
            lambda: self.export_requested.emit(self.export_format.value(), self.export_scope.currentData())
        )
        self.export_button = export_button
        data.add_row("导出统计数据", "导出所选范围内的按键、快捷键和符号统计", self.export_scope, self.export_format, export_button)
        backup_button = QPushButton("备份数据库")
        backup_button.setCursor(Qt.CursorShape.PointingHandCursor)
        backup_button.clicked.connect(self.backup_requested)
        self.backup_button = backup_button
        import_button = QPushButton("导入 JSON")
        import_button.setCursor(Qt.CursorShape.PointingHandCursor)
        import_button.clicked.connect(self.import_requested)
        self.import_button = import_button
        data.add_row("备份与导入", "安全热备 SQLite 数据库，或将导出的 JSON 数据合并导入", backup_button, import_button)
        path = QLabel(str(config.database_path))
        path.setObjectName("PathLabel")
        path.setWordWrap(True)
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        folder_button = QPushButton(" 打开文件夹")
        folder_button.setCursor(Qt.CursorShape.PointingHandCursor)
        folder_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(config.data_dir))))
        self.folder_button = folder_button
        data.add_row("数据文件位置", "", folder_button, extra=path)
        column.addWidget(data)

        danger = SettingsSection("危险操作", danger=True)
        clear_today = QPushButton("清空今日")
        clear_today.setObjectName("DangerButton")
        clear_today.clicked.connect(self.clear_today_requested)
        danger.add_row("清空今日数据", "删除今天 0 点以来的所有记录，无法恢复", clear_today)
        clear_all = QPushButton("清空全部")
        clear_all.setObjectName("DangerButton")
        clear_all.clicked.connect(self.clear_all_requested)
        danger.add_row("清空全部数据", "删除数据库中的所有记录，无法恢复", clear_all)
        column.addWidget(danger)

        about = SettingsSection("关于")
        quit_button = QPushButton(" 退出程序")
        quit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        quit_button.clicked.connect(self.quit_requested)
        self.quit_button = quit_button
        about.add_row("KeyPulse 1.0", "Windows · PySide6 · SQLite · 只记录按键频次", quit_button)
        column.addWidget(about)

        wrapper = QHBoxLayout()
        wrapper.addStretch(1)
        holder = QWidget()
        holder.setObjectName("Transparent")
        holder.setLayout(column)
        holder.setMaximumWidth(800)
        column.setContentsMargins(0, 0, 0, 0)
        wrapper.addWidget(holder, 100)
        wrapper.addStretch(1)
        self.layout_.addLayout(wrapper)
        self.layout_.addStretch(1)

        theme().changed.connect(self._sync_theme)
        self._sync_theme()

    def _sync_theme(self, _palette=None) -> None:
        manager = theme()
        self.theme_switch.set_value(manager.mode)
        for card in self.scheme_cards:
            card.setChecked(card.spec.id == manager.scheme)
            card.update()
        preset = False
        for swatch in self.swatches:
            match = swatch.color.upper() == manager.accent.upper()
            swatch.setChecked(match)
            preset = preset or match
        self.custom_swatch.setChecked(not preset)
        self.hex_label.setText(manager.accent.upper())
        p = palette()
        self.export_button.setIcon(line_icon("download", p.on_accent, 15))
        self.folder_button.setIcon(line_icon("folder", p.text, 15))
        self.quit_button.setIcon(line_icon("power", p.text, 15))
        for widget in (self.export_button,):
            repolish(widget)

    def _pick_custom_accent(self) -> None:
        manager = theme()
        color = QColorDialog.getColor(QColor(manager.accent), self, "自定义强调色")
        if color.isValid():
            manager.set_accent(color.name())
        self._sync_theme()

    def set_exporting(self, busy: bool) -> None:
        self.export_button.setEnabled(not busy)
        self.export_button.setText(" 导出中…" if busy else " 导出")

    def refresh(self, scope: str) -> None:
        """Re-read autostart: it can also be changed from Task Manager."""
        enabled = autostart.is_enabled()
        self.login_start.blockSignals(True)
        self.login_start.setChecked(enabled)
        self.login_start.blockSignals(False)
        self.login_tray_only.setEnabled(enabled)
        self._sync_break_controls()

    def _sync_break_controls(self) -> None:
        on = self.break_switch.isChecked()
        self.work_minutes.setEnabled(on)
        self.rest_minutes.setEnabled(on)
        self.preview_button.setEnabled(on)

    @staticmethod
    def _minutes_combo(options: list[int], current: int) -> ComboBox:
        combo = ComboBox()
        combo.setMinimumWidth(116)
        for minutes in options:
            combo.addItem(f"{minutes} 分钟", minutes)
        index = combo.findData(current)
        if index < 0:
            combo.addItem(f"{current} 分钟", current)
            index = combo.count() - 1
        combo.setCurrentIndex(index)
        return combo

    def _save_break(self, key: str, value) -> None:
        self.config.set(key, value)
        self._sync_break_controls()
        self.reminder_settings_changed.emit()

    def _set_login_start(self, enabled: bool) -> None:
        try:
            autostart.set_enabled(enabled, self.login_tray_only.isChecked())
        except OSError as exc:
            QMessageBox.warning(self, "设置失败", f"无法修改开机启动项：{exc}")
        self.refresh("")

    def _set_login_tray_only(self, tray_only: bool) -> None:
        self.config.set("autostart_tray_only", tray_only)
        if autostart.is_enabled():
            try:
                autostart.set_enabled(True, tray_only)
            except OSError as exc:
                QMessageBox.warning(self, "设置失败", f"无法修改开机启动项：{exc}")
