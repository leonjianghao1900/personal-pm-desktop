"""Workspace-scoped repositories for the seven business tables."""

from __future__ import annotations

from pmdesktop.repository.connection import Database
from pmdesktop.util import utcnow

BUSINESS_TABLES = (
    "projects",
    "tasks",
    "task_dependencies",
    "cost_categories",
    "costs",
    "inbox_items",
    "attachments",
)


class WorkspaceScopedRepository:
    table: str

    def __init__(self, db: Database):
        self.db = db

    def list_for_workspace(self, workspace_id: int) -> list[dict]:
        return self.db.fetch_all(
            f"SELECT * FROM {self.table} WHERE workspace_id = ? ORDER BY id",
            (workspace_id,),
        )

    def get(self, workspace_id: int, row_id: int) -> dict | None:
        return self.db.fetch_one(
            f"SELECT * FROM {self.table} WHERE workspace_id = ? AND id = ?",
            (workspace_id, row_id),
        )

    def delete(self, workspace_id: int, row_id: int) -> bool:
        cursor = self.db.execute(
            f"DELETE FROM {self.table} WHERE workspace_id = ? AND id = ?",
            (workspace_id, row_id),
        )
        self.db.commit()
        return cursor.rowcount > 0

    def count(self, workspace_id: int) -> int:
        row = self.db.fetch_one(
            f"SELECT COUNT(*) AS n FROM {self.table} WHERE workspace_id = ?",
            (workspace_id,),
        )
        return int(row["n"]) if row else 0


class ProjectRepository(WorkspaceScopedRepository):
    table = "projects"

    def create(self, workspace_id: int, name: str, **fields) -> dict:
        now = utcnow()
        cursor = self.db.execute(
            """
            INSERT INTO projects (
              workspace_id, name, color, description, start_date, end_date, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workspace_id,
                name.strip(),
                fields.get("color") or "#0071e3",
                fields.get("description"),
                fields.get("start_date"),
                fields.get("end_date"),
                fields.get("status") or "active",
                now,
                now,
            ),
        )
        self.db.commit()
        created = self.get(workspace_id, int(cursor.lastrowid))
        assert created is not None
        return created


class TaskRepository(WorkspaceScopedRepository):
    table = "tasks"

    def create(self, workspace_id: int, project_id: int, name: str, **fields) -> dict:
        project = self.db.fetch_one(
            "SELECT id FROM projects WHERE workspace_id = ? AND id = ?",
            (workspace_id, project_id),
        )
        if project is None:
            raise ValueError("项目不存在")
        now = utcnow()
        cursor = self.db.execute(
            """
            INSERT INTO tasks (
              workspace_id, project_id, parent_id, name, description, status, priority,
              start_date, end_date, progress, sort_order, is_milestone, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workspace_id,
                project_id,
                fields.get("parent_id"),
                name.strip(),
                fields.get("description"),
                fields.get("status") or "todo",
                fields.get("priority") or "normal",
                fields.get("start_date"),
                fields.get("end_date"),
                int(fields.get("progress") or 0),
                int(fields.get("sort_order") or 0),
                int(fields.get("is_milestone") or 0),
                now,
                now,
            ),
        )
        self.db.commit()
        created = self.get(workspace_id, int(cursor.lastrowid))
        assert created is not None
        return created


class DependencyRepository(WorkspaceScopedRepository):
    table = "task_dependencies"

    def create(
        self,
        workspace_id: int,
        predecessor_id: int,
        successor_id: int,
        dep_type: str = "FS",
    ) -> dict:
        now = utcnow()
        cursor = self.db.execute(
            """
            INSERT INTO task_dependencies (
              workspace_id, predecessor_id, successor_id, dep_type, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (workspace_id, predecessor_id, successor_id, dep_type, now),
        )
        self.db.commit()
        created = self.get(workspace_id, int(cursor.lastrowid))
        assert created is not None
        return created


class CostCategoryRepository(WorkspaceScopedRepository):
    table = "cost_categories"


class CostRepository(WorkspaceScopedRepository):
    table = "costs"

    def create(self, workspace_id: int, project_id: int, name: str, amount: float, spent_at: str, **fields) -> dict:
        now = utcnow()
        cursor = self.db.execute(
            """
            INSERT INTO costs (
              workspace_id, project_id, task_id, name, category, amount, description, spent_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workspace_id,
                project_id,
                fields.get("task_id"),
                name.strip(),
                fields.get("category") or "other",
                amount,
                fields.get("description"),
                spent_at,
                now,
            ),
        )
        self.db.commit()
        created = self.get(workspace_id, int(cursor.lastrowid))
        assert created is not None
        return created


class InboxRepository(WorkspaceScopedRepository):
    table = "inbox_items"

    def create(self, workspace_id: int, title: str, **fields) -> dict:
        now = utcnow()
        cursor = self.db.execute(
            """
            INSERT INTO inbox_items (
              workspace_id, kind, title, notes, priority, due_at, project_id,
              promoted_task_id, status, created_at, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workspace_id,
                fields.get("kind") or "idea",
                title.strip(),
                fields.get("notes"),
                fields.get("priority") or "normal",
                fields.get("due_at"),
                fields.get("project_id"),
                fields.get("promoted_task_id"),
                fields.get("status") or "active",
                now,
                fields.get("completed_at"),
            ),
        )
        self.db.commit()
        created = self.get(workspace_id, int(cursor.lastrowid))
        assert created is not None
        return created


class AttachmentRepository(WorkspaceScopedRepository):
    table = "attachments"

    def list_for_entity(self, workspace_id: int, entity_type: str, entity_id: int) -> list[dict]:
        return self.db.fetch_all(
            """
            SELECT * FROM attachments
            WHERE workspace_id = ? AND entity_type = ? AND entity_id = ?
            ORDER BY id
            """,
            (workspace_id, entity_type, entity_id),
        )
