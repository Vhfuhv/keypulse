from __future__ import annotations

import csv
import json
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from app.stats.service import StatsService
from app.storage.database import SCHEMA_VERSION, Database
from app.storage.repository import StatsRepository, export_from_db_path


def minute(offset_days: int = 0, hour: int = 10, minute_of_hour: int = 0) -> str:
    value = datetime.now().replace(hour=hour, minute=minute_of_hour, second=0, microsecond=0)
    return (value - timedelta(days=offset_days)).strftime("%Y-%m-%d %H:%M:00")


class StorageTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp())
        self.path = self.temp_dir / "test.sqlite3"
        self.db = Database(self.path)
        self.repo = StatsRepository(self.db.conn)
        self.stats = StatsService(self.repo)

    def tearDown(self) -> None:
        self.db.close()
        shutil.rmtree(self.temp_dir, ignore_errors=True)


class RollupTests(StorageTestCase):
    def test_flush_updates_minute_and_daily_tables(self) -> None:
        self.repo.add_buffered_counts(
            [
                (minute(hour=10), "KeyA", "A", "letter", 3),
                (minute(hour=10), "Backspace", "Backspace", "function", 1),
                (minute(hour=11), "KeyA", "A", "letter", 2),
            ],
            [(minute(hour=10), "Ctrl+C", 2)],
            [(minute(hour=11), "!", 1)],
        )
        summary = self.stats.summary("today")
        self.assertEqual(summary["total"], 6)
        self.assertEqual(summary["unique_keys"], 2)
        self.assertEqual(summary["active_minutes"], 2)
        self.assertEqual(summary["top_key"], ("A", 5))
        self.assertEqual(summary["top_combo"], ("Ctrl+C", 2))
        self.assertEqual(summary["top_symbol"], ("!", 1))
        self.assertEqual(summary["peak_minute"], (minute(hour=10), 4))
        self.assertAlmostEqual(summary["delete_rate"], 1 / 6)
        self.assertEqual(self.stats.today_brief(), (6, ("A", 5)))
        hourly = dict(self.stats.hourly_counts("today"))
        self.assertEqual((hourly["10:00"], hourly["11:00"]), (4, 2))

    def test_retention_and_clear_keep_tables_consistent(self) -> None:
        self.repo.add_buffered_counts(
            [
                (minute(0), "KeyA", "A", "letter", 1),
                (minute(10), "KeyB", "B", "letter", 2),
                (minute(40), "KeyC", "C", "letter", 4),
            ],
            [(minute(40), "Ctrl+C", 1)],
            [],
        )
        self.stats.cleanup_retention(30)
        self.assertEqual(self.stats.summary("all")["total"], 3)
        self.assertEqual(self._count("key_counts"), 2)
        self.assertEqual(self._count("daily_combo_counts"), 0)

        today = self.stats.period("today")
        self.repo.clear_today(today.start, today.end)
        self.assertEqual(self.stats.summary("all")["total"], 2)
        self.assertEqual(self._count("minute_totals"), 1)

        self.repo.clear_all()
        for table in ("key_counts", "daily_key_counts", "minute_totals"):
            self.assertEqual(self._count(table), 0)

    def _count(self, table: str) -> int:
        return self.db.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


