"""Apply numbered SQL migrations."""

from __future__ import annotations

from pathlib import Path

from pmdesktop.repository.connection import Database

SCHEMA_VERSION = 1


def migrations_dir() -> Path:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "migrations",
        here.parents[2] / "migrations",
        Path.cwd() / "migrations",
    ]
    for candidate in candidates:
        if (candidate / "0001_init.sql").is_file():
            return candidate
    raise FileNotFoundError("migrations/0001_init.sql not found")


def current_schema_version(db: Database) -> int:
    row = db.fetch_one(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
    )
    if row is None:
        return 0
    version_row = db.fetch_one("SELECT COALESCE(MAX(version), 0) AS version FROM schema_migrations")
    return int(version_row["version"]) if version_row else 0


def apply_migrations(db: Database) -> int:
    applied = current_schema_version(db)
    directory = migrations_dir()
    files = sorted(directory.glob("*.sql"))
    for path in files:
        version = int(path.name.split("_", 1)[0])
        if version <= applied:
            continue
        db.executescript(path.read_text(encoding="utf-8"))
        db.execute("INSERT INTO schema_migrations (version) VALUES (?)", (version,))
        db.commit()
        applied = version
    return applied
