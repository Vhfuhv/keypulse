from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


APP_NAME = "KeyPulse"


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / APP_NAME
    return Path.home() / f".{APP_NAME.lower()}"


class ConfigManager:
    def __init__(self, path: Path | None = None) -> None:
        self.data_dir = path.parent if path else app_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = path or self.data_dir / "settings.json"
        self._data: dict[str, Any] = {
            "retention_days": 365,
            "close_hint_seen": False,
            "start_paused": False,
            "close_to_tray": True,
            "theme": "system",
            "accent": "#3B6CF6",
            "keyboard_layout": "87",
            "autostart_tray_only": True,
            "break_reminder": True,
            "break_work_minutes": 50,
            "break_rest_minutes": 5,
        }
        self.load()

    @property
    def database_path(self) -> Path:
        return self.data_dir / "keypulse.sqlite3"

    def load(self) -> None:
        if not self.path.exists():
            self.save()
            return
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        if isinstance(loaded, dict):
            self._data.update(loaded)

    def save(self) -> None:
        self.path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self.save()
