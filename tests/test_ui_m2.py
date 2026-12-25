import os

from PySide6.QtWidgets import QApplication

from pmdesktop.ui.app import ensure_application
from pmdesktop.ui.dashboard_page import DashboardPage
from pmdesktop.ui.dialogs.inbox_dialog import InboxDialog
from pmdesktop.ui.dialogs.project_dialog import ProjectDialog
from pmdesktop.ui.dialogs.promote_dialog import PromoteDialog
from pmdesktop.ui.dialogs.task_dialog import TaskDialog
from pmdesktop.ui.inbox_page import InboxPage
from pmdesktop.ui.main_window import MainWindow
from pmdesktop.ui.projects_page import ProjectsPage
from pmdesktop.ui.tasks_page import TasksPage
from pmdesktop.ui.theme import apply_theme
from pmdesktop.ui.widgets.attachments_panel import AttachmentsPanel
from pmdesktop.ui.widgets.expense_chart import ExpenseBarChart


def _window(admin_env):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = ensure_application()
    apply_theme(app, "light")
    window = MainWindow(
        db=admin_env["db"],
        paths=admin_env["paths"],
        auth=admin_env["auth"],
        backup=admin_env["backup"],
        users=admin_env["users"],
        workspaces=admin_env["workspaces"],
        attachments=admin_env["attachments"],
    )
    window.show()
    return app, window


def test_m2_pages_and_dialogs_render_offscreen(admin_env, tmp_path):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Demo Project", "color": "#ff9500"})
    task = services.tasks.create(
        workspace_id,
        project["id"],
        {"name": "Demo Task", "status": "progress", "end_date": "2026-06-15", "is_milestone": 1},
    )
    child = services.tasks.add_subtask(workspace_id, task["id"], {"name": "Demo Subtask"})
    services.inbox.create(workspace_id, {"title": "Demo idea", "kind": "idea"})
    blob = tmp_path / "ui-note.txt"
    blob.write_text("ui-bytes", encoding="utf-8")
    admin_env["attachments"].save_path(workspace_id, "task", task["id"], blob)

    app, window = _window(admin_env)
    try:
        assert "tasks" in window.pages
        window.show_page("dashboard")
        dashboard = window.pages["dashboard"]
        assert isinstance(dashboard, DashboardPage)
        assert dashboard.card_projects.value.text() == "1"
        dashboard.calendar.go_today()
        dashboard.chart.set_data([{"month": "2026-06", "total": 12.5}])
        dashboard.chart.repaint()

        window.show_page("projects")
        projects = window.pages["projects"]
        assert isinstance(projects, ProjectsPage)
        assert projects.table.rowCount() == 1

        window.open_project_tasks(project["id"])
        tasks = window.pages["tasks"]
        assert isinstance(tasks, TasksPage)
        assert tasks.model.rowCount() == 1
        parent_item = tasks.model.item(0, 0)
        assert parent_item.rowCount() == 1
        parent_item.setText("Renamed Demo Task")
        renamed = services.tasks.get(workspace_id, task["id"])
        assert renamed["name"] == "Renamed Demo Task"

        window.show_page("inbox")
        inbox = window.pages["inbox"]
        assert isinstance(inbox, InboxPage)
        assert inbox.tables["active"].rowCount() == 1

        project_dialog = ProjectDialog(project, parent=window)
        project_dialog.show()
        assert project_dialog.payload()["name"] == "Demo Project"

        task_dialog = TaskDialog(
            services=services,
            workspace_id=workspace_id,
            project_id=project["id"],
            task=services.tasks.get(workspace_id, task["id"]),
            parent=window,
        )
        task_dialog.show()
        assert task_dialog.attachments_panel.list.count() == 1
        task_dialog.progress_spin.setValue(40)

        inbox_dialog = InboxDialog(
            attachments=admin_env["attachments"],
            workspace_id=workspace_id,
            projects=services.projects.list(workspace_id),
            item=services.inbox.list(workspace_id)[0],
            parent=window,
        )
        inbox_dialog.show()
        promote = PromoteDialog(services.inbox.list(workspace_id)[0], services.projects.list(workspace_id), parent=window)
        promote.show()
        assert promote.project_id() == project["id"]

        panel = AttachmentsPanel(admin_env["attachments"], parent=window)
        panel.bind(workspace_id, "task", child["id"])
        panel.add_file(blob)
        assert panel.list.count() == 1

        chart = ExpenseBarChart()
        chart.set_data([])
        chart.resize(320, 180)
        chart.show()
        chart.repaint()

        apply_theme(app, "dark")
        window.toggle_theme()
        window.refresh_all_views()
        QApplication.processEvents()

        project_dialog.close()
        task_dialog.close()
        inbox_dialog.close()
        promote.close()
        panel.close()
        chart.close()
        window.close()
    finally:
        window.close()


def test_main_window_refreshes_after_workspace_switch(admin_env):
    auth = admin_env["auth"]
    east = auth.create_workspace(auth.session, "East Workspace")
    services = admin_env["services"]
    services.projects.create(admin_env["workspace"]["id"], {"name": "West Project"})
    services.projects.create(east["id"], {"name": "East Project"})

    app, window = _window(admin_env)
    try:
        projects = window.pages["projects"]
        assert isinstance(projects, ProjectsPage)
        assert projects.table.item(0, 1).text() == "West Project"
        index = window.workspace_combo.findData(east["id"])
        assert index >= 0
        window.workspace_combo.setCurrentIndex(index)
        QApplication.processEvents()
        assert window.auth.session.workspace_id == east["id"]
        projects.reload(east["id"])
        assert projects.table.rowCount() == 1
        assert projects.table.item(0, 1).text() == "East Project"
        window.close()
    finally:
        window.close()
    del app
