from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PySide6.QtCore import QCoreApplication

from app.input.keyboard_listener import KeyEventAggregator
from app.reminder import BreakReminder
from app.settings import autostart
from app.settings.config import ConfigManager
from app.stats.ergonomics import ergonomic_breakdown, finger_label
from app.ui.theme import ACCENT_PRESETS, DEFAULT_SCHEME, THEME_SCHEMES, ThemeManager, build_palette, contrast_ratio
from app.ui.widgets.calendar_heatmap import calendar_weeks
from app.ui.widgets.common import split_combo
from app.ui.widgets.keyboard_heatmap import format_key_count


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeConfig(dict):
    def get(self, key, default=None):  # noqa: D401 - dict API
        return super().get(key, default)

    def set(self, key, value) -> None:
        self[key] = value


class BreakReminderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self) -> None:
        self.clock = FakeClock()
        self.agg = KeyEventAggregator(clock=self.clock)
        self.config = FakeConfig(break_reminder=True, break_work_minutes=50, break_rest_minutes=5)
        self.reminder = BreakReminder(self.agg, self.config, clock=self.clock)
        self.fired: list[int] = []
        self.reminder.due.connect(self.fired.append)

    def type_for(self, minutes: int, step: int = 60) -> None:
        """Press a key every ``step`` seconds, checking like the real timer."""
        end = self.clock.now + minutes * 60
        while self.clock.now < end:
            self.agg.handle_press("a")
            self.reminder.check()
            self.clock.now += step

    def test_reminds_after_work_interval_and_repeats(self) -> None:
        self.type_for(49)
        self.assertEqual(self.fired, [])
        self.type_for(2)
        self.assertEqual(self.fired, [50])
        self.type_for(50)
        self.assertEqual(self.fired, [50, 100])

    def test_short_pauses_do_not_reset_but_long_ones_do(self) -> None:
        self.type_for(30)
        self.clock.now += 4 * 60  # shorter than the 5-minute rest
        self.type_for(17)
        self.assertEqual(len(self.fired), 1)

        self.clock.now += 6 * 60  # a real break
        self.reminder.check()
        self.type_for(40)
        self.assertEqual(len(self.fired), 1)

    def test_paused_or_disabled_never_reminds(self) -> None:
        self.agg.set_paused(True)
        self.type_for(60)
        self.agg.set_paused(False)
        self.config.set("break_reminder", False)
        self.reminder.apply_settings()
        self.type_for(60)
        self.assertEqual(self.fired, [])

    def test_rest_setting_drives_session_gap(self) -> None:
        self.config.set("break_rest_minutes", 10)
        self.reminder.apply_settings()
        self.assertEqual(self.agg.session_gap, 600)

    def test_idle_user_already_resting_is_not_reminded(self) -> None:
        self.type_for(46)
        # User stops typing for 4 minutes (< 5 min rest gap): should not nag at minute 50.
        self.clock.now += 4 * 60
        self.reminder.check()
        self.assertEqual(self.fired, [])

    def test_changing_settings_does_not_immediately_fire_stale_session(self) -> None:
        self.type_for(45)
        self.config.set("break_work_minutes", 30)
        self.reminder.apply_settings()
        self.reminder.check()
        self.assertEqual(self.fired, [])


