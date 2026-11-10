from __future__ import annotations

import sqlite3
from pathlib import Path


SCHEMA_VERSION = 1

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS key_counts (
    minute_start TEXT NOT NULL,
    key_code TEXT NOT NULL,
    key_label TEXT NOT NULL,
    key_type TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (minute_start, key_code)
);

CREATE TABLE IF NOT EXISTS combo_counts (
    minute_start TEXT NOT NULL,
    combo_name TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (minute_start, combo_name)
);

CREATE TABLE IF NOT EXISTS symbol_counts (
    minute_start TEXT NOT NULL,
    symbol TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (minute_start, symbol)
);

-- Rollups maintained alongside the minute tables. Statistics read from these
-- so week/month/year views do not scan millions of minute-level rows.
CREATE TABLE IF NOT EXISTS daily_key_counts (
    day TEXT NOT NULL,
    key_code TEXT NOT NULL,
    key_label TEXT NOT NULL,
    key_type TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, key_code)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS daily_combo_counts (
    day TEXT NOT NULL,
    combo_name TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, combo_name)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS daily_symbol_counts (
    day TEXT NOT NULL,
    symbol TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, symbol)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS minute_totals (
    minute_start TEXT NOT NULL PRIMARY KEY,
    count INTEGER NOT NULL DEFAULT 0
) WITHOUT ROWID;
"""

# The primary keys already start with minute_start, so these only cost space.
REDUNDANT_INDEXES = (
    "idx_key_counts_minute",
    "idx_combo_counts_minute",
    "idx_symbol_counts_minute",
)


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        legacy_changed = migrate_legacy_key_codes(self.conn)
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        if version < 1 or legacy_changed:
            rebuild_rollups(self.conn)
        if version < 1:
            for index_name in REDUNDANT_INDEXES:
                self.conn.execute(f"DROP INDEX IF EXISTS {index_name}")
        if version < SCHEMA_VERSION:
            self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


def rebuild_rollups(conn: sqlite3.Connection) -> None:
    """Recompute every rollup table from the minute-level tables."""
    for table in ("daily_key_counts", "daily_combo_counts", "daily_symbol_counts", "minute_totals"):
        conn.execute(f"DELETE FROM {table}")
    conn.execute(
        """
        INSERT INTO daily_key_counts (day, key_code, key_label, key_type, count)
        SELECT substr(minute_start, 1, 10), key_code, MAX(key_label), MAX(key_type), SUM(count)
        FROM key_counts
        GROUP BY substr(minute_start, 1, 10), key_code
        """
    )
    conn.execute(
        """
        INSERT INTO daily_combo_counts (day, combo_name, count)
        SELECT substr(minute_start, 1, 10), combo_name, SUM(count)
        FROM combo_counts
        GROUP BY substr(minute_start, 1, 10), combo_name
        """
    )
    conn.execute(
        """
        INSERT INTO daily_symbol_counts (day, symbol, count)
        SELECT substr(minute_start, 1, 10), symbol, SUM(count)
        FROM symbol_counts
        GROUP BY substr(minute_start, 1, 10), symbol
        """
    )
    conn.execute(
        """
        INSERT INTO minute_totals (minute_start, count)
        SELECT minute_start, SUM(count)
        FROM key_counts
        GROUP BY minute_start
        """
    )


LEGACY_VK_MAPPINGS = {
    "<97>": ("Numpad1", "Num 1", "numpad"),
    "<98>": ("Numpad2", "Num 2", "numpad"),
    "<99>": ("Numpad3", "Num 3", "numpad"),
    "<100>": ("Numpad4", "Num 4", "numpad"),
    "<101>": ("Numpad5", "Num 5", "numpad"),
    "<102>": ("Numpad6", "Num 6", "numpad"),
    "<103>": ("Numpad7", "Num 7", "numpad"),
    "<104>": ("Numpad8", "Num 8", "numpad"),
    "<105>": ("Numpad9", "Num 9", "numpad"),
    "<106>": ("NumpadMultiply", "Num *", "numpad"),
    "<107>": ("NumpadAdd", "Num +", "numpad"),
    "<109>": ("NumpadSubtract", "Num -", "numpad"),
    "<110>": ("NumpadDecimal", "Num .", "numpad"),
    "<111>": ("NumpadDivide", "Num /", "numpad"),
}


def migrate_legacy_key_codes(conn: sqlite3.Connection) -> bool:
    """Rewrite key codes produced by older versions. Return True if rows changed."""
    changed = False
    for old_code, (new_code, label, kind) in LEGACY_VK_MAPPINGS.items():
        rows = list(
            conn.execute(
                """
                SELECT minute_start, count
                FROM key_counts
                WHERE key_code = ?
                """,
                (old_code,),
            )
        )
        changed = changed or bool(rows)
        for minute_start, count in rows:
            conn.execute(
                """
                INSERT INTO key_counts (minute_start, key_code, key_label, key_type, count)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(minute_start, key_code)
                DO UPDATE SET count = count + excluded.count,
                              key_label = excluded.key_label,
                              key_type = excluded.key_type
                """,
                (minute_start, new_code, label, kind, count),
            )
        conn.execute("DELETE FROM key_counts WHERE key_code = ?", (old_code,))

    for index in range(1, 27):
        old_code = f"Char{index:04X}"
        letter = chr(ord("A") + index - 1)
        rows = list(
            conn.execute(
                """
                SELECT minute_start, count
                FROM key_counts
                WHERE key_code = ?
                """,
                (old_code,),
            )
        )
        changed = changed or bool(rows)
        for minute_start, count in rows:
            conn.execute(
                """
                INSERT INTO key_counts (minute_start, key_code, key_label, key_type, count)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(minute_start, key_code)
                DO UPDATE SET count = count + excluded.count,
                              key_label = excluded.key_label,
                              key_type = excluded.key_type
                """,
                (minute_start, f"Key{letter}", letter, "letter", count),
            )
        conn.execute("DELETE FROM key_counts WHERE key_code = ?", (old_code,))

    return migrate_legacy_combo_names(conn) or changed


def migrate_legacy_combo_names(conn: sqlite3.Connection) -> bool:
    changed = False
    rows = list(conn.execute("SELECT minute_start, combo_name, count FROM combo_counts"))
    for minute_start, combo_name, count in rows:
        new_name = _normalize_combo_name(combo_name)
        if new_name == combo_name:
            continue
        changed = True
        conn.execute(
            """
            INSERT INTO combo_counts (minute_start, combo_name, count)
            VALUES (?, ?, ?)
            ON CONFLICT(minute_start, combo_name)
            DO UPDATE SET count = count + excluded.count
            """,
            (minute_start, new_name, count),
        )
        conn.execute(
            "DELETE FROM combo_counts WHERE minute_start = ? AND combo_name = ?",
            (minute_start, combo_name),
        )
    return changed


def _normalize_combo_name(combo_name: str) -> str:
    parts = combo_name.split("+")
    normalized: list[str] = []
    changed = False
    for part in parts:
        if len(part) == 1 and 1 <= ord(part) <= 26:
            normalized.append(chr(ord("A") + ord(part) - 1))
            changed = True
        else:
            normalized.append(part)
    return "+".join(normalized) if changed else combo_name
