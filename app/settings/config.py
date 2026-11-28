from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any


APP_NAME = "KeyPulse"

DEFAULTS: dict[str, Any] = {
    "retention_days": 365,
    "close_hint_seen": False,
    "start_paused": False,
    "close_to_tray": True,
    "theme": "system",
    "scheme": "pine",
    "accent": "#26855E",
    "keyboard_layout": "87",
    "autostart_tray_only": True,
    "break_reminder": True,
    "break_work_minutes": 50,
    "break_rest_minutes": 5,
}


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / APP_NAME
    return Path.home() / f".{APP_NAME.lower()}"


def _coerce_value(key: str, value: Any) -> tuple[bool, Any]:
    """Validate known setting keys against their expected default types."""
    if key not in DEFAULTS:
        return True, value
    default = DEFAULTS[key]
    if isinstance(default, bool):
        return isinstance(value, bool), value
    if isinstance(default, int):
        if isinstance(value, bool):
            return False, default
        try:
            return True, int(value)
        except (TypeError, ValueError):
            return False, default
    if isinstance(default, str):
        return isinstance(value, str), value
    return True, value


class ConfigManager:
    def __init__(self, path: Path | None = None) -> None:
        self._lock = threading.RLock()
        self.data_dir = path.parent if path else app_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = path or self.data_dir / "settings.json"
        self._data: dict[str, Any] = dict(DEFAULTS)
        self.load()

    @property
    def database_path(self) -> Path:
        return self.data_dir / "keypulse.sqlite3"

    def _backup_corrupt_file(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.path.with_name(f"{self.path.name}.bak.{stamp}")
        try:
            os.replace(self.path, backup)
        except OSError:
            pass

    def load(self) -> None:
        with self._lock:
            if not self.path.exists():
                self.save()
                return
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError, UnicodeDecodeError):
                self._backup_corrupt_file()
                return
            if not isinstance(loaded, dict):
                self._backup_corrupt_file()
                return
            for key, value in loaded.items():
                ok, coerced = _coerce_value(key, value)
                if ok:
                    self._data[key] = coerced

    def save(self) -> None:
        with self._lock:
            payload = json.dumps(self._data, ensure_ascii=False, indent=2)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path: Path | None = None
            try:
                fd, tmp_name = tempfile.mkstemp(
                    prefix=".settings-",
                    suffix=".tmp",
                    dir=self.path.parent,
                )
                tmp_path = Path(tmp_name)
                with os.fdopen(fd, "w", encoding="utf-8") as file:
                    file.write(payload)
                    file.flush()
                    os.fsync(file.fileno())
                os.replace(tmp_path, self.path)
            except OSError:
                if tmp_path is not None:
                    try:
                        tmp_path.unlink(missing_ok=True)
                    except OSError:
                        pass

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            ok, coerced = _coerce_value(key, value)
            if not ok:
                return
            self._data[key] = coerced
            self.save()
