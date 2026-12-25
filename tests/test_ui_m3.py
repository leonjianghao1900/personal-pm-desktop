import os

from PySide6.QtWidgets import QApplication

from pmdesktop.services.idle_lock import IdleLockController
from pmdesktop.ui.app import ensure_application
from pmdesktop.ui.costs_page import CostsPage
from pmdesktop.ui.dialogs.cost_dialog import CostDialog
from pmdesktop.ui.dialogs.lock_dialog import LockDialog
from pmdesktop.ui.dialogs.password_dialog import ChangePasswordDialog
from pmdesktop.ui.dialogs.user_dialogs import CreateUserDialog
from pmdesktop.ui.gantt_page import GanttPage
from pmdesktop.ui.main_window import MainWindow
from pmdesktop.ui.pages import SettingsPage, UsersPage, WorkspacesPage
from pmdesktop.ui.theme import apply_theme
from pmdesktop.ui.widgets.pie_chart import CategoryPieChart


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


def test_m3_pages_render_offscreen(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    services = admin_env["services"]
    project = services.projects.create(workspace_id, {"name": "Demo Project"})
    task = services.tasks.create(
        workspace_id,
        project["id"],
        {"name": "Demo Task", "start_date": "2026-06-01", "end_date": "2026-06-04", "progress": 25},
    )
    successor = services.tasks.create(
        workspace_id,
        project["id"],
        {"name": "Next Task", "start_date": "2026-06-05", "end_date": "2026-06-08"},
    )
    services.dependencies.add(workspace_id, successor["id"], task["id"], "FS")
    services.costs.create(
        workspace_id,
        {
            "project_id": project["id"],
            "name": "Demo material",
            "category": "材料",
            "amount": 16,
            "spent_at": "2026-06-02",
        },
    )

    app, window = _window(admin_env)
    try:
        window.open_gantt_for_project(project["id"])
        gantt = window.pages["gantt"]
        assert isinstance(gantt, GanttPage)
        assert gantt.project_combo.currentData() == project["id"]
        assert gantt.model.rowCount() >= 1
        gantt.set_zoom("week")
        gantt.set_zoom("month")
        gantt.set_zoom("day")
        gantt.persist_bar({
            "task_id": task["id"],
            "start": "2026-06-02",
            "end": "2026-06-05",
        })
        moved = services.tasks.get(workspace_id, task["id"])
        assert moved["start_date"] == "2026-06-02"

        window.show_page("costs")
        costs = window.pages["costs"]
        assert isinstance(costs, CostsPage)
        assert costs.model.rowCount() == 1
        costs.pie.repaint()
        costs.trend.repaint()

        window.show_page("users")
        users = window.pages["users"]
        assert isinstance(users, UsersPage)
        assert users.table.rowCount() >= 1
        assert users.table.columnCount() == 6

        window.show_page("workspaces")
        workspaces = window.pages["workspaces"]
        assert isinstance(workspaces, WorkspacesPage)
        assert workspaces.table.rowCount() >= 1

        window.show_page("settings")
        settings = window.pages["settings"]
        assert isinstance(settings, SettingsPage)
        assert settings.category_table.rowCount() >= 4
        settings.idle_combo.setCurrentIndex(settings.idle_combo.findData(15))
        assert admin_env["paths"].load_config().get("idle_lock_minutes") == 15

        dialog = CostDialog(services=services, workspace_id=workspace_id, parent=window)
        dialog.show()
        password = ChangePasswordDialog(admin_env["auth"], parent=window)
        password.show()
        create_user = CreateUserDialog(admin_env["auth"], admin_env["workspaces"], parent=window)
        create_user.show()
        pie = CategoryPieChart()
        pie.set_data([{"name": "材料", "total": 16, "color": "#ff9500"}])
        pie.resize(320, 180)
        pie.show()
        pie.repaint()
        QApplication.processEvents()
        dialog.close()
        password.close()
        create_user.close()
        pie.close()
        window.close()
    finally:
        window.close()
    del app


def test_admin_without_workspace_lands_on_workspaces(app_env):
    auth = app_env["auth"]
    auth.complete_initial_setup("admin@example.com", "correct-horse-battery", "Demo Admin")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = ensure_application()
    apply_theme(app, "light")
    window = MainWindow(
        db=app_env["db"],
        paths=app_env["paths"],
        auth=auth,
        backup=app_env["backup"],
        users=app_env["users"],
        workspaces=app_env["workspaces"],
        attachments=app_env["attachments"],
    )
    try:
        window.show()
        assert window.stack.currentWidget() is window.pages["workspaces"]
        window.close()
    finally:
        window.close()
    del app


def test_lock_dialog_and_idle_controller_offscreen(admin_env):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = ensure_application()
    dialog = LockDialog(admin_env["auth"])
    dialog.show()
    dialog.password.setText("wrong-password")
    controller = IdleLockController(5)
    controller.lock_now()
    assert controller.locked
    dialog.close()
    QApplication.processEvents()
    del app
