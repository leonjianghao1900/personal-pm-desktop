import os

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from pmdesktop.services.auth import AuthService
from pmdesktop.ui.app import bootstrap, ensure_application, start_for_test
from pmdesktop.ui.login_dialog import LoginDialog
from pmdesktop.ui.main_window import MainWindow
from pmdesktop.ui.setup_wizard import SetupWizard
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD


def test_offscreen_smoke_initializes_temp_db_and_exits(data_dir):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app, context, window = start_for_test(str(data_dir))
    try:
        assert context.paths.db_path.is_file()
        assert context.auth.needs_initial_setup()
        wizard = SetupWizard(context.auth)
        wizard.show()
        login = LoginDialog(context.auth)
        login.show()
        context.auth.complete_initial_setup(ADMIN_EMAIL, ADMIN_PASSWORD, "Demo Admin")
        workspace = context.auth.create_workspace(context.auth.session, "Demo Workspace")
        context.auth.update_user(
            context.auth.session,
            context.auth.session.user_id,
            {"workspace_id": workspace["id"]},
        )
        main = MainWindow(
            db=context.db,
            paths=context.paths,
            auth=context.auth,
            backup=context.backup,
            users=context.users,
            workspaces=context.workspaces,
            attachments=context.attachments,
        )
        main.show()
        QTimer.singleShot(0, app.quit)
        app.exec()
        main.close()
        wizard.close()
        login.close()
        if window is not None:
            window.close()
    finally:
        context.close()


def test_qapplication_uses_offscreen_platform(data_dir):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = ensure_application()
    assert isinstance(app, QApplication)
    context = bootstrap(str(data_dir))
    try:
        assert context.db.fetch_one("SELECT COUNT(*) AS n FROM users")["n"] == 0
        assert isinstance(context.auth, AuthService)
    finally:
        context.close()
