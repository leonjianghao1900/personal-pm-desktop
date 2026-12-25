"""Workspace persistence. Creating a workspace seeds built-in cost categories."""

from __future__ import annotations

from pmdesktop.repository.connection import Database
from pmdesktop.util import utcnow

DEFAULT_CATEGORIES = (
    ("材料", "#ff9500", 0),
    ("人工", "#0071e3", 1),
    ("差旅", "#34c759", 2),
    ("其他", "#8e8e93", 3),
)


class WorkspaceRepository:
    def __init__(self, db: Database):
        self.db = db

    def list_all(self) -> list[dict]:
        return self.db.fetch_all(
            """
            SELECT w.id, w.name, w.created_at, w.updated_at,
                   (SELECT COUNT(*) FROM users u WHERE u.workspace_id = w.id) AS member_count
            FROM workspaces w
            ORDER BY w.id
            """
        )

    def get(self, workspace_id: int) -> dict | None:
        return self.db.fetch_one(
            """
            SELECT w.id, w.name, w.created_at, w.updated_at,
                   (SELECT COUNT(*) FROM users u WHERE u.workspace_id = w.id) AS member_count
            FROM workspaces w
            WHERE w.id = ?
            """,
            (workspace_id,),
        )

    def create(self, name: str, *, commit: bool = True) -> dict:
        cleaned = name.strip()
        if not cleaned:
            raise ValueError("工作区名称不能为空")
        now = utcnow()
        cursor = self.db.execute(
            "INSERT INTO workspaces (name, created_at, updated_at) VALUES (?, ?, ?)",
            (cleaned, now, now),
        )
        workspace_id = int(cursor.lastrowid)
        for cat_name, color, sort_order in DEFAULT_CATEGORIES:
            self.db.execute(
                """
                INSERT INTO cost_categories (workspace_id, name, color, is_builtin, sort_order)
                VALUES (?, ?, ?, 1, ?)
                """,
                (workspace_id, cat_name, color, sort_order),
            )
        if commit:
            self.db.commit()
        created = self.get(workspace_id)
        assert created is not None
        return created

    def rename(self, workspace_id: int, name: str) -> dict | None:
        if self.get(workspace_id) is None:
            return None
        cleaned = name.strip()
        if not cleaned:
            raise ValueError("工作区名称不能为空")
        self.db.execute(
            "UPDATE workspaces SET name = ?, updated_at = ? WHERE id = ?",
            (cleaned, utcnow(), workspace_id),
        )
        self.db.commit()
        return self.get(workspace_id)

    def delete(self, workspace_id: int) -> bool:
        current = self.get(workspace_id)
        if current is None:
            return False
        if int(current["member_count"]) > 0:
            raise ValueError("工作区仍有成员，请先把成员调离")
        self.db.execute("DELETE FROM workspaces WHERE id = ?", (workspace_id,))
        self.db.commit()
        return True
