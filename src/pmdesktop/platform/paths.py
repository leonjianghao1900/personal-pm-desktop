"""Cross-platform application data directories."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path


APP_DIR_NAME = "PersonalPMDesktop"


def default_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_DIR_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / APP_DIR_NAME
    return Path.home() / ".local" / "share" / APP_DIR_NAME


def _read_config(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def resolve_data_dir(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    env = os.environ.get("PM_DATA_DIR")
    if env:
        return Path(env).expanduser()
    fallback = default_data_dir()
    override = _read_config(fallback / "config.json").get("data_dir")
    if isinstance(override, str) and override.strip():
        return Path(override).expanduser()
    return fallback


@dataclass(frozen=True)
class AppPaths:
    data_dir: Path
    db_path: Path
    blobs_dir: Path
    backups_dir: Path
    config_path: Path

    def ensure(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.blobs_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        if not self.config_path.exists():
            self.config_path.write_text(
                json.dumps({"theme": "light"}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

    def load_config(self) -> dict:
        return _read_config(self.config_path)

    def save_config(self, updates: dict) -> dict:
        current = self.load_config()
        current.update(updates)
        self.config_path.write_text(
            json.dumps(current, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return current


def resolve_paths(explicit: str | Path | None = None) -> AppPaths:
    data_dir = resolve_data_dir(explicit)
    paths = AppPaths(
        data_dir=data_dir,
        db_path=data_dir / "pm.sqlite",
        blobs_dir=data_dir / "blobs",
        backups_dir=data_dir / "backups",
        config_path=data_dir / "config.json",
    )
    paths.ensure()
    return paths
