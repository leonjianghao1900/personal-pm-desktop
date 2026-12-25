"""Normalize and validate single-workspace backup payloads (v1–v3)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from pmdesktop.backup.errors import BackupError

SUPPORTED_VERSIONS = {1, 2, 3}
PROJECT_STATUSES = {"active", "archived"}
TASK_STATUSES = {"todo", "progress", "delayed", "done", "cancelled"}
PRIORITIES = {"low", "normal", "high", "urgent"}
DEP_TYPES = {"FS", "SS", "FF", "SF"}
INBOX_KINDS = {"interrupt", "idea"}
INBOX_STATUSES = {"active", "completed", "archived"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%S")


def _require_list(payload: dict, key: str) -> list:
    if key not in payload:
        raise BackupError(f"备份缺少数据表: {key}")
    rows = payload[key]
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise BackupError(f"备份表 {key} 必须是对象数组")
    return rows


def _as_int(value, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        if isinstance(value, float) and value.is_integer():
            return int(value)
        raise BackupError(f"{label} 必须是整数")
    return value


def _as_optional_int(value, label: str) -> int | None:
    if value is None or value == "":
        return None
    return _as_int(value, label)


def _as_text(value, label: str, limit: int, *, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise BackupError(f"{label} 不能为空")
        return None
    if not isinstance(value, str):
        raise BackupError(f"{label} 必须是字符串")
    if required:
        value = value.strip()
        if not value:
            raise BackupError(f"{label} 不能为空")
    if len(value) > limit:
        raise BackupError(f"{label} 过长")
    return value


def _as_date(value, label: str) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise BackupError(f"{label} 无效")
    try:
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError as exc:
        raise BackupError(f"{label} 无效") from exc


def _as_datetime(value, label: str) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise BackupError(f"{label} 无效")
    raw = value.replace("Z", "+00:00")
    try:
        datetime.fromisoformat(raw)
    except ValueError as exc:
        raise BackupError(f"{label} 无效") from exc
    text = value[:-1] if value.endswith("Z") else value
    if "+" in text[10:]:
        text = text.split("+", 1)[0]
    return text[:19]


def _as_bit(value, label: str, default: int = 0) -> int:
    if value is None:
        return default
    if isinstance(value, bool):
        return int(value)
    if value in (0, 1):
        return int(value)
    raise BackupError(f"{label} 无效")


def _as_amount(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BackupError("金额无效")
    if value <= 0:
        raise BackupError("金额必须大于 0")
    return float(value)


def strip_workspace_prefix(path: str) -> str:
    cleaned = path.replace("\\", "/")
    if cleaned.startswith("ws/"):
        parts = cleaned.split("/", 2)
        if len(parts) == 3 and parts[1].isdigit():
            return parts[2]
    return cleaned


def clean_stored_path(path: str) -> str:
    if not isinstance(path, str):
        raise BackupError("附件路径无效")
    raw = path.replace("\\", "/")
    if raw.startswith("/") or raw.startswith("~") or (len(raw) >= 2 and raw[1] == ":"):
        raise BackupError("附件路径无效")
    cleaned = strip_workspace_prefix(raw.lstrip("/"))
    pieces = cleaned.split("/")
    if not cleaned.startswith("attachments/") or ".." in pieces or "" in pieces:
        raise BackupError("附件路径无效")
    return cleaned


def _unique_ids(rows: list[dict], table: str) -> None:
    seen = set()
    for index, row in enumerate(rows, start=1):
        if row["id"] in seen:
            raise BackupError(f"备份表 {table} 第 {index} 条记录 id 重复")
        seen.add(row["id"])


def _v1_cost_name(cost: dict, index: int) -> str:
    candidates = (cost.get("description"), cost.get("category"))
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()[:200]
    raise BackupError(f"备份表 costs 第 {index} 条记录无法生成名称")


def _assert_parent_acyclic(tasks: list[dict]) -> None:
    parent = {task["id"]: task["parent_id"] for task in tasks}
    for start in parent:
        seen = set()
        cursor = start
        while cursor is not None:
            if cursor in seen:
                raise BackupError("备份中的任务父子关系存在循环")
            seen.add(cursor)
            cursor = parent.get(cursor)


def _assert_dependency_acyclic(dependencies: list[dict]) -> None:
    downstream: dict[int, list[int]] = {}
    for dep in dependencies:
        downstream.setdefault(dep["predecessor_id"], []).append(dep["successor_id"])

    def reaches(start: int, target: int) -> bool:
        seen = set()
        stack = [start]
        while stack:
            node = stack.pop()
            if node == target:
                return True
            if node in seen:
                continue
            seen.add(node)
            stack.extend(downstream.get(node, []))
        return False

    for dep in dependencies:
        if reaches(dep["successor_id"], dep["predecessor_id"]):
            raise BackupError("备份中的任务依赖存在循环")


def normalize(payload: dict) -> dict[str, list[dict]]:
    if not isinstance(payload, dict):
        raise BackupError("备份文件不是有效的 JSON 对象")
    if payload.get("kind") == "full-instance":
        raise BackupError("这是桌面端 full-instance 备份，不能作为单工作区备份导入")
    if "users" in payload or "workspaces" in payload:
        raise BackupError("单工作区备份不得包含 users 或 workspaces")
    version = payload.get("version")
    if type(version) is not int:
        raise BackupError(f"备份版本不支持（支持 1、2、3，得到 {version}）")
    if version > 3:
        raise BackupError(f"备份版本 {version} 过新，请升级 personal-pm-desktop 后再导入")
    if version not in SUPPORTED_VERSIONS:
        raise BackupError(f"备份版本不支持（支持 1、2、3，得到 {version}）")

    required = ["projects", "tasks", "task_dependencies", "costs", "cost_categories", "inbox_items"]
    if version >= 3:
        required.append("attachments")
    for key in required:
        _require_list(payload, key)

    projects = []
    for index, row in enumerate(payload["projects"], start=1):
        projects.append({
            "id": _as_int(row.get("id"), f"projects[{index}].id"),
            "name": _as_text(row.get("name"), f"projects[{index}].name", 100, required=True),
            "color": _as_text(row.get("color") or "#0071e3", f"projects[{index}].color", 20) or "#0071e3",
            "description": _as_text(row.get("description"), f"projects[{index}].description", 2000),
            "start_date": _as_date(row.get("start_date"), f"projects[{index}].start_date"),
            "end_date": _as_date(row.get("end_date"), f"projects[{index}].end_date"),
            "status": row.get("status") if row.get("status") in PROJECT_STATUSES else "active",
            "created_at": _as_datetime(row.get("created_at"), f"projects[{index}].created_at") or _now(),
            "updated_at": _as_datetime(row.get("updated_at"), f"projects[{index}].updated_at") or _now(),
        })
    _unique_ids(projects, "projects")
    project_ids = {row["id"] for row in projects}

    tasks = []
    for index, row in enumerate(payload["tasks"], start=1):
        project_id = _as_int(row.get("project_id"), f"tasks[{index}].project_id")
        if project_id not in project_ids:
            raise BackupError(f"备份表 tasks 第 {index} 条记录的项目不存在")
        status = row.get("status") if row.get("status") in TASK_STATUSES else "todo"
        priority = row.get("priority") if row.get("priority") in PRIORITIES else "normal"
        tasks.append({
            "id": _as_int(row.get("id"), f"tasks[{index}].id"),
            "project_id": project_id,
            "parent_id": _as_optional_int(row.get("parent_id"), f"tasks[{index}].parent_id"),
            "name": _as_text(row.get("name"), f"tasks[{index}].name", 200, required=True),
            "description": _as_text(row.get("description"), f"tasks[{index}].description", 20000),
            "status": status,
            "priority": priority,
            "start_date": _as_date(row.get("start_date"), f"tasks[{index}].start_date"),
            "end_date": _as_date(row.get("end_date"), f"tasks[{index}].end_date"),
            "progress": _as_int(row.get("progress") or 0, f"tasks[{index}].progress"),
            "sort_order": _as_int(row.get("sort_order") or 0, f"tasks[{index}].sort_order"),
            "is_milestone": _as_bit(row.get("is_milestone"), f"tasks[{index}].is_milestone"),
            "created_at": _as_datetime(row.get("created_at"), f"tasks[{index}].created_at") or _now(),
            "updated_at": _as_datetime(row.get("updated_at"), f"tasks[{index}].updated_at") or _now(),
        })
        if not 0 <= tasks[-1]["progress"] <= 100:
            raise BackupError(f"备份表 tasks 第 {index} 条记录进度无效")
    _unique_ids(tasks, "tasks")
    task_ids = {row["id"] for row in tasks}
    task_project = {row["id"]: row["project_id"] for row in tasks}
    for index, task in enumerate(tasks, start=1):
        parent_id = task["parent_id"]
        if parent_id is None:
            continue
        if parent_id not in task_ids:
            raise BackupError(f"备份表 tasks 第 {index} 条记录的父任务不存在")
        if task_project[parent_id] != task["project_id"]:
            raise BackupError(f"备份表 tasks 第 {index} 条记录的父任务不属于同一项目")
        if parent_id == task["id"]:
            raise BackupError(f"备份表 tasks 第 {index} 条记录不能以自己为父任务")
    _assert_parent_acyclic(tasks)

    dependencies = []
    seen_pairs: set[tuple[int, int]] = set()
    for index, row in enumerate(payload["task_dependencies"], start=1):
        predecessor = _as_int(row.get("predecessor_id"), f"deps[{index}].predecessor_id")
        successor = _as_int(row.get("successor_id"), f"deps[{index}].successor_id")
        pair = (predecessor, successor)
        if pair in seen_pairs:
            raise BackupError(f"备份表 task_dependencies 第 {index} 条记录与已有依赖重复")
        seen_pairs.add(pair)
        if predecessor not in task_ids or successor not in task_ids:
            raise BackupError(f"备份表 task_dependencies 第 {index} 条记录引用了不存在的任务")
        if predecessor == successor:
            raise BackupError(f"备份表 task_dependencies 第 {index} 条记录不能依赖自己")
        if task_project[predecessor] != task_project[successor]:
            raise BackupError(f"备份表 task_dependencies 第 {index} 条记录必须属于同一项目")
        dep_type = row.get("dep_type") if row.get("dep_type") in DEP_TYPES else "FS"
        dependencies.append({
            "id": _as_int(row.get("id"), f"deps[{index}].id"),
            "predecessor_id": predecessor,
            "successor_id": successor,
            "dep_type": dep_type,
            "created_at": _as_datetime(row.get("created_at"), f"deps[{index}].created_at") or _now(),
        })
    _unique_ids(dependencies, "task_dependencies")
    _assert_dependency_acyclic(dependencies)

    categories = []
    seen_names = set()
    for index, row in enumerate(payload["cost_categories"], start=1):
        name = _as_text(row.get("name"), f"categories[{index}].name", 50, required=True)
        if name in seen_names:
            raise BackupError(f"备份表 cost_categories 类别名重复: {name}")
        seen_names.add(name)
        categories.append({
            "id": _as_int(row.get("id"), f"categories[{index}].id"),
            "name": name,
            "color": _as_text(row.get("color") or "#8e8e93", f"categories[{index}].color", 20) or "#8e8e93",
            "is_builtin": _as_bit(row.get("is_builtin"), f"categories[{index}].is_builtin"),
            "sort_order": _as_int(row.get("sort_order") or 0, f"categories[{index}].sort_order"),
        })
    _unique_ids(categories, "cost_categories")

    costs = []
    for index, row in enumerate(payload["costs"], start=1):
        if version == 1 and not (isinstance(row.get("name"), str) and row.get("name").strip()):
            name = _v1_cost_name(row, index)
        else:
            name = _as_text(row.get("name"), f"costs[{index}].name", 200, required=True)
        project_id = _as_int(row.get("project_id"), f"costs[{index}].project_id")
        if project_id not in project_ids:
            raise BackupError(f"备份表 costs 第 {index} 条记录的项目不存在")
        task_id = _as_optional_int(row.get("task_id"), f"costs[{index}].task_id")
        if task_id is not None and task_project.get(task_id) != project_id:
            raise BackupError(f"备份表 costs 第 {index} 条记录的任务不属于该项目")
        costs.append({
            "id": _as_int(row.get("id"), f"costs[{index}].id"),
            "project_id": project_id,
            "task_id": task_id,
            "name": name,
            "category": _as_text(row.get("category") or "other", f"costs[{index}].category", 50) or "other",
            "amount": _as_amount(row.get("amount")),
            "description": _as_text(row.get("description"), f"costs[{index}].description", 20000),
            "spent_at": _as_date(row.get("spent_at"), f"costs[{index}].spent_at"),
            "created_at": _as_datetime(row.get("created_at"), f"costs[{index}].created_at") or _now(),
        })
        if costs[-1]["spent_at"] is None:
            raise BackupError(f"备份表 costs 第 {index} 条记录缺少支出日期")
    _unique_ids(costs, "costs")

    inbox = []
    for index, row in enumerate(payload["inbox_items"], start=1):
        project_id = _as_optional_int(row.get("project_id"), f"inbox[{index}].project_id")
        if project_id is not None and project_id not in project_ids:
            raise BackupError(f"备份表 inbox_items 第 {index} 条记录的项目不存在")
        promoted = _as_optional_int(row.get("promoted_task_id"), f"inbox[{index}].promoted_task_id")
        if promoted is not None and promoted not in task_ids:
            raise BackupError(f"备份表 inbox_items 第 {index} 条记录的任务不存在")
        kind = row.get("kind") if row.get("kind") in INBOX_KINDS else "idea"
        status = row.get("status") if row.get("status") in INBOX_STATUSES else "active"
        priority = row.get("priority") if row.get("priority") in PRIORITIES else "normal"
        inbox.append({
            "id": _as_int(row.get("id"), f"inbox[{index}].id"),
            "kind": kind,
            "title": _as_text(row.get("title"), f"inbox[{index}].title", 200, required=True),
            "notes": _as_text(row.get("notes"), f"inbox[{index}].notes", 20000),
            "priority": priority,
            "due_at": _as_datetime(row.get("due_at"), f"inbox[{index}].due_at"),
            "project_id": project_id,
            "promoted_task_id": promoted,
            "status": status,
            "created_at": _as_datetime(row.get("created_at"), f"inbox[{index}].created_at") or _now(),
            "completed_at": _as_datetime(row.get("completed_at"), f"inbox[{index}].completed_at"),
        })
    _unique_ids(inbox, "inbox_items")

    raw_attachments = payload.get("attachments") or []
    if not isinstance(raw_attachments, list):
        raise BackupError("备份表 attachments 必须是对象数组")
    attachments = []
    seen_paths = set()
    cost_ids = {item["id"] for item in costs}
    inbox_ids = {item["id"] for item in inbox}
    for index, row in enumerate(raw_attachments, start=1):
        if not isinstance(row, dict):
            raise BackupError(f"备份表 attachments 第 {index} 条记录无效")
        entity_type = row.get("entity_type")
        if entity_type not in ("task", "cost", "inbox"):
            raise BackupError(f"备份表 attachments 第 {index} 条记录实体类型无效")
        entity_id = _as_int(row.get("entity_id"), f"attachments[{index}].entity_id")
        if entity_type == "task" and entity_id not in task_ids:
            raise BackupError(f"备份表 attachments 第 {index} 条记录的任务不存在")
        if entity_type == "cost" and entity_id not in cost_ids:
            raise BackupError(f"备份表 attachments 第 {index} 条记录的费用不存在")
        if entity_type == "inbox" and entity_id not in inbox_ids:
            raise BackupError(f"备份表 attachments 第 {index} 条记录的收件箱条目不存在")
        stored = clean_stored_path(row.get("stored_path"))
        if stored in seen_paths:
            raise BackupError(f"备份表 attachments 路径重复: {stored}")
        seen_paths.add(stored)
        attachments.append({
            "id": _as_int(row.get("id"), f"attachments[{index}].id"),
            "entity_type": entity_type,
            "entity_id": entity_id,
            "original_name": _as_text(row.get("original_name"), f"attachments[{index}].original_name", 255, required=True),
            "mime": _as_text(row.get("mime") or "application/octet-stream", f"attachments[{index}].mime", 100) or "application/octet-stream",
            "size": _as_int(row.get("size"), f"attachments[{index}].size"),
            "stored_path": stored,
            "uploaded_at": _as_datetime(row.get("uploaded_at"), f"attachments[{index}].uploaded_at") or _now(),
        })
        if attachments[-1]["size"] < 0:
            raise BackupError(f"备份表 attachments 第 {index} 条记录大小无效")
    _unique_ids(attachments, "attachments")

    return {
        "projects": projects,
        "tasks": tasks,
        "task_dependencies": dependencies,
        "costs": costs,
        "cost_categories": categories,
        "inbox_items": inbox,
        "attachments": attachments,
    }
