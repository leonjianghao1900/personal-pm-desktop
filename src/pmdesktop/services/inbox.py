"""Workspace-scoped inbox operations, including promote-to-task."""

from __future__ import annotations

from datetime import timedelta

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.domain import INBOX_KINDS, INBOX_STATUSES, PRIORITIES
from pmdesktop.repository.business import InboxRepository, ProjectRepository
from pmdesktop.repository.connection import Database
from pmdesktop.services.errors import DomainError
from pmdesktop.services.tasks import TaskService
from pmdesktop.services.validation import (
    optional_datetime,
    optional_text,
    require_choice,
    require_int,
    require_text,
)
from pmdesktop.util import today_local, utcnow


class InboxService:
    def __init__(self, db: Database, attachments: AttachmentManager, tasks: TaskService):
        self.db = db
        self.attachments = attachments
        self.tasks = tasks
        self.inbox = InboxRepository(db)
        self.projects = ProjectRepository(db)

    def list(self, workspace_id: int, status: str | None = None) -> list[dict]:
        if status is not None:
            require_choice(status, INBOX_STATUSES, "收件箱状态", "active")
        return self.inbox.list_by_status(workspace_id, status)

    def get(self, workspace_id: int, item_id: int) -> dict | None:
        return self.inbox.get(workspace_id, item_id)

    def create(self, workspace_id: int, data: dict) -> dict:
        payload = self._normalize(workspace_id, data, creating=True)
        title = payload.pop("title")
        payload.pop("status", None)
        return self.inbox.create(workspace_id, title, **payload)

    def update(self, workspace_id: int, item_id: int, data: dict) -> dict:
        current = self.inbox.get(workspace_id, item_id)
        if current is None:
            raise DomainError("收件箱条目不存在")
        payload = self._normalize(workspace_id, {**current, **data}, creating=False)
        if "status" in data or payload["status"] != current["status"]:
            if payload["status"] == "completed" and current["status"] != "completed":
                payload["completed_at"] = utcnow()
            elif payload["status"] != "completed":
                payload["completed_at"] = None
        updated = self.inbox.update(workspace_id, item_id, payload)
        if updated is None:
            raise DomainError("收件箱条目不存在")
        return updated

    def complete(self, workspace_id: int, item_id: int) -> dict:
        return self.update(workspace_id, item_id, {"status": "completed"})

    def archive(self, workspace_id: int, item_id: int) -> dict:
        return self.update(workspace_id, item_id, {"status": "archived"})

    def delete(self, workspace_id: int, item_id: int) -> None:
        if self.inbox.get(workspace_id, item_id) is None:
            raise DomainError("收件箱条目不存在")
        self.attachments.delete_for_entities(workspace_id, "inbox", [item_id])
        if not self.inbox.delete(workspace_id, item_id):
            raise DomainError("收件箱条目不存在")

    def promote(self, workspace_id: int, item_id: int, data: dict) -> dict:
        item = self.inbox.get(workspace_id, item_id)
        if item is None:
            raise DomainError("收件箱条目不存在")
        project_id = data.get("project_id") or item.get("project_id")
        if project_id in ("", None):
            raise DomainError("转正需要选择目标项目")
        project_id = require_int(project_id, "项目")
        project = self.projects.get(workspace_id, project_id)
        if project is None:
            raise DomainError("项目不存在")
        if project.get("status") == "archived":
            raise DomainError("项目已归档，恢复后才能修改")
        start = today_local()
        end = start + timedelta(days=1)
        name = require_text(data.get("name") or item["title"], "任务名称", 200)
        priority = item["priority"] if item.get("priority") in PRIORITIES else "normal"
        task = self.tasks.create(
            workspace_id,
            project_id,
            {
                "name": name,
                "description": item.get("notes"),
                "priority": priority,
                "start_date": data.get("start_date") or start.isoformat(),
                "end_date": data.get("end_date") or end.isoformat(),
                "status": "todo",
                "progress": 0,
                "parent_id": None,
                "is_milestone": 0,
                "sort_order": 0,
            },
        )
        updated = self.inbox.update(
            workspace_id,
            item_id,
            {"promoted_task_id": task["id"], "status": "archived"},
        )
        if updated is None:
            raise DomainError("收件箱条目不存在")
        return updated

    def _normalize(self, workspace_id: int, data: dict, *, creating: bool) -> dict:
        project_id = data.get("project_id")
        if project_id in ("", None):
            project_id = None
        else:
            project_id = require_int(project_id, "项目")
            if self.projects.get(workspace_id, project_id) is None:
                raise DomainError("项目不存在")
        payload = {
            "kind": require_choice(data.get("kind"), INBOX_KINDS, "类型", "idea"),
            "title": require_text(data.get("title"), "标题", 200),
            "notes": optional_text(data.get("notes"), "备注", 20000),
            "priority": require_choice(data.get("priority"), PRIORITIES, "优先级", "normal"),
            "due_at": optional_datetime(data.get("due_at"), "截止时间"),
            "project_id": project_id,
            "status": require_choice(data.get("status"), INBOX_STATUSES, "收件箱状态", "active"),
        }
        if creating:
            payload["status"] = "active"
        return payload
