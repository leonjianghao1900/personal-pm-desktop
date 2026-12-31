import pytest

from pmdesktop.services.auth import AuthError
from pmdesktop.services.idle_lock import IdleLockController, normalize_idle_minutes
from pmdesktop.services.updates import LATEST_RELEASE_URL, UpdateCheckError, check_latest_release
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, USER_PASSWORD


def test_change_password_and_must_rotate_flag(admin_env):
    auth = admin_env["auth"]
    admin = auth.session
    created = auth.create_user_record(
        actor=admin,
        email="plain@example.com",
        password=USER_PASSWORD,
        display_name="Demo User",
        role="user",
        workspace_id=admin_env["workspace"]["id"],
    )
    assert created["must_rotate_password"] == 1
    auth.logout()
    session = auth.login("plain@example.com", USER_PASSWORD)
    assert session.must_rotate_password
    with pytest.raises(AuthError, match="当前密码不正确"):
        auth.change_password(session, "wrong-password-1", "new-password-ok")
    with pytest.raises(AuthError, match="相同"):
        auth.change_password(session, USER_PASSWORD, USER_PASSWORD)
    with pytest.raises(AuthError, match="至少"):
        auth.change_password(session, USER_PASSWORD, "short")
    updated = auth.change_password(session, USER_PASSWORD, "new-password-ok")
    assert not updated.must_rotate_password
    auth.logout()
    auth.login("plain@example.com", "new-password-ok")


def test_admin_reset_password_sets_rotate_flag(admin_env):
    auth = admin_env["auth"]
    admin = auth.session
    created = auth.create_user_record(
        actor=admin,
        email="reset@example.com",
        password=USER_PASSWORD,
        role="user",
        workspace_id=admin_env["workspace"]["id"],
    )
    auth.update_user(admin, created["id"], {"password": "reset-password"})
    row = admin_env["users"].get(created["id"])
    assert row["must_rotate_password"] == 1


def test_workspace_delete_cascades_blobs(admin_env, tmp_path):
    auth = admin_env["auth"]
    admin = auth.session
    extra = auth.create_workspace(admin, "Temp Workspace")
    project = admin_env["services"].projects.create(extra["id"], {"name": "Temp Project"})
    task = admin_env["services"].tasks.create(extra["id"], project["id"], {"name": "Temp Task"})
    blob = tmp_path / "temp-note.txt"
    blob.write_text("temp-bytes", encoding="utf-8")
    saved = admin_env["attachments"].save_path(extra["id"], "task", task["id"], blob)
    path = admin_env["attachments"].blob_path(extra["id"], saved["stored_path"])
    assert path.is_file()
    auth.delete_workspace(admin, extra["id"])
    assert admin_env["workspaces"].get(extra["id"]) is None
    assert not path.exists()
    leftover = admin_env["db"].fetch_one(
        "SELECT COUNT(*) AS n FROM tasks WHERE workspace_id = ?",
        (extra["id"],),
    )
    assert leftover["n"] == 0


def test_rename_workspace(admin_env):
    auth = admin_env["auth"]
    renamed = auth.rename_workspace(auth.session, admin_env["workspace"]["id"], "Renamed Workspace")
    assert renamed["name"] == "Renamed Workspace"


def test_idle_lock_controller_timeout_and_activity():
    controller = IdleLockController(0)
    assert not controller.enabled
    assert controller.tick(60_000) is False
    controller.set_timeout_minutes(5)
    assert controller.enabled
    controller.note_activity()
    assert controller.tick(4 * 60 * 1000) is False
    controller.note_activity()
    assert controller.tick(5 * 60 * 1000) is True
    assert controller.locked
    controller.unlock()
    assert not controller.locked
    controller.lock_now()
    assert controller.locked
    assert normalize_idle_minutes(15) == 15
    assert normalize_idle_minutes(7) == 0


def test_update_check_is_opt_in_and_handles_offline(monkeypatch):
    calls = []

    def boom(*_args, **_kwargs):
        calls.append(LATEST_RELEASE_URL)
        raise OSError("offline")

    monkeypatch.setattr("pmdesktop.services.updates.urlopen", boom)
    with pytest.raises(UpdateCheckError, match="网络"):
        check_latest_release()
    assert calls == [LATEST_RELEASE_URL]


def test_update_check_reads_latest_tag(monkeypatch):
    class FakeResponse:
        def read(self):
            return b'{"tag_name":"v9.9.9","html_url":"https://example.com/release","body":"notes","assets":[{"name":"PersonalPMDesktop-9.9.9-macos-arm64.dmg"},{"name":"Yinglong-9.9.9-windows-x64.zip"}]}'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=5):
        assert "personal-pm-desktop" in request.full_url
        return FakeResponse()

    monkeypatch.setattr("pmdesktop.services.updates.urlopen", fake_urlopen)
    result = check_latest_release()
    assert result["latest_version"] == "9.9.9"
    assert result["has_update"] is True
    assert "PersonalPMDesktop-9.9.9-macos-arm64.dmg" in result["asset_names"]
    assert "Yinglong-9.9.9-windows-x64.zip" in result["asset_names"]


def test_duplicate_email_rejected(admin_env):
    auth = admin_env["auth"]
    with pytest.raises(AuthError, match="邮箱已存在"):
        auth.create_user_record(
            actor=auth.session,
            email=ADMIN_EMAIL,
            password=ADMIN_PASSWORD,
            role="admin",
        )
