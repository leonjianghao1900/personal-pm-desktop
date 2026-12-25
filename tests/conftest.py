from __future__ import annotations

import os
from pathlib import Path

import pytest

from pmdesktop.attachments.manager import AttachmentManager
from pmdesktop.backup.service import BackupService
from pmdesktop.platform.paths import resolve_paths
from pmdesktop.repository.business import (
    CostRepository,
    InboxRepository,
    ProjectRepository,
    TaskRepository,
)
from pmdesktop.repository.connection import Database
from pmdesktop.repository.migrate import apply_migrations
from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import AuthService
from pmdesktop.services.workspace import WorkspaceServices

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "contract"
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "correct-horse-battery"
USER_PASSWORD = "user-password-ok"


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PM_DATA_DIR", str(tmp_path / "pm-data"))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    return tmp_path / "pm-data"


@pytest.fixture
def app_env(data_dir):
    paths = resolve_paths(data_dir)
    db = Database(paths.db_path)
    apply_migrations(db)
    users = UserRepository(db)
    workspaces = WorkspaceRepository(db)
    attachments = AttachmentManager(db, paths.blobs_dir)
    auth = AuthService(users, workspaces, attachments)
    backup = BackupService(db, paths, attachments)
    env = {
        "paths": paths,
        "db": db,
        "users": users,
        "workspaces": workspaces,
        "auth": auth,
        "attachments": attachments,
        "backup": backup,
        "projects": ProjectRepository(db),
        "tasks": TaskRepository(db),
        "costs": CostRepository(db),
        "inbox": InboxRepository(db),
        "services": WorkspaceServices(db, attachments),
    }
    yield env
    db.close()


@pytest.fixture
def admin_env(app_env):
    session = app_env["auth"].complete_initial_setup(ADMIN_EMAIL, ADMIN_PASSWORD, "Demo Admin")
    workspace = app_env["auth"].create_workspace(session, "Demo Workspace")
    app_env["auth"].update_user(session, session.user_id, {"workspace_id": workspace["id"]})
    app_env["admin"] = app_env["auth"].refresh_session()
    app_env["workspace"] = workspace
    return app_env
