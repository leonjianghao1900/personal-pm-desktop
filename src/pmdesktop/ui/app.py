from __future__ import annotations

import os
import sys
from dataclasses import dataclass

from PySide6.QtWidgets import QApplication, QDialog

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.backup.service import BackupService
from pmdesktop.branding import apply_application_branding
from pmdesktop.platform.paths import AppPaths, resolve_paths
from pmdesktop.repository.connection import Database
from pmdesktop.repository.migrate import apply_migrations
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import AuthService
from pmdesktop.ui.login_dialog import LoginDialog
from pmdesktop.ui.main_window import MainWindow
from pmdesktop.ui.setup_wizard import SetupWizard
from pmdesktop.ui.theme import apply_theme


@dataclass
class AppContext:
    paths: AppPaths
    db: Database
    users: UserRepository
    workspaces: WorkspaceRepository
    auth: AuthService
    attachments: AttachmentManager
    backup: BackupService

    def close(self) -> None:
        self.db.close()


def bootstrap(data_dir: str | None = None) -> AppContext:
    paths = resolve_paths(data_dir)
    db = Database(paths.db_path)
    apply_migrations(db)
    users = UserRepository(db)
    workspaces = WorkspaceRepository(db)
    attachments = AttachmentManager(db, paths.blobs_dir)
    auth = AuthService(users, workspaces, attachments)
    backup = BackupService(db, paths, attachments)
    return AppContext(
        paths=paths,
        db=db,
        users=users,
        workspaces=workspaces,
        auth=auth,
        attachments=attachments,
        backup=backup,
    )


def ensure_application(argv: list[str] | None = None) -> QApplication:
    existing = QApplication.instance()
    if existing is not None:
        apply_application_branding(existing)
        return existing
    app = QApplication(sys.argv if argv is None else argv)
    apply_application_branding(app)
    return app


def run_session(context: AppContext, app: QApplication) -> int:
    theme = context.paths.load_config().get("theme") or "light"
    apply_theme(app, theme)
    if context.auth.needs_initial_setup():
        wizard = SetupWizard(context.auth)
        if wizard.exec() != QDialog.DialogCode.Accepted:
            return 0
    if context.auth.session is None:
        login = LoginDialog(context.auth)
        if login.exec() != QDialog.DialogCode.Accepted:
            return 0
    window = MainWindow(
        db=context.db,
        paths=context.paths,
        auth=context.auth,
        backup=context.backup,
        users=context.users,
        workspaces=context.workspaces,
        attachments=context.attachments,
    )
    window.show()
    return app.exec()


def main(argv: list[str] | None = None) -> int:
    from pmdesktop.cli import parse_args, run_smoke_test

    raw = list(sys.argv[1:] if argv is None else argv)
    args = parse_args(raw)
    if args.smoke_test:
        return run_smoke_test(args.data_dir)
    if args.ui_probe:
        from pmdesktop.ui.native_probe import run_ui_probe

        return run_ui_probe(args.data_dir, args.capture_dir)

    os.environ.setdefault("QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", ""))
    if os.environ.get("QT_QPA_PLATFORM") == "":
        os.environ.pop("QT_QPA_PLATFORM", None)
    app = ensure_application([sys.argv[0]] if argv is None else [sys.argv[0], *raw])
    context = bootstrap(args.data_dir)
    try:
        while True:
            code = run_session(context, app)
            if context.auth.session is None and code == 0:
                # Window closed after logout: show login again unless the user cancelled.
                if context.users.count() == 0:
                    return 0
                login = LoginDialog(context.auth)
                if login.exec() != QDialog.DialogCode.Accepted:
                    return 0
                continue
            return code
    finally:
        context.close()


def start_for_test(data_dir: str) -> tuple[QApplication, AppContext, MainWindow | None]:
    """Initialize a temp database and construct UI objects without entering the event loop."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = ensure_application()
    context = bootstrap(data_dir)
    apply_theme(app, "light")
    window = None
    if not context.auth.needs_initial_setup() and context.auth.session is not None:
        window = MainWindow(
            db=context.db,
            paths=context.paths,
            auth=context.auth,
            backup=context.backup,
            users=context.users,
            workspaces=context.workspaces,
            attachments=context.attachments,
        )
        window.show()
    return app, context, window
