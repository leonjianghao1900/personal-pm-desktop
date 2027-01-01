import pytest

from pmdesktop.services.errors import DomainError


def test_project_crud_and_cascade_attachment_cleanup(admin_env, tmp_path):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(
        workspace_id,
        {
            "name": "Demo Project",
            "color": "#34c759",
            "start_date": "2026-03-01",
            "end_date": "2026-03-31",
            "description": "Synthetic project",
        },
    )
    updated = services.projects.update(workspace_id, project["id"], {"status": "archived", "name": "Demo Archived"})
    assert updated["status"] == "archived"
    listed = services.projects.list(workspace_id)
    assert listed[0]["name"] == "Demo Archived"
    services.projects.restore(workspace_id, project["id"])

    task = services.tasks.create(workspace_id, project["id"], {"name": "Demo Task"})
    blob = tmp_path / "note.txt"
    blob.write_text("fictional attachment", encoding="utf-8")
    saved = admin_env["attachments"].save_path(workspace_id, "task", task["id"], blob)
    path = admin_env["attachments"].blob_path(workspace_id, saved["stored_path"])
    assert path.is_file()

    services.projects.delete(workspace_id, project["id"])
    assert services.projects.get(workspace_id, project["id"]) is None
    assert services.tasks.get(workspace_id, task["id"]) is None
    assert not path.exists()
    assert admin_env["attachments"].repo.get(workspace_id, saved["id"]) is None


def test_subtask_parent_rules_and_recursive_delete(admin_env, tmp_path):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Demo Project"})
    other = services.projects.create(workspace_id, {"name": "Other Project"})
    parent = services.tasks.create(workspace_id, project["id"], {"name": "Parent Task"})
    child = services.tasks.add_subtask(workspace_id, parent["id"], {"name": "Child Task"})
    grandchild = services.tasks.add_subtask(workspace_id, child["id"], {"name": "Grandchild Task"})
    foreign = services.tasks.create(workspace_id, other["id"], {"name": "Foreign Task"})

    with pytest.raises(DomainError, match="同一项目"):
        services.tasks.update(workspace_id, child["id"], {"parent_id": foreign["id"]})
    with pytest.raises(DomainError, match="循环"):
        services.tasks.update(workspace_id, parent["id"], {"parent_id": grandchild["id"]})
    with pytest.raises(DomainError, match="自己"):
        services.tasks.update(workspace_id, parent["id"], {"parent_id": parent["id"]})

    blob = tmp_path / "child.txt"
    blob.write_text("child-bytes", encoding="utf-8")
    saved = admin_env["attachments"].save_path(workspace_id, "task", grandchild["id"], blob)
    path = admin_env["attachments"].blob_path(workspace_id, saved["stored_path"])

    done = services.tasks.mark_done(workspace_id, child["id"])
    assert done["status"] == "done"
    assert done["progress"] == 100
    reset = services.tasks.reset_progress(workspace_id, child["id"])
    assert reset["progress"] == 0

    services.tasks.delete(workspace_id, parent["id"])
    assert services.tasks.get(workspace_id, child["id"]) is None
    assert services.tasks.get(workspace_id, grandchild["id"]) is None
    assert not path.exists()


def test_cross_workspace_ids_are_treated_as_missing(admin_env):
    auth = admin_env["auth"]
    west = admin_env["workspace"]
    east = auth.create_workspace(auth.session, "East Workspace")
    services = admin_env["services"]
    project = services.projects.create(west["id"], {"name": "West Project"})
    task = services.tasks.create(west["id"], project["id"], {"name": "West Task"})

    assert services.projects.get(east["id"], project["id"]) is None
    assert services.tasks.get(east["id"], task["id"]) is None
    with pytest.raises(DomainError, match="不存在"):
        services.projects.update(east["id"], project["id"], {"name": "Hijack"})
    with pytest.raises(DomainError, match="不存在"):
        services.tasks.delete(east["id"], task["id"])
    with pytest.raises(DomainError, match="不存在"):
        services.projects.delete(east["id"], project["id"])
