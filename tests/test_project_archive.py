"""Project archive, restore, default-view exclusion, and Web backup round trip."""

from __future__ import annotations

import json
from pathlib import Path

from pmdesktop.backup.codec import read_zip
from pmdesktop.repository.migrate import SCHEMA_VERSION, current_schema_version
from pmdesktop.services.errors import DomainError
from tests.fixtures.web_backup_contract import web_export_zip, web_read_zip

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


def test_desktop_zip_keeps_archived_status_for_web_import(admin_env, tmp_path):
    workspace_id, _active, archived = _seed(admin_env)
    exported = admin_env["backup"].export_zip(workspace_id, dest=tmp_path / "desktop-archived.zip")
    payload = web_read_zip(exported.path.read_bytes())
    statuses = {row["name"]: row["status"] for row in payload["projects"]}
    assert statuses["Archived Project"] == "archived"
    assert statuses["Active Project"] == "active"
    schema = (REPO_ROOT / "migrations" / "0001_init.sql").read_text(encoding="utf-8")
    assert "archived_at" not in schema
    assert current_schema_version(admin_env["db"]) == SCHEMA_VERSION == 1


def test_web_export_with_archived_project_imports_into_desktop(admin_env, tmp_path):
    workspace_id = admin_env["workspace"]["id"]
    categories = admin_env["services"].categories.list(workspace_id)
    web_zip = web_export_zip(
        {
            "workspace_name": "Web Workspace",
            "projects": [
                {
                    "id": 7,
                    "name": "Web Archived",
                    "color": "#0071e3",
                    "description": "from web",
                    "start_date": "2026-10-01",
                    "end_date": "2026-10-31",
                    "status": "archived",
                    "created_at": "2026-10-01T00:00:00",
                    "updated_at": "2026-10-02T00:00:00",
                }
            ],
            "tasks": [
                {
                    "id": 9,
                    "project_id": 7,
                    "parent_id": None,
                    "name": "Web Task",
                    "description": "",
                    "status": "todo",
                    "priority": "normal",
                    "start_date": "2026-10-02",
                    "end_date": "2026-10-03",
                    "progress": 0,
                    "sort_order": 0,
                    "is_milestone": 0,
                    "created_at": "2026-10-01T00:00:00",
                    "updated_at": "2026-10-01T00:00:00",
                }
            ],
            "cost_categories": [
                {
                    "id": row["id"],
                    "name": row["name"],
                    "color": row["color"],
                    "is_builtin": row["is_builtin"],
                    "sort_order": row["sort_order"],
                }
                for row in categories
            ],
        }
    )
    source = tmp_path / "web-archived.zip"
    source.write_bytes(web_zip)
    raw_payload, _files = read_zip(source.read_bytes())
    assert "schema_version" not in raw_payload
    assert "generator" not in raw_payload
    admin_env["backup"].import_into_workspace(workspace_id, source, create_rollback=False)
    imported = admin_env["services"].projects.list(workspace_id)
    assert len(imported) == 1
    assert imported[0]["name"] == "Web Archived"
    assert imported[0]["status"] == "archived"
    assert admin_env["services"].projects.list_active(workspace_id) == []
    contract = json.loads((REPO_ROOT / "docs" / "contract" / "backup-v3.schema.json").read_text(encoding="utf-8"))
    assert contract["properties"]["schema_version"]["minimum"] == 1
