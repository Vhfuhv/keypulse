from __future__ import annotations

import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from app.stats.service import StatsService
from app.storage.database import Database
from app.storage.repository import StatsRepository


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
                ],
            )
            conn.execute("INSERT INTO combo_counts VALUES (?, ?, ?)", (minute(0), "Ctrl+\x03", 4))
            conn.commit()
            conn.close()

            db = Database(path)
            stats = StatsService(StatsRepository(db.conn))
            self.assertEqual(db.conn.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(stats.summary("today")["total"], 7)
            self.assertEqual(stats.summary("all")["total"], 14)
            self.assertIn(("Num 4", 7), stats.top_keys("all"))
            self.assertEqual(stats.top_combos("all"), [("Ctrl+C", 4)])
            indexes = db.conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND name LIKE 'idx_%'"
            ).fetchall()
            self.assertEqual(indexes, [])
            db.close()
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
