import pytest

from pmdesktop.services.errors import DomainError


def test_inbox_crud_complete_archive_and_promote(admin_env, tmp_path):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Demo Project"})
    item = services.inbox.create(
        workspace_id,
        {
            "kind": "interrupt",
            "title": "Buy lamps",
            "notes": "Synthetic inbox note",
            "priority": "high",
            "due_at": "2026-04-01T09:00:00",
            "project_id": project["id"],
        },
    )
    assert item["status"] == "active"
    updated = services.inbox.update(workspace_id, item["id"], {"title": "Buy demo lamps"})
    assert updated["title"] == "Buy demo lamps"

    completed = services.inbox.complete(workspace_id, item["id"])
    assert completed["status"] == "completed"
    assert completed["completed_at"]
    archived = services.inbox.archive(workspace_id, item["id"])
    assert archived["status"] == "archived"

    idea = services.inbox.create(workspace_id, {"kind": "idea", "title": "Try a sample layout"})
    promoted = services.inbox.promote(workspace_id, idea["id"], {"project_id": project["id"]})
    assert promoted["status"] == "archived"
    assert promoted["promoted_task_id"]
    task = services.tasks.get(workspace_id, promoted["promoted_task_id"])
    assert task is not None
    assert task["name"] == "Try a sample layout"
    assert task["project_id"] == project["id"]

    blob = tmp_path / "inbox.txt"
    blob.write_text("inbox-bytes", encoding="utf-8")
    saved = admin_env["attachments"].save_path(workspace_id, "inbox", idea["id"], blob)
    path = admin_env["attachments"].blob_path(workspace_id, saved["stored_path"])
    services.inbox.delete(workspace_id, idea["id"])
    assert services.inbox.get(workspace_id, idea["id"]) is None
    assert not path.exists()


def test_inbox_promote_requires_workspace_project(admin_env):
    auth = admin_env["auth"]
    west = admin_env["workspace"]
    east = auth.create_workspace(auth.session, "East Workspace")
    services = admin_env["services"]
    east_project = services.projects.create(east["id"], {"name": "East Project"})
    item = services.inbox.create(west["id"], {"title": "West idea"})
    with pytest.raises(DomainError, match="项目不存在"):
        services.inbox.promote(west["id"], item["id"], {"project_id": east_project["id"]})
    with pytest.raises(DomainError, match="不存在"):
        services.inbox.delete(east["id"], item["id"])
