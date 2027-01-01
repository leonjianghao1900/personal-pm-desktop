"""Workspace-scoped task and subtask operations."""

from __future__ import annotations

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.domain import PRIORITIES, TASK_STATUSES
from pmdesktop.repository.business import ProjectRepository, TaskRepository
from pmdesktop.repository.connection import Database
from pmdesktop.services.errors import DomainError
from pmdesktop.services.validation import (
    as_flag,
    optional_date,
    optional_text,
    require_choice,
    require_int,
    require_progress,
    require_text,
)


class TaskService:
    def __init__(self, db: Database, attachments: AttachmentManager):
        self.db = db
        self.attachments = attachments
        self.projects = ProjectRepository(db)
        self.tasks = TaskRepository(db)

    def list(self, workspace_id: int, project_id: int | None = None) -> list[dict]:
        if project_id is None:
            return self.tasks.list_for_workspace(workspace_id)
        if self.projects.get(workspace_id, project_id) is None:
            raise DomainError("项目不存在")
        return self.tasks.list_for_project(workspace_id, project_id)

    def get(self, workspace_id: int, task_id: int) -> dict | None:
        return self.tasks.get(workspace_id, task_id)

    def create(self, workspace_id: int, project_id: int, data: dict) -> dict:
        project = self.projects.get(workspace_id, project_id)
        if project is None:
            raise DomainError("项目不存在")
        if project.get("status") == "archived":
            raise DomainError("项目已归档，恢复后才能修改")
        payload = self._normalize(data)
        self._validate_parent(workspace_id, project_id, payload.get("parent_id"))
        name = payload.pop("name")
        return self.tasks.create(workspace_id, project_id, name, **payload)

    def update(self, workspace_id: int, task_id: int, data: dict) -> dict:
        current = self.tasks.get(workspace_id, task_id)
        if current is None:
            raise DomainError("任务不存在")
        project = self.projects.get(workspace_id, int(current["project_id"]))
        if project is not None and project.get("status") == "archived":
            raise DomainError("项目已归档，恢复后才能修改")
        merged = {**current, **data}
        payload = self._normalize(merged)
        if "parent_id" in data or payload.get("parent_id") != current.get("parent_id"):
            self._validate_parent(
                workspace_id,
                int(current["project_id"]),
                payload.get("parent_id"),
                task_id=task_id,
            )
        updated = self.tasks.update(workspace_id, task_id, payload)
        if updated is None:
            raise DomainError("任务不存在")
        return updated

    def rename(self, workspace_id: int, task_id: int, name: str) -> dict:
        return self.update(workspace_id, task_id, {"name": name})

    def mark_done(self, workspace_id: int, task_id: int) -> dict:
        return self.update(workspace_id, task_id, {"status": "done", "progress": 100})

    def reset_progress(self, workspace_id: int, task_id: int) -> dict:
        return self.update(workspace_id, task_id, {"progress": 0})

    def add_subtask(self, workspace_id: int, parent_id: int, data: dict) -> dict:
        parent = self.tasks.get(workspace_id, parent_id)
        if parent is None:
            raise DomainError("任务不存在")
        payload = dict(data)
        payload["parent_id"] = parent_id
        return self.create(workspace_id, int(parent["project_id"]), payload)

    def delete(self, workspace_id: int, task_id: int) -> None:
        current = self.tasks.get(workspace_id, task_id)
        if current is None:
            raise DomainError("任务不存在")
        project = self.projects.get(workspace_id, int(current["project_id"]))
        if project is not None and project.get("status") == "archived":
            raise DomainError("项目已归档，恢复后才能修改")
        ids = self.tasks.descendant_ids(workspace_id, task_id)
        self.attachments.delete_for_entities(workspace_id, "task", ids)
        if not self.tasks.delete(workspace_id, task_id):
            raise DomainError("任务不存在")

    def _normalize(self, data: dict) -> dict:
        start_date = optional_date(data.get("start_date"), "开始日期")
        end_date = optional_date(data.get("end_date"), "结束日期")
        if start_date and end_date and end_date < start_date:
            raise DomainError("结束日期不能早于开始日期")
        parent_id = data.get("parent_id")
        if parent_id in ("", None):
            parent_id = None
        else:
            parent_id = require_int(parent_id, "父任务")
        return {
            "name": require_text(data.get("name"), "任务名称", 200),
            "description": optional_text(data.get("description"), "任务描述", 20000),
            "status": require_choice(data.get("status"), TASK_STATUSES, "任务状态", "todo"),
            "priority": require_choice(data.get("priority"), PRIORITIES, "优先级", "normal"),
            "start_date": start_date,
            "end_date": end_date,
            "progress": require_progress(data.get("progress")),
            "sort_order": require_int(data.get("sort_order"), "排序", 0),
            "is_milestone": as_flag(data.get("is_milestone")),
            "parent_id": parent_id,
        }

    def _validate_parent(
        self,
        workspace_id: int,
        project_id: int,
        parent_id: int | None,
        task_id: int | None = None,
    ) -> None:
        if parent_id is None:
            return
        parent = self.tasks.get(workspace_id, parent_id)
        if parent is None:
            raise DomainError("父任务不存在")
        if int(parent["project_id"]) != int(project_id):
            raise DomainError("子任务必须属于同一项目")
        if task_id is not None and parent_id == task_id:
            raise DomainError("任务不能以自己为父任务")
        if task_id is None:
            return
        cursor = parent_id
        seen: set[int] = set()
        while cursor is not None:
            if cursor == task_id:
                raise DomainError("父子关系会形成循环")
            if cursor in seen:
                break
            seen.add(cursor)
            node = self.tasks.get(workspace_id, cursor)
            if node is None:
                break
            cursor = node.get("parent_id")
