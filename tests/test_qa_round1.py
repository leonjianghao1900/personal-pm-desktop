"""Regression coverage for QA round-1 defects BUG-01 through BUG-07."""

from __future__ import annotations

import io
import json
import os
import zipfile
from pathlib import Path

import pytest

from pmdesktop import __version__
from pmdesktop.backup.errors import BackupError
from pmdesktop.backup.full_instance import is_illegal_zip_path, read_full_instance
from pmdesktop.services.errors import DomainError
from pmdesktop.ui.app import ensure_application
from pmdesktop.ui.pages import SettingsPage
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, FIXTURES, USER_PASSWORD

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_bug01_release_workflow_passes_github_repository():
    workflow = (REPO_ROOT / ".github" / "workflows" / "build-release.yml").read_text(encoding="utf-8")
    assert "gh release create" in workflow
    assert '--repo "${GITHUB_REPOSITORY}"' in workflow


def _member_session(admin_env):
    admin_env["auth"].create_user_record(
        actor=admin_env["auth"].session,
        email="member@example.com",
        password=USER_PASSWORD,
        display_name="Demo Member",
        role="user",
        workspace_id=admin_env["workspace"]["id"],
    )
    admin_env["auth"].logout()
    return admin_env["auth"].login("member@example.com", USER_PASSWORD)


def test_bug02_non_admin_cannot_use_cross_workspace_or_full_instance_backup(admin_env, tmp_path):
    member = _member_session(admin_env)
    source = FIXTURES / "v2.json"
    with pytest.raises(BackupError, match="管理员"):
        admin_env["backup"].import_into_new_workspace(source, actor=member)
    dest = tmp_path / "full.zip"
    with pytest.raises(BackupError, match="管理员"):
        admin_env["backup"].export_full_instance(dest, actor=member)
    with pytest.raises(BackupError, match="管理员"):
        admin_env["backup"].import_full_instance(dest, actor=member)

    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    ensure_application()
    page = SettingsPage(
        admin_env["backup"],
        auth=admin_env["auth"],
        paths=admin_env["paths"],
        services=admin_env["services"],
    )
    page.set_workspace(member.workspace_id)
    assert page.import_new_button.isHidden()
    assert page.export_full_button.isHidden()
    assert page.import_full_button.isHidden()
    page.close()


def test_bug03_full_instance_restore_keeps_admin_able_to_login(admin_env, tmp_path):
    dest = tmp_path / "full.zip"
    admin_env["backup"].export_full_instance(dest, actor=admin_env["auth"].session)
    result = admin_env["backup"].import_full_instance(
        dest,
        actor=admin_env["auth"].session,
        admin_password="brand-new-admin-password",
    )
    assert result["preserved_admin_email"] == ADMIN_EMAIL
    session = admin_env["auth"].login(ADMIN_EMAIL, "brand-new-admin-password")
    assert session.is_admin
    assert not session.must_rotate_password


def test_bug03_restore_without_new_password_preserves_current_admin_hash(admin_env, tmp_path):
    dest = tmp_path / "full.zip"
    admin_env["backup"].export_full_instance(dest, actor=admin_env["auth"].session)
    admin_env["backup"].import_full_instance(dest, actor=admin_env["auth"].session)
    session = admin_env["auth"].login(ADMIN_EMAIL, ADMIN_PASSWORD)
    assert session.email == ADMIN_EMAIL


def test_bug04_corrupt_full_instance_does_not_wipe_database(admin_env, tmp_path):
    admin_env["projects"].create(admin_env["workspace"]["id"], "Keep Alive")
    before_users = admin_env["users"].count()
    before_projects = admin_env["projects"].list_for_workspace(admin_env["workspace"]["id"])
    corrupt = tmp_path / "corrupt-full.zip"
    with zipfile.ZipFile(corrupt, "w") as archive:
        archive.writestr(
            "manifest.json",
            json.dumps({
                "kind": "full-instance",
                "version": 1,
                "users": [{"email": "admin@example.com", "role": "admin"}],
                "workspaces": [{"id": 1, "name": "Broken"}],
            }),
        )
        archive.writestr("workspaces/1/backup.json", json.dumps({"version": 3, "projects": "nope"}))
    with pytest.raises(BackupError):
        admin_env["backup"].import_full_instance(
            corrupt,
            actor=admin_env["auth"].session,
            admin_password="brand-new-admin-password",
        )
    assert admin_env["users"].count() == before_users
    names = {row["name"] for row in admin_env["projects"].list_for_workspace(admin_env["workspace"]["id"])}
    assert "Keep Alive" in names
    assert {row["name"] for row in before_projects} <= names
    session = admin_env["auth"].login(ADMIN_EMAIL, ADMIN_PASSWORD)
    assert session.email == ADMIN_EMAIL


