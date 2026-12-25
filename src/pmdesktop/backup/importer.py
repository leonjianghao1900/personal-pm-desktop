"""Workspace-scoped atomic restore with ID remapping."""

from __future__ import annotations

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.backup.codec import lookup_file
from pmdesktop.backup.errors import BackupError
from pmdesktop.backup.validator import normalize
from pmdesktop.repository.connection import Database

TABLES = (
    "projects",
    "tasks",
    "task_dependencies",
    "costs",
    "cost_categories",
    "inbox_items",
    "attachments",
)


def _allocate(db: Database, table: str, old_ids: list[int]) -> dict[int, int]:
    row = db.fetch_one(f"SELECT COALESCE(MAX(id), 0) AS m FROM {table}")
    nxt = int(row["m"]) if row else 0
    mapping = {}
    for old in old_ids:
        nxt += 1
        mapping[old] = nxt
    return mapping


def _remap(value: int | None, mapping: dict[int, int]) -> int | None:
    if value is None:
        return None
    return mapping[value]


def _leaf_first(tasks: list[dict]) -> list[int]:
    children: dict[int, list[int]] = {}
    ids: list[int] = []
    for task in tasks:
        ids.append(task["id"])
        if task["parent_id"]:
            children.setdefault(task["parent_id"], []).append(task["id"])
    ordered: list[int] = []
    seen: set[int] = set()

    def walk(task_id: int) -> None:
        for child in children.get(task_id, []):
            walk(child)
        if task_id not in seen:
            seen.add(task_id)
            ordered.append(task_id)

    for task_id in ids:
        walk(task_id)
    return ordered


