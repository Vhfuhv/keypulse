"""Colours, accent handling and the application style sheet.

Everything visual derives from two user choices: light/dark (or follow the
system) and a single accent colour. Custom-painted widgets read the current
``Palette`` from ``palette()`` and repaint when ``ThemeManager.changed`` fires.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette


@dataclass(frozen=True)
class SchemeSpec:
    id: str
    name: str
    subtitle: str
    default_accent: str
    dark_accent: str
    light: dict[str, str]
    dark: dict[str, str]
    comp_light: tuple[str, ...]
    comp_dark: tuple[str, ...]
    peak_light: str | None = None
    peak_dark: str | None = None


THEME_SCHEMES: tuple[SchemeSpec, ...] = (
    SchemeSpec(
        id="pine",
        name="霜白松绿",
        subtitle="纸白松针绿 · 护眼耐看",
        default_accent="#26855E",
        dark_accent="#5FD19C",
        light=dict(
            bg="#F8F9F7", sidebar="#F2F4F0", surface="#FFFFFF", surface2="#F3F5F2", surface3="#EAECE8",
            border="#E4E7E1", border_strong="#CED4CB", text="#1B1F1C", text2="#525B55", muted="#7F8A83",
            seg_on="#FFFFFF", good="#26855E", warn="#C07414", danger="#D14343", toast_bg="#1B1F1C",
        ),
        dark=dict(
            bg="#161A17", sidebar="#1B1F1C", surface="#1F2420", surface2="#262C27", surface3="#303731",
            border="#323A34", border_strong="#465149", text="#F2F6F2", text2="#B4BFB7", muted="#828D85",
            seg_on="#303731", good="#5FD19C", warn="#F4C430", danger="#FB7D7D", toast_bg="#29302B",
        ),
        comp_light=("#26855E", "#4EA57F", "#7BC0A1", "#A9D6C1", "#CCE4D8", "#E2EDE7"),
        comp_dark=("#5FD19C", "#48AE7E", "#388964", "#2E6A4F", "#3A5448", "#48564F"),
    ),
    SchemeSpec(
        id="braun",
        name="博朗石墨",
        subtitle="工业黑白灰 · 峰值朱红",
        default_accent="#3F3F46",
        dark_accent="#F0F0F3",
        light=dict(
            bg="#F7F7F5", sidebar="#EFEFEC", surface="#FFFFFF", surface2="#F2F2EF", surface3="#E9E9E5",
            border="#E4E4DF", border_strong="#CECEC7", text="#1B1B1F", text2="#55555E", muted="#85858E",
            seg_on="#FFFFFF", good="#2F855E", warn="#C27416", danger="#D14343", toast_bg="#1B1B1F",
        ),
        dark=dict(
            bg="#161618", sidebar="#1A1A1E", surface="#1F1F23", surface2="#26262B", surface3="#303036",
            border="#323239", border_strong="#484852", text="#F6F6F8", text2="#B2B2BD", muted="#80808C",
            seg_on="#303036", good="#58E391", warn="#FCD34D", danger="#FB7D7D", toast_bg="#2B2B32",
        ),
        comp_light=("#3F3F46", "#64646E", "#8A8A94", "#AEAEB8", "#CDCDD4", "#E3E3E8"),
        comp_dark=("#F0F0F3", "#B9B9C4", "#888894", "#62626D", "#484852", "#383840"),
        peak_light="#E85933",
        peak_dark="#FF7457",
    ),
    SchemeSpec(
        id="slate",
        name="清爽岩蓝",
        subtitle="灰白清透 · 沉稳靛蓝",
        default_accent="#426BE0",
        dark_accent="#7C9EFF",
        light=dict(
            bg="#F7F8FB", sidebar="#EFF2F8", surface="#FFFFFF", surface2="#F2F4F9", surface3="#E8ECF3",
            border="#E3E7F0", border_strong="#CCD3E2", text="#171B26", text2="#545E73", muted="#828BA0",
            seg_on="#FFFFFF", good="#249063", warn="#C07414", danger="#D6454D", toast_bg="#171B26",
        ),
        dark=dict(
            bg="#151820", sidebar="#191D27", surface="#1E222D", surface2="#252A38", surface3="#2E3546",
            border="#303748", border_strong="#454E66", text="#F3F6FC", text2="#B0BACF", muted="#7E89A2",
            seg_on="#2E3546", good="#4ADBA0", warn="#FCD34D", danger="#FB7D7D", toast_bg="#292F3E",
        ),
        comp_light=("#426BE0", "#688CE8", "#91AEEF", "#B7CBF5", "#D3DFF7", "#E4EAF6"),
        comp_dark=("#7C9EFF", "#6183DF", "#4A68B5", "#3A508B", "#3C4868", "#434C62"),
    ),
    SchemeSpec(
        id="terra",
        name="燕麦陶土",
        subtitle="降噪暖纸 · 赤陶莫兰迪",
        default_accent="#B85832",
        dark_accent="#E89874",
        light=dict(
            bg="#FAF8F5", sidebar="#F3EFE9", surface="#FFFFFF", surface2="#F5F2EC", surface3="#EDE7E0",
            border="#E8E2D9", border_strong="#D6CCC0", text="#25211E", text2="#615952", muted="#8E857B",
            seg_on="#FFFFFF", good="#3F845D", warn="#C2781E", danger="#CE4949", toast_bg="#25211E",
        ),
        dark=dict(
            bg="#1A1816", sidebar="#201D1A", surface="#25221E", surface2="#2D2925", surface3="#37332D",
            border="#39342E", border_strong="#504941", text="#F7F2EC", text2="#C0B7AD", muted="#8F867C",
            seg_on="#37332D", good="#76C893", warn="#FCD34D", danger="#FB7D7D", toast_bg="#322D29",
        ),
        comp_light=("#B85832", "#D28463", "#DFB188", "#ACB69D", "#C7BFB3", "#E4DED6"),
        comp_dark=("#E89874", "#C98060", "#B59472", "#7E8A73", "#776E66", "#564F49"),
    ),
)
SCHEME_MAP: dict[str, SchemeSpec] = {s.id: s for s in THEME_SCHEMES}
DEFAULT_SCHEME = THEME_SCHEMES[0].id

ACCENT_PRESETS: list[tuple[str, str]] = [
    ("#26855E", "松针绿"),
    ("#3F3F46", "博朗石墨"),
    ("#426BE0", "岩板蓝"),
    ("#B85832", "赤陶棕"),
    ("#108278", "青黛"),
    ("#5E5CE0", "雾靛紫"),
    ("#B55E10", "琥珀棕"),
    ("#C63B62", "梅子红"),
    ("#5B6B80", "石板灰"),
]
DEFAULT_ACCENT = ACCENT_PRESETS[0][0]
THEME_MODES = ("light", "dark", "system")


def mix(a: str | QColor, b: str | QColor, weight: float) -> QColor:
    """Blend ``weight`` of colour ``a`` with ``1 - weight`` of colour ``b``."""
    ca, cb = QColor(a), QColor(b)
    w = max(0.0, min(1.0, weight))
    return QColor(
        round(ca.red() * w + cb.red() * (1 - w)),
        round(ca.green() * w + cb.green() * (1 - w)),
        round(ca.blue() * w + cb.blue() * (1 - w)),
    )


def luminance(color: str | QColor) -> float:
    """WCAG relative luminance, 0 (black) to 1 (white)."""
    c = QColor(color)

    def channel(value: int) -> float:
        v = value / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(c.red()) + 0.7152 * channel(c.green()) + 0.0722 * channel(c.blue())


def contrast_ratio(a: str | QColor, b: str | QColor) -> float:
    """WCAG 2.1 contrast ratio between two colours (1.0 to 21.0)."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _ensure_contrast(color: str | QColor, bg: str | QColor, min_ratio: float, target: str) -> QColor:
    """Nudge ``color`` toward ``target`` just enough to reach ``min_ratio`` over ``bg``."""
    current = QColor(color)
    if contrast_ratio(current, bg) >= min_ratio:
        return current
    lo, hi = 0.0, 1.0  # weight of target (0 = original, 1 = pure target)
    best = QColor(target)
    for _ in range(14):
        mid = (lo + hi) / 2
        candidate = mix(target, current, mid)
        if contrast_ratio(candidate, bg) >= min_ratio:
            best = candidate
            hi = mid
        else:
            lo = mid
    return best


