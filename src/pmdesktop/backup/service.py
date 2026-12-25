"""High-level backup/restore operations used by the UI and tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.backup.codec import (
    WEB_ZIP_WARN_BYTES,
    build_zip,
    dumps_json,
    export_payload,
    lookup_file,
    read_backup_file,
)
from pmdesktop.backup.errors import BackupError
from pmdesktop.backup.full_instance import export_full_instance, restore_full_instance
from pmdesktop.backup.importer import restore_workspace
from pmdesktop.backup.validator import normalize
from pmdesktop.platform.paths import AppPaths
from pmdesktop.repository.connection import Database
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import Session


@dataclass
class ExportResult:
    path: Path
    size: int
    warnings: list[str] = field(default_factory=list)


@dataclass
class ImportResult:
    workspace_id: int
    counts: dict[str, int]
    rollback_path: Path | None
    warnings: list[str] = field(default_factory=list)


class BackupService:
    def __init__(self, db: Database, paths: AppPaths, attachments: AttachmentManager):
        self.db = db
        self.paths = paths
        self.attachments = attachments
        self.workspaces = WorkspaceRepository(db)
        self.users = UserRepository(db)

    def _require_admin(self, actor: Session | None) -> None:
        if actor is None or not actor.is_admin:
            raise BackupError("只有管理员可以执行此操作")

    def collect_files(self, workspace_id: int, payload: dict) -> dict[str, bytes]:
        files: dict[str, bytes] = {}
        for row in payload.get("attachments") or []:
            path = self.attachments.blob_path(workspace_id, row["stored_path"])
            if path.is_file():
                files[row["stored_path"]] = path.read_bytes()
        return files

    def export_json(self, workspace_id: int, dest: Path | None = None) -> ExportResult:
        payload = export_payload(self.db, workspace_id)
        raw = dumps_json(payload)
        path = dest or self._stamp_path("pm-backup", "json")
        path.write_bytes(raw)
        return ExportResult(path=path, size=len(raw))

    def export_zip(self, workspace_id: int, dest: Path | None = None) -> ExportResult:
        payload = export_payload(self.db, workspace_id)
        raw = build_zip(payload, self.collect_files(workspace_id, payload))
        path = dest or self._stamp_path("pm-backup-full", "zip")
        path.write_bytes(raw)
        warnings = []
        if len(raw) > WEB_ZIP_WARN_BYTES:
            warnings.append("导出的单工作区 ZIP 超过 100MB，Web 版可能无法导入")
        return ExportResult(path=path, size=len(raw), warnings=warnings)

    def export_rollback(self, workspace_id: int) -> Path:
        result = self.export_zip(
            workspace_id,
            dest=self._stamp_path(f"rollback-ws{workspace_id}", "zip"),
        )
        return result.path

    def import_into_workspace(
        self,
        workspace_id: int,
        source: Path,
        *,
        create_rollback: bool = True,
    ) -> ImportResult:
        if self.workspaces.get(workspace_id) is None:
            raise BackupError("工作区不存在")
        payload, files = read_backup_file(source)
        normalize(payload)
        rollback = self.export_rollback(workspace_id) if create_rollback else None
        counts = restore_workspace(self.db, self.attachments, workspace_id, payload, files)
        return ImportResult(workspace_id=workspace_id, counts=counts, rollback_path=rollback)

    def import_into_new_workspace(
        self,
        source: Path,
        name: str | None = None,
        *,
        actor: Session | None = None,
    ) -> ImportResult:
        self._require_admin(actor)
        payload, files = read_backup_file(source)
        normalize(payload)
        workspace_name = (name or payload.get("workspace_name") or "Imported Workspace").strip()
        created = self.workspaces.create(workspace_name)
        counts = restore_workspace(self.db, self.attachments, created["id"], payload, files)
        return ImportResult(workspace_id=created["id"], counts=counts, rollback_path=None)

    def export_full_instance(self, dest: Path | None = None, *, actor: Session | None = None) -> ExportResult:
        self._require_admin(actor)
        raw = export_full_instance(self.db, self.attachments)
        path = dest or self._stamp_path("pm-full-instance", "zip")
        path.write_bytes(raw)
        return ExportResult(path=path, size=len(raw))

    def import_full_instance(
        self,
        source: Path,
        *,
        actor: Session | None = None,
        admin_password: str | None = None,
    ) -> dict:
        if self.users.count() > 0:
            self._require_admin(actor)
        elif actor is not None:
            self._require_admin(actor)
        raw = Path(source).read_bytes()
        rollback = self._stamp_path("rollback-full-instance", "zip")
        return restore_full_instance(
            self.db,
            self.attachments,
            raw,
            actor=actor,
            admin_password=admin_password,
            rollback_path=rollback,
        )

    def _stamp_path(self, prefix: str, suffix: str) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.paths.backups_dir.mkdir(parents=True, exist_ok=True)
        return self.paths.backups_dir / f"{prefix}-{stamp}.{suffix}"
