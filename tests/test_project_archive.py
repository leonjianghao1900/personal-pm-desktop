"""Project archive, restore, default-view exclusion, and Web backup round trip."""

from __future__ import annotations

import json
from pathlib import Path

import asyncio
import sqlite3
import sys
from pathlib import Path

from pmdesktop.attachments.manager import AttachmentError
from pmdesktop.repository.migrate import SCHEMA_VERSION, current_schema_version
from pmdesktop.services.errors import DomainError
from pmdesktop.util import today_local

REPO_ROOT = Path(__file__).resolve().parents[1]


def _seed(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    active = services.projects.create(
        workspace_id,
        {"name": "Active Project", "start_date": "2026-12-01", "end_date": "2026-12-31"},
    )
    archived = services.projects.create(
        workspace_id,
        {"name": "Archived Project", "start_date": "2026-11-01", "end_date": "2026-11-30"},
    )
    services.tasks.create(
        workspace_id,
        active["id"],
        {"name": "Active Task", "status": "progress", "start_date": "2026-12-02", "end_date": "2026-12-04"},
    )
    services.tasks.create(
        workspace_id,
        archived["id"],
        {"name": "Archived Task", "status": "delayed", "start_date": "2026-11-02", "end_date": "2026-11-03"},
    )
    services.costs.create(
        workspace_id,
        {"project_id": archived["id"], "name": "Old spend", "category": "材料", "amount": 18, "spent_at": "2026-11-05"},
    )
    services.costs.create(
        workspace_id,
        {
            "project_id": archived["id"],
            "name": "Archived month spend",
            "category": "材料",
            "amount": 9,
            "spent_at": today_local().isoformat(),
        },
    )
    services.projects.archive(workspace_id, archived["id"])
    return workspace_id, active, archived


def test_archive_restore_and_default_views_exclude_archived(admin_env):
    workspace_id, active, archived = _seed(admin_env)
    services = admin_env["services"]

    assert services.projects.get(workspace_id, archived["id"])["status"] == "archived"
    assert [row["name"] for row in services.projects.list_active(workspace_id)] == ["Active Project"]
    assert [row["name"] for row in services.projects.list_archived(workspace_id)] == ["Archived Project"]

    overview = services.dashboard.overview(workspace_id)
    assert overview["project_count"] == 1
    assert overview["active_task_count"] == 1
    assert overview["delayed_task_count"] == 0
    assert [row["name"] for row in overview["projects"]] == ["Active Project"]
    assert "2026-11-03" not in services.dashboard.deadline_dates(workspace_id)
    day_tasks = services.dashboard.tasks_on_date(workspace_id, "2026-11-03")
    assert day_tasks == []

    trend = services.dashboard.monthly_expense_trend(workspace_id)
    november = next(row for row in trend if row["month"] == "2026-11")
    assert november["total"] == 18
    assert overview["this_month_cost"] == 9

    try:
        services.tasks.create(workspace_id, archived["id"], {"name": "Should fail"})
        raise AssertionError("archived project accepted a new task")
    except DomainError as exc:
        assert "归档" in str(exc)

    restored = services.projects.restore(workspace_id, archived["id"])
    assert restored["status"] == "active"
    assert {row["name"] for row in services.projects.list_active(workspace_id)} == {
        "Active Project",
        "Archived Project",
    }
    assert services.projects.list_archived(workspace_id) == []
    assert active["id"] != archived["id"]


def test_archive_stays_inside_workspace(admin_env):
    workspace_id, _active, archived = _seed(admin_env)
    other = admin_env["auth"].create_workspace(admin_env["admin"], "Other Workspace")
    assert admin_env["services"].projects.get(other["id"], archived["id"]) is None
    assert admin_env["services"].projects.list_archived(other["id"]) == []
    assert admin_env["services"].projects.get(workspace_id, archived["id"])["status"] == "archived"


def test_archived_project_rejects_delete_and_writes(admin_env, tmp_path):
    workspace_id, _active, archived = _seed(admin_env)
    services = admin_env["services"]
    task = services.tasks.list(workspace_id, archived["id"])[0]
    cost = services.costs.list(workspace_id, archived["id"])[0]

    try:
        services.projects.delete(workspace_id, archived["id"])
        raise AssertionError("archived project was deleted")
    except DomainError as exc:
        assert "先恢复" in str(exc)
    assert services.projects.get(workspace_id, archived["id"]) is not None

    try:
        services.tasks.update(workspace_id, task["id"], {"name": "Changed"})
        raise AssertionError("archived task was edited")
    except DomainError as exc:
        assert "归档" in str(exc)

    try:
        services.costs.update(workspace_id, cost["id"], {"name": "Changed cost"})
        raise AssertionError("archived cost was edited")
    except DomainError as exc:
        assert "归档" in str(exc)

    note = tmp_path / "blocked.txt"
    note.write_text("fictional", encoding="utf-8")
    try:
        admin_env["attachments"].save_path(workspace_id, "task", task["id"], note)
        raise AssertionError("archived attachment was added")
    except AttachmentError as exc:
        assert "归档" in str(exc)

    other = services.tasks.create(workspace_id, archived["id"], {"name": "nope"}) if False else task
    second = None
    services.projects.restore(workspace_id, archived["id"])
    second = services.tasks.create(workspace_id, archived["id"], {"name": "Second"})
    dependency = services.dependencies.add(workspace_id, second["id"], task["id"])
    services.projects.archive(workspace_id, archived["id"])
    try:
        services.dependencies.add(workspace_id, task["id"], second["id"])
        raise AssertionError("archived dependency was added")
    except DomainError as exc:
        assert "归档" in str(exc)
    try:
        services.dependencies.delete(workspace_id, dependency["id"])
        raise AssertionError("archived dependency was deleted")
    except DomainError as exc:
        assert "归档" in str(exc)
    assert other["id"] == task["id"]
    assert second is not None


def _web_modules():
    vendor = Path(__file__).resolve().parent / "vendor" / "personal_pm_web"
    if str(vendor) not in sys.path:
        sys.path.insert(0, str(vendor))
    import backup as web_backup
    from app.blobs import LocalBlobStore

    return web_backup, LocalBlobStore


class _WebDb:
    def __init__(self, path: Path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        schema = (Path(__file__).resolve().parent / "vendor" / "personal_pm_web" / "0001_init.sql").read_text(encoding="utf-8")
        self.conn.executescript(schema)

    async def fetch_one(self, sql, params=()):
        row = self.conn.execute(sql, tuple(params)).fetchone()
        return dict(row) if row is not None else None

    async def fetch_all(self, sql, params=()):
        return [dict(row) for row in self.conn.execute(sql, tuple(params)).fetchall()]

    async def batch(self, statements):
        for sql, params in statements:
            self.conn.execute(sql, tuple(params))
        self.conn.commit()


def test_desktop_zip_keeps_archived_status_for_web_import(admin_env, tmp_path):
    workspace_id, _active, archived = _seed(admin_env)
    exported = admin_env["backup"].export_zip(workspace_id, dest=tmp_path / "desktop-archived.zip")
    web_backup, blob_store = _web_modules()
    payload, files = web_backup.read_zip(exported.path.read_bytes())
    normalized = web_backup.normalize(payload)
    statuses = {row["name"]: row["status"] for row in normalized["projects"]}
    assert statuses["Archived Project"] == "archived"
    assert statuses["Active Project"] == "active"

    web_db = _WebDb(tmp_path / "web.sqlite")
    web_db.conn.execute(
        "INSERT INTO workspaces (id, name, created_at, updated_at) VALUES (1, 'Web', '2026-01-01T00:00:00', '2026-01-01T00:00:00')"
    )
    web_db.conn.commit()
    blobs = blob_store(tmp_path / "web-blobs")
    asyncio.run(web_backup.restore_workspace(web_db, blobs, 1, payload, files))
    stored = web_db.conn.execute("SELECT name, status FROM projects ORDER BY name").fetchall()
    assert {row["name"]: row["status"] for row in stored}["Archived Project"] == "archived"

    schema = (REPO_ROOT / "migrations" / "0001_init.sql").read_text(encoding="utf-8")
    assert "archived_at" not in schema
    assert current_schema_version(admin_env["db"]) == SCHEMA_VERSION == 1


def test_web_export_with_archived_project_imports_into_desktop(admin_env, tmp_path):
    workspace_id, _active, _archived = _seed(admin_env)
    exported = admin_env["backup"].export_zip(workspace_id, dest=tmp_path / "seed.zip")
    web_backup, blob_store = _web_modules()
    payload, files = web_backup.read_zip(exported.path.read_bytes())

    web_db = _WebDb(tmp_path / "web.sqlite")
    web_db.conn.execute(
        "INSERT INTO workspaces (id, name, created_at, updated_at) VALUES (1, 'Web', '2026-01-01T00:00:00', '2026-01-01T00:00:00')"
    )
    web_db.conn.commit()
    blobs = blob_store(tmp_path / "web-blobs")
    asyncio.run(web_backup.restore_workspace(web_db, blobs, 1, payload, files))
    raw, _name = asyncio.run(web_backup.export_full(web_db, blobs, 1))
    source = tmp_path / "web-archived.zip"
    source.write_bytes(raw)
    web_payload, _files = web_backup.read_zip(raw)
    assert "schema_version" not in web_payload
    assert {row["name"]: row["status"] for row in web_payload["projects"]}["Archived Project"] == "archived"

    admin_env["backup"].import_into_workspace(workspace_id, source, create_rollback=False)
    imported = {row["name"]: row["status"] for row in admin_env["services"].projects.list(workspace_id)}
    assert imported["Archived Project"] == "archived"
    assert "Archived Project" not in {row["name"] for row in admin_env["services"].projects.list_active(workspace_id)}
    contract = json.loads((REPO_ROOT / "docs" / "contract" / "backup-v3.schema.json").read_text(encoding="utf-8"))
    assert contract["properties"]["schema_version"]["minimum"] == 1
