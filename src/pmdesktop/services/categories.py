"""Workspace-scoped cost category management."""

from __future__ import annotations

import sqlite3

from pmdesktop.domain import PRESET_COLORS
from pmdesktop.repository.business import CostCategoryRepository
from pmdesktop.repository.connection import Database
from pmdesktop.services.errors import DomainError
from pmdesktop.services.validation import require_text


class CostCategoryService:
    def __init__(self, db: Database):
        self.db = db
        self.categories = CostCategoryRepository(db)

    def list(self, workspace_id: int) -> list[dict]:
        return self.categories.list_ordered(workspace_id)

    def get(self, workspace_id: int, category_id: int) -> dict | None:
        return self.categories.get(workspace_id, category_id)

    def create(self, workspace_id: int, data: dict) -> dict:
        name = require_text(data.get("name"), "类别名称", 50)
        color = self._color(data.get("color"))
        if self.categories.get_by_name(workspace_id, name) is not None:
            raise DomainError("类别名已存在")
        existing = self.categories.list_ordered(workspace_id)
        sort_order = (max((int(row["sort_order"]) for row in existing), default=-1) + 1)
        try:
            return self.categories.create(workspace_id, name, color, sort_order=sort_order)
        except sqlite3.IntegrityError as exc:
            raise DomainError("类别名已存在") from exc

    def rename(self, workspace_id: int, category_id: int, name: str) -> dict:
        current = self.categories.get(workspace_id, category_id)
        if current is None:
            raise DomainError("类别不存在")
        new_name = require_text(name, "类别名称", 50)
        if new_name == current["name"]:
            return current
        if self.categories.get_by_name(workspace_id, new_name) is not None:
            raise DomainError("类别名已存在")
        try:
            self.categories.rename_costs(workspace_id, current["name"], new_name)
            self.db.execute(
                "UPDATE cost_categories SET name = ? WHERE id = ? AND workspace_id = ?",
                (new_name, category_id, workspace_id),
            )
            self.db.commit()
        except sqlite3.IntegrityError as exc:
            self.db.rollback()
            raise DomainError("类别名已存在") from exc
        updated = self.categories.get(workspace_id, category_id)
        assert updated is not None
        return updated

    def recolor(self, workspace_id: int, category_id: int, color: str) -> dict:
        current = self.categories.get(workspace_id, category_id)
        if current is None:
            raise DomainError("类别不存在")
        updated = self.categories.update(workspace_id, category_id, {"color": self._color(color)})
        assert updated is not None
        return updated

    def delete(self, workspace_id: int, category_id: int) -> None:
        current = self.categories.get(workspace_id, category_id)
        if current is None:
            raise DomainError("类别不存在")
        used = self.categories.usage_count(workspace_id, current["name"])
        if used:
            raise DomainError(f"该类别已被 {used} 笔费用使用，无法删除")
        if not self.categories.delete(workspace_id, category_id):
            raise DomainError("类别不存在")

    @staticmethod
    def _color(value) -> str:
        color = (value or PRESET_COLORS[-1]).strip() or PRESET_COLORS[-1]
        if len(color) > 20:
            raise DomainError("颜色无效")
        return color
