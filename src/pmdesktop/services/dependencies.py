"""Workspace-scoped task dependency operations."""

from __future__ import annotations

from pmdesktop.domain import DEP_TYPES
from pmdesktop.repository.business import DependencyRepository, TaskRepository
from pmdesktop.repository.connection import Database
from pmdesktop.services.errors import DomainError
from pmdesktop.services.validation import require_choice


class DependencyService:
    def __init__(self, db: Database):
        self.db = db
        self.tasks = TaskRepository(db)
        self.deps = DependencyRepository(db)

    def list_for_project(self, workspace_id: int, project_id: int) -> list[dict]:
        return self.deps.list_for_project(workspace_id, project_id)

    def list_predecessors(self, workspace_id: int, successor_id: int) -> list[dict]:
        successor = self.tasks.get(workspace_id, successor_id)
        if successor is None:
            raise DomainError("任务不存在")
        rows = self.deps.list_for_successor(workspace_id, successor_id)
        result = []
        for row in rows:
            predecessor = self.tasks.get(workspace_id, int(row["predecessor_id"]))
            item = dict(row)
            item["predecessor_name"] = predecessor["name"] if predecessor else ""
            result.append(item)
        return result

    def add(
        self,
        workspace_id: int,
        successor_id: int,
        predecessor_id: int,
        dep_type: str = "FS",
    ) -> dict:
        successor = self.tasks.get(workspace_id, successor_id)
        predecessor = self.tasks.get(workspace_id, predecessor_id)
        if successor is None or predecessor is None:
            raise DomainError("任务不存在")
        if int(successor["id"]) == int(predecessor["id"]):
            raise DomainError("不能依赖自己")
        if int(successor["project_id"]) != int(predecessor["project_id"]):
            raise DomainError("依赖必须属于同一项目")
        dep_type = require_choice(dep_type, DEP_TYPES, "依赖类型", "FS")
        existing = self.deps.find_pair(workspace_id, predecessor_id, successor_id)
        if existing is not None:
            return existing
        if self._would_cycle(workspace_id, predecessor_id, successor_id):
            raise DomainError("依赖会形成循环")
        return self.deps.create(workspace_id, predecessor_id, successor_id, dep_type)

    def delete(self, workspace_id: int, dependency_id: int) -> None:
        if not self.deps.delete(workspace_id, dependency_id):
            raise DomainError("依赖不存在")

    def _would_cycle(self, workspace_id: int, predecessor_id: int, successor_id: int) -> bool:
        rows = self.deps.list_for_workspace(workspace_id)
        downstream: dict[int, list[int]] = {}
        for row in rows:
            downstream.setdefault(int(row["predecessor_id"]), []).append(int(row["successor_id"]))
        seen: set[int] = set()
        stack = [successor_id]
        while stack:
            node = stack.pop()
            if node == predecessor_id:
                return True
            if node in seen:
                continue
            seen.add(node)
            stack.extend(downstream.get(node, []))
        return False
