from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Iterable


MINUTE_TABLES = ("key_counts", "combo_counts", "symbol_counts", "minute_totals")
DAILY_TABLES = ("daily_key_counts", "daily_combo_counts", "daily_symbol_counts")


class StatsRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def add_buffered_counts(
        self,
        key_rows: Iterable[tuple[str, str, str, str, int]],
        combo_rows: Iterable[tuple[str, str, int]],
        symbol_rows: Iterable[tuple[str, str, int]],
    ) -> None:
        key_rows = list(key_rows)
        combo_rows = list(combo_rows)
        symbol_rows = list(symbol_rows)
        with self.conn:
            self._add_key_counts_no_commit(key_rows)
            self._add_combo_counts_no_commit(combo_rows)
            self._add_symbol_counts_no_commit(symbol_rows)
            self._add_rollups_no_commit(key_rows, combo_rows, symbol_rows)

    def _add_key_counts_no_commit(self, rows: list[tuple[str, str, str, str, int]]) -> None:
        if not rows:
            return
        self.conn.executemany(
            """
            INSERT INTO key_counts (minute_start, key_code, key_label, key_type, count)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(minute_start, key_code)
            DO UPDATE SET count = count + excluded.count,
                          key_label = excluded.key_label,
                          key_type = excluded.key_type
            """,
            rows,
        )

    def _add_combo_counts_no_commit(self, rows: list[tuple[str, str, int]]) -> None:
        if not rows:
            return
        self.conn.executemany(
            """
            INSERT INTO combo_counts (minute_start, combo_name, count)
            VALUES (?, ?, ?)
            ON CONFLICT(minute_start, combo_name)
            DO UPDATE SET count = count + excluded.count
            """,
            rows,
        )

    def _add_symbol_counts_no_commit(self, rows: list[tuple[str, str, int]]) -> None:
        if not rows:
            return
        self.conn.executemany(
            """
            INSERT INTO symbol_counts (minute_start, symbol, count)
            VALUES (?, ?, ?)
            ON CONFLICT(minute_start, symbol)
            DO UPDATE SET count = count + excluded.count
            """,
            rows,
        )

    def _add_rollups_no_commit(
        self,
        key_rows: list[tuple[str, str, str, str, int]],
        combo_rows: list[tuple[str, str, int]],
        symbol_rows: list[tuple[str, str, int]],
    ) -> None:
        daily_keys: dict[tuple[str, str], list] = {}
        minute_totals: Counter[str] = Counter()
        for minute, code, label, kind, count in key_rows:
            entry = daily_keys.setdefault((minute[:10], code), [label, kind, 0])
            entry[0], entry[1] = label, kind
            entry[2] += count
            minute_totals[minute] += count
        daily_combos: Counter[tuple[str, str]] = Counter()
        for minute, combo, count in combo_rows:
            daily_combos[(minute[:10], combo)] += count
        daily_symbols: Counter[tuple[str, str]] = Counter()
        for minute, symbol, count in symbol_rows:
            daily_symbols[(minute[:10], symbol)] += count

        if daily_keys:
            self.conn.executemany(
                """
                INSERT INTO daily_key_counts (day, key_code, key_label, key_type, count)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(day, key_code)
                DO UPDATE SET count = count + excluded.count,
                              key_label = excluded.key_label,
                              key_type = excluded.key_type
                """,
                [(day, code, label, kind, count) for (day, code), (label, kind, count) in daily_keys.items()],
            )
        if minute_totals:
            self.conn.executemany(
                """
                INSERT INTO minute_totals (minute_start, count)
                VALUES (?, ?)
                ON CONFLICT(minute_start)
                DO UPDATE SET count = count + excluded.count
                """,
                list(minute_totals.items()),
            )
        if daily_combos:
            self.conn.executemany(
                """
                INSERT INTO daily_combo_counts (day, combo_name, count)
                VALUES (?, ?, ?)
                ON CONFLICT(day, combo_name)
                DO UPDATE SET count = count + excluded.count
                """,
                [(day, combo, count) for (day, combo), count in daily_combos.items()],
            )
        if daily_symbols:
            self.conn.executemany(
                """
                INSERT INTO daily_symbol_counts (day, symbol, count)
                VALUES (?, ?, ?)
                ON CONFLICT(day, symbol)
                DO UPDATE SET count = count + excluded.count
                """,
                [(day, symbol, count) for (day, symbol), count in daily_symbols.items()],
            )

    def fetchall(self, query: str, params: tuple = ()) -> list[sqlite3.Row]:
        return list(self.conn.execute(query, params))

    def delete_before_day(self, cutoff_day: str) -> None:
        """Delete every record before ``cutoff_day`` (YYYY-MM-DD)."""
        cutoff_minute = f"{cutoff_day} 00:00:00"
        with self.conn:
            for table in MINUTE_TABLES:
                self.conn.execute(f"DELETE FROM {table} WHERE minute_start < ?", (cutoff_minute,))
            for table in DAILY_TABLES:
                self.conn.execute(f"DELETE FROM {table} WHERE day < ?", (cutoff_day,))

    def clear_today(self, day_start: str, day_end: str) -> None:
        with self.conn:
            for table in MINUTE_TABLES:
                self.conn.execute(
                    f"DELETE FROM {table} WHERE minute_start >= ? AND minute_start < ?",
                    (day_start, day_end),
                )
            for table in DAILY_TABLES:
                self.conn.execute(
                    f"DELETE FROM {table} WHERE day >= ? AND day < ?",
                    (day_start[:10], day_end[:10]),
                )

    def clear_all(self) -> None:
        with self.conn:
            for table in (*MINUTE_TABLES, *DAILY_TABLES):
                self.conn.execute(f"DELETE FROM {table}")

    def export_csv(self, path: Path, start: str | None, end: str | None) -> None:
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["table", "minute_start", "name", "label", "type", "count"])
            for row in self._export_rows(start, end):
                writer.writerow(row)

    def export_json(self, path: Path, start: str | None, end: str | None) -> None:
        payload = [
            {
                "table": table,
                "minute_start": minute,
                "name": name,
                "label": label,
                "type": kind,
                "count": count,
            }
            for table, minute, name, label, kind, count in self._export_rows(start, end)
        ]
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _export_rows(self, start: str | None, end: str | None) -> list[tuple]:
        where, params = _where_period(start, end)
        rows: list[tuple] = []
        for row in self.conn.execute(
            f"""
            SELECT minute_start, key_code, key_label, key_type, count
            FROM key_counts {where}
            ORDER BY minute_start
            """,
            params,
        ):
            rows.append(("key_counts", row[0], row[1], row[2], row[3], row[4]))
        for row in self.conn.execute(
            f"""
            SELECT minute_start, combo_name, count
            FROM combo_counts {where}
            ORDER BY minute_start
            """,
            params,
        ):
            rows.append(("combo_counts", row[0], row[1], "", "combo", row[2]))
        for row in self.conn.execute(
            f"""
            SELECT minute_start, symbol, count
            FROM symbol_counts {where}
            ORDER BY minute_start
            """,
            params,
        ):
            rows.append(("symbol_counts", row[0], row[1], row[1], "symbol", row[2]))
        return rows


def _where_period(start: str | None, end: str | None) -> tuple[str, tuple]:
    if start and end:
        return "WHERE minute_start >= ? AND minute_start < ?", (start, end)
    if start:
        return "WHERE minute_start >= ?", (start,)
    if end:
        return "WHERE minute_start < ?", (end,)
    return "", ()
