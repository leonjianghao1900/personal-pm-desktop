from datetime import date

from pmdesktop.services.gantt import (
    apply_drag,
    bar_geometry,
    dependency_polyline,
    fitted_day_px,
    flatten_tasks,
    include_nearby_tasks,
    shift_cursor,
    visible_range,
)


def test_flatten_tasks_indents_children():
    tasks = [
        {"id": 1, "parent_id": None, "name": "Parent", "sort_order": 0},
        {"id": 2, "parent_id": 1, "name": "Child", "sort_order": 0},
        {"id": 3, "parent_id": None, "name": "Other", "sort_order": 1},
    ]
    ordered = flatten_tasks(tasks)
    assert [row["name"] for row in ordered] == ["Parent", "Child", "Other"]
    assert [row["depth"] for row in ordered] == [0, 1, 0]


def test_bar_geometry_and_dependency_polyline():
    task = {
        "id": 1,
        "start_date": "2026-03-02",
        "end_date": "2026-03-04",
        "progress": 40,
        "status": "progress",
        "is_milestone": 0,
        "name": "Demo Task",
    }
    geom = bar_geometry(task, date(2026, 3, 1), "day", 0)
    assert geom is not None
    assert geom["width"] > 0
    succ = dict(geom)
    succ["task_id"] = 2
    succ["x"] = geom["x"] + 80
    succ["y"] = geom["y"] + 28
    points = dependency_polyline(geom, succ, "FS")
    assert len(points) == 4
    ss = dependency_polyline(geom, succ, "SS")
    ff = dependency_polyline(geom, succ, "FF")
    sf = dependency_polyline(geom, succ, "SF")
    assert ss[0][0] == geom["x"]
    assert ff[-1][0] == succ["x"] + succ["width"]
    assert sf[0][0] == geom["x"]


def test_apply_drag_reschedule_modes():
    start = date(2026, 3, 2)
    end = date(2026, 3, 5)
    assert apply_drag(start, end, "move", 2) == (date(2026, 3, 4), date(2026, 3, 7))
    assert apply_drag(start, end, "start", 1) == (date(2026, 3, 3), end)
    assert apply_drag(start, end, "end", -1) == (start, date(2026, 3, 4))
    assert apply_drag(start, end, "start", 10)[0] == end


def test_gantt_reschedule_persists_and_layout_includes_dependencies(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Demo Project"})
    first = services.tasks.create(
        workspace_id,
        project["id"],
        {"name": "Design", "start_date": "2026-04-01", "end_date": "2026-04-03"},
    )
    second = services.tasks.create(
        workspace_id,
        project["id"],
        {"name": "Build", "start_date": "2026-04-04", "end_date": "2026-04-08"},
    )
    services.dependencies.add(workspace_id, second["id"], first["id"], "FS")
    layout = services.gantt.layout(
        workspace_id,
        project["id"],
        zoom="day",
        cursor=date(2026, 4, 3),
        today=date(2026, 4, 3),
    )
    assert len(layout["bars"]) == 2
    assert layout["arrows"]
    assert layout["today_x"] is not None
    updated = services.gantt.reschedule(workspace_id, first["id"], "2026-04-02", "2026-04-05")
    assert updated["start_date"] == "2026-04-02"
    assert updated["end_date"] == "2026-04-05"
    week_start, week_end = visible_range("week", date(2026, 4, 8))
    assert (week_end - week_start).days == 27
    assert shift_cursor("month", date(2026, 1, 31), 1) == date(2026, 2, 28)
    jan_start, jan_end = visible_range("week", date(2027, 1, 1))
    assert jan_end < date(2027, 1, 20)
    _expanded_start, expanded_end = include_nearby_tasks(
        jan_start,
        jan_end,
        [{"start_date": "2027-01-20", "end_date": "2027-01-20"}],
    )
    assert expanded_end >= date(2027, 1, 20)
    assert fitted_day_px("week", 28, 700) >= 32
    assert fitted_day_px("week", 20, 900) * 20 >= 900


def test_gantt_is_workspace_isolated(admin_env):
    auth = admin_env["auth"]
    west = admin_env["workspace"]
    east = auth.create_workspace(auth.session, "East Workspace")
    services = admin_env["services"]
    project = services.projects.create(west["id"], {"name": "West Project"})
    try:
        services.gantt.load(east["id"], project["id"])
        raised = False
    except Exception:
        raised = True
    assert raised