def _best_ink(bg: str | QColor) -> str:
    """Pick dark or white text guaranteed to reach WCAG AA (>= 4.5:1) over ``bg``."""
    dark_ratio = contrast_ratio("#111318", bg)
    white_ratio = contrast_ratio("#FFFFFF", bg)
    if dark_ratio >= white_ratio:
        return "#111318" if dark_ratio >= 4.5 else "#000000"
    return "#FFFFFF" if white_ratio >= 4.5 else "#000000"


def normalize_hex(value: object) -> str | None:
    color = QColor(str(value)) if value else QColor()
    return color.name(QColor.NameFormat.HexRgb).upper() if color.isValid() else None


def _hex(color: str | QColor) -> str:
    return QColor(color).name(QColor.NameFormat.HexRgb).upper()


@dataclass(frozen=True)
class Palette:
    dark: bool
    scheme: str
    bg: str
    sidebar: str
    surface: str
    surface2: str
    surface3: str
    border: str
    border_strong: str
    text: str
    text2: str
    muted: str
    seg_on: str
    good: str
    good_bg: str
    good_border: str
    warn: str
    warn_bg: str
    danger: str
    danger_bg: str
    danger_border: str
    accent_base: str
    accent: str
    accent_strong: str
    accent_soft: str
    accent_text: str
    on_accent: str
    peak: str
    peak_text: str
    comp_colors: tuple[str, ...]
    toast_bg: str

    def c(self, name: str) -> QColor:
        return QColor(getattr(self, name))

    def accent_mix(self, percent: float) -> QColor:
        """Accent laid over the card surface at ``percent`` strength."""
        return mix(self.accent, self.surface, percent / 100)

    def heat(self, level: int) -> QColor:
        """Six-step ramp shared by the keyboard heatmap and the calendar."""
        if level <= 0:
            return self.c("surface3")
        return self.accent_mix((12, 26, 45, 70, 100)[min(level, 5) - 1])

    def heat_text(self, level: int) -> QColor:
        if level <= 0:
            return self.c("muted")
        return QColor(_best_ink(self.heat(level)))


