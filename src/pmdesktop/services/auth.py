"""Offline authentication and admin invariants."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

from pmdesktop.repository.users import UserRepository
from pmdesktop.repository.workspaces import WorkspaceRepository

PBKDF2_ITERATIONS = 100_000
PASSWORD_MIN_LENGTH = 10
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(ValueError):
    pass


@dataclass
class Session:
    user_id: int
    email: str
    display_name: str
    role: str
    workspace_id: int | None
    workspace_name: str | None
    must_rotate_password: bool

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def normalize_email(email: str) -> str:
    value = (email or "").strip().lower()
    if len(value) > 200 or not EMAIL_RE.match(value):
        raise AuthError("邮箱格式不正确")
    return value


def validate_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < PASSWORD_MIN_LENGTH:
        raise AuthError(f"密码至少 {PASSWORD_MIN_LENGTH} 个字符")
    if len(password) > 200:
        raise AuthError("密码过长")
    return password


def hash_password(password: str, *, salt: bytes | None = None, iterations: int = PBKDF2_ITERATIONS) -> str:
    if salt is None:
        salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        hash_password(password or "missing-password")
        return False
    try:
        algo, rounds_s, salt_hex, digest_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        rounds = int(rounds_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (TypeError, ValueError):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(digest, expected)


def _session_from_user(user: dict) -> Session:
    return Session(
        user_id=int(user["id"]),
        email=user["email"],
        display_name=user.get("display_name") or "",
        role=user["role"],
        workspace_id=user.get("workspace_id"),
        workspace_name=user.get("workspace_name"),
        must_rotate_password=bool(user.get("must_rotate_password")),
    )


class AuthService:
    def __init__(self, users: UserRepository, workspaces: WorkspaceRepository, attachments=None):
        self.users = users
        self.workspaces = workspaces
        self.attachments = attachments
        self.session: Session | None = None

    def needs_initial_setup(self) -> bool:
        return self.users.count() == 0

    def complete_initial_setup(self, email: str, password: str, display_name: str = "") -> Session:
        if not self.needs_initial_setup():
            raise AuthError("初始管理员已存在")
        session = self._create_user(
            email=email,
            password=password,
            display_name=display_name,
            role="admin",
            workspace_id=None,
            must_rotate_password=0,
        )
        self.session = session
        return session

    def login(self, email: str, password: str) -> Session:
        normalized = normalize_email(email)
        row = self.users.get_auth_row(normalized)
        stored = row["password_hash"] if row else None
        if row is None or not verify_password(password, stored):
            raise AuthError("邮箱或密码错误")
        public = self.users.get(int(row["id"]))
        assert public is not None
        self.session = _session_from_user(public)
        return self.session

    def logout(self) -> None:
        self.session = None

    def refresh_session(self) -> Session | None:
        if self.session is None:
            return None
        public = self.users.get(self.session.user_id)
        if public is None:
            self.session = None
            return None
        self.session = _session_from_user(public)
        return self.session

    def create_user_record(
        self,
        *,
        actor: Session,
        email: str,
        password: str,
        display_name: str = "",
        role: str = "user",
        workspace_id: int | None = None,
    ) -> dict:
        self._require_admin(actor)
        session = self._create_user(
            email=email,
            password=password,
            display_name=display_name,
            role=role,
            workspace_id=workspace_id,
            must_rotate_password=1,
        )
        user = self.users.get(session.user_id)
        assert user is not None
        return user

    def update_user(self, actor: Session, user_id: int, changes: dict) -> dict:
        self._require_admin(actor)
        current = self.users.get(user_id)
        if current is None:
            raise AuthError("用户不存在")
        new_role = changes.get("role", current["role"])
        new_workspace = changes["workspace_id"] if "workspace_id" in changes else current["workspace_id"]
        if new_role not in ("admin", "user"):
            raise AuthError("角色无效")
        if new_role != "admin" and new_workspace is None:
            raise AuthError("普通用户必须属于一个工作区")
        if current["role"] == "admin" and new_role != "admin" and self.users.count_admins() <= 1:
            raise AuthError("不能取消最后一名管理员")
        if new_workspace is not None and self.workspaces.get(int(new_workspace)) is None:
            raise AuthError("工作区不存在")
        values: dict = {}
        if "display_name" in changes:
            values["display_name"] = str(changes["display_name"] or "").strip()
        if "role" in changes:
            values["role"] = new_role
        if "workspace_id" in changes:
            values["workspace_id"] = new_workspace
        if changes.get("password"):
            values["password_hash"] = hash_password(validate_password(changes["password"]))
            values["must_rotate_password"] = 1
        updated = self.users.update(user_id, values)
        assert updated is not None
        if self.session and self.session.user_id == user_id:
            self.refresh_session()
        return updated

    def delete_user(self, actor: Session, user_id: int) -> None:
        self._require_admin(actor)
        if user_id == actor.user_id:
            raise AuthError("不能删除当前登录账号")
        user = self.users.get(user_id)
        if user is None:
            raise AuthError("用户不存在")
        if user["role"] == "admin" and self.users.count_admins() <= 1:
            raise AuthError("不能删除最后一名管理员")
        self.users.delete(user_id)

    def change_password(self, actor: Session, current_password: str, new_password: str) -> Session:
        row = self.users.get_auth_row(actor.email)
        if row is None or not verify_password(current_password, row["password_hash"]):
            raise AuthError("当前密码不正确")
        validate_password(new_password)
        if verify_password(new_password, row["password_hash"]):
            raise AuthError("新密码不能与当前密码相同")
        self.users.update(
            actor.user_id,
            {"password_hash": hash_password(new_password), "must_rotate_password": 0},
        )
        refreshed = self.refresh_session()
        assert refreshed is not None
        return refreshed

    def verify_current_password(self, password: str) -> bool:
        if self.session is None:
            return False
        row = self.users.get_auth_row(self.session.email)
        return bool(row and verify_password(password, row["password_hash"]))

    def create_workspace(self, actor: Session, name: str) -> dict:
        self._require_admin(actor)
        return self.workspaces.create(name)

    def rename_workspace(self, actor: Session, workspace_id: int, name: str) -> dict:
        self._require_admin(actor)
        renamed = self.workspaces.rename(workspace_id, name)
        if renamed is None:
            raise AuthError("工作区不存在")
        if self.session and self.session.workspace_id == workspace_id:
            self.refresh_session()
        return renamed

    def delete_workspace(self, actor: Session, workspace_id: int) -> None:
        self._require_admin(actor)
        stored_paths: list[str] = []
        if self.attachments is not None:
            stored_paths = self.attachments.repo.list_stored_paths(workspace_id)
        self.workspaces.delete(workspace_id)
        if self.attachments is not None:
            self.attachments.delete_workspace_blobs(workspace_id, stored_paths)
            workspace_dir = self.attachments.blobs_dir / "ws" / str(int(workspace_id))
            if workspace_dir.is_dir():
                for leftover in workspace_dir.rglob("*"):
                    if leftover.is_file():
                        leftover.unlink()
                for leftover in sorted(workspace_dir.rglob("*"), reverse=True):
                    if leftover.is_dir():
                        leftover.rmdir()
                try:
                    workspace_dir.rmdir()
                except OSError:
                    pass

    def _create_user(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
        role: str,
        workspace_id: int | None,
        must_rotate_password: int,
    ) -> Session:
        if role not in ("admin", "user"):
            raise AuthError("角色无效")
        normalized = normalize_email(email)
        validate_password(password)
        if self.users.get_auth_row(normalized) is not None:
            raise AuthError("邮箱已存在")
        if role != "admin" and workspace_id is None:
            raise AuthError("普通用户必须属于一个工作区")
        if workspace_id is not None and self.workspaces.get(int(workspace_id)) is None:
            raise AuthError("工作区不存在")
        display = (display_name or normalized.split("@", 1)[0] or "用户").strip()[:100]
        public = self.users.insert(
            email=normalized,
            password_hash=hash_password(password),
            display_name=display,
            role=role,
            workspace_id=workspace_id,
            must_rotate_password=must_rotate_password,
        )
        return _session_from_user(public)

    @staticmethod
    def _require_admin(actor: Session) -> None:
        if actor.role != "admin":
            raise AuthError("需要管理员权限")
