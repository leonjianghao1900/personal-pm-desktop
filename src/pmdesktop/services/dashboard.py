"""Dashboard statistics, calendar deadlines, and monthly expense trend."""

from __future__ import annotations

from datetime import date, datetime

from pmdesktop.repository.business import CostRepository, ProjectRepository, TaskRepository
from pmdesktop.repository.connection import Database
from pmdesktop.util import month_key, today_local


def compute_leaf_progress(tasks: list[dict]) -> int:
    children: dict[int | None, list[dict]] = {}
    for task in tasks:
        children.setdefault(task.get("parent_id"), []).append(task)

    def weight(task: dict) -> int:
        subs = children.get(task["id"], [])
        if not subs:
            return 1
        return sum(weight(child) for child in subs)

    def done_weight(task: dict) -> int:
        if task.get("status") == "done":
            return weight(task)
        return sum(done_weight(child) for child in children.get(task["id"], []))

    roots = children.get(None, [])
    total = sum(weight(task) for task in roots)
    if total == 0:
        return 0
    done = sum(done_weight(task) for task in roots)
    return round(done / total * 100)


class DashboardService:
    def __init__(self, db: Database):
        self.db = db
        self.projects = ProjectRepository(db)
        self.tasks = TaskRepository(db)
        self.costs = CostRepository(db)

    def overview(self, workspace_id: int, *, now: datetime | None = None) -> dict:
        today = today_local(now)
        projects = [
            project
            for project in self.projects.list_for_workspace(workspace_id)
            if project.get("status") != "archived"
        ]
        active_ids = {int(project["id"]) for project in projects}
        tasks = [
            task
            for task in self.tasks.list_for_workspace(workspace_id)
            if int(task["project_id"]) in active_ids
        ]
        month = month_key(today)
        cost_row = self.db.fetch_one(
            """
            SELECT COALESCE(SUM(amount), 0) AS total FROM costs
            WHERE workspace_id = ? AND substr(spent_at, 1, 7) = ?
            """,
            (workspace_id, month),
        )
        project_rows = []
        for project in projects:
            owned = [task for task in tasks if task["project_id"] == project["id"]]
            due = [
                task
                for task in owned
                if task.get("end_date")
                and task["end_date"] >= today.isoformat()
                and task.get("status") not in ("done", "cancelled")
            ]
            next_due = min(due, key=lambda task: task["end_date"]) if due else None
            project_rows.append({
                "id": project["id"],
                "name": project["name"],
                "color": project["color"],
                "task_total": len(owned),
                "task_done": sum(1 for task in owned if task.get("status") == "done"),
                "progress": compute_leaf_progress(owned),
                "next_due_task": {
                    "id": next_due["id"],
                    "name": next_due["name"],
                    "end_date": next_due["end_date"],
                } if next_due else None,
            })
        return {
            "project_count": len(projects),
            "active_task_count": sum(1 for task in tasks if task.get("status") == "progress"),
            "delayed_task_count": sum(1 for task in tasks if task.get("status") == "delayed"),
            "this_month_cost": round(float(cost_row["total"] or 0), 2) if cost_row else 0.0,
            "month": month,
            "today": today.isoformat(),
            "projects": project_rows,
        }

    def deadline_dates(self, workspace_id: int) -> set[str]:
        rows = self.db.fetch_all(
            """
            SELECT DISTINCT tasks.end_date FROM tasks
            JOIN projects ON projects.id = tasks.project_id
            WHERE tasks.workspace_id = ? AND tasks.end_date IS NOT NULL AND tasks.end_date != ''
              AND tasks.status != 'cancelled' AND projects.status != 'archived'
            """,
            (workspace_id,),
        )
        return {row["end_date"][:10] for row in rows if row.get("end_date")}

    def tasks_on_date(self, workspace_id: int, day: date | str) -> list[dict]:
        key = day.isoformat() if isinstance(day, date) else str(day)[:10]
        projects = {
            row["id"]: row
            for row in self.projects.list_for_workspace(workspace_id)
            if row.get("status") != "archived"
        }
        tasks = [
            task
            for task in self.tasks.list_for_workspace(workspace_id)
            if task["project_id"] in projects
        ]
        result = []
        for task in tasks:
            if task.get("status") == "cancelled":
                continue
            end = (task.get("end_date") or "")[:10]
            start = (task.get("start_date") or "")[:10]
            in_range = bool(start) and start <= key <= (end or start)
            is_due = end == key
            if in_range or is_due:
                item = dict(task)
                project = projects.get(task["project_id"])
                item["project_name"] = project["name"] if project else ""
                item["project_color"] = project["color"] if project else "#8e8e93"
                result.append(item)
        result.sort(key=lambda row: (row.get("end_date") or "", row["id"]))
        return result

    def monthly_expense_trend(
        self,
        workspace_id: int,
        *,
        months: int = 12,
        now: datetime | None = None,
    ) -> list[dict]:
        today = today_local(now)
        keys: list[str] = []
        year, month = today.year, today.month
        for _ in range(months):
            keys.append(f"{year:04d}-{month:02d}")
            month -= 1
            if month == 0:
                month = 12
                year -= 1
        keys.reverse()
        rows = self.db.fetch_all(
            """
            SELECT substr(spent_at, 1, 7) AS month, SUM(amount) AS amount
            FROM costs
            WHERE workspace_id = ?
            GROUP BY month
            """,
            (workspace_id,),
        )
        totals = {row["month"]: round(float(row["amount"] or 0), 2) for row in rows if row.get("month")}
        return [{"month": key, "total": totals.get(key, 0.0)} for key in keys]
