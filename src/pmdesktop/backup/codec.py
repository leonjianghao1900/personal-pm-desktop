"""JSON / ZIP codec for single-workspace backups."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from pmdesktop import __version__
from pmdesktop.backup.errors import BackupError
from pmdesktop.backup.validator import strip_workspace_prefix
from pmdesktop.repository.connection import Database
from pmdesktop.repository.migrate import SCHEMA_VERSION
from pmdesktop.util import utcnow_z

EXPORT_VERSION = 3
MAX_JSON_BYTES = 50 * 1024 * 1024
MAX_ZIP_BYTES = 500 * 1024 * 1024
WEB_ZIP_WARN_BYTES = 100 * 1024 * 1024
MAX_UNCOMPRESSED = 600 * 1024 * 1024
GENERATOR = f"personal-pm-desktop/{__version__}"

EXPORT_COLUMNS = {
    "projects": "id, name, color, description, start_date, end_date, status, created_at, updated_at",
    "tasks": (
        "id, project_id, parent_id, name, description, status, priority, "
        "start_date, end_date, progress, sort_order, is_milestone, created_at, updated_at"
    ),
    "task_dependencies": "id, predecessor_id, successor_id, dep_type, created_at",
    "costs": "id, project_id, task_id, name, category, amount, description, spent_at, created_at",
    "cost_categories": "id, name, color, is_builtin, sort_order",
    "inbox_items": (
        "id, kind, title, notes, priority, due_at, project_id, promoted_task_id, "
        "status, created_at, completed_at"
    ),
    "attachments": "id, entity_type, entity_id, original_name, mime, size, stored_path, uploaded_at",
}


def export_payload(db: Database, workspace_id: int) -> dict:
    workspace = db.fetch_one("SELECT name FROM workspaces WHERE id = ?", (workspace_id,))
    if workspace is None:
        raise BackupError("工作区不存在")
    payload = {
        "version": EXPORT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "exported_at": utcnow_z(),
        "workspace_name": workspace["name"],
        "generator": GENERATOR,
    }
    for table, columns in EXPORT_COLUMNS.items():
        payload[table] = db.fetch_all(
            f"SELECT {columns} FROM {table} WHERE workspace_id = ? ORDER BY id",
            (workspace_id,),
        )
    return payload


def dumps_json(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def loads_json(raw: bytes) -> dict:
    if len(raw) > MAX_JSON_BYTES:
        raise BackupError("备份 JSON 超过 50MB 限制")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupError(f"JSON 解析失败: {exc}") from exc
    if not isinstance(payload, dict):
        raise BackupError("备份文件不是有效的 JSON 对象")
    return payload


def lookup_file(files: dict[str, bytes], stored_path: str) -> bytes | None:
    stripped = strip_workspace_prefix(stored_path.replace("\\", "/").lstrip("/"))
    relative = stripped.removeprefix("attachments/")
    candidates = (
        stored_path,
        stripped,
        f"attachments/{relative}",
        relative,
    )
    for candidate in candidates:
        if candidate in files:
            return files[candidate]
    return None


def build_zip(payload: dict, files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("backup.json", dumps_json(payload))
        referenced = {row["stored_path"] for row in payload.get("attachments") or []}
        for stored_path in sorted(referenced):
            content = lookup_file(files, stored_path)
            if content is None:
                continue
            archive.writestr(stored_path, content)
    return buffer.getvalue()


def read_zip(raw: bytes) -> tuple[dict, dict[str, bytes]]:
    if len(raw) > MAX_ZIP_BYTES:
        raise BackupError("备份 zip 超过 500MB 限制")
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise BackupError("不是有效的 zip 文件") from exc
    total = 0
    files: dict[str, bytes] = {}
    with archive:
        try:
            payload_bytes = archive.read("backup.json")
        except KeyError as exc:
            raise BackupError("备份 zip 缺少 backup.json") from exc
        payload = loads_json(payload_bytes)
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if name.endswith("/") or name == "backup.json":
                continue
            if name.startswith("/") or ".." in name.split("/") or (len(name) >= 2 and name[1] == ":"):
                raise BackupError("备份 zip 包含非法路径")
            total += info.file_size
            if total > MAX_UNCOMPRESSED:
                raise BackupError("备份解压后超过限制")
            files[name] = archive.read(info)
    return payload, files


def read_backup_file(path: str | Path) -> tuple[dict, dict[str, bytes] | None]:
    file_path = Path(path)
    raw = file_path.read_bytes()
    suffix = file_path.suffix.lower()
    if suffix == ".zip" or raw[:2] == b"PK":
        return read_zip(raw)
    return loads_json(raw), None