LIGHT = dict(SCHEME_MAP[DEFAULT_SCHEME].light)
DARK = dict(SCHEME_MAP[DEFAULT_SCHEME].dark)


def build_palette(dark: bool, accent: str, scheme: str = DEFAULT_SCHEME) -> Palette:
    spec = SCHEME_MAP.get(scheme, SCHEME_MAP[DEFAULT_SCHEME])
    base = dict(spec.dark if dark else spec.light)
    surface = base["surface"]
    accent_base = normalize_hex(accent) or spec.default_accent
    is_scheme_default = accent_base == spec.default_accent.upper()
    if dark:
        if is_scheme_default:
            lifted = QColor(spec.dark_accent)
        elif luminance(accent_base) < 0.04:
            lifted = mix(accent_base, "#FFFFFF", 0.25)
        else:
            lifted = mix(accent_base, "#FFFFFF", 0.82)
        accent_color = _ensure_contrast(lifted, surface, 3.0, "#FFFFFF")
        accent_strong = mix(accent_color, "#FFFFFF", 0.78)
        accent_text = _ensure_contrast(accent_color, surface, 4.5, "#FFFFFF")
    else:
        accent_color = _ensure_contrast(accent_base, surface, 3.0, "#000000")
        accent_strong = mix(accent_color, "#000000", 0.84)
        accent_text = _ensure_contrast(accent_color, surface, 4.5, "#000000")
    on_accent = _best_ink(accent_color)

    raw_peak = (spec.peak_dark if dark else spec.peak_light) if is_scheme_default else None
    if raw_peak:
        target = "#FFFFFF" if dark else "#000000"
        peak_color = _ensure_contrast(raw_peak, surface, 3.0, target)
        peak_text_color = _ensure_contrast(peak_color, surface, 4.5, target)
    else:
        peak_color = accent_color
        peak_text_color = accent_text

    comp_colors = (spec.comp_dark if dark else spec.comp_light) if is_scheme_default else ()
    return Palette(
        dark=dark,
        scheme=spec.id,
        good_bg=_hex(mix(base["good"], surface, 0.14 if dark else 0.10)),
        good_border=_hex(mix(base["good"], surface, 0.25)),
        warn_bg=_hex(mix(base["warn"], surface, 0.12 if dark else 0.10)),
        danger_bg=_hex(mix(base["danger"], surface, 0.12 if dark else 0.08)),
        danger_border=_hex(mix(base["danger"], base["border"], 0.35)),
        accent_base=accent_base,
        accent=_hex(accent_color),
        accent_strong=_hex(accent_strong),
        accent_soft=_hex(mix(accent_color, surface, 0.12)),
        accent_text=_hex(accent_text),
        on_accent=on_accent,
        peak=_hex(peak_color),
        peak_text=_hex(peak_text_color),
        comp_colors=comp_colors,
        **base,
    )


