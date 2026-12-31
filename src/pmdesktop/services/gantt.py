"""Gantt layout math and task rescheduling. Pure functions stay Qt-free."""

from __future__ import annotations

from datetime import date, timedelta

from pmdesktop.repository.business import DependencyRepository, ProjectRepository, TaskRepository
from pmdesktop.repository.connection import Database
from pmdesktop.services.errors import DomainError
from pmdesktop.services.tasks import TaskService

ROW_HEIGHT = 40
HEADER_HEIGHT = 48
DAY_PX = {"day": 36, "week": 18, "month": 8}
ZOOM_MODES = ("day", "week", "month")


def parse_iso(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def flatten_tasks(tasks: list[dict]) -> list[dict]:
    by_parent: dict[int | None, list[dict]] = {}
    for task in tasks:
        by_parent.setdefault(task.get("parent_id"), []).append(task)
    for group in by_parent.values():
        group.sort(key=lambda row: (int(row.get("sort_order") or 0), int(row["id"])))
    ordered: list[dict] = []

    def visit(parent_id: int | None, depth: int) -> None:
        for task in by_parent.get(parent_id, []):
            item = dict(task)
            item["depth"] = depth
            ordered.append(item)
            visit(int(task["id"]), depth + 1)

    visit(None, 0)
    return ordered


def task_span(task: dict) -> tuple[date, date] | None:
    start = parse_iso(task.get("start_date"))
    end = parse_iso(task.get("end_date"))
    if start is None and end is None:
        return None
    if start is None:
        start = end
    if end is None:
        end = start
    assert start is not None and end is not None
    if end < start:
        end = start
    return start, end


def visible_range(zoom: str, cursor: date) -> tuple[date, date]:
    if zoom == "day":
        start = cursor - timedelta(days=3)
        return start, start + timedelta(days=13)
    if zoom == "week":
        start = cursor - timedelta(days=cursor.weekday())
        start = start - timedelta(days=7)
        return start, start + timedelta(days=27)
    first = cursor.replace(day=1)
    lead = (first.weekday() + 1) % 7  # Sunday-first, matching 应龙·云
    grid_start = first - timedelta(days=lead)
    return grid_start, grid_start + timedelta(days=41)


def shift_cursor(zoom: str, cursor: date, delta: int) -> date:
    if zoom == "day":
        return cursor + timedelta(days=delta)
    if zoom == "week":
        return cursor + timedelta(days=7 * delta)
    month = cursor.month + delta
    year = cursor.year
    while month < 1:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    day = min(cursor.day, 28)
    return date(year, month, day)


def px_per_day(zoom: str) -> int:
    return DAY_PX.get(zoom, DAY_PX["day"])


def date_to_x(day: date, range_start: date, zoom: str) -> float:
    return (day - range_start).days * px_per_day(zoom)


def bar_geometry(task: dict, range_start: date, zoom: str, row_index: int) -> dict | None:
    span = task_span(task)
    if span is None:
        return None
    start, end = span
    x = date_to_x(start, range_start, zoom)
    width = max(((end - start).days + 1) * px_per_day(zoom) - 4, 8)
    y = HEADER_HEIGHT + row_index * ROW_HEIGHT + 12
    return {
        "task_id": int(task["id"]),
        "x": x + 2,
        "y": y,
        "width": width,
        "height": 16,
        "milestone": bool(task.get("is_milestone")) or start == end,
        "progress": int(task.get("progress") or 0),
        "status": task.get("status") or "todo",
        "name": task.get("name") or "",
        "start": start.isoformat(),
        "end": end.isoformat(),
    }


def dependency_polyline(
    pred: dict,
    succ: dict,
    dep_type: str,
) -> list[tuple[float, float]]:
    pred_left = pred["x"]
    pred_right = pred["x"] + pred["width"]
    succ_left = succ["x"]
    succ_right = succ["x"] + succ["width"]
    pred_mid_y = pred["y"] + pred["height"] / 2
    succ_mid_y = succ["y"] + succ["height"] / 2
    kind = dep_type if dep_type in {"FS", "SS", "FF", "SF"} else "FS"
    if kind == "FS":
        start = (pred_right, pred_mid_y)
        end = (succ_left, succ_mid_y)
    elif kind == "SS":
        start = (pred_left, pred_mid_y)
        end = (succ_left, succ_mid_y)
    elif kind == "FF":
        start = (pred_right, pred_mid_y)
        end = (succ_right, succ_mid_y)
    else:
        start = (pred_left, pred_mid_y)
        end = (succ_right, succ_mid_y)
    mid_x = (start[0] + end[0]) / 2
    if abs(end[0] - start[0]) < 12:
        mid_x = max(start[0], end[0]) + 12
    return [start, (mid_x, start[1]), (mid_x, end[1]), end]


def apply_drag(
    start: date,
    end: date,
    mode: str,
    delta_days: int,
) -> tuple[date, date]:
    if mode == "move":
        return start + timedelta(days=delta_days), end + timedelta(days=delta_days)
    if mode == "start":
        new_start = start + timedelta(days=delta_days)
        if new_start > end:
            new_start = end
        return new_start, end
    if mode == "end":
        new_end = end + timedelta(days=delta_days)
        if new_end < start:
            new_end = start
        return start, new_end
    raise DomainError("拖拽模式无效")


def month_cells(cursor: date, today: date) -> list[dict]:
    first = cursor.replace(day=1)
    lead = (first.weekday() + 1) % 7  # Sunday-first, matching 应龙·云
    grid_start = first - timedelta(days=lead)
    cells = []
    for index in range(42):
        day = grid_start + timedelta(days=index)
        cells.append({
            "date": day.isoformat(),
            "day": day.day,
            "in_month": day.month == cursor.month,
            "is_today": day == today,
        })
    return cells


def tasks_on_day(tasks: list[dict], day: date) -> list[dict]:
    result = []
    for task in tasks:
        if task.get("status") == "cancelled":
            continue
        span = task_span(task)
        if span is None:
            continue
        start, end = span
        if start <= day <= end:
            result.append(task)
    return result


class GanttService:
    def __init__(self, db: Database, tasks: TaskService):
        self.db = db
        self.task_service = tasks
        self.projects = ProjectRepository(db)
        self.tasks = TaskRepository(db)
        self.deps = DependencyRepository(db)

    def load(self, workspace_id: int, project_id: int) -> dict:
        project = self.projects.get(workspace_id, project_id)
        if project is None:
            raise DomainError("项目不存在")
        tasks = flatten_tasks(self.tasks.list_for_project(workspace_id, project_id))
        dependencies = self.deps.list_for_project(workspace_id, project_id)
        return {"project": project, "tasks": tasks, "dependencies": dependencies}

    def layout(
        self,
        workspace_id: int,
        project_id: int,
        *,
        zoom: str = "day",
        cursor: date | None = None,
        today: date | None = None,
    ) -> dict:
        payload = self.load(workspace_id, project_id)
        zoom = zoom if zoom in ZOOM_MODES else "day"
        cursor = cursor or date.today()
        today = today or date.today()
        range_start, range_end = visible_range(zoom, cursor)
        bars = []
        by_id: dict[int, dict] = {}
        for index, task in enumerate(payload["tasks"]):
            geom = bar_geometry(task, range_start, zoom, index)
            if geom is None:
                continue
            bars.append(geom)
            by_id[int(task["id"])] = geom
        arrows = []
        for dep in payload["dependencies"]:
            pred = by_id.get(int(dep["predecessor_id"]))
            succ = by_id.get(int(dep["successor_id"]))
            if pred is None or succ is None:
                continue
            arrows.append({
                "id": int(dep["id"]),
                "dep_type": dep.get("dep_type") or "FS",
                "points": dependency_polyline(pred, succ, dep.get("dep_type") or "FS"),
            })
        today_x = None
        if range_start <= today <= range_end:
            today_x = date_to_x(today, range_start, zoom) + px_per_day(zoom) / 2
        return {
            **payload,
            "zoom": zoom,
            "cursor": cursor.isoformat(),
            "range_start": range_start.isoformat(),
            "range_end": range_end.isoformat(),
            "px_per_day": px_per_day(zoom),
            "bars": bars,
            "arrows": arrows,
            "today_x": today_x,
            "month_cells": month_cells(cursor, today) if zoom == "month" else [],
            "row_count": len(payload["tasks"]),
            "scene_width": ((range_end - range_start).days + 1) * px_per_day(zoom),
            "scene_height": HEADER_HEIGHT + max(len(payload["tasks"]), 1) * ROW_HEIGHT,
        }

    def reschedule(
        self,
        workspace_id: int,
        task_id: int,
        start_date: str,
        end_date: str,
    ) -> dict:
        return self.task_service.update(
            workspace_id,
            task_id,
            {"start_date": start_date, "end_date": end_date},
        )
