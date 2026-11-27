from __future__ import annotations

import csv
import json
import os
import sqlite3
import tempfile
import threading
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator

from app.storage.database import rebuild_rollups


MINUTE_TABLES = ("key_counts", "combo_counts", "symbol_counts", "minute_totals")
HOUR_TABLES = ("hourly_totals",)
DAILY_TABLES = ("daily_key_counts", "daily_combo_counts", "daily_symbol_counts")
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: object) -> object:
    """Prevent spreadsheet apps (Excel) from evaluating symbol cells as formulas."""
    if isinstance(value, str) and value and value[0] in _CSV_FORMULA_PREFIXES:
        return "'" + value
    return value


def _iter_export_rows(conn: sqlite3.Connection, start: str | None, end: str | None) -> Iterator[tuple]:
    where, params = _where_period(start, end)
    for row in conn.execute(
        f"""
        SELECT minute_start, key_code, key_label, key_type, count
        FROM key_counts {where}
        ORDER BY minute_start
        """,
        params,
    ):
        yield ("key_counts", row[0], row[1], row[2], row[3], row[4])
    for row in conn.execute(
        f"""
        SELECT minute_start, combo_name, count
        FROM combo_counts {where}
        ORDER BY minute_start
        """,
        params,
    ):
        yield ("combo_counts", row[0], row[1], "", "combo", row[2])
    for row in conn.execute(
        f"""
        SELECT minute_start, symbol, count
        FROM symbol_counts {where}
        ORDER BY minute_start
        """,
        params,
    ):
        yield ("symbol_counts", row[0], row[1], row[1], "symbol", row[2])


def _atomic_write(path: Path, writer_fn) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".keypulse-export-", suffix=path.suffix or ".tmp", dir=path.parent)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        writer_fn(tmp_path)
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def export_csv_from_connection(
    conn: sqlite3.Connection,
    path: Path,
    start: str | None,
    end: str | None,
) -> None:
    def _write(tmp_path: Path) -> None:
        with tmp_path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["table", "minute_start", "name", "label", "type", "count"])
            for table, minute, name, label, kind, count in _iter_export_rows(conn, start, end):
                writer.writerow([table, minute, _csv_safe(name), _csv_safe(label), _csv_safe(kind), count])

    _atomic_write(path, _write)


def export_json_from_connection(
    conn: sqlite3.Connection,
    path: Path,
    start: str | None,
    end: str | None,
) -> None:
    def _write(tmp_path: Path) -> None:
        with tmp_path.open("w", encoding="utf-8", newline="\n") as file:
            file.write("[")
            first = True
            for table, minute, name, label, kind, count in _iter_export_rows(conn, start, end):
                item = {
                    "table": table,
                    "minute_start": minute,
                    "name": name,
                    "label": label,
                    "type": kind,
                    "count": count,
                }
                file.write("\n  " if first else ",\n  ")
                file.write(json.dumps(item, ensure_ascii=False))
                first = False
            file.write("\n]\n" if not first else "]\n")

    _atomic_write(path, _write)


def export_from_db_path(
    db_path: Path,
    kind: str,
    target: Path,
    start: str | None,
    end: str | None,
) -> None:
    """Run a streaming export using an independent read-only connection."""
    conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=5.0)
    try:
        conn.execute("PRAGMA busy_timeout = 5000")
        if kind == "json":
            export_json_from_connection(conn, target, start, end)
        else:
            export_csv_from_connection(conn, target, start, end)
    finally:
        conn.close()


