"""Workspace-scoped cost records, summaries, and attachment cleanup."""

from __future__ import annotations

import math
from datetime import datetime

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.repository.business import CostCategoryRepository, CostRepository, ProjectRepository, TaskRepository
from pmdesktop.repository.connection import Database
from pmdesktop.services.errors import DomainError
from pmdesktop.services.validation import optional_date, optional_text, require_text
from pmdesktop.util import month_key, today_local


class CostService:
    def __init__(self, db: Database, attachments: AttachmentManager):
        self.db = db
        self.attachments = attachments
        self.costs = CostRepository(db)
        self.projects = ProjectRepository(db)
        self.tasks = TaskRepository(db)
        self.categories = CostCategoryRepository(db)

    def list(self, workspace_id: int, project_id: int | None = None) -> list[dict]:
        if project_id is not None and self.projects.get(workspace_id, project_id) is None:
            raise DomainError("项目不存在")
        rows = self.costs.list_filtered(workspace_id, project_id)
        for row in rows:
            row["attachment_count"] = self.attachments.count_for_entity(
                workspace_id, "cost", int(row["id"])
            )
        return rows

    def get(self, workspace_id: int, cost_id: int) -> dict | None:
        return self.costs.get(workspace_id, cost_id)

    def create(self, workspace_id: int, data: dict) -> dict:
        payload = self._normalize(workspace_id, data)
        project_id = payload.pop("project_id")
        self._require_writable(workspace_id, int(project_id))
        name = payload.pop("name")
        amount = payload.pop("amount")
        spent_at = payload.pop("spent_at")
        return self.costs.create(workspace_id, project_id, name, amount, spent_at, **payload)

    def update(self, workspace_id: int, cost_id: int, data: dict) -> dict:
        current = self.costs.get(workspace_id, cost_id)
        if current is None:
            raise DomainError("费用不存在")
        self._require_writable(workspace_id, int(current["project_id"]))
        payload = self._normalize(workspace_id, {**current, **data})
        updated = self.costs.update(workspace_id, cost_id, payload)
        if updated is None:
            raise DomainError("费用不存在")
        return updated

    def delete(self, workspace_id: int, cost_id: int) -> None:
        current = self.costs.get(workspace_id, cost_id)
        if current is None:
            raise DomainError("费用不存在")
        self._require_writable(workspace_id, int(current["project_id"]))
        self.attachments.delete_for_entities(workspace_id, "cost", [cost_id])
        if not self.costs.delete(workspace_id, cost_id):
            raise DomainError("费用不存在")

    def _require_writable(self, workspace_id: int, project_id: int) -> None:
        project = self.projects.get(workspace_id, project_id)
        if project is None:
            raise DomainError("项目不存在")
        if project.get("status") == "archived":
            raise DomainError("项目已归档，恢复后才能修改")

    def summary(
        self,
        workspace_id: int,
        project_id: int | None = None,
        *,
        now: datetime | None = None,
    ) -> dict:
        rows = self.list(workspace_id, project_id)
        month = month_key(today_local(now))
        total = round(sum(float(row["amount"]) for row in rows), 2)
        month_total = round(
            sum(float(row["amount"]) for row in rows if str(row.get("spent_at") or "")[:7] == month),
            2,
        )
        max_amount = round(max((float(row["amount"]) for row in rows), default=0.0), 2)
        by_category: dict[str, float] = {}
        by_month: dict[str, float] = {}
        for row in rows:
            category = row.get("category") or "其他"
            by_category[category] = round(by_category.get(category, 0.0) + float(row["amount"]), 2)
            key = str(row.get("spent_at") or "")[:7]
            if key:
                by_month[key] = round(by_month.get(key, 0.0) + float(row["amount"]), 2)
        categories = {row["name"]: row for row in self.categories.list_ordered(workspace_id)}
        category_share = []
        for name, amount in sorted(by_category.items(), key=lambda item: (-item[1], item[0])):
            meta = categories.get(name) or {}
            category_share.append({
                "name": name,
                "total": amount,
                "color": meta.get("color") or "#8e8e93",
                "pct": round(amount / total * 100) if total else 0,
            })
        trend = [{"month": key, "total": by_month[key]} for key in sorted(by_month)]
        return {
            "total": total,
            "count": len(rows),
            "this_month": month_total,
            "max_amount": max_amount,
            "month": month,
            "by_category": category_share,
            "by_month": trend,
        }

    def _normalize(self, workspace_id: int, data: dict) -> dict:
        project_id = data.get("project_id")
        try:
            project_id = int(project_id)
        except (TypeError, ValueError) as exc:
            raise DomainError("请选择项目") from exc
        if self.projects.get(workspace_id, project_id) is None:
            raise DomainError("项目不存在")
        amount = data.get("amount")
        try:
            amount = float(amount)
        except (TypeError, ValueError) as exc:
            raise DomainError("金额无效") from exc
        if not math.isfinite(amount) or amount <= 0:
            raise DomainError("金额必须大于 0")
        spent_at = optional_date(data.get("spent_at"), "支出日期")
        if not spent_at:
            raise DomainError("支出日期不能为空")
        category = require_text(data.get("category"), "费用类别", 50)
        if self.categories.get_by_name(workspace_id, category) is None:
            raise DomainError("费用类别不存在")
        task_id = data.get("task_id")
        if task_id in ("", None):
            task_id = None
        else:
            try:
                task_id = int(task_id)
            except (TypeError, ValueError) as exc:
                raise DomainError("任务无效") from exc
            task = self.tasks.get(workspace_id, task_id)
            if task is None:
                raise DomainError("任务不存在")
            if int(task["project_id"]) != project_id:
                raise DomainError("任务不属于该项目")
        return {
            "project_id": project_id,
            "task_id": task_id,
            "name": require_text(data.get("name"), "费用名称", 200),
            "category": category,
            "amount": amount,
            "description": optional_text(data.get("description"), "费用说明", 2000),
            "spent_at": spent_at,
        }
