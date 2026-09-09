from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Iterable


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

    def fetchall(self, query: str, params: tuple = ()) -> list[sqlite3.Row]:
        return list(self.conn.execute(query, params))

    def delete_before(self, cutoff_minute: str) -> None:
        for table in ("key_counts", "combo_counts", "symbol_counts"):
            self.conn.execute(f"DELETE FROM {table} WHERE minute_start < ?", (cutoff_minute,))
        self.conn.commit()

    def clear_today(self, day_start: str, day_end: str) -> None:
        for table in ("key_counts", "combo_counts", "symbol_counts"):
            self.conn.execute(
                f"DELETE FROM {table} WHERE minute_start >= ? AND minute_start < ?",
                (day_start, day_end),
            )
        self.conn.commit()

    def clear_all(self) -> None:
        for table in ("key_counts", "combo_counts", "symbol_counts"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()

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