def restore_workspace(
    db: Database,
    attachments: AttachmentManager,
    workspace_id: int,
    payload: dict,
    files: dict[str, bytes] | None,
    *,
    manage_transaction: bool = True,
    write_blobs: bool = True,
) -> dict[str, int]:
    tables = normalize(payload)
    maps = {table: _allocate(db, table, [row["id"] for row in tables[table]]) for table in TABLES}

    projects = []
    for row in tables["projects"]:
        item = dict(row)
        item["id"] = maps["projects"][row["id"]]
        projects.append(item)

    tasks = []
    for row in tables["tasks"]:
        item = dict(row)
        item["id"] = maps["tasks"][row["id"]]
        item["project_id"] = maps["projects"][row["project_id"]]
        item["parent_id"] = _remap(row["parent_id"], maps["tasks"])
        tasks.append(item)

    dependencies = []
    for row in tables["task_dependencies"]:
        item = dict(row)
        item["id"] = maps["task_dependencies"][row["id"]]
        item["predecessor_id"] = maps["tasks"][row["predecessor_id"]]
        item["successor_id"] = maps["tasks"][row["successor_id"]]
        dependencies.append(item)

    costs = []
    for row in tables["costs"]:
        item = dict(row)
        item["id"] = maps["costs"][row["id"]]
        item["project_id"] = maps["projects"][row["project_id"]]
        item["task_id"] = _remap(row["task_id"], maps["tasks"])
        costs.append(item)

    categories = []
    for row in tables["cost_categories"]:
        item = dict(row)
        item["id"] = maps["cost_categories"][row["id"]]
        categories.append(item)

    inbox = []
    for row in tables["inbox_items"]:
        item = dict(row)
        item["id"] = maps["inbox_items"][row["id"]]
        item["project_id"] = _remap(row["project_id"], maps["projects"])
        item["promoted_task_id"] = _remap(row["promoted_task_id"], maps["tasks"])
        inbox.append(item)

    entity_maps = {"task": maps["tasks"], "cost": maps["costs"], "inbox": maps["inbox_items"]}
    restored_attachments = []
    for row in tables["attachments"]:
        item = dict(row)
        item["id"] = maps["attachments"][row["id"]]
        item["entity_id"] = entity_maps[row["entity_type"]][row["entity_id"]]
        restored_attachments.append(item)

    old_rows = db.fetch_all(
        "SELECT stored_path FROM attachments WHERE workspace_id = ?",
        (workspace_id,),
    )
    existing_tasks = db.fetch_all(
        "SELECT id, parent_id FROM tasks WHERE workspace_id = ?",
        (workspace_id,),
    )

    def _write_rows() -> None:
        db.execute("DELETE FROM attachments WHERE workspace_id = ?", (workspace_id,))
        db.execute("DELETE FROM inbox_items WHERE workspace_id = ?", (workspace_id,))
        db.execute("DELETE FROM task_dependencies WHERE workspace_id = ?", (workspace_id,))
        db.execute("DELETE FROM costs WHERE workspace_id = ?", (workspace_id,))
        for task_id in _leaf_first(existing_tasks):
            db.execute(
                "DELETE FROM tasks WHERE id = ? AND workspace_id = ?",
                (task_id, workspace_id),
            )
        db.execute("DELETE FROM projects WHERE workspace_id = ?", (workspace_id,))
        db.execute("DELETE FROM cost_categories WHERE workspace_id = ?", (workspace_id,))

        for row in projects:
            db.execute(
                """
                INSERT INTO projects (
                  id, workspace_id, name, color, description, start_date, end_date, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["id"], workspace_id, row["name"], row["color"], row["description"],
                    row["start_date"], row["end_date"], row["status"], row["created_at"], row["updated_at"],
                ),
            )
        for row in categories:
            db.execute(
                """
                INSERT INTO cost_categories (id, workspace_id, name, color, is_builtin, sort_order)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (row["id"], workspace_id, row["name"], row["color"], row["is_builtin"], row["sort_order"]),
            )
        for row in tasks:
            db.execute(
                """
                INSERT INTO tasks (
                  id, workspace_id, project_id, parent_id, name, description, status, priority,
                  start_date, end_date, progress, sort_order, is_milestone, created_at, updated_at
                ) VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["id"], workspace_id, row["project_id"], row["name"], row["description"],
                    row["status"], row["priority"], row["start_date"], row["end_date"],
                    row["progress"], row["sort_order"], row["is_milestone"], row["created_at"], row["updated_at"],
                ),
            )
        for row in tasks:
            if row["parent_id"] is not None:
                db.execute(
                    "UPDATE tasks SET parent_id = ? WHERE id = ? AND workspace_id = ?",
                    (row["parent_id"], row["id"], workspace_id),
                )
        for row in dependencies:
            db.execute(
                """
                INSERT INTO task_dependencies (
                  id, workspace_id, predecessor_id, successor_id, dep_type, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    row["id"], workspace_id, row["predecessor_id"], row["successor_id"],
                    row["dep_type"], row["created_at"],
                ),
            )
        for row in costs:
            db.execute(
                """
                INSERT INTO costs (
                  id, workspace_id, project_id, task_id, name, category, amount, description, spent_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["id"], workspace_id, row["project_id"], row["task_id"], row["name"],
                    row["category"], row["amount"], row["description"], row["spent_at"], row["created_at"],
                ),
            )
        for row in inbox:
            db.execute(
                """
                INSERT INTO inbox_items (
                  id, workspace_id, kind, title, notes, priority, due_at, project_id,
                  promoted_task_id, status, created_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["id"], workspace_id, row["kind"], row["title"], row["notes"], row["priority"],
                    row["due_at"], row["project_id"], row["promoted_task_id"], row["status"],
                    row["created_at"], row["completed_at"],
                ),
            )
        for row in restored_attachments:
            db.execute(
                """
                INSERT INTO attachments (
                  id, workspace_id, entity_type, entity_id, original_name, mime, size, stored_path, uploaded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["id"], workspace_id, row["entity_type"], row["entity_id"], row["original_name"],
                    row["mime"], row["size"], row["stored_path"], row["uploaded_at"],
                ),
            )

    try:
        if manage_transaction:
            with db.transaction():
                _write_rows()
        else:
            _write_rows()
    except Exception as exc:
        raise BackupError(f"备份数据无法写入: {exc}") from exc

    if write_blobs:
        write_workspace_blobs(attachments, workspace_id, restored_attachments, files)
        new_paths = {row["stored_path"] for row in restored_attachments}
        stale = [row["stored_path"] for row in old_rows if row["stored_path"] not in new_paths]
        attachments.delete_workspace_blobs(workspace_id, stale)
    return {key: len(tables[key]) for key in TABLES}


def write_workspace_blobs(
    attachments: AttachmentManager,
    workspace_id: int,
    restored_attachments: list[dict],
    files: dict[str, bytes] | None,
) -> None:
    if files is None:
        return
    for row in restored_attachments:
        content = lookup_file(files, row["stored_path"])
        if content is None:
            continue
        attachments.write_imported(workspace_id, row["stored_path"], content)
