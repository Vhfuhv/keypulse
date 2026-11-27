from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
from datetime import datetime
from pathlib import Path


SCHEMA_VERSION = 3

SCHEMA = """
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

CREATE TABLE IF NOT EXISTS hourly_totals (
    hour_start TEXT NOT NULL PRIMARY KEY,
    count INTEGER NOT NULL DEFAULT 0
) WITHOUT ROWID;
"""

# The primary keys already start with minute_start, so these only cost space.
REDUNDANT_INDEXES = (
    "idx_key_counts_minute",
    "idx_combo_counts_minute",
    "idx_symbol_counts_minute",
)


def _open_connection(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=5.0, check_same_thread=False)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("PRAGMA cache_size = -16000")
    except Exception:
        conn.close()
        raise
    return conn


def _quarantine_corrupt_db(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.stem}.corrupt.{stamp}{path.suffix}")
    counter = 1
    while backup.exists():
        backup = path.with_name(f"{path.stem}.corrupt.{stamp}-{counter}{path.suffix}")
        counter += 1
    if path.exists():
        os.replace(path, backup)
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{path}{suffix}")
        if sidecar.exists():
            try:
                os.replace(sidecar, Path(f"{backup}{suffix}"))
            except OSError:
                pass
    return backup


def _is_corruption_error(exc: sqlite3.DatabaseError) -> bool:
    if isinstance(exc, sqlite3.OperationalError):
        msg = str(exc).lower()
        return any(token in msg for token in ("malformed", "not a database", "corrupt", "file is encrypted"))
    return True


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = threading.RLock()
        self.recovered_from: Path | None = None
        self.conn = self._open_or_recover(path)
        self._initialize()

    def _open_or_recover(self, path: Path) -> sqlite3.Connection:
        existed = path.exists() and path.stat().st_size > 0
        conn: sqlite3.Connection | None = None
        try:
            conn = _open_connection(path)
            if existed:
                row = conn.execute("PRAGMA quick_check(1)").fetchone()
                if not row or str(row[0]).lower() != "ok":
                    raise sqlite3.DatabaseError(f"quick_check failed: {row[0] if row else 'empty'}")
            return conn
        except sqlite3.DatabaseError as exc:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
            if not _is_corruption_error(exc):
                raise
            self.recovered_from = _quarantine_corrupt_db(path)
            return _open_connection(path)

    def _initialize(self) -> None:
        with self.lock:
            is_empty = not self.conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            if is_empty:
                self.conn.execute("PRAGMA auto_vacuum = INCREMENTAL")
            self.conn.execute("PRAGMA journal_mode = WAL")
            self.conn.execute("PRAGMA synchronous = NORMAL")
            self.conn.executescript(SCHEMA)

            version = int(self.conn.execute("PRAGMA user_version").fetchone()[0])
            if version < SCHEMA_VERSION:
                with self.conn:
                    if version < 2:
                        legacy_changed = migrate_legacy_key_codes(self.conn)
                        if version < 1 or legacy_changed:
                            rebuild_rollups(self.conn)
                        else:
                            backfill_hourly_totals(self.conn)
                        if version < 1:
                            for index_name in REDUNDANT_INDEXES:
                                self.conn.execute(f"DROP INDEX IF EXISTS {index_name}")
                    elif version < 3:
                        backfill_hourly_totals(self.conn)
                    self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def backup_to(self, target: Path) -> None:
        """Create a consistent WAL-safe backup via SQLite's Online Backup API."""
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".keypulse-backup-", suffix=".sqlite3", dir=target.parent)
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            with self.lock:
                dst = sqlite3.connect(tmp_path)
                try:
                    self.conn.backup(dst)
                finally:
                    dst.close()
            os.replace(tmp_path, target)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def reclaim_space(self, full: bool = False) -> None:
        with self.lock:
            self.conn.commit()
            if full:
                self.conn.execute("PRAGMA auto_vacuum = INCREMENTAL")
                self.conn.execute("VACUUM")
                self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            else:
                self.conn.execute("PRAGMA incremental_vacuum(256)")
                self.conn.execute("PRAGMA wal_checkpoint(PASSIVE)")

    def close(self) -> None:
        with self.lock:
            try:
                self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:
                pass
            self.conn.close()


