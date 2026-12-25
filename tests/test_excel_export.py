from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook

from pmdesktop.services.excel_export import SHEET_NAMES, build_project_workbook, render_gantt_png


def test_excel_export_has_four_sheets_and_embedded_png(admin_env, tmp_path):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(
        workspace_id,
        {
            "name": "Demo Project",
            "start_date": "2026-05-01",
            "end_date": "2026-05-31",
            "description": "Synthetic export",
        },
    )
    parent = services.tasks.create(
        workspace_id,
        project["id"],
        {
            "name": "Parent Task",
            "start_date": "2026-05-02",
            "end_date": "2026-05-06",
            "progress": 40,
        },
    )
    services.tasks.add_subtask(
        workspace_id,
        parent["id"],
        {"name": "Child Task", "start_date": "2026-05-03", "end_date": "2026-05-04", "is_milestone": 1},
    )
    services.costs.create(
        workspace_id,
        {
            "project_id": project["id"],
            "name": "Demo material",
            "category": "材料",
            "amount": 18,
            "spent_at": "2026-05-03",
        },
    )
    path = tmp_path / "demo-project.xlsx"
    services.excel.export_project(workspace_id, project["id"], path)
    workbook = load_workbook(path)
    assert workbook.sheetnames == list(SHEET_NAMES)
    overview = workbook["项目概览"]
    assert overview["B1"].value == "Demo Project"
    tasks = workbook["任务清单"]
    names = [tasks.cell(row, 2).value for row in range(2, tasks.max_row + 1)]
    assert any("Parent Task" in str(name) for name in names)
    costs = workbook["费用记录"]
    assert costs.cell(2, 2).value == "Demo material"
    assert costs.cell(3, 3).value == "合计"
    gantt = workbook["甘特图"]
    assert gantt._images
    with ZipFile(path) as archive:
        media = [name for name in archive.namelist() if name.startswith("xl/media/")]
        assert media
        png = archive.read(media[0])
    assert png.startswith(b"\x89PNG")


def test_excel_export_handles_project_without_dated_tasks(admin_env, tmp_path):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Empty Dates"})
    services.tasks.create(workspace_id, project["id"], {"name": "Undated Task"})
    png = render_gantt_png(project, services.tasks.list(workspace_id, project["id"]))
    assert png.startswith(b"\x89PNG")
    payload = build_project_workbook(
        project,
        services.tasks.list(workspace_id, project["id"]),
        [],
    )
    workbook = load_workbook(BytesIO(payload))
    assert workbook.sheetnames == list(SHEET_NAMES)
    path = tmp_path / "empty.xlsx"
    services.excel.export_project(workspace_id, project["id"], path)
    assert path.is_file()