class AutostartCommandTests(unittest.TestCase):
    def test_source_command_uses_windowless_launcher(self) -> None:
        command = autostart.launch_command(tray_only=True)
        self.assertIn("run_keypulse.pyw", command)
        self.assertTrue(command.endswith(autostart.TRAY_FLAG))
        self.assertNotIn(autostart.TRAY_FLAG, autostart.launch_command(tray_only=False))

    def test_frozen_command_points_at_exe(self) -> None:
        import sys

        original = getattr(sys, "frozen", None), sys.executable
        try:
            sys.frozen = True
            sys.executable = r"D:\Apps\KeyPulse.exe"
            self.assertEqual(autostart.launch_command(tray_only=True), r'"D:\Apps\KeyPulse.exe" --tray')
        finally:
            if original[0] is None:
                del sys.frozen
            else:
                sys.frozen = original[0]
            sys.executable = original[1]

    def test_non_bytes_startup_approved_does_not_crash(self) -> None:
        class FakeKey:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with (
            mock.patch.object(autostart.winreg, "OpenKey", return_value=FakeKey()),
            mock.patch.object(autostart.winreg, "QueryValueEx", return_value=("corrupt-string", 1)),
        ):
            self.assertFalse(autostart._disabled_in_task_manager())

    def test_sync_does_not_hijack_existing_valid_exe(self) -> None:
        import sys

        temp_dir = Path(tempfile.mkdtemp())
        installed = temp_dir / "installed.exe"
        portable = temp_dir / "portable.exe"
        installed.write_bytes(b"exe")
        portable.write_bytes(b"exe")
        original = getattr(sys, "frozen", None), sys.executable
        try:
            sys.frozen = True
            sys.executable = str(portable)
            with (
                mock.patch.object(autostart, "is_enabled", return_value=True),
                mock.patch.object(autostart, "registered_command", return_value=f'"{installed}" --tray'),
                mock.patch.object(autostart.winreg, "CreateKeyEx") as create_key,
            ):
                autostart.sync(tray_only=True)
                create_key.assert_not_called()
        finally:
            if original[0] is None:
                del sys.frozen
            else:
                sys.frozen = original[0]
            sys.executable = original[1]
            shutil.rmtree(temp_dir, ignore_errors=True)


class ConfigManagerTests(unittest.TestCase):
    def test_corrupt_utf8_config_is_backed_up_and_falls_back(self) -> None:
        temp_dir = Path(tempfile.mkdtemp())
        path = temp_dir / "settings.json"
        try:
            path.write_bytes(b"\xff\xfe\x00broken")
            cfg = ConfigManager(path)
            self.assertEqual(cfg.get("retention_days"), 365)
            self.assertTrue(list(temp_dir.glob("settings.json.bak.*")))
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_invalid_field_types_fall_back_to_defaults(self) -> None:
        temp_dir = Path(tempfile.mkdtemp())
        path = temp_dir / "settings.json"
        try:
            path.write_text(
                json.dumps({"retention_days": None, "break_work_minutes": "bad", "close_to_tray": "yes", "theme": "dark"}),
                encoding="utf-8",
            )
            cfg = ConfigManager(path)
            self.assertEqual(cfg.get("retention_days"), 365)
            self.assertEqual(cfg.get("break_work_minutes"), 50)
            self.assertIs(cfg.get("close_to_tray"), True)
            self.assertEqual(cfg.get("theme"), "dark")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class ThemeContrastTests(unittest.TestCase):
    def test_accents_meet_wcag_contrast_in_light_and_dark_modes(self) -> None:
        candidates = [color for color, _name in ACCENT_PRESETS] + ["#FFFFFF", "#FEF08A", "#000000", "#1E293B"]
        for spec in THEME_SCHEMES:
            for dark in (False, True):
                for hex_color in candidates:
                    pal = build_palette(dark, hex_color, spec.id)
                    self.assertGreaterEqual(
                        contrast_ratio(pal.accent, pal.surface),
                        3.0,
                        f"accent contrast too low for {spec.id}/{hex_color} (dark={dark})",
                    )
                    self.assertGreaterEqual(
                        contrast_ratio(pal.accent_text, pal.surface),
                        4.5,
                        f"accent_text contrast too low for {spec.id}/{hex_color} (dark={dark})",
                    )
                    self.assertGreaterEqual(
                        contrast_ratio(pal.peak_text, pal.surface),
                        4.5,
                        f"peak_text contrast too low for {spec.id}/{hex_color} (dark={dark})",
                    )
                    self.assertGreaterEqual(
                        contrast_ratio(pal.on_accent, pal.accent),
                        4.5,
                        f"on_accent contrast too low for {spec.id}/{hex_color} (dark={dark})",
                    )
                    for level in range(1, 6):
                        self.assertGreaterEqual(
                            contrast_ratio(pal.heat_text(level), pal.heat(level)),
                            4.5,
                            f"heat_text contrast too low for {spec.id}/{hex_color} level={level} (dark={dark})",
                        )

    def test_default_scheme_and_switching_schemes_updates_accent_and_peak(self) -> None:
        self.assertEqual(DEFAULT_SCHEME, "pine")
        self.assertEqual([s.id for s in THEME_SCHEMES], ["pine", "braun", "slate", "terra"])
        temp_dir = Path(tempfile.mkdtemp())
        try:
            cfg = ConfigManager(temp_dir / "settings.json")
            manager = ThemeManager(cfg)
            self.assertEqual(manager.scheme, "pine")
            self.assertEqual(manager.accent, "#26855E")

            manager.set_scheme("braun")
            self.assertEqual(manager.scheme, "braun")
            self.assertEqual(manager.accent, "#3F3F46")
            self.assertEqual(cfg.get("scheme"), "braun")
            self.assertEqual(cfg.get("accent"), "#3F3F46")
            braun_light = build_palette(False, manager.accent, "braun")
            self.assertEqual(braun_light.peak, "#E85933")
            self.assertTrue(len(braun_light.comp_colors) == 6)

            # Customizing accent on top of a scheme keeps the scheme background
            # and falls back to monochrome composition bars (no colour clash).
            manager.set_accent("#426BE0")
            custom_pal = build_palette(False, manager.accent, manager.scheme)
            self.assertEqual(custom_pal.scheme, "braun")
            self.assertEqual(custom_pal.comp_colors, ())
            self.assertEqual(custom_pal.peak, custom_pal.accent)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class WidgetFormattingTests(unittest.TestCase):
    def test_heatmap_count_formats_millions_without_thousands_overflow(self) -> None:
        self.assertEqual(format_key_count(1_200_000, compact=True), "1.2m")
        self.assertEqual(format_key_count(2_000_000, compact=True), "2m")
        self.assertEqual(format_key_count(1_500, compact=True), "1.5k")
        self.assertEqual(format_key_count(1_500, compact=False), "1,500")

    def test_calendar_weeks_handles_leap_year_starting_sunday(self) -> None:
        self.assertEqual(calendar_weeks(2026), 53)
        # 2040 is a leap year starting on Sunday -> spans 54 Monday-aligned columns.
        self.assertEqual(calendar_weeks(2040), 54)

    def test_split_combo_preserves_minus_and_plus_keys(self) -> None:
        self.assertEqual(split_combo("-"), ["-"])
        self.assertEqual(split_combo("+"), ["+"])
        self.assertEqual(split_combo("Ctrl+-"), ["Ctrl", "-"])
        self.assertEqual(split_combo("Ctrl++"), ["Ctrl", "+"])
        self.assertEqual(split_combo("Num -"), ["Num -"])
        self.assertEqual(split_combo("Num +"), ["Num +"])
        self.assertEqual(split_combo(""), [])
        self.assertEqual(split_combo("—"), [])