def backfill_hourly_totals(conn: sqlite3.Connection) -> None:
    """Populate ``hourly_totals`` from ``minute_totals`` (or ``key_counts``)."""
    conn.execute("DELETE FROM hourly_totals")
    conn.execute(
        """
        INSERT INTO hourly_totals (hour_start, count)
        SELECT substr(minute_start, 1, 13) || ':00:00', SUM(count)
        FROM minute_totals
        GROUP BY substr(minute_start, 1, 13)
        """
    )


def rebuild_rollups(conn: sqlite3.Connection) -> None:
    """Recompute every rollup table from the minute-level tables."""
    for table in ("daily_key_counts", "daily_combo_counts", "daily_symbol_counts", "minute_totals", "hourly_totals"):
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
    backfill_hourly_totals(conn)


LEGACY_VK_MAPPINGS = {
    "<96>": ("Numpad0", "Num 0", "numpad"),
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

LEGACY_KEY_CODE_MAP = {
    **LEGACY_VK_MAPPINGS,
    **{
        f"Char{index:04X}": (f"Key{chr(ord('A') + index - 1)}", chr(ord("A") + index - 1), "letter")
        for index in range(1, 27)
    },
}


def migrate_legacy_key_codes(conn: sqlite3.Connection) -> bool:
    """Rewrite key codes produced by older versions in a single scan. Return True if rows changed."""
    old_codes = tuple(LEGACY_KEY_CODE_MAP)
    placeholders = ",".join("?" for _ in old_codes)
    rows = conn.execute(
        f"""
        SELECT minute_start, key_code, count
        FROM key_counts
        WHERE key_code IN ({placeholders})
        """,
        old_codes,
    ).fetchall()
    changed = bool(rows)
    if rows:
        merged = [
            (minute_start, *LEGACY_KEY_CODE_MAP[old_code], count)
            for minute_start, old_code, count in rows
        ]
        conn.executemany(
            """
            INSERT INTO key_counts (minute_start, key_code, key_label, key_type, count)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(minute_start, key_code)
            DO UPDATE SET count = count + excluded.count,
                          key_label = excluded.key_label,
                          key_type = excluded.key_type
            """,
            merged,
        )
        conn.execute(f"DELETE FROM key_counts WHERE key_code IN ({placeholders})", old_codes)

    return migrate_legacy_combo_names(conn) or changed


def migrate_legacy_combo_names(conn: sqlite3.Connection) -> bool:
    updates: list[tuple[str, str, str, int]] = []
    for minute_start, combo_name, count in conn.execute(
        "SELECT minute_start, combo_name, count FROM combo_counts"
    ):
        new_name = _normalize_combo_name(combo_name)
        if new_name != combo_name:
            updates.append((minute_start, combo_name, new_name, count))
    if not updates:
        return False
    conn.executemany(
        """
        INSERT INTO combo_counts (minute_start, combo_name, count)
        VALUES (?, ?, ?)
        ON CONFLICT(minute_start, combo_name)
        DO UPDATE SET count = count + excluded.count
        """,
        [(minute_start, new_name, count) for minute_start, _old, new_name, count in updates],
    )
    conn.executemany(
        "DELETE FROM combo_counts WHERE minute_start = ? AND combo_name = ?",
        [(minute_start, old_name) for minute_start, old_name, _new, _count in updates],
    )
    return True


_CONTROL_COMBO_LABELS = {27: "[", 28: "\\", 29: "]"}


def _normalize_combo_name(combo_name: str) -> str:
    parts = combo_name.split("+")
    normalized: list[str] = []
    changed = False
    for part in parts:
        if len(part) == 1 and 1 <= ord(part) <= 26:
            normalized.append(chr(ord("A") + ord(part) - 1))
            changed = True
        elif len(part) == 1 and ord(part) in _CONTROL_COMBO_LABELS:
            normalized.append(_CONTROL_COMBO_LABELS[ord(part)])
            changed = True
        else:
            normalized.append(part)
    return "+".join(normalized) if changed else combo_name
