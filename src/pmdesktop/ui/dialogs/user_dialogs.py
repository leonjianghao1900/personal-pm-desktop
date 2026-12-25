"""Admin dialogs for creating, editing, and resetting local users."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from pmdesktop.repository.workspaces import WorkspaceRepository
from pmdesktop.services.auth import AuthError, AuthService, Session


class CreateUserDialog(QDialog):
    def __init__(self, auth: AuthService, workspaces: WorkspaceRepository, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.setWindowTitle("创建用户")
        self.email = QLineEdit()
        self.display_name = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.role = QComboBox()
        self.role.addItem("普通用户", "user")
        self.role.addItem("管理员", "admin")
        self.workspace = QComboBox()
        self.workspace.addItem("（无）", None)
        for row in workspaces.list_all():
            self.workspace.addItem(row["name"], row["id"])
        form = QFormLayout()
        form.addRow("邮箱", self.email)
        form.addRow("显示名", self.display_name)
        form.addRow("初始密码", self.password)
        form.addRow("角色", self.role)
        form.addRow("工作区", self.workspace)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _save(self) -> None:
        session = self.auth.session
        if session is None:
            return
        try:
            self.auth.create_user_record(
                actor=session,
                email=self.email.text(),
                password=self.password.text(),
                display_name=self.display_name.text(),
                role=self.role.currentData(),
                workspace_id=self.workspace.currentData(),
            )
        except AuthError as exc:
            QMessageBox.warning(self, "无法创建用户", str(exc))
            return
        self.accept()


class EditUserDialog(QDialog):
    def __init__(
        self,
        auth: AuthService,
        workspaces: WorkspaceRepository,
        user: dict,
        parent=None,
    ):
        super().__init__(parent)
        self.auth = auth
        self.user = user
        self.setWindowTitle("编辑用户")
        self.display_name = QLineEdit(user.get("display_name") or "")
        self.role = QComboBox()
        self.role.addItem("普通用户", "user")
        self.role.addItem("管理员", "admin")
        role_index = self.role.findData(user.get("role"))
        if role_index >= 0:
            self.role.setCurrentIndex(role_index)
        self.workspace = QComboBox()
        self.workspace.addItem("（无）", None)
        for row in workspaces.list_all():
            self.workspace.addItem(row["name"], row["id"])
        ws_index = self.workspace.findData(user.get("workspace_id"))
        if ws_index >= 0:
            self.workspace.setCurrentIndex(ws_index)
        form = QFormLayout()
        form.addRow("显示名", self.display_name)
        form.addRow("角色", self.role)
        form.addRow("工作区", self.workspace)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _save(self) -> None:
        session = self.auth.session
        if session is None:
            return
        try:
            self.auth.update_user(
                session,
                int(self.user["id"]),
                {
                    "display_name": self.display_name.text(),
                    "role": self.role.currentData(),
                    "workspace_id": self.workspace.currentData(),
                },
            )
        except AuthError as exc:
            QMessageBox.warning(self, "无法保存用户", str(exc))
            return
        self.accept()


class ResetPasswordDialog(QDialog):
    def __init__(self, auth: AuthService, user: dict, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.user = user
        self.setWindowTitle("重置密码")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        form = QFormLayout()
        form.addRow("新密码", self.password)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _save(self) -> None:
        session = self.auth.session
        if session is None:
            return
        try:
            self.auth.update_user(session, int(self.user["id"]), {"password": self.password.text()})
        except AuthError as exc:
            QMessageBox.warning(self, "无法重置密码", str(exc))
            return
        self.accept()


def require_admin(session: Session | None) -> bool:
    return bool(session and session.is_admin)
