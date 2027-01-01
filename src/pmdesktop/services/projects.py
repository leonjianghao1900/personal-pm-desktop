"""Workspace-scoped project operations, including cascade attachment cleanup."""

from __future__ import annotations

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.domain import PRESET_COLORS, PROJECT_STATUSES
from pmdesktop.repository.business import CostRepository, ProjectRepository, TaskRepository
from pmdesktop.repository.connection import Database
from pmdesktop.services.errors import DomainError
from pmdesktop.services.validation import optional_date, optional_text, require_choice, require_text


class ProjectService:
    def __init__(self, db: Database, attachments: AttachmentManager):
        self.db = db
        self.attachments = attachments
        self.projects = ProjectRepository(db)
        self.tasks = TaskRepository(db)
        self.costs = CostRepository(db)

    def list(self, workspace_id: int) -> list[dict]:
        return self.projects.list_with_task_counts(workspace_id)

    def list_active(self, workspace_id: int) -> list[dict]:
        return [row for row in self.list(workspace_id) if row.get("status") != "archived"]

    def list_archived(self, workspace_id: int) -> list[dict]:
        return [row for row in self.list(workspace_id) if row.get("status") == "archived"]

    def archive(self, workspace_id: int, project_id: int) -> dict:
        return self._set_status(workspace_id, project_id, "archived")

    def restore(self, workspace_id: int, project_id: int) -> dict:
        return self._set_status(workspace_id, project_id, "active")

    def require_writable(self, workspace_id: int, project_id: int) -> dict:
        project = self.projects.get(workspace_id, project_id)
        if project is None:
            raise DomainError("项目不存在")
        if project.get("status") == "archived":
            raise DomainError("项目已归档，恢复后才能修改")
        return project

    def _set_status(self, workspace_id: int, project_id: int, status: str) -> dict:
        current = self.projects.get(workspace_id, project_id)
        if current is None:
            raise DomainError("项目不存在")
        updated = self.projects.update(workspace_id, project_id, {**current, "status": status})
        if updated is None:
            raise DomainError("项目不存在")
        return updated

    def get(self, workspace_id: int, project_id: int) -> dict | None:
        return self.projects.get(workspace_id, project_id)

    def create(self, workspace_id: int, data: dict) -> dict:
        payload = self._normalize(data, creating=True)
        name = payload.pop("name")
        return self.projects.create(workspace_id, name, **payload)

    def update(self, workspace_id: int, project_id: int, data: dict) -> dict:
        current = self.projects.get(workspace_id, project_id)
        if current is None:
            raise DomainError("项目不存在")
        if current.get("status") == "archived":
            raise DomainError("项目已归档，恢复后才能修改")
        payload = self._normalize({**current, **data}, creating=False)
        updated = self.projects.update(workspace_id, project_id, payload)
        if updated is None:
            raise DomainError("项目不存在")
        return updated

    def delete(self, workspace_id: int, project_id: int) -> None:
        current = self.projects.get(workspace_id, project_id)
        if current is None:
            raise DomainError("项目不存在")
        if current.get("status") == "archived":
            raise DomainError("项目已归档，请先恢复再删除")
        task_ids = [
            int(row["id"])
            for row in self.db.fetch_all(
                "SELECT id FROM tasks WHERE workspace_id = ? AND project_id = ?",
                (workspace_id, project_id),
            )
        ]
        cost_ids = [
            int(row["id"])
            for row in self.db.fetch_all(
                "SELECT id FROM costs WHERE workspace_id = ? AND project_id = ?",
                (workspace_id, project_id),
            )
        ]
        self.attachments.delete_for_entities(workspace_id, "task", task_ids)
        self.attachments.delete_for_entities(workspace_id, "cost", cost_ids)
        if not self.projects.delete(workspace_id, project_id):
            raise DomainError("项目不存在")

    def _normalize(self, data: dict, *, creating: bool) -> dict:
        name = require_text(data.get("name"), "项目名称", 100)
        color = (data.get("color") or PRESET_COLORS[0]).strip() or PRESET_COLORS[0]
        if len(color) > 20:
            raise DomainError("颜色无效")
        start_date = optional_date(data.get("start_date"), "开始日期")
        end_date = optional_date(data.get("end_date"), "结束日期")
        if start_date and end_date and end_date < start_date:
            raise DomainError("结束日期不能早于开始日期")
        status = require_choice(data.get("status"), PROJECT_STATUSES, "项目状态", "active")
        payload = {
            "name": name,
            "color": color,
            "description": optional_text(data.get("description"), "项目描述", 2000),
            "start_date": start_date,
            "end_date": end_date,
            "status": status,
        }
        if creating:
            return payload
        return payload