def test_bug05_version_is_1_0_0():
    assert __version__ == "1.0.0"
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "1.0.0"' in pyproject
    installer = (REPO_ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
    assert '#define MyAppVersion "1.0.0"' in installer
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "v1.0.0" in readme
    assert "v0.1.0" not in readme


def test_bug06_rejects_illegal_zip_paths_and_enforces_uncompressed_limit(monkeypatch):
    assert is_illegal_zip_path("C:\\Windows\\notepad.exe")
    assert is_illegal_zip_path("C:/Windows/notepad.exe")
    assert is_illegal_zip_path("/etc/passwd")
    assert is_illegal_zip_path("\\Windows\\notepad.exe")
    assert is_illegal_zip_path("workspaces/1/../../secret.txt")
    assert not is_illegal_zip_path("workspaces/1/backup.json")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("manifest.json", json.dumps({"kind": "full-instance", "users": [], "workspaces": []}))
        archive.writestr("C:/evil.txt", b"nope")
    with pytest.raises(BackupError, match="非法路径"):
        read_full_instance(buffer.getvalue())

    monkeypatch.setattr("pmdesktop.backup.full_instance.MAX_UNCOMPRESSED", 32)
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w") as archive:
        archive.writestr("manifest.json", json.dumps({"kind": "full-instance", "users": [], "workspaces": []}))
        archive.writestr("workspaces/1/backup.json", b"x" * 64)
    with pytest.raises(BackupError, match="解压后超过限制"):
        read_full_instance(bomb.getvalue())


def test_bug06_duplicate_workspace_names_keep_user_assignments(admin_env, tmp_path):
    first = admin_env["workspace"]
    second = admin_env["auth"].create_workspace(admin_env["auth"].session, first["name"])
    admin_env["auth"].create_user_record(
        actor=admin_env["auth"].session,
        email="west@example.com",
        password=USER_PASSWORD,
        display_name="West User",
        role="user",
        workspace_id=first["id"],
    )
    admin_env["auth"].create_user_record(
        actor=admin_env["auth"].session,
        email="east@example.com",
        password=USER_PASSWORD,
        display_name="East User",
        role="user",
        workspace_id=second["id"],
    )
    admin_env["projects"].create(first["id"], "West Project")
    admin_env["projects"].create(second["id"], "East Project")
    dest = tmp_path / "dup-names.zip"
    admin_env["backup"].export_full_instance(dest, actor=admin_env["auth"].session)

    other_dir = tmp_path / "restored-dup"
    from pmdesktop.attachments.manager import AttachmentManager
    from pmdesktop.backup.service import BackupService
    from pmdesktop.platform.paths import resolve_paths
    from pmdesktop.repository.connection import Database
    from pmdesktop.repository.migrate import apply_migrations
    from pmdesktop.repository.users import UserRepository
    from pmdesktop.repository.workspaces import WorkspaceRepository

    paths = resolve_paths(other_dir)
    db = Database(paths.db_path)
    apply_migrations(db)
    backup = BackupService(db, paths, AttachmentManager(db, paths.blobs_dir))
    backup.import_full_instance(dest, admin_password="restored-admin-password")
    users = {row["email"]: row for row in UserRepository(db).list_all()}
    west = users["west@example.com"]
    east = users["east@example.com"]
    assert west["workspace_id"] != east["workspace_id"]
    west_projects = db.fetch_all("SELECT name FROM projects WHERE workspace_id = ?", (west["workspace_id"],))
    east_projects = db.fetch_all("SELECT name FROM projects WHERE workspace_id = ?", (east["workspace_id"],))
    assert {row["name"] for row in west_projects} == {"West Project"}
    assert {row["name"] for row in east_projects} == {"East Project"}
    assert len(WorkspaceRepository(db).list_all()) == 2
    db.close()


def test_bug07_cost_amount_rejects_nan_and_inf(admin_env):
    workspace_id = admin_env["workspace"]["id"]
    project = admin_env["services"].projects.create(workspace_id, {"name": "Demo Project"})
    payload = {
        "project_id": project["id"],
        "name": "Bad amount",
        "category": "材料",
        "spent_at": "2026-03-02",
    }
    for amount in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(DomainError, match="金额必须大于 0"):
            admin_env["services"].costs.create(workspace_id, {**payload, "amount": amount})