class ThemeManager(QObject):
    changed = Signal(object)

    def __init__(self, config=None) -> None:
        super().__init__()
        self.config = config
        mode = str(config.get("theme", "system")) if config else "light"
        self.mode = mode if mode in THEME_MODES else "system"
        scheme = str(config.get("scheme", DEFAULT_SCHEME)) if config else DEFAULT_SCHEME
        self.scheme = scheme if scheme in SCHEME_MAP else DEFAULT_SCHEME
        fallback_accent = SCHEME_MAP[self.scheme].default_accent
        self.accent = normalize_hex(config.get("accent", fallback_accent)) if config else fallback_accent
        self.accent = self.accent or fallback_accent
        self.palette = build_palette(False, self.accent, self.scheme)
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.styleHints().colorSchemeChanged.connect(self._on_system_scheme)

    def set_mode(self, mode: str) -> None:
        if mode not in THEME_MODES or mode == self.mode:
            return
        self.mode = mode
        if self.config:
            self.config.set("theme", mode)
        self.apply()

    def set_scheme(self, scheme: str) -> None:
        if scheme not in SCHEME_MAP:
            return
        spec = SCHEME_MAP[scheme]
        if scheme == self.scheme and self.accent.upper() == spec.default_accent.upper():
            return
        self.scheme = scheme
        self.accent = spec.default_accent
        if self.config:
            self.config.set("scheme", scheme)
            self.config.set("accent", spec.default_accent)
        self.apply()

    def set_accent(self, accent: str) -> None:
        value = normalize_hex(accent)
        if not value or value == self.accent:
            return
        self.accent = value
        if self.config:
            self.config.set("accent", value)
        self.apply()

    def is_dark(self) -> bool:
        if self.mode == "system":
            app = QGuiApplication.instance()
            return isinstance(app, QGuiApplication) and app.styleHints().colorScheme() == Qt.ColorScheme.Dark
        return self.mode == "dark"

    def apply(self) -> None:
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            hints = app.styleHints()
            # Telling Qt the scheme also gives Windows a matching (dark) title bar.
            # "Unknown" hands control back to the operating system.
            wanted = {
                "light": Qt.ColorScheme.Light,
                "dark": Qt.ColorScheme.Dark,
                "system": Qt.ColorScheme.Unknown,
            }[self.mode]
            hints.blockSignals(True)
            hints.setColorScheme(wanted)
            hints.blockSignals(False)
        self.palette = build_palette(self.is_dark(), self.accent, self.scheme)
        if isinstance(app, QGuiApplication):
            app.setPalette(qt_palette(self.palette))
            if hasattr(app, "setStyleSheet"):
                app.setStyleSheet(build_stylesheet(self.palette))
        self.changed.emit(self.palette)

    def _on_system_scheme(self, _scheme) -> None:
        if self.mode == "system" and self.palette.dark != self.is_dark():
            self.apply()


