import pytest

from pmdesktop.services.auth import AuthError, hash_password, verify_password
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, USER_PASSWORD


def test_pbkdf2_roundtrip_and_format():
    stored = hash_password("correct-horse-battery")
    assert stored.startswith("pbkdf2_sha256$100000$")
    parts = stored.split("$")
    assert len(parts) == 4
    assert verify_password("correct-horse-battery", stored)
    assert not verify_password("wrong-password-1", stored)
    assert not verify_password("correct-horse-battery", None)


def test_password_minimum_length(app_env):
    with pytest.raises(AuthError, match="至少"):
        app_env["auth"].complete_initial_setup(ADMIN_EMAIL, "short")


def test_initial_setup_only_when_users_empty(app_env):
    auth = app_env["auth"]
    assert auth.needs_initial_setup()
    session = auth.complete_initial_setup(ADMIN_EMAIL, ADMIN_PASSWORD, "Demo Admin")
    assert session.role == "admin"
    assert not auth.needs_initial_setup()
    with pytest.raises(AuthError, match="已存在"):
        auth.complete_initial_setup("other@example.com", ADMIN_PASSWORD)


def test_login_logout_and_bad_password(admin_env):
    auth = admin_env["auth"]
    auth.logout()
    with pytest.raises(AuthError, match="邮箱或密码错误"):
        auth.login(ADMIN_EMAIL, "wrong-password-1")
    session = auth.login(ADMIN_EMAIL, ADMIN_PASSWORD)
    assert session.email == ADMIN_EMAIL
    auth.logout()
    assert auth.session is None


def test_regular_user_must_have_workspace(admin_env):
    auth = admin_env["auth"]
    admin = auth.session
    with pytest.raises(AuthError, match="必须属于一个工作区"):
        auth.create_user_record(
            actor=admin,
            email="plain@example.com",
            password=USER_PASSWORD,
            role="user",
        )
    created = auth.create_user_record(
        actor=admin,
        email="plain@example.com",
        password=USER_PASSWORD,
        role="user",
        workspace_id=admin_env["workspace"]["id"],
    )
    assert created["workspace_id"] == admin_env["workspace"]["id"]


def test_cannot_delete_self_or_last_admin(admin_env):
    auth = admin_env["auth"]
    admin = auth.session
    with pytest.raises(AuthError, match="不能删除当前登录账号"):
        auth.delete_user(admin, admin.user_id)
    second = auth.create_user_record(
        actor=admin,
        email="admin2@example.com",
        password=ADMIN_PASSWORD,
        role="admin",
    )
    auth.delete_user(admin, second["id"])
    remaining = [row for row in admin_env["users"].list_all() if row["role"] == "admin"]
    assert len(remaining) == 1


def test_cannot_demote_last_admin(admin_env):
    auth = admin_env["auth"]
    admin = auth.session
    with pytest.raises(AuthError, match="最后一名管理员"):
        auth.update_user(admin, admin.user_id, {"role": "user", "workspace_id": admin_env["workspace"]["id"]})


def test_cannot_delete_workspace_with_members(admin_env):
    auth = admin_env["auth"]
    admin = auth.session
    workspace_id = admin_env["workspace"]["id"]
    with pytest.raises(ValueError, match="仍有成员"):
        auth.delete_workspace(admin, workspace_id)


def test_creating_workspace_seeds_builtin_categories(admin_env):
    rows = admin_env["db"].fetch_all(
        "SELECT name, is_builtin FROM cost_categories WHERE workspace_id = ? ORDER BY sort_order",
        (admin_env["workspace"]["id"],),
    )
    assert [row["name"] for row in rows] == ["材料", "人工", "差旅", "其他"]
    assert all(row["is_builtin"] == 1 for row in rows)


def test_no_self_registration_api(app_env):
    assert not hasattr(app_env["auth"], "register")
