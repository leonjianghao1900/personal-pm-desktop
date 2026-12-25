"""End-to-end acceptance coverage for the offline desktop lifecycle.

All emails, names, and files are fictional. No real personal data is used.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook
from PySide6.QtWidgets import QDialog

from pmdesktop.attachments.manager import MAX_FILE_BYTES, AttachmentError
from pmdesktop.backup.codec import export_payload
from pmdesktop.repository.connection import Database
from pmdesktop.repository.migrate import SCHEMA_VERSION, apply_migrations, current_schema_version
from pmdesktop.services.auth import AuthError
from pmdesktop.services.errors import DomainError
from pmdesktop.services.excel_export import SHEET_NAMES
from pmdesktop.services.idle_lock import IdleLockController
from pmdesktop.services.workspace import WorkspaceServices
from pmdesktop.ui.app import bootstrap, ensure_application
from pmdesktop.ui.login_dialog import LoginDialog
from pmdesktop.ui.main_window import MainWindow
from pmdesktop.ui.setup_wizard import SetupWizard
from pmdesktop.ui.theme import apply_theme
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, FIXTURES, USER_PASSWORD

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"


def _submit_setup(wizard: SetupWizard) -> None:
    wizard.email.setText(ADMIN_EMAIL)
    wizard.display_name.setText("Demo Admin")
    wizard.password.setText(ADMIN_PASSWORD)
    wizard.confirm.setText(ADMIN_PASSWORD)
    wizard._submit()


def _submit_login(dialog: LoginDialog, email: str, password: str) -> None:
    dialog.email.setText(email)
    dialog.password.setText(password)
    dialog._submit()


def test_e2e_offline_desktop_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("PM_DATA_DIR", str(tmp_path / "primary"))
    os.environ["QT_QPA_PLATFORM"] = "offscreen"

    data_dir = tmp_path / "primary"
    app = ensure_application()
    apply_theme(app, "light")
    context = bootstrap(str(data_dir))
    try:
        # 1. Empty DB → initial admin setup wizard & login
        assert context.auth.needs_initial_setup()
        assert current_schema_version(context.db) == SCHEMA_VERSION
        wizard = SetupWizard(context.auth)
        wizard.show()
        _submit_setup(wizard)
        assert wizard.result() == QDialog.DialogCode.Accepted
        assert context.auth.session is not None
        assert context.auth.session.email == ADMIN_EMAIL
        context.auth.logout()
        login = LoginDialog(context.auth)
        login.show()
        _submit_login(login, ADMIN_EMAIL, ADMIN_PASSWORD)
        assert login.result() == QDialog.DialogCode.Accepted
        assert context.auth.session is not None

        # 2. Workspace creation seeds built-in cost categories
        workspace = context.auth.create_workspace(context.auth.session, "Demo Workspace")
        context.auth.update_user(
            context.auth.session,
            context.auth.session.user_id,
            {"workspace_id": workspace["id"]},
        )
        session = context.auth.refresh_session()
        assert session is not None
        workspace_id = workspace["id"]
        categories = context.db.fetch_all(
            "SELECT name, is_builtin FROM cost_categories WHERE workspace_id = ? ORDER BY sort_order",
            (workspace_id,),
        )
        assert [row["name"] for row in categories] == ["材料", "人工", "差旅", "其他"]
        assert all(row["is_builtin"] == 1 for row in categories)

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
        services = WorkspaceServices(context.db, context.attachments)

        # 3. Project CRUD → hierarchical tasks/subtasks + FS/SS/FF/SF dependencies
        project = services.projects.create(
            workspace_id,
            {
                "name": "Demo Project",
                "start_date": "2026-05-01",
                "end_date": "2026-05-31",
                "description": "Synthetic acceptance project",
            },
        )
        renamed = services.projects.update(workspace_id, project["id"], {"name": "Demo Project Alpha"})
        assert renamed["name"] == "Demo Project Alpha"
        parent = services.tasks.create(
            workspace_id,
            project["id"],
            {"name": "Design", "start_date": "2026-05-02", "end_date": "2026-05-06", "progress": 20},
        )
        child = services.tasks.add_subtask(
            workspace_id,
            parent["id"],
            {"name": "Wireframes", "start_date": "2026-05-03", "end_date": "2026-05-04"},
        )
        build = services.tasks.create(
            workspace_id,
            project["id"],
            {"name": "Build", "start_date": "2026-05-07", "end_date": "2026-05-12"},
        )
        review = services.tasks.create(
            workspace_id,
            project["id"],
            {"name": "Review", "start_date": "2026-05-13", "end_date": "2026-05-15"},
        )
        ship = services.tasks.create(
            workspace_id,
            project["id"],
            {"name": "Ship", "start_date": "2026-05-16", "end_date": "2026-05-18"},
        )
        services.dependencies.add(workspace_id, build["id"], parent["id"], "FS")
        services.dependencies.add(workspace_id, review["id"], build["id"], "SS")
        services.dependencies.add(workspace_id, ship["id"], review["id"], "FF")
        services.dependencies.add(workspace_id, ship["id"], parent["id"], "SF")
        deps = services.dependencies.list_for_project(workspace_id, project["id"])
        assert {row["dep_type"] for row in deps} == {"FS", "SS", "FF", "SF"}
        listed_tasks = services.tasks.list(workspace_id, project["id"])
        assert {row["name"] for row in listed_tasks} >= {"Design", "Wireframes", "Build", "Review", "Ship"}
        assert child["parent_id"] == parent["id"]

        # 4. Gantt date rescheduling
        moved = services.gantt.reschedule(workspace_id, parent["id"], "2026-05-03", "2026-05-08")
        assert moved["start_date"] == "2026-05-03"
        assert moved["end_date"] == "2026-05-08"
        window.open_gantt_for_project(project["id"])
        gantt = window.pages["gantt"]
        gantt.persist_bar({"task_id": build["id"], "start": "2026-05-08", "end": "2026-05-14"})
        persisted = services.tasks.get(workspace_id, build["id"])
        assert persisted["start_date"] == "2026-05-08"
        assert persisted["end_date"] == "2026-05-14"

        # 5. Costs & cost categories (rename cascade + in-use delete protection)
        custom = services.categories.create(workspace_id, {"name": "设计费", "color": "#af52de"})
        cost = services.costs.create(
            workspace_id,
            {
                "project_id": project["id"],
                "task_id": parent["id"],
                "name": "Demo material",
                "category": "设计费",
                "amount": 42.5,
                "spent_at": "2026-05-04",
                "description": "Synthetic receipt",
            },
        )
        renamed_category = services.categories.rename(workspace_id, custom["id"], "品牌设计")
        assert renamed_category["name"] == "品牌设计"
        assert services.costs.get(workspace_id, cost["id"])["category"] == "品牌设计"
        with pytest.raises(DomainError, match="无法删除"):
            services.categories.delete(workspace_id, custom["id"])

        # 6. Four-sheet Excel export with embedded Gantt PNG
        xlsx_path = tmp_path / "demo-project.xlsx"
        services.excel.export_project(workspace_id, project["id"], xlsx_path)
        workbook = load_workbook(xlsx_path)
        assert workbook.sheetnames == list(SHEET_NAMES)
        assert workbook["项目概览"]["B1"].value == "Demo Project Alpha"
        assert workbook["费用记录"].cell(2, 2).value == "Demo material"
        assert workbook["甘特图"]._images
        with ZipFile(xlsx_path) as archive:
            media = [name for name in archive.namelist() if name.startswith("xl/media/")]
            assert media
            assert archive.read(media[0]).startswith(b"\x89PNG")

        # 7. Inbox item creation & promote-to-task
        inbox_item = services.inbox.create(
            workspace_id,
            {
                "kind": "idea",
                "title": "Try a sample layout",
                "notes": "Synthetic inbox note",
                "project_id": project["id"],
            },
        )
        promoted = services.inbox.promote(workspace_id, inbox_item["id"], {"project_id": project["id"]})
        assert promoted["status"] == "archived"
        promoted_task = services.tasks.get(workspace_id, promoted["promoted_task_id"])
        assert promoted_task is not None
        assert promoted_task["name"] == "Try a sample layout"

        # 8. Local attachments: add, size/count limits, cascade cleanup on delete
        note = tmp_path / "demo-note.txt"
        note.write_text("fictional attachment", encoding="utf-8")
        saved = context.attachments.save_path(workspace_id, "task", parent["id"], note)
        blob_path = context.attachments.blob_path(workspace_id, saved["stored_path"])
        assert blob_path.is_file()
        with pytest.raises(AttachmentError, match="20MB"):
            context.attachments.save(
                workspace_id,
                "task",
                parent["id"],
                "too-big.bin",
                b"x" * (MAX_FILE_BYTES + 1),
            )
        for index in range(9):
            context.attachments.save(workspace_id, "task", parent["id"], f"n{index}.txt", b"x")
        with pytest.raises(AttachmentError, match="上限"):
            context.attachments.save(workspace_id, "task", parent["id"], "overflow.txt", b"x")
        services.tasks.delete(workspace_id, parent["id"])
        assert services.tasks.get(workspace_id, parent["id"]) is None
        assert services.tasks.get(workspace_id, child["id"]) is None
        assert not blob_path.exists()

        # Recreate a parent task so later export/import still has project content.
        keeper = services.tasks.create(
            workspace_id,
            project["id"],
            {"name": "Keeper Task", "start_date": "2026-05-20", "end_date": "2026-05-22"},
        )
        keeper_note = context.attachments.save(
            workspace_id, "task", keeper["id"], "keeper.txt", b"keeper-bytes"
        )

        # 9. Single-workspace v3 ZIP/JSON export & import with ID remapping + v1/v2/v3 fixtures
        export_zip = tmp_path / "workspace-v3.zip"
        export_json = tmp_path / "workspace-v3.json"
        context.backup.export_zip(workspace_id, export_zip)
        context.backup.export_json(workspace_id, export_json)
        exported = json.loads(export_json.read_text(encoding="utf-8"))
        assert exported["version"] == 3
        assert "users" not in exported
        assert "workspace_id" not in exported["projects"][0]

        east = context.auth.create_workspace(session, "East Workspace")
        east_project = services.projects.create(east["id"], {"name": "Keep East"})
        imported = context.backup.import_into_workspace(east["id"], export_zip)
        assert imported.counts["projects"] >= 1
        east_names = {row["name"] for row in services.projects.list(east["id"])}
        assert "Demo Project Alpha" in east_names
        remapped = services.projects.list(east["id"])
        imported_project = next(row for row in remapped if row["name"] == "Demo Project Alpha")
        assert imported_project["id"] != project["id"] or east_project["id"] != imported_project["id"]
        kept = services.projects.get(workspace_id, project["id"])
        assert kept["name"] == "Demo Project Alpha"
        imported_attachments = context.db.fetch_all(
            "SELECT stored_path FROM attachments WHERE workspace_id = ?",
            (east["id"],),
        )
        assert imported_attachments
        remapped_blob = context.attachments.blob_path(east["id"], imported_attachments[0]["stored_path"])
        assert remapped_blob.is_file()

        for fixture_name in ("v1.json", "v2.json", "v3.json"):
            target = context.auth.create_workspace(session, f"Import {fixture_name}")
            result = context.backup.import_into_workspace(target["id"], FIXTURES / fixture_name)
            assert result.counts["projects"] >= 1
            names = {row["name"] for row in services.projects.list(target["id"])}
            assert "Demo Project" in names
        zip_target = context.auth.create_workspace(session, "Import v3 zip")
        zip_result = context.backup.import_into_workspace(
            zip_target["id"], FIXTURES / "v3-with-attachment.zip"
        )
        assert zip_result.counts["attachments"] == 1

        # 10. Full-instance backup & restore (passwordless user manifest)
        context.auth.create_user_record(
            actor=session,
            email="member@example.com",
            password=USER_PASSWORD,
            display_name="Demo Member",
            role="user",
            workspace_id=workspace_id,
        )
        full_zip = tmp_path / "full-instance.zip"
        context.backup.export_full_instance(full_zip, actor=session)
        with zipfile.ZipFile(full_zip) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            dumped = json.dumps(manifest)
            assert manifest["kind"] == "full-instance"
            assert "password_hash" not in dumped
            emails = {row["email"] for row in manifest["users"]}
            assert "admin@example.com" in emails
            assert "member@example.com" in emails

        other_dir = tmp_path / "restored"
        other = bootstrap(str(other_dir))
        try:
            restored = other.backup.import_full_instance(
                full_zip,
                admin_password="restored-admin-password",
            )
            assert restored["users"] >= 2
            users = other.db.fetch_all("SELECT email, password_hash, must_rotate_password FROM users")
            assert {row["email"] for row in users} >= {"admin@example.com", "member@example.com"}
            member = next(row for row in users if row["email"] == "member@example.com")
            admin = next(row for row in users if row["email"] == "admin@example.com")
            assert member["must_rotate_password"] == 1
            assert admin["must_rotate_password"] == 0
            restored_projects = other.db.fetch_all("SELECT name FROM projects")
            assert any(row["name"] == "Demo Project Alpha" for row in restored_projects)
        finally:
            other.close()

        # 11. Admin user management, workspace isolation, forced password rotation, idle lock
        west_only = services.projects.create(workspace_id, {"name": "West Only"})
        assert services.projects.get(east["id"], west_only["id"]) is None
        member_session = context.auth.login("member@example.com", USER_PASSWORD)
        assert member_session.must_rotate_password
        rotated = context.auth.change_password(member_session, USER_PASSWORD, "member-password-2")
        assert not rotated.must_rotate_password
        context.auth.logout()
        context.auth.login(ADMIN_EMAIL, ADMIN_PASSWORD)
        session = context.auth.refresh_session()
        assert session is not None
        with pytest.raises(AuthError, match="普通用户必须属于一个工作区"):
            context.auth.create_user_record(
                actor=session,
                email="orphan@example.com",
                password=USER_PASSWORD,
                role="user",
                workspace_id=None,
            )
        controller = IdleLockController(5)
        controller.note_activity()
        assert controller.tick(4 * 60 * 1000) is False
        controller.note_activity()
        assert controller.tick(5 * 60 * 1000) is True
        assert controller.locked
        controller.unlock()
        assert not controller.locked
        window.idle.set_timeout_minutes(5)
        window.note_activity()
        assert window.idle.tick(5 * 60 * 1000) is True
        window.idle.unlock()
        window.close()
        wizard.close()
        login.close()

        payload = export_payload(context.db, workspace_id)
        assert payload["schema_version"] == 1
        tables = {
            row["name"]
            for row in context.db.fetch_all("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert {
            "schema_migrations",
            "workspaces",
            "users",
            "projects",
            "tasks",
            "task_dependencies",
            "cost_categories",
            "costs",
            "inbox_items",
            "attachments",
        } <= tables
        assert keeper_note["id"]
    finally:
        context.close()

    # 12. CLI --smoke-test subprocess check under QT_QPA_PLATFORM=offscreen
    smoke_dir = tmp_path / "cli-smoke"
    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONPATH"] = str(SRC_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "pmdesktop",
            "--smoke-test",
            "--data-dir",
            str(smoke_dir),
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    smoke_db = smoke_dir / "pm.sqlite"
    assert smoke_db.is_file()
    db = Database(smoke_db)
    try:
        apply_migrations(db)
        assert current_schema_version(db) == SCHEMA_VERSION
    finally:
        db.close()
