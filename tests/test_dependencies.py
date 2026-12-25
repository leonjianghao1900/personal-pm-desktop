import pytest

from pmdesktop.services.errors import DomainError


def test_dependency_validation_cycle_and_dedupe(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Demo Project"})
    other = services.projects.create(workspace_id, {"name": "Other Project"})
    first = services.tasks.create(workspace_id, project["id"], {"name": "Design"})
    second = services.tasks.create(workspace_id, project["id"], {"name": "Build"})
    third = services.tasks.create(workspace_id, project["id"], {"name": "Ship"})
    foreign = services.tasks.create(workspace_id, other["id"], {"name": "Foreign"})

    created = services.dependencies.add(workspace_id, second["id"], first["id"], "FS")
    again = services.dependencies.add(workspace_id, second["id"], first["id"], "SS")
    assert again["id"] == created["id"]
    assert again["dep_type"] == "FS"

    services.dependencies.add(workspace_id, third["id"], second["id"], "FF")
    with pytest.raises(DomainError, match="循环"):
        services.dependencies.add(workspace_id, first["id"], third["id"], "SF")
    with pytest.raises(DomainError, match="自己"):
        services.dependencies.add(workspace_id, first["id"], first["id"])
    with pytest.raises(DomainError, match="同一项目"):
        services.dependencies.add(workspace_id, first["id"], foreign["id"])

    listed = services.dependencies.list_predecessors(workspace_id, second["id"])
    assert len(listed) == 1
    services.dependencies.delete(workspace_id, created["id"])
    assert services.dependencies.list_predecessors(workspace_id, second["id"]) == []


def test_dependency_cross_workspace_is_missing(admin_env):
    auth = admin_env["auth"]
    west = admin_env["workspace"]
    east = auth.create_workspace(auth.session, "East Workspace")
    services = admin_env["services"]
    project = services.projects.create(west["id"], {"name": "West Project"})
    first = services.tasks.create(west["id"], project["id"], {"name": "A"})
    second = services.tasks.create(west["id"], project["id"], {"name": "B"})
    with pytest.raises(DomainError, match="不存在"):
        services.dependencies.add(east["id"], second["id"], first["id"])
