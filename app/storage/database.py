from __future__ import annotations

import sqlite3
from pathlib import Path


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

CREATE INDEX IF NOT EXISTS idx_key_counts_minute ON key_counts (minute_start);
CREATE INDEX IF NOT EXISTS idx_combo_counts_minute ON combo_counts (minute_start);
CREATE INDEX IF NOT EXISTS idx_symbol_counts_minute ON symbol_counts (minute_start);
"""


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        migrate_legacy_key_codes(self.conn)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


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


def migrate_legacy_key_codes(conn: sqlite3.Connection) -> None:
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

    migrate_legacy_combo_names(conn)


def migrate_legacy_combo_names(conn: sqlite3.Connection) -> None:
    rows = list(conn.execute("SELECT minute_start, combo_name, count FROM combo_counts"))
    for minute_start, combo_name, count in rows:
        new_name = _normalize_combo_name(combo_name)
        if new_name == combo_name:
            continue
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
