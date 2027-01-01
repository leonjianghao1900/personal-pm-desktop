"""Mirror of personal-pm-web backup import/export rules used by archive tests.

Source read from https://github.com/leonjianghao1900/personal-pm-web
`src/app/services/backup.py`:
- export_payload selects project status and writes version 3 without requiring schema_version
- normalize keeps project status only when it is active or archived
"""

from __future__ import annotations

import io
import json
import zipfile

WEB_PROJECT_STATUSES = ("active", "archived")
WEB_EXPORT_VERSION = 3


def web_normalize_project_status(status: object) -> str:
    return status if status in WEB_PROJECT_STATUSES else "active"


def web_read_zip(raw: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        payload = json.loads(archive.read("backup.json").decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("备份文件不是有效的 JSON 对象")
    version = payload.get("version")
    if type(version) is not int or version not in (1, 2, 3):
        raise ValueError(f"备份版本不支持（支持 1、2、3，得到 {version}）")
    projects = []
    for row in payload.get("projects") or []:
        item = dict(row)
        item["status"] = web_normalize_project_status(row.get("status"))
        projects.append(item)
    payload = dict(payload)
    payload["projects"] = projects
    return payload


def web_export_zip(payload: dict) -> bytes:
    """Build a Web-format ZIP the way personal-pm-web export_full does."""
    body = {
        "version": WEB_EXPORT_VERSION,
        "exported_at": payload.get("exported_at") or "2026-01-01T00:00:00Z",
        "workspace_name": payload.get("workspace_name") or "Web Workspace",
        "projects": payload.get("projects") or [],
        "tasks": payload.get("tasks") or [],
        "task_dependencies": payload.get("task_dependencies") or [],
        "costs": payload.get("costs") or [],
        "cost_categories": payload.get("cost_categories") or [],
        "inbox_items": payload.get("inbox_items") or [],
        "attachments": payload.get("attachments") or [],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("backup.json", json.dumps(body, ensure_ascii=False, indent=2))
    return buffer.getvalue()
