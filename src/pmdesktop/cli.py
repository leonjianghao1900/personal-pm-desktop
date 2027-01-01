"""Command-line entry helpers, including the packaged smoke test."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="pmdesktop",
        description="应龙桌面 — offline native project manager",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Initialize a temp database, open the startup UI offscreen, and exit",
    )
    parser.add_argument(
        "--data-dir",
        metavar="PATH",
        help="Override the application data directory",
    )
    parser.add_argument(
        "--ui-probe",
        action="store_true",
        help="Show the real startup windows on the native platform and capture them",
    )
    parser.add_argument(
        "--capture-dir",
        metavar="PATH",
        help="Directory for --ui-probe window captures",
    )
    return parser.parse_args(argv)


def run_smoke_test(data_dir: str | None) -> int:
    """Headless packaged/source verification used by CI and local builds."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    created_temp = False
    if data_dir:
        target = Path(data_dir)
    else:
        target = Path(tempfile.mkdtemp(prefix="pmdesktop-smoke-"))
        created_temp = True
    target.mkdir(parents=True, exist_ok=True)

    from PySide6.QtWidgets import QApplication

    from pmdesktop.branding import load_app_icon
    from pmdesktop.platform.resources import icon_file, migrations_dir, theme_file
    from pmdesktop.repository.migrate import SCHEMA_VERSION, current_schema_version
    from pmdesktop.ui.app import bootstrap, ensure_application
    from pmdesktop.ui.login_dialog import LoginDialog
    from pmdesktop.ui.main_window import MainWindow
    from pmdesktop.ui.setup_wizard import SetupWizard
    from pmdesktop.ui.theme import apply_theme

    # Fail fast if frozen bundles omitted required files.
    migrations_dir()
    theme_file("light.qss")
    theme_file("dark.qss")
    icon_file("yinglong.png")
    from pmdesktop.ui.icons import lucide_svg

    lucide_svg("layout-dashboard")
    lucide_svg("archive")

    app = ensure_application(["pmdesktop-smoke-test"])
    if load_app_icon().isNull():
        raise RuntimeError("应龙图标无法加载")
    context = bootstrap(str(target))
    try:
        apply_theme(app, "light")
        if current_schema_version(context.db) != SCHEMA_VERSION:
            return 1
        if not context.paths.db_path.is_file():
            return 1

        wizard = SetupWizard(context.auth)
        wizard.show()
        app.processEvents()
        wizard.close()

        login = LoginDialog(context.auth)
        login.show()
        app.processEvents()
        login.close()

        # Exercise the post-login window against the temp database only.
        context.auth.complete_initial_setup(
            "smoke@example.com",
            "smoke-test-password",
            "Smoke Admin",
        )
        workspace = context.auth.create_workspace(context.auth.session, "Smoke Workspace")
        context.auth.update_user(
            context.auth.session,
            context.auth.session.user_id,
            {"workspace_id": workspace["id"]},
        )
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
        app.processEvents()
        window.close()
        if isinstance(app, QApplication):
            app.processEvents()
        return 0
    except Exception as exc:  # noqa: BLE001 — smoke test must surface any startup failure
        sys.stderr.write(f"smoke-test failed: {exc}\n")
        return 1
    finally:
        context.close()
        if created_temp:
            # Leave the directory; the OS temp cleaner can remove it.
            pass
