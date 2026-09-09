from pathlib import Path
import tempfile

from app.storage.database import Database


def main() -> None:
    path = Path(tempfile.mkdtemp()) / "t.sqlite3"
    db = Database(path)
    db.conn.execute(
        "INSERT INTO key_counts VALUES (?, ?, ?, ?, ?)",
        ("2026-06-29 10:00:00", "<100>", "<100>", "unknown", 7),
    )
    db.conn.execute(
        "INSERT INTO key_counts VALUES (?, ?, ?, ?, ?)",
        ("2026-06-29 10:00:00", "Char0003", "\x03", "symbol", 2),
    )
    db.conn.execute(
        "INSERT INTO combo_counts VALUES (?, ?, ?)",
        ("2026-06-29 10:00:00", "Ctrl+\x03", 5),
    )
    db.conn.commit()
    db.close()

    db = Database(path)
    key_rows = [tuple(row) for row in db.conn.execute("SELECT key_code, key_label, key_type, count FROM key_counts ORDER BY key_code")]
    combo_rows = [tuple(row) for row in db.conn.execute("SELECT combo_name, count FROM combo_counts")]
    print(key_rows)
    print(combo_rows)
    db.close()


if __name__ == "__main__":
    main()
