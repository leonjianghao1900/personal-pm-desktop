import pytest

from pmdesktop.services.errors import DomainError


def test_cost_crud_summary_and_project_reassign(admin_env, tmp_path):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    first = services.projects.create(workspace_id, {"name": "Demo Project"})
    second = services.projects.create(workspace_id, {"name": "Other Project"})
    task = services.tasks.create(workspace_id, first["id"], {"name": "Demo Task"})
    cost = services.costs.create(
        workspace_id,
        {
            "project_id": first["id"],
            "task_id": task["id"],
            "name": "Demo material",
            "category": "材料",
            "amount": 20.5,
            "spent_at": "2026-03-02",
            "description": "Synthetic receipt",
        },
    )
    blob = tmp_path / "receipt.txt"
    blob.write_text("fictional receipt", encoding="utf-8")
    saved = admin_env["attachments"].save_path(workspace_id, "cost", cost["id"], blob)
    path = admin_env["attachments"].blob_path(workspace_id, saved["stored_path"])
    listed = services.costs.list(workspace_id, first["id"])
    assert listed[0]["attachment_count"] == 1

    updated = services.costs.update(
        workspace_id,
        cost["id"],
        {"project_id": second["id"], "amount": 30, "task_id": None},
    )
    assert updated["project_id"] == second["id"]
    assert updated["task_id"] is None

    summary = services.costs.summary(workspace_id)
    assert summary["count"] == 1
    assert summary["total"] == 30
    assert summary["max_amount"] == 30

    services.costs.delete(workspace_id, cost["id"])
    assert services.costs.get(workspace_id, cost["id"]) is None
    assert not path.exists()


def test_cost_amount_must_be_positive_and_task_must_match_project(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Demo Project"})
    other = services.projects.create(workspace_id, {"name": "Other Project"})
    foreign = services.tasks.create(workspace_id, other["id"], {"name": "Foreign Task"})
    with pytest.raises(DomainError, match="大于 0"):
        services.costs.create(
            workspace_id,
            {
                "project_id": project["id"],
                "name": "Bad amount",
                "category": "其他",
                "amount": 0,
                "spent_at": "2026-03-02",
            },
        )
    with pytest.raises(DomainError, match="不属于该项目"):
        services.costs.create(
            workspace_id,
            {
                "project_id": project["id"],
                "task_id": foreign["id"],
                "name": "Wrong task",
                "category": "其他",
                "amount": 8,
                "spent_at": "2026-03-02",
            },
        )


def test_category_rename_cascades_and_in_use_delete_is_blocked(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Demo Project"})
    created = services.categories.create(workspace_id, {"name": "设计费", "color": "#af52de"})
    services.costs.create(
        workspace_id,
        {
            "project_id": project["id"],
            "name": "Logo draft",
            "category": "设计费",
            "amount": 12,
            "spent_at": "2026-03-03",
        },
    )
    renamed = services.categories.rename(workspace_id, created["id"], "品牌设计")
    assert renamed["name"] == "品牌设计"
    costs = services.costs.list(workspace_id)
    assert costs[0]["category"] == "品牌设计"
    with pytest.raises(DomainError, match="无法删除"):
        services.categories.delete(workspace_id, created["id"])
    services.categories.recolor(workspace_id, created["id"], "#ff3b30")
    unused = services.categories.create(workspace_id, {"name": "临时类别"})
    services.categories.delete(workspace_id, unused["id"])
    names = [row["name"] for row in services.categories.list(workspace_id)]
    assert "临时类别" not in names
    with pytest.raises(DomainError, match="已存在"):
        services.categories.create(workspace_id, {"name": "材料"})


def test_costs_are_workspace_isolated(admin_env):
    auth = admin_env["auth"]
    west = admin_env["workspace"]
    east = auth.create_workspace(auth.session, "East Workspace")
    services = admin_env["services"]
    project = services.projects.create(west["id"], {"name": "West Project"})
    cost = services.costs.create(
        west["id"],
        {
            "project_id": project["id"],
            "name": "West cost",
            "category": "材料",
            "amount": 9,
            "spent_at": "2026-03-04",
        },
    )
    assert services.costs.get(east["id"], cost["id"]) is None
    with pytest.raises(DomainError, match="不存在"):
        services.costs.delete(east["id"], cost["id"])