_manager: ThemeManager | None = None


def init_theme(config) -> ThemeManager:
    global _manager
    _manager = ThemeManager(config)
    _manager.apply()
    return _manager


def theme() -> ThemeManager:
    global _manager
    if _manager is None:
        _manager = ThemeManager(None)
    return _manager


def palette() -> Palette:
    return theme().palette


def qt_palette(p: Palette) -> QPalette:
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: p.bg,
        QPalette.ColorRole.WindowText: p.text,
        QPalette.ColorRole.Base: p.surface,
        QPalette.ColorRole.AlternateBase: p.surface2,
        QPalette.ColorRole.Text: p.text,
        QPalette.ColorRole.Button: p.surface,
        QPalette.ColorRole.ButtonText: p.text,
        QPalette.ColorRole.Highlight: p.accent,
        QPalette.ColorRole.HighlightedText: p.on_accent,
        QPalette.ColorRole.ToolTipBase: p.toast_bg,
        QPalette.ColorRole.ToolTipText: "#FFFFFF",
        QPalette.ColorRole.PlaceholderText: p.muted,
        QPalette.ColorRole.Link: p.accent_text,
        QPalette.ColorRole.Mid: p.border_strong,
        QPalette.ColorRole.Midlight: p.border,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(p.muted))
    return pal


def build_stylesheet(p: Palette) -> str:
    return STYLE % asdict(p)