class DashboardQueryTests(StorageTestCase):
    def test_delete_rate_counts_backspace_and_delete(self) -> None:
        self.repo.add_buffered_counts(
            [
                (minute(hour=9), "KeyA", "A", "letter", 6),
                (minute(hour=9), "Backspace", "Backspace", "function", 3),
                (minute(hour=9), "Delete", "Del", "function", 1),
            ],
            [],
            [],
        )
        summary = self.stats.summary("today")
        self.assertEqual((summary["backspace"], summary["delete_count"]), (3, 1))
        self.assertAlmostEqual(summary["delete_rate"], 4 / 10)

    def test_kind_breakdown_groups_keys(self) -> None:
        self.repo.add_buffered_counts(
            [
                (minute(hour=9), "KeyA", "A", "letter", 5),
                (minute(hour=9), "Space", "Space", "function", 4),
                (minute(hour=9), "Digit1", "1", "number", 3),
                (minute(hour=9), "Numpad2", "Num 2", "numpad", 1),
                (minute(hour=9), "Backspace", "Backspace", "function", 2),
                (minute(hour=9), "ShiftLeft", "Shift", "modifier", 2),
                (minute(hour=9), "F5", "F5", "function", 1),
            ],
            [],
            [],
        )
        breakdown = dict(self.stats.kind_breakdown("today"))
        self.assertEqual(
            breakdown,
            {"字母": 5, "空格 · 回车 · Tab": 4, "数字": 4, "删除": 2, "修饰键": 2, "符号 · 导航 · 功能键": 1},
        )

    def test_previous_total_compares_same_elapsed_time(self) -> None:
        now = datetime.now()
        if now.hour == 0 and now.minute < 2:
            self.skipTest("too close to midnight to place an earlier minute today")
        earlier = (now - timedelta(minutes=1)).replace(second=0, microsecond=0)
        yesterday_before = (earlier - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:00")
        yesterday_after = (now + timedelta(minutes=5) - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:00")
        self.assertIsNone(self.stats.previous_total("today"))
        self.repo.add_buffered_counts(
            [
                (yesterday_before, "KeyA", "A", "letter", 7),
                (yesterday_after, "KeyB", "B", "letter", 100),
            ],
            [],
            [],
        )
        # Only the part of yesterday before the current clock time counts.
        if yesterday_after[:10] == yesterday_before[:10]:
            self.assertEqual(self.stats.previous_total("today"), 7)

    def test_weekday_hour_grid(self) -> None:
        self.repo.add_buffered_counts(
            [
                (minute(0, 10), "KeyA", "A", "letter", 5),
                (minute(0, 10, 30), "KeyB", "B", "letter", 2),
                (minute(1, 22), "KeyA", "A", "letter", 3),
            ],
            [],
            [],
        )
        grid = self.stats.weekday_hour_counts(28)
        today = datetime.now().weekday()
        yesterday = (today + 6) % 7
        self.assertEqual(len(grid), 7)
        self.assertEqual(grid[today][10], 7)
        self.assertEqual(grid[yesterday][22], 3)
        self.assertEqual(sum(map(sum, grid)), 10)
        self.assertEqual(sum(map(sum, self.stats.weekday_hour_counts(1))), 7)

    def test_calendar_month_and_top_day_queries(self) -> None:
        self.repo.add_buffered_counts(
            [
                (minute(0), "KeyA", "A", "letter", 5),
                (minute(0, 11), "KeyB", "B", "letter", 4),
                (minute(1), "KeyA", "A", "letter", 2),
            ],
            [],
            [],
        )
        today = datetime.now().strftime("%Y-%m-%d")
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        calendar = self.stats.calendar_counts()
        self.assertEqual(calendar[today], 9)
        if yesterday[:4] == today[:4]:
            self.assertEqual(calendar[yesterday], 2)
        self.assertEqual(self.stats.first_record_day(), min(today, yesterday))

        top = self.stats.top_day_dates("year", 5)
        self.assertEqual(top[0][0].strftime("%Y-%m-%d"), today)
        self.assertEqual(top[0][1], 9)

        months = self.stats.month_stats()
        this_month = datetime.now().month
        month_row = next(row for row in months if row[0] == this_month)
        self.assertEqual(month_row[1], 9 + (2 if yesterday[:7] == today[:7] else 0))

    def test_left_and_right_modifiers_match_across_summary_and_rankings(self) -> None:
        now = datetime(2026, 6, 15, 14, 30, 0)
        m = "2026-06-15 10:00:00"
        self.repo.add_buffered_counts(
            [
                (m, "ShiftLeft", "Shift", "modifier", 500),
                (m, "ShiftRight", "Shift", "modifier", 1),
                (m, "KeyZ", "Z", "letter", 3),
            ],
            [],
            [],
        )
        summary = self.stats.summary("today", now=now)
        self.assertEqual(summary["unique_keys"], 3)
        self.assertEqual(summary["top_key"], ("Shift", 501))
        self.assertEqual(summary["least_key"], ("Z", 3))
        self.assertEqual(self.stats.top_keys("today", 10, now=now), [("Shift", 501), ("Z", 3)])
        self.assertEqual(self.stats.least_keys("today", 10, now=now), [("Z", 3), ("Shift", 501)])

    def test_previous_total_includes_current_minute_at_midnight(self) -> None:
        now = datetime(2026, 6, 15, 0, 0, 30)
        self.repo.add_buffered_counts(
            [
                ("2026-06-14 00:00:00", "KeyA", "A", "letter", 12),
                ("2026-06-14 00:01:00", "KeyA", "A", "letter", 99),
            ],
            [],
            [],
        )
        self.assertEqual(self.stats.previous_total("today", now=now), 12)

    def test_weekday_hour_counts_excludes_future_records(self) -> None:
        now = datetime(2026, 6, 15, 10, 0, 0)  # Monday
        self.repo.add_buffered_counts(
            [
                ("2026-06-15 09:00:00", "KeyA", "A", "letter", 5),
                ("2026-06-16 09:00:00", "KeyA", "A", "letter", 99),  # future day
            ],
            [],
            [],
        )
        grid = self.stats.weekday_hour_counts(7, now=now)
        self.assertEqual(sum(map(sum, grid)), 5)
        self.assertEqual(grid[0][9], 5)

    def test_previous_total_multi_day_uses_daily_and_partial_day(self) -> None:
        # Wednesday 2026-06-17 10:30 -> compares Mon..Wed 10:30 of previous week (2026-06-08..2026-06-10 10:30).
        now = datetime(2026, 6, 17, 10, 30, 0)
        self.repo.add_buffered_counts(
            [
                ("2026-06-08 09:00:00", "KeyA", "A", "letter", 10),  # prev Mon (full day)
                ("2026-06-09 15:00:00", "KeyA", "A", "letter", 20),  # prev Tue (full day)
                ("2026-06-10 10:30:00", "KeyA", "A", "letter", 5),   # prev Wed at 10:30 (included)
                ("2026-06-10 10:31:00", "KeyA", "A", "letter", 99),  # prev Wed after 10:30 (excluded)
            ],
            [],
            [],
        )
        self.assertEqual(self.stats.previous_total("week", now=now), 35)

    def test_hourly_totals_stays_in_sync_with_writes_and_clears(self) -> None:
        self.repo.add_buffered_counts(
            [
                (minute(0, 10, 1), "KeyA", "A", "letter", 4),
                (minute(0, 10, 2), "KeyB", "B", "letter", 6),
                (minute(40, 8, 0), "KeyA", "A", "letter", 9),
            ],
            [],
            [],
        )
        hourly = dict(self.stats.hourly_counts("today"))
        self.assertEqual(hourly["10:00"], 10)
        self.stats.cleanup_retention(30)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM hourly_totals").fetchone()[0], 1)
        self.repo.clear_all()
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM hourly_totals").fetchone()[0], 0)

    def test_kpm_distribution_streaks_years_and_day_detail(self) -> None:
        from datetime import date

        self.repo.add_buffered_counts(
            [
                ("2025-12-30 10:00:00", "KeyA", "A", "letter", 20),   # <40
                ("2025-12-31 10:00:00", "KeyA", "A", "letter", 80),   # 40-120
                ("2026-01-01 09:00:00", "KeyA", "A", "letter", 160),  # 120-240
                ("2026-01-01 09:01:00", "KeyB", "B", "letter", 280),  # >=240
                ("2026-01-01 14:00:00", "Space", "Space", "function", 50),
            ],
            [("2026-01-01 09:00:00", "Ctrl+C", 6)],
            [],
        )
        years = self.stats.available_years(now=datetime(2026, 1, 2, 9, 0, 0))
        self.assertEqual(years, [2026, 2025])

        # Cross-year streak: Dec 30, Dec 31, Jan 1 -> 3 days; on Jan 2 before typing, streak still holds at 3!
        records = self.stats.streaks_and_records(today=date(2026, 1, 2))
        self.assertEqual(records["current_streak"], 3)
        self.assertEqual(records["longest_streak"], 3)
        self.assertEqual(records["best_day"], ("2026-01-01", 490))
        self.assertEqual(records["best_minute"], ("2026-01-01 09:01:00", 280))

        # On Jan 3 without typing on Jan 2, current streak resets to 0 while longest stays 3.
        records_broken = self.stats.streaks_and_records(today=date(2026, 1, 3))
        self.assertEqual(records_broken["current_streak"], 0)
        self.assertEqual(records_broken["longest_streak"], 3)

        kpm_2026 = dict(self.stats.kpm_distribution("year", year=2026))
        self.assertEqual(kpm_2026["轻度 (<40/分)"], 0)
        self.assertEqual(kpm_2026["匀速 (40–120/分)"], 1)
        self.assertEqual(kpm_2026["高速 (120–240/分)"], 1)
        self.assertEqual(kpm_2026["爆发 (>240/分)"], 1)

        detail = self.stats.day_detail(date(2026, 1, 1))
        self.assertEqual(detail["total"], 490)
        self.assertEqual(detail["active_minutes"], 3)
        self.assertEqual(detail["peak_minute"], ("2026-01-01 09:01:00", 280))
        hourly = dict(detail["hourly"])
        self.assertEqual((hourly["09:00"], hourly["14:00"]), (440, 50))
        self.assertEqual(detail["top_keys"][0], ("B", 280))
        self.assertEqual(detail["top_combos"], [("Ctrl+C", 6)])


class UpgradeTests(unittest.TestCase):
    def test_existing_database_is_backfilled(self) -> None:
        temp_dir = Path(tempfile.mkdtemp())
        path = temp_dir / "old.sqlite3"
        try:
            conn = sqlite3.connect(path)
            conn.executescript(
                """
                CREATE TABLE key_counts (minute_start TEXT NOT NULL, key_code TEXT NOT NULL,
                    key_label TEXT NOT NULL, key_type TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (minute_start, key_code));
                CREATE TABLE combo_counts (minute_start TEXT NOT NULL, combo_name TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (minute_start, combo_name));
                CREATE TABLE symbol_counts (minute_start TEXT NOT NULL, symbol TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (minute_start, symbol));
                CREATE INDEX idx_key_counts_minute ON key_counts (minute_start);
                """
            )
            conn.executemany(
                "INSERT INTO key_counts VALUES (?, ?, ?, ?, ?)",
                [
                    (minute(0, 9), "KeyA", "A", "letter", 5),
                    (minute(0, 9, 1), "KeyA", "A", "letter", 2),
                    (minute(3), "<100>", "<100>", "unknown", 7),
                    (minute(3), "<96>", "<96>", "unknown", 3),
                ],
            )
            conn.executemany(
                "INSERT INTO combo_counts VALUES (?, ?, ?)",
                [
                    (minute(0), "Ctrl+\x03", 4),
                    (minute(0), "Ctrl+\x1b", 2),
                ],
            )
            conn.commit()
            conn.close()

            db = Database(path)
            stats = StatsService(StatsRepository(db.conn, db.lock))
            self.assertEqual(db.conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(stats.summary("today")["total"], 7)
            self.assertEqual(stats.summary("all")["total"], 17)
            top = stats.top_keys("all")
            self.assertIn(("Num 4", 7), top)
            self.assertIn(("Num 0", 3), top)
            self.assertEqual(stats.top_combos("all"), [("Ctrl+C", 4), ("Ctrl+[", 2)])
            indexes = db.conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND name LIKE 'idx_%'"
            ).fetchall()
            self.assertEqual(indexes, [])
            db.close()

            # Re-opening at current schema version must not re-run legacy migration scans.
            with mock.patch("app.storage.database.migrate_legacy_key_codes") as migrate:
                db2 = Database(path)
                migrate.assert_not_called()
                db2.close()
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_corrupt_database_is_quarantined_and_rebuilt(self) -> None:
        temp_dir = Path(tempfile.mkdtemp())
        path = temp_dir / "broken.sqlite3"
        try:
            path.write_bytes(b"not a valid sqlite database payload")
            db = Database(path)
            self.assertIsNotNone(db.recovered_from)
            self.assertTrue(db.recovered_from.exists())
            self.assertEqual(db.recovered_from.read_bytes(), b"not a valid sqlite database payload")
            repo = StatsRepository(db.conn, db.lock)
            repo.add_buffered_counts([(minute(0), "KeyA", "A", "letter", 3)], [], [])
            self.assertEqual(StatsService(repo).summary("all")["total"], 3)
            db.close()
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_locked_database_is_not_quarantined(self) -> None:
        temp_dir = Path(tempfile.mkdtemp())
        path = temp_dir / "locked.sqlite3"
        try:
            db = Database(path)
            db.close()
            with mock.patch("app.storage.database._open_connection", side_effect=sqlite3.OperationalError("database is locked")):
                with self.assertRaises(sqlite3.OperationalError):
                    Database(path)
            self.assertTrue(path.exists())
            self.assertEqual(list(temp_dir.glob("*.corrupt.*")), [])
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


class ExportBackupTests(StorageTestCase):
    def test_streaming_export_csv_formula_guard_and_json_roundtrip(self) -> None:
        self.repo.add_buffered_counts(
            [
                (minute(0, 10), "KeyA", "A", "letter", 5),
                (minute(0, 10), "Equal", "=", "symbol", 2),
            ],
            [(minute(0, 10), "Ctrl+C", 3)],
            [
                (minute(0, 10), "=", 2),
                (minute(0, 10), "+", 4),
                (minute(0, 10), "-", 1),
                (minute(0, 10), "@", 6),
                (minute(0, 10), "!", 8),
            ],
        )
        csv_path = self.temp_dir / "out.csv"
        json_path = self.temp_dir / "out.json"
        export_from_db_path(self.path, "csv", csv_path, None, None)
        export_from_db_path(self.path, "json", json_path, None, None)

        with csv_path.open("r", encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))
        symbol_rows = {row[2]: row[3] for row in rows[1:] if row[0] == "symbol_counts"}
        self.assertEqual(symbol_rows["'="], "'=")
        self.assertEqual(symbol_rows["'+"], "'+")
        self.assertEqual(symbol_rows["'-"], "'-")
        self.assertEqual(symbol_rows["'@"], "'@")
        self.assertEqual(symbol_rows["!"], "!")

        payload = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(len(payload), 8)

        # Round-trip import into a clean database (merge + replace).
        other_db = Database(self.temp_dir / "imported.sqlite3")
        try:
            other_repo = StatsRepository(other_db.conn, other_db.lock)
            imported = other_repo.import_json(json_path, mode="merge")
            self.assertEqual(imported, 8)
            other_stats = StatsService(other_repo)
            self.assertEqual(other_stats.summary("all")["total"], 7)
            self.assertEqual(other_stats.top_combos("all"), [("Ctrl+C", 3)])
            # Merging again doubles counts; replacing restores exact counts.
            other_repo.import_json(json_path, mode="merge")
            self.assertEqual(other_stats.summary("all")["total"], 14)
            other_repo.import_json(json_path, mode="replace")
            self.assertEqual(other_stats.summary("all")["total"], 7)
        finally:
            other_db.close()

    def test_online_backup_is_wal_safe_and_complete(self) -> None:
        self.repo.add_buffered_counts([(minute(0, 10), "KeyA", "A", "letter", 9)], [], [])
        backup_path = self.temp_dir / "backup.sqlite3"
        self.db.backup_to(backup_path)
        self.assertTrue(backup_path.exists())

        copy_db = Database(backup_path)
        try:
            copy_stats = StatsService(StatsRepository(copy_db.conn, copy_db.lock))
            self.assertEqual(copy_stats.summary("all")["total"], 9)
        finally:
            copy_db.close()

    def test_clear_all_reclaims_space(self) -> None:
        rows = [(f"2025-01-{(day % 28) + 1:02d} {hour:02d}:{m:02d}:00", f"Key{chr(65 + (m % 26))}", "A", "letter", 1)
                for day in range(10) for hour in range(12) for m in range(30)]
        self.repo.add_buffered_counts(rows, [], [])
        self.db.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        size_before = self.path.stat().st_size
        self.repo.clear_all()
        size_after = self.path.stat().st_size
        self.assertLess(size_after, size_before)


if __name__ == "__main__":
    unittest.main()