class StatsRepository:
    def __init__(self, conn: sqlite3.Connection, lock: threading.RLock | None = None) -> None:
        self.conn = conn
        self._lock = lock or threading.RLock()
        self.revision = 0

    def add_buffered_counts(
        self,
        key_rows: Iterable[tuple[str, str, str, str, int]],
        combo_rows: Iterable[tuple[str, str, int]],
        symbol_rows: Iterable[tuple[str, str, int]],
    ) -> None:
        key_rows = list(key_rows)
        combo_rows = list(combo_rows)
        symbol_rows = list(symbol_rows)
        with self._lock:
            with self.conn:
                self._add_key_counts_no_commit(key_rows)
                self._add_combo_counts_no_commit(combo_rows)
                self._add_symbol_counts_no_commit(symbol_rows)
                self._add_rollups_no_commit(key_rows, combo_rows, symbol_rows)
            if key_rows or combo_rows or symbol_rows:
                self.revision += 1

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
        hourly_totals: Counter[str] = Counter()
        for minute, code, label, kind, count in key_rows:
            entry = daily_keys.setdefault((minute[:10], code), [label, kind, 0])
            entry[0], entry[1] = label, kind
            entry[2] += count
            minute_totals[minute] += count
            hourly_totals[f"{minute[:13]}:00:00"] += count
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
        if hourly_totals:
            self.conn.executemany(
                """
                INSERT INTO hourly_totals (hour_start, count)
                VALUES (?, ?)
                ON CONFLICT(hour_start)
                DO UPDATE SET count = count + excluded.count
                """,
                list(hourly_totals.items()),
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
        with self._lock:
            return list(self.conn.execute(query, params))

    def delete_before_day(self, cutoff_day: str) -> int:
        """Delete every record before ``cutoff_day`` (YYYY-MM-DD). Returns removed rows."""
        cutoff_minute = f"{cutoff_day} 00:00:00"
        removed = 0
        with self._lock:
            with self.conn:
                for table in MINUTE_TABLES:
                    cur = self.conn.execute(f"DELETE FROM {table} WHERE minute_start < ?", (cutoff_minute,))
                    removed += max(0, cur.rowcount)
                for table in HOUR_TABLES:
                    cur = self.conn.execute(f"DELETE FROM {table} WHERE hour_start < ?", (cutoff_minute,))
                    removed += max(0, cur.rowcount)
                for table in DAILY_TABLES:
                    cur = self.conn.execute(f"DELETE FROM {table} WHERE day < ?", (cutoff_day,))
                    removed += max(0, cur.rowcount)
            if removed > 0:
                self.revision += 1
                self.conn.execute("PRAGMA incremental_vacuum(256)")
        return removed

    def clear_today(self, day_start: str, day_end: str) -> None:
        with self._lock:
            with self.conn:
                for table in MINUTE_TABLES:
                    self.conn.execute(
                        f"DELETE FROM {table} WHERE minute_start >= ? AND minute_start < ?",
                        (day_start, day_end),
                    )
                for table in HOUR_TABLES:
                    self.conn.execute(
                        f"DELETE FROM {table} WHERE hour_start >= ? AND hour_start < ?",
                        (day_start, day_end),
                    )
                for table in DAILY_TABLES:
                    self.conn.execute(
                        f"DELETE FROM {table} WHERE day >= ? AND day < ?",
                        (day_start[:10], day_end[:10]),
                    )
            self.revision += 1
            self.conn.execute("PRAGMA incremental_vacuum(256)")

    def clear_all(self) -> None:
        with self._lock:
            with self.conn:
                for table in (*MINUTE_TABLES, *HOUR_TABLES, *DAILY_TABLES):
                    self.conn.execute(f"DELETE FROM {table}")
            self.revision += 1
            self.conn.execute("PRAGMA auto_vacuum = INCREMENTAL")
            self.conn.execute("VACUUM")
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def export_csv(self, path: Path, start: str | None, end: str | None) -> None:
        with self._lock:
            export_csv_from_connection(self.conn, path, start, end)

    def export_json(self, path: Path, start: str | None, end: str | None) -> None:
        with self._lock:
            export_json_from_connection(self.conn, path, start, end)

    def import_json(self, path: Path, mode: str = "merge") -> int:
        """Import records from a KeyPulse JSON export (``merge`` or ``replace``)."""
        if mode not in ("merge", "replace"):
            raise ValueError(f"unsupported import mode: {mode}")
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("导入文件格式无效：根节点必须是 JSON 数组")

        key_rows: list[tuple[str, str, str, str, int]] = []
        combo_rows: list[tuple[str, str, int]] = []
        symbol_rows: list[tuple[str, str, int]] = []

        for entry in raw:
            if not isinstance(entry, dict):
                continue
            table = entry.get("table")
            minute = entry.get("minute_start")
            name = entry.get("name")
            count = entry.get("count")
            if not (isinstance(minute, str) and len(minute) == 19 and isinstance(name, str) and name):
                continue
            if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
                continue
            if table == "key_counts":
                label = entry.get("label")
                kind = entry.get("type")
                key_rows.append(
                    (
                        minute,
                        name,
                        label if isinstance(label, str) and label else name,
                        kind if isinstance(kind, str) and kind else "unknown",
                        count,
                    )
                )
            elif table == "combo_counts":
                combo_rows.append((minute, name, count))
            elif table == "symbol_counts":
                symbol_rows.append((minute, name, count))

        with self._lock:
            with self.conn:
                if mode == "replace":
                    for table in (*MINUTE_TABLES, *HOUR_TABLES, *DAILY_TABLES):
                        self.conn.execute(f"DELETE FROM {table}")
                self._add_key_counts_no_commit(key_rows)
                self._add_combo_counts_no_commit(combo_rows)
                self._add_symbol_counts_no_commit(symbol_rows)
                rebuild_rollups(self.conn)
            self.revision += 1
        return len(key_rows) + len(combo_rows) + len(symbol_rows)

    def _export_rows(self, start: str | None, end: str | None) -> Iterator[tuple]:
        return _iter_export_rows(self.conn, start, end)


def _where_period(start: str | None, end: str | None) -> tuple[str, tuple]:
    if start and end:
        return "WHERE minute_start >= ? AND minute_start < ?", (start, end)
    if start:
        return "WHERE minute_start >= ?", (start,)
    if end:
        return "WHERE minute_start < ?", (end,)
    return "", ()
