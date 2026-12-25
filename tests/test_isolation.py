from tests.conftest import ADMIN_PASSWORD, USER_PASSWORD


def test_workspace_isolation_for_business_tables(admin_env):
    auth = admin_env["auth"]
    admin = auth.session
    west = admin_env["workspace"]
    east = auth.create_workspace(admin, "East Workspace")
    auth.create_user_record(
        actor=admin,
        email="west@example.com",
        password=USER_PASSWORD,
        role="user",
        workspace_id=west["id"],
    )
    auth.create_user_record(
        actor=admin,
        email="east@example.com",
        password=USER_PASSWORD,
        role="user",
        workspace_id=east["id"],
    )

    west_project = admin_env["projects"].create(west["id"], "West Project")
    east_project = admin_env["projects"].create(east["id"], "East Project")
    west_task = admin_env["tasks"].create(west["id"], west_project["id"], "West Task")
    admin_env["tasks"].create(east["id"], east_project["id"], "East Task")

    assert [row["name"] for row in admin_env["projects"].list_for_workspace(west["id"])] == ["West Project"]
    assert [row["name"] for row in admin_env["projects"].list_for_workspace(east["id"])] == ["East Project"]
    assert admin_env["projects"].get(east["id"], west_project["id"]) is None
    assert admin_env["tasks"].get(east["id"], west_task["id"]) is None
    assert admin_env["projects"].get(west["id"], west_project["id"])["name"] == "West Project"
