"""Desktop-to-desktop full-instance backup. Never includes password hashes."""

from __future__ import annotations

import io
import json
import re
import secrets
import shutil
import zipfile
from pathlib import Path

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.backup.codec import GENERATOR, MAX_UNCOMPRESSED, MAX_ZIP_BYTES, dumps_json, export_payload
from pmdesktop.backup.errors import BackupError
from pmdesktop.backup.importer import restore_workspace, write_workspace_blobs
from pmdesktop.backup.validator import normalize
from pmdesktop.repository.connection import Database
from pmdesktop.repository.migrate import SCHEMA_VERSION
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import Session, hash_password, validate_password
from pmdesktop.util import utcnow_z

FULL_KIND = "full-instance"
_DRIVE_PATH = re.compile(r"^[A-Za-z]:")
_EMPTY_WORKSPACE = {
    "version": 3,
    "projects": [],
    "tasks": [],
    "task_dependencies": [],
    "costs": [],
    "cost_categories": [],
    "inbox_items": [],
    "attachments": [],
}


def export_full_instance(db: Database, attachments: AttachmentManager) -> bytes:
    workspaces = WorkspaceRepository(db).list_all()
    users = []
    for row in UserRepository(db).list_all():
        users.append({
            "email": row["email"],
            "display_name": row["display_name"],
            "role": row["role"],
            "workspace_id": row.get("workspace_id"),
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


def is_illegal_zip_path(name: str) -> bool:
    if not name or name.startswith(("/", "\\")):
        return True
    if _DRIVE_PATH.match(name) or (len(name) >= 2 and name[1] == ":"):
        return True
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or normalized.startswith("//"):
        return True
    parts = [part for part in normalized.split("/") if part not in ("", ".")]
    return ".." in parts or any(_DRIVE_PATH.match(part) for part in parts)


def read_full_instance(raw: bytes) -> tuple[dict, dict[int, tuple[dict, dict[str, bytes]]]]:
    if len(raw) > MAX_ZIP_BYTES:
        raise BackupError("备份 zip 超过 500MB 限制")
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise BackupError("不是有效的 zip 文件") from exc
    with archive:
        total = 0
        for info in archive.infolist():
            if is_illegal_zip_path(info.filename):
                raise BackupError("备份 zip 包含非法路径")
            total += int(info.file_size)
            if total > MAX_UNCOMPRESSED:
                raise BackupError("备份解压后超过限制")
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
            parts = name.split("/")
            if len(parts) < 3 or parts[0] != "workspaces" or not parts[1].isdigit():
                continue
            workspace_id = int(parts[1])
            relative = "/".join(parts[2:])
            payload, files = workspaces.get(workspace_id, ({}, {}))
            if relative == "backup.json":
                try:
                    payload = json.loads(archive.read(info).decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise BackupError(f"工作区备份解析失败: {exc}") from exc
            else:
                files[relative] = archive.read(info)
            workspaces[workspace_id] = (payload, files)
    return manifest, workspaces


def validate_full_instance(raw: bytes) -> tuple[dict, dict[int, tuple[dict, dict[str, bytes]]]]:
    manifest, workspace_payloads = read_full_instance(raw)
    workspaces = manifest.get("workspaces") or []
    if not isinstance(workspaces, list):
        raise BackupError("full-instance 备份的工作区清单无效")
    users = manifest.get("users") or []
    if not isinstance(users, list):
        raise BackupError("full-instance 备份的用户清单无效")
    for user in users:
        if isinstance(user, dict) and "password_hash" in user:
            raise BackupError("full-instance 备份不得包含 password_hash")
    validated: dict[int, tuple[dict, dict[str, bytes]]] = {}
    for item in workspaces:
        if not isinstance(item, dict):
            raise BackupError("full-instance 备份的工作区条目无效")
        old_id = _workspace_old_id(item, workspace_payloads)
        payload, files = workspace_payloads.get(old_id, (dict(_EMPTY_WORKSPACE), {}))
        if not payload:
            payload = dict(_EMPTY_WORKSPACE)
        normalize(payload)
        validated[old_id] = (payload, files)
    for old_id, (payload, files) in workspace_payloads.items():
        if old_id in validated:
            continue
        if not payload:
            payload = dict(_EMPTY_WORKSPACE)
        normalize(payload)
        validated[old_id] = (payload, files)
    return manifest, validated


def restore_full_instance(
    db: Database,
    attachments: AttachmentManager,
    raw: bytes,
    *,
    actor: Session | None = None,
    admin_password: str | None = None,
    rollback_path: Path | None = None,
) -> dict:
    manifest, workspace_payloads = validate_full_instance(raw)
    if rollback_path is not None:
        rollback_path.parent.mkdir(parents=True, exist_ok=True)
        rollback_path.write_bytes(export_full_instance(db, attachments))

    workspace_repo = WorkspaceRepository(db)
    user_repo = UserRepository(db)
    actor_hash = None
    actor_email = None
    actor_must_rotate = 0
    if actor is not None:
        actor_row = user_repo.get_auth_row(actor.email)
        if actor_row is not None:
            actor_hash = actor_row["password_hash"]
            actor_email = actor.email
            actor_must_rotate = int(actor_row.get("must_rotate_password") or 0)
    if admin_password is not None:
        admin_password = validate_password(admin_password)

    old_blob_root = attachments.blobs_dir / "ws"
    old_workspace_ids = [
        int(path.name) for path in old_blob_root.iterdir() if path.is_dir() and path.name.isdigit()
    ] if old_blob_root.is_dir() else []

    pending_blobs: list[tuple[int, list[dict], dict[str, bytes]]] = []
    temporary_passwords: dict[str, str] = {}
    old_to_new: dict[int, int] = {}
    restored_users = 0
    preserved_admin_email = None

    try:
        with db.transaction():
            db.execute("DELETE FROM users")
            db.execute("DELETE FROM workspaces")

            manifest_workspaces = list(manifest.get("workspaces") or [])
            if not manifest_workspaces:
                manifest_workspaces = [
                    {"id": old_id, "name": (payload.get("workspace_name") or f"Workspace {old_id}")}
                    for old_id, (payload, _files) in workspace_payloads.items()
                ]

            restored_names: dict[str, list[int]] = {}
            for item in manifest_workspaces:
                old_id = _workspace_old_id(item, workspace_payloads)
                created = workspace_repo.create(str(item.get("name") or "Workspace"), commit=False)
                old_to_new[old_id] = created["id"]
                restored_names.setdefault(created["name"], []).append(created["id"])
                payload, files = workspace_payloads.get(old_id, (dict(_EMPTY_WORKSPACE), {}))
                restore_workspace(
                    db,
                    attachments,
                    created["id"],
                    payload,
                    files,
                    manage_transaction=False,
                    write_blobs=False,
                )
                pending_blobs.append((created["id"], payload.get("attachments") or [], files))

            unique_names = {name: ids[0] for name, ids in restored_names.items() if len(ids) == 1}

            restored_admin_emails: list[str] = []
            pending_users: list[dict] = []
            for user in manifest.get("users") or []:
                if not isinstance(user, dict):
                    continue
                email = str(user.get("email") or "").strip().lower()
                if not email:
                    continue
                role = user.get("role") if user.get("role") in ("admin", "user") else "user"
                workspace_id = _map_user_workspace(user, old_to_new, unique_names)
                if role != "admin" and workspace_id is None:
                    continue
                pending_users.append({
                    "email": email,
                    "display_name": str(user.get("display_name") or ""),
                    "role": role,
                    "workspace_id": workspace_id,
                })
                if role == "admin":
                    restored_admin_emails.append(email)

            if not restored_admin_emails:
                raise BackupError("备份中没有可恢复的管理员账号")

            target_admin = None
            if actor_email and actor_email in restored_admin_emails:
                target_admin = actor_email
            else:
                target_admin = restored_admin_emails[0]

            for user in pending_users:
                email = user["email"]
                if email == target_admin and admin_password:
                    password_hash = hash_password(admin_password)
                    must_rotate = 0
                    preserved_admin_email = email
                elif email == target_admin and actor_hash and actor_email == email:
                    password_hash = actor_hash
                    must_rotate = actor_must_rotate
                    preserved_admin_email = email
                elif email == target_admin and actor_hash and actor_email != email:
                    # Restoring admin chose this account implicitly by being logged in.
                    password_hash = actor_hash
                    must_rotate = 0
                    preserved_admin_email = email
                else:
                    temporary = secrets.token_urlsafe(12)
                    if len(temporary) < 10:
                        temporary = temporary + "Aa1xxxx"
                    temporary_passwords[email] = temporary
                    password_hash = hash_password(temporary)
                    must_rotate = 1
                user_repo.insert(
                    email=email,
                    password_hash=password_hash,
                    display_name=user["display_name"],
                    role=user["role"],
                    workspace_id=user["workspace_id"],
                    must_rotate_password=must_rotate,
                    commit=False,
                )
                restored_users += 1
    except BackupError:
        raise
    except Exception as exc:
        raise BackupError(f"全量恢复失败: {exc}") from exc

    try:
        for workspace_id, attachment_rows, files in pending_blobs:
            write_workspace_blobs(attachments, workspace_id, attachment_rows, files)
    except Exception as exc:
        raise BackupError(f"全量恢复已写入数据库，但附件落盘失败: {exc}") from exc

    new_ids = set(old_to_new.values())
    for old_id in old_workspace_ids:
        if old_id in new_ids:
            continue
        stale_dir = old_blob_root / str(old_id)
        if stale_dir.is_dir():
            shutil.rmtree(stale_dir, ignore_errors=True)

    return {
        "workspaces": len(old_to_new),
        "users": restored_users,
        "temporary_passwords": temporary_passwords,
        "preserved_admin_email": preserved_admin_email,
        "rollback_path": str(rollback_path) if rollback_path else None,
    }


def _workspace_old_id(item: dict, payloads: dict[int, tuple[dict, dict[str, bytes]]]) -> int:
    if item.get("id") is not None:
        try:
            return int(item["id"])
        except (TypeError, ValueError) as exc:
            raise BackupError("工作区 id 无效") from exc
    if len(payloads) == 1:
        return next(iter(payloads))
    raise BackupError("旧版 full-instance 备份缺少工作区 id，无法安全恢复")


def _map_user_workspace(
    user: dict,
    old_to_new: dict[int, int],
    unique_names: dict[str, int],
) -> int | None:
    raw_id = user.get("workspace_id")
    if raw_id is not None and raw_id != "":
        try:
            old_id = int(raw_id)
        except (TypeError, ValueError):
            old_id = None
        if old_id is not None and old_id in old_to_new:
            return old_to_new[old_id]
    workspace_name = user.get("workspace_name")
    if workspace_name and workspace_name in unique_names:
        return unique_names[workspace_name]
    return None
