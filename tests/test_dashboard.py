from datetime import datetime, timezone

from pmdesktop.services.dashboard import compute_leaf_progress


def test_leaf_weighted_progress_counts_done_leaves_only():
    tasks = [
        {"id": 1, "parent_id": None, "status": "progress"},
        {"id": 2, "parent_id": 1, "status": "done"},
        {"id": 3, "parent_id": 1, "status": "todo"},
        {"id": 4, "parent_id": None, "status": "done"},
    ]
    # leaves: 2 (done), 3 (todo), 4 (done) => 2/3 => 67
    assert compute_leaf_progress(tasks) == 67


def test_dashboard_metrics_and_utc8_month_boundary(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Demo Project", "color": "#0071e3"})
    services.tasks.create(
        workspace_id,
        project["id"],
        {"name": "Active Task", "status": "progress", "end_date": "2026-02-10"},
    )
    services.tasks.create(
        workspace_id,
        project["id"],
        {"name": "Late Task", "status": "delayed", "end_date": "2026-01-20"},
    )
    admin_env["costs"].create(workspace_id, project["id"], "Jan spend", 10, "2026-01-31")
    admin_env["costs"].create(workspace_id, project["id"], "Feb spend", 25.5, "2026-02-01")

    # 2026-01-31 16:30 UTC == 2026-02-01 00:30 Asia/Shanghai
    february = datetime(2026, 1, 31, 16, 30, tzinfo=timezone.utc)
    overview = services.dashboard.overview(workspace_id, now=february)
    assert overview["project_count"] == 1
    assert overview["active_task_count"] == 1
    assert overview["delayed_task_count"] == 1
    assert overview["month"] == "2026-02"
    assert overview["this_month_cost"] == 25.5
    assert overview["projects"][0]["task_total"] == 2
    assert overview["projects"][0]["next_due_task"]["name"] == "Active Task"

    january = datetime(2026, 1, 31, 15, 30, tzinfo=timezone.utc)
    jan_overview = services.dashboard.overview(workspace_id, now=january)
    assert jan_overview["month"] == "2026-01"
    assert jan_overview["this_month_cost"] == 10

    trend = services.dashboard.monthly_expense_trend(workspace_id, months=2, now=february)
    assert trend[-1]["month"] == "2026-02"
    assert trend[-1]["total"] == 25.5


def test_dashboard_is_workspace_isolated(admin_env):
    auth = admin_env["auth"]
    west = admin_env["workspace"]
    east = auth.create_workspace(auth.session, "East Workspace")
    services = admin_env["services"]
    west_project = services.projects.create(west["id"], {"name": "West Project"})
    services.projects.create(east["id"], {"name": "East Project"})
    services.tasks.create(west["id"], west_project["id"], {"name": "West Task", "status": "progress"})
    west_overview = services.dashboard.overview(west["id"])
    east_overview = services.dashboard.overview(east["id"])
    assert west_overview["project_count"] == 1
    assert east_overview["project_count"] == 1
    assert west_overview["active_task_count"] == 1
    assert east_overview["active_task_count"] == 0
