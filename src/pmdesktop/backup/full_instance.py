"""Desktop-to-desktop full-instance backup. Never includes password hashes."""

from __future__ import annotations

import io
import json
import secrets
import zipfile

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.backup.codec import GENERATOR, MAX_ZIP_BYTES, dumps_json, export_payload
from pmdesktop.backup.errors import BackupError
from pmdesktop.backup.importer import restore_workspace
from pmdesktop.repository.connection import Database
from pmdesktop.repository.migrate import SCHEMA_VERSION
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import hash_password
from pmdesktop.util import utcnow_z

FULL_KIND = "full-instance"


def export_full_instance(db: Database, attachments: AttachmentManager) -> bytes:
    workspaces = WorkspaceRepository(db).list_all()
    users = []
    for row in UserRepository(db).list_all():
        users.append({
            "email": row["email"],
            "display_name": row["display_name"],
            "role": row["role"],
            "workspace_name": row.get("workspace_name"),
        })
    manifest = {
        "kind": FULL_KIND,
        "version": 1,
        "schema_version": SCHEMA_VERSION,
        "exported_at": utcnow_z(),
        "generator": GENERATOR,
        "users": users,
        "workspaces": [{"id": row["id"], "name": row["name"]} for row in workspaces],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        for workspace in workspaces:
            payload = export_payload(db, workspace["id"])
            prefix = f"workspaces/{workspace['id']}"
            archive.writestr(f"{prefix}/backup.json", dumps_json(payload))
            for attachment in payload["attachments"]:
                try:
                    content = attachments.blob_path(workspace["id"], attachment["stored_path"]).read_bytes()
                except (OSError, ValueError):
                    continue
                archive.writestr(f"{prefix}/{attachment['stored_path']}", content)
    return buffer.getvalue()


def read_full_instance(raw: bytes) -> tuple[dict, dict[int, tuple[dict, dict[str, bytes]]]]:
    if len(raw) > MAX_ZIP_BYTES:
        raise BackupError("备份 zip 超过 500MB 限制")
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise BackupError("不是有效的 zip 文件") from exc
    with archive:
        try:
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        except KeyError as exc:
            raise BackupError("full-instance 备份缺少 manifest.json") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BackupError(f"manifest.json 解析失败: {exc}") from exc
        if not isinstance(manifest, dict) or manifest.get("kind") != FULL_KIND:
            raise BackupError("不是 full-instance 备份")
        if "password_hash" in json.dumps(manifest):
            raise BackupError("full-instance 备份不得包含 password_hash")
        workspaces: dict[int, tuple[dict, dict[str, bytes]]] = {}
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if name.endswith("/") or name == "manifest.json":
                continue
            if name.startswith("/") or ".." in name.split("/"):
                raise BackupError("备份 zip 包含非法路径")
            parts = name.split("/")
            if len(parts) < 3 or parts[0] != "workspaces" or not parts[1].isdigit():
                continue
            workspace_id = int(parts[1])
            relative = "/".join(parts[2:])
            payload, files = workspaces.get(workspace_id, ({}, {}))
            if relative == "backup.json":
                payload = json.loads(archive.read(info).decode("utf-8"))
            else:
                files[relative] = archive.read(info)
            workspaces[workspace_id] = (payload, files)
    return manifest, workspaces


def restore_full_instance(
    db: Database,
    attachments: AttachmentManager,
    raw: bytes,
) -> dict:
    manifest, workspace_payloads = read_full_instance(raw)
    workspace_repo = WorkspaceRepository(db)
    user_repo = UserRepository(db)

    # Replace instance data. Existing password hashes are discarded with users.
    db.execute("DELETE FROM users")
    db.execute("DELETE FROM workspaces")
    db.commit()

    name_to_id: dict[str, int] = {}
    for item in manifest.get("workspaces") or []:
        created = workspace_repo.create(str(item.get("name") or "Workspace"))
        name_to_id[created["name"]] = created["id"]
        old_id = int(item["id"])
        payload, files = workspace_payloads.get(old_id, ({
            "version": 3,
            "projects": [],
            "tasks": [],
            "task_dependencies": [],
            "costs": [],
            "cost_categories": [],
            "inbox_items": [],
            "attachments": [],
        }, {}))
        restore_workspace(db, attachments, created["id"], payload, files)

    restored_users = 0
    for user in manifest.get("users") or []:
        if not isinstance(user, dict):
            continue
        if "password_hash" in user:
            raise BackupError("full-instance 备份不得包含 password_hash")
        email = str(user.get("email") or "").strip().lower()
        if not email:
            continue
        role = user.get("role") if user.get("role") in ("admin", "user") else "user"
        workspace_name = user.get("workspace_name")
        workspace_id = name_to_id.get(workspace_name) if workspace_name else None
        if role != "admin" and workspace_id is None:
            continue
        user_repo.insert(
            email=email,
            password_hash=hash_password(secrets.token_urlsafe(24)),
            display_name=str(user.get("display_name") or ""),
            role=role,
            workspace_id=workspace_id,
            must_rotate_password=1,
        )
        restored_users += 1
    return {
        "workspaces": len(name_to_id),
        "users": restored_users,
    }