STYLE = """
QWidget { color: %(text)s; }
QMainWindow, QDialog { background: %(bg)s; }
QWidget#WindowRoot, QWidget#Page, QStackedWidget#Pages { background: transparent; }
QScrollArea { background: transparent; border: 0; }
QScrollArea > QWidget > QWidget#Page { background: transparent; }
QWidget#Transparent { background: transparent; }

QFrame#TopBar { background: transparent; border: 0; border-bottom: 1px solid %(border)s; }
QLabel#BrandMark { background: %(accent)s; border-radius: 9px; }
QLabel#BrandName { font-size: 15px; font-weight: 700; letter-spacing: -0.2px; }

QFrame#NavPill { background: %(surface)s; border: 1px solid %(border)s; border-radius: 19px; }
QPushButton#NavPillBtn {
    border: 0; border-radius: 15px; padding: 0 18px; min-height: 30px; max-height: 30px;
    background: transparent; color: %(text2)s; font-size: 13px; font-weight: 500;
}
QPushButton#NavPillBtn:hover { background: %(surface2)s; color: %(text)s; }
QPushButton#NavPillBtn:checked { background: %(text)s; color: %(surface)s; font-weight: 600; }

QPushButton#StatusPill {
    border: 1px solid %(border)s; border-radius: 14px; padding: 0 12px 0 8px;
    min-height: 28px; max-height: 28px; background: %(surface)s; color: %(text2)s; font-size: 12px;
}
QPushButton#StatusPill:hover { background: %(surface2)s; color: %(text)s; }
QPushButton#StatusPill[paused="true"] { border-color: %(warn)s; color: %(warn)s; background: %(warn_bg)s; }

QLabel#PageTitle { font-size: 20px; font-weight: 600; }
QLabel#PageSubtitle { color: %(muted)s; font-size: 13px; }
QLabel#Eyebrow {
    font-family: "Cascadia Mono", Consolas, monospace; font-size: 11px; font-weight: 600;
    color: %(muted)s; letter-spacing: 0.8px;
}
QLabel#HeroCount {
    font-family: "Cascadia Mono", Consolas, "Segoe UI Variable Display", sans-serif;
    font-size: 44px; font-weight: 700; color: %(text)s;
}
QLabel#MetricBig {
    font-family: "Cascadia Mono", Consolas, "Segoe UI Variable Display", sans-serif;
    font-size: 28px; font-weight: 700; color: %(text)s;
}

QFrame#Card { background: %(surface)s; border: 1px solid %(border)s; border-radius: 16px; }
QFrame#Card[danger="true"] { border-color: %(danger_border)s; }
QLabel#CardTitle { font-size: 14px; font-weight: 600; }
QLabel#CardSubtitle, QLabel#Muted { color: %(muted)s; font-size: 12px; }
QLabel#Legend { color: %(muted)s; font-size: 12px; }
QLabel#IconChip { background: %(surface2)s; border: 1px solid %(border)s; border-radius: 8px; }
QLabel#KpiLabel { color: %(text2)s; font-size: 13px; }
QLabel#KpiValue {
    font-family: "Cascadia Mono", Consolas, "Segoe UI Variable Display", sans-serif;
    font-size: 28px; font-weight: 700;
}
QLabel#KpiFoot { color: %(muted)s; font-size: 12px; }
QLabel#Delta { font-family: "Cascadia Mono", Consolas, monospace; font-size: 12px; font-weight: 600; padding: 2px 8px; border-radius: 6px; }
QLabel#Delta[tone="up"] { color: %(good)s; background: %(good_bg)s; }
QLabel#Delta[tone="down"] { color: %(danger)s; background: %(danger_bg)s; }
QLabel#Delta[tone="flat"] { color: %(text2)s; background: %(surface3)s; }
QLabel#HighlightTitle { color: %(muted)s; font-size: 12px; }
QLabel#HighlightValue { font-size: 14px; font-weight: 600; }
QLabel#HighlightCount { font-family: "Cascadia Mono", Consolas, monospace; color: %(text2)s; font-size: 12px; }
QFrame#HighlightRow { border: 0; border-top: 1px solid %(border)s; border-radius: 0; background: transparent; }
QFrame#HighlightRow[first="true"] { border-top-color: transparent; }
QFrame#HighlightRow[clickable="true"]:hover { background: %(surface2)s; border-radius: 10px; border-top-color: transparent; }
QLabel#StatTitle { color: %(muted)s; font-size: 12px; }
QLabel#StatValue {
    font-family: "Cascadia Mono", Consolas, "Segoe UI Variable Display", sans-serif;
    font-size: 20px; font-weight: 600;
}
QLabel#Note { color: %(muted)s; font-size: 12px; }
QFrame#Divider { background: %(border)s; border: 0; min-height: 1px; max-height: 1px; }
QFrame#VDivider { background: %(border)s; border: 0; min-width: 1px; max-width: 1px; }

QFrame#Segmented { background: %(surface3)s; border: 1px solid %(border)s; border-radius: 10px; }
QPushButton#SegButton {
    border: 1px solid transparent; border-radius: 7px; padding: 0 13px;
    min-height: 26px; max-height: 26px; background: transparent; color: %(text2)s; font-size: 12px;
}
QPushButton#SegButton:hover { color: %(text)s; }
QPushButton#SegButton:checked { background: %(seg_on)s; color: %(text)s; font-weight: 600; border-color: %(border)s; }
QFrame#Segmented[size="sm"] QPushButton#SegButton { min-height: 22px; max-height: 22px; padding: 0 10px; font-size: 12px; }

QPushButton {
    min-height: 30px; padding: 0 13px; border: 1px solid %(border_strong)s; border-radius: 9px;
    background: %(surface)s; color: %(text)s; font-size: 13px;
}
QPushButton:hover { background: %(surface2)s; }
QPushButton:pressed { background: %(surface3)s; }
QPushButton:disabled { color: %(muted)s; border-color: %(border)s; background: %(surface2)s; }
QPushButton#PrimaryButton { background: %(accent)s; border-color: %(accent)s; color: %(on_accent)s; }
QPushButton#PrimaryButton:hover { background: %(accent_strong)s; border-color: %(accent_strong)s; }
QPushButton#DangerButton { color: %(danger)s; border-color: %(danger_border)s; }
QPushButton#DangerButton:hover { background: %(danger_bg)s; }
QPushButton#IconButton { min-width: 32px; max-width: 32px; min-height: 32px; max-height: 32px; padding: 0; border-radius: 16px; }
QPushButton#LinkButton {
    border: 0; background: transparent; color: %(accent_text)s; font-size: 12px; font-weight: 500;
    padding: 0; min-height: 18px;
}
QPushButton#LinkButton:hover { text-decoration: underline; }

QComboBox {
    min-height: 30px; padding: 0 30px 0 12px; border: 1px solid %(border_strong)s; border-radius: 9px;
    background: %(surface)s; color: %(text)s; font-size: 13px;
}
QComboBox:hover { background: %(surface2)s; }
QComboBox:disabled { color: %(muted)s; border-color: %(border)s; background: %(surface2)s; }
QComboBox::drop-down { border: 0; width: 28px; }
QComboBox::down-arrow { image: none; width: 0; height: 0; }
QComboBox QAbstractItemView {
    background: %(surface)s; border: 1px solid %(border)s; outline: 0; padding: 4px;
    selection-background-color: %(accent_soft)s; selection-color: %(text)s;
}

QFrame#PrivacyNote { background: %(good_bg)s; border: 1px solid %(good_border)s; border-radius: 16px; }
QLabel#NoteTitle { font-size: 14px; font-weight: 600; }
QLabel#NoteText { color: %(text2)s; font-size: 12px; }
QLabel#SectionLabel {
    font-family: "Cascadia Mono", Consolas, monospace; color: %(muted)s; font-size: 11px; font-weight: 600;
}
QLabel#SectionLabel[danger="true"] { color: %(danger)s; }
QLabel#RowTitle { font-size: 14px; }
QLabel#RowDesc { color: %(muted)s; font-size: 12px; }
QLabel#PathLabel {
    font-family: "Cascadia Mono", Consolas, monospace; font-size: 12px; color: %(text2)s;
    background: %(surface2)s; border: 1px solid %(border)s; border-radius: 8px; padding: 6px 10px;
}
QLabel#Hex { font-family: "Cascadia Mono", Consolas, monospace; font-size: 12px; color: %(text2)s; }

QLabel#Toast { background: %(toast_bg)s; color: #FFFFFF; border-radius: 10px; padding: 9px 16px; font-size: 13px; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: %(border_strong)s; border-radius: 3px; min-height: 30px; margin: 0 2px; }
QScrollBar::handle:vertical:hover { background: %(muted)s; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; border: 0; height: 0; }
QScrollBar:horizontal { height: 0; }

QToolTip { background: %(toast_bg)s; color: #FFFFFF; border: 1px solid %(border_strong)s; padding: 6px 10px; border-radius: 8px; font-size: 12px; }
QMenu { background: %(surface)s; border: 1px solid %(border)s; border-radius: 10px; padding: 4px; }
QMenu::item { padding: 6px 22px 6px 14px; border-radius: 6px; color: %(text)s; }
QMenu::item:selected { background: %(accent_soft)s; color: %(text)s; }
QMenu::item:disabled { color: %(muted)s; }
QMenu::separator { height: 1px; background: %(border)s; margin: 4px 6px; }
QMessageBox, QColorDialog { background: %(surface)s; }
"""
