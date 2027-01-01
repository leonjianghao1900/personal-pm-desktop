"""Local attachment blobs under <data_dir>/blobs/ws/{workspace_id}/..."""

from __future__ import annotations

import mimetypes
import secrets
from pathlib import Path

from pmdesktop.repository.business import AttachmentRepository
from pmdesktop.repository.connection import Database
from pmdesktop.util import utcnow

MAX_FILE_BYTES = 20 * 1024 * 1024
ENTITY_LIMITS = {"task": 10, "cost": 5, "inbox": 5}
ENTITY_TABLES = {"task": "tasks", "cost": "costs", "inbox": "inbox_items"}


class AttachmentError(ValueError):
    pass


def _safe_ext(original_name: str) -> str:
    suffix = Path(original_name).suffix.lower().lstrip(".")
    cleaned = "".join(ch for ch in suffix if ch.isalnum())
    return cleaned[:10]


class AttachmentManager:
    def __init__(self, db: Database, blobs_dir: Path):
        self.db = db
        self.blobs_dir = Path(blobs_dir)
        self.repo = AttachmentRepository(db)
        self.blobs_dir.mkdir(parents=True, exist_ok=True)

    def blob_path(self, workspace_id: int, stored_path: str) -> Path:
        relative = self._clean_relative(stored_path)
        path = (self.blobs_dir / "ws" / str(int(workspace_id)) / relative).resolve()
        root = (self.blobs_dir / "ws" / str(int(workspace_id))).resolve()
        if path != root and root not in path.parents:
            raise AttachmentError("附件路径无效")
        return path

    def save(
        self,
        workspace_id: int,
        entity_type: str,
        entity_id: int,
        original_name: str,
        content: bytes,
        mime: str | None = None,
    ) -> dict:
        if entity_type not in ENTITY_LIMITS:
            raise AttachmentError("附件实体类型无效")
        if len(content) > MAX_FILE_BYTES:
            raise AttachmentError("单个附件不能超过 20MB")
        table = ENTITY_TABLES[entity_type]
        owner = self.db.fetch_one(
            f"SELECT id FROM {table} WHERE workspace_id = ? AND id = ?",
            (workspace_id, entity_id),
        )
        self._reject_archived_project(workspace_id, entity_type, entity_id)
        if owner is None:
            raise AttachmentError("附件所属记录不存在")
        existing = self.repo.list_for_entity(workspace_id, entity_type, entity_id)
        if len(existing) >= ENTITY_LIMITS[entity_type]:
            raise AttachmentError("附件数量已达上限")
        ext = _safe_ext(original_name)
        stored_name = secrets.token_hex(16) + (f".{ext}" if ext else "")
        stored_path = f"attachments/{entity_type}/{entity_id}/{stored_name}"
        path = self.blob_path(workspace_id, stored_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        guessed = mime or mimetypes.guess_type(original_name)[0] or "application/octet-stream"
        cursor = self.db.execute(
            """
            INSERT INTO attachments (
              workspace_id, entity_type, entity_id, original_name, mime, size, stored_path, uploaded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workspace_id,
                entity_type,
                entity_id,
                Path(original_name).name,
                guessed,
                len(content),
                stored_path,
                utcnow(),
            ),
        )
        self.db.commit()
        created = self.repo.get(workspace_id, int(cursor.lastrowid))
        assert created is not None
        return created

    def read(self, workspace_id: int, attachment_id: int) -> bytes:
        row = self.repo.get(workspace_id, attachment_id)
        if row is None:
            raise AttachmentError("附件不存在")
        path = self.blob_path(workspace_id, row["stored_path"])
        if not path.is_file():
            raise AttachmentError("附件文件缺失")
        return path.read_bytes()

    def delete(self, workspace_id: int, attachment_id: int) -> None:
        row = self.repo.get(workspace_id, attachment_id)
        if row is None:
            raise AttachmentError("附件不存在")
        self._reject_archived_project(workspace_id, row["entity_type"], int(row["entity_id"]))
        path = self.blob_path(workspace_id, row["stored_path"])
        self.repo.delete(workspace_id, attachment_id)
        try:
            path.unlink()
        except FileNotFoundError:
            pass

    def list_for_entity(self, workspace_id: int, entity_type: str, entity_id: int) -> list[dict]:
        return self.repo.list_for_entity(workspace_id, entity_type, entity_id)

    def count_for_entity(self, workspace_id: int, entity_type: str, entity_id: int) -> int:
        return len(self.list_for_entity(workspace_id, entity_type, entity_id))

    def save_path(
        self,
        workspace_id: int,
        entity_type: str,
        entity_id: int,
        source: str | Path,
        mime: str | None = None,
    ) -> dict:
        path = Path(source)
        if not path.is_file():
            raise AttachmentError("附件文件不存在")
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise AttachmentError("单个附件不能超过 20MB")
        return self.save(
            workspace_id,
            entity_type,
            entity_id,
            path.name,
            path.read_bytes(),
            mime=mime,
        )

    def delete_for_entities(self, workspace_id: int, entity_type: str, entity_ids: list[int]) -> None:
        for entity_id in entity_ids:
            for row in self.repo.list_for_entity(workspace_id, entity_type, int(entity_id)):
                self.delete(workspace_id, int(row["id"]))

    def write_imported(self, workspace_id: int, stored_path: str, content: bytes) -> None:
        path = self.blob_path(workspace_id, stored_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def delete_workspace_blobs(self, workspace_id: int, stored_paths: list[str]) -> None:
        for stored_path in stored_paths:
            try:
                self.blob_path(workspace_id, stored_path).unlink()
            except (FileNotFoundError, AttachmentError):
                continue

    def _reject_archived_project(self, workspace_id: int, entity_type: str, entity_id: int) -> None:
        if entity_type == "task":
            row = self.db.fetch_one(
                """
                SELECT projects.status FROM tasks
                JOIN projects ON projects.id = tasks.project_id
                WHERE tasks.workspace_id = ? AND tasks.id = ?
                """,
                (workspace_id, entity_id),
            )
        elif entity_type == "cost":
            row = self.db.fetch_one(
                """
                SELECT projects.status FROM costs
                JOIN projects ON projects.id = costs.project_id
                WHERE costs.workspace_id = ? AND costs.id = ?
                """,
                (workspace_id, entity_id),
            )
        else:
            return
        if row is not None and row["status"] == "archived":
            raise AttachmentError("项目已归档，恢复后才能修改")

    @staticmethod
    def _clean_relative(stored_path: str) -> str:
        if not isinstance(stored_path, str) or not stored_path:
            raise AttachmentError("附件路径无效")
        path = stored_path.replace("\\", "/")
        if path.startswith("/") or path.startswith("~") or (len(path) >= 2 and path[1] == ":"):
            raise AttachmentError("附件路径无效")
        if path.startswith("ws/"):
            parts = path.split("/", 2)
            if len(parts) == 3 and parts[1].isdigit():
                path = parts[2]
        pieces = path.split("/")
        if ".." in pieces or "" in pieces or not path.startswith("attachments/"):
            raise AttachmentError("附件路径无效")
        return path