class ErgonomicsTests(unittest.TestCase):
    def test_ergonomic_breakdown_splits_hands_fingers_and_pinky_share(self) -> None:
        counts = {
            "ControlLeft": 20,   # L5
            "KeyA": 10,          # L5
            "Space": 30,         # THUMB
            "Backspace": 25,     # R5
            "KeyJ": 15,          # R2
            "UnknownMedia": 99,  # unmapped
        }
        result = ergonomic_breakdown(counts)
        self.assertEqual(result["mapped_total"], 100)
        self.assertEqual(result["unmapped_total"], 99)
        self.assertEqual(dict(result["hands"]), {"左手": 30, "拇指 · 空格": 30, "右手": 40})
        self.assertEqual(result["busiest"].code, "L5")  # L5=30, THUMB=30 -> first max is L5
        self.assertAlmostEqual(result["pinky_share"], 0.55)
        self.assertEqual(finger_label("ShiftRight"), "右小指")
        self.assertEqual(finger_label("NumpadEnter"), "右小指")

    def test_ergonomic_breakdown_handles_empty_counts(self) -> None:
        result = ergonomic_breakdown({})
        self.assertEqual(result["mapped_total"], 0)
        self.assertIsNone(result["busiest"])
        self.assertEqual(result["pinky_share"], 0.0)
        self.assertEqual(len(result["fingers"]), 9)


if __name__ == "__main__":
    unittest.main()
