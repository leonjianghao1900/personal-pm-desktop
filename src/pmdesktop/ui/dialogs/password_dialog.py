"""Change-password dialog used from Settings and forced rotation after login."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from pmdesktop.services.auth import AuthError, AuthService


class ChangePasswordDialog(QDialog):
    def __init__(self, auth: AuthService, *, forced: bool = False, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.forced = forced
        self.setWindowTitle("修改密码")
        self.setModal(True)
        self.resize(380, 220)
        hint = QLabel(
            "管理员已要求你立即更换密码。" if forced else "请输入当前密码，并设置至少 10 位的新密码。"
        )
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        self.current = QLineEdit()
        self.current.setEchoMode(QLineEdit.EchoMode.Password)
        self.new = QLineEdit()
        self.new.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm = QLineEdit()
        self.confirm.setEchoMode(QLineEdit.EchoMode.Password)
        form = QFormLayout()
        form.addRow("当前密码", self.current)
        form.addRow("新密码", self.new)
        form.addRow("确认新密码", self.confirm)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        if forced:
            buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("退出登录")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _save(self) -> None:
        session = self.auth.session
        if session is None:
            self.reject()
            return
        if self.new.text() != self.confirm.text():
            QMessageBox.warning(self, "无法修改密码", "两次输入的新密码不一致")
            return
        try:
            self.auth.change_password(session, self.current.text(), self.new.text())
        except AuthError as exc:
            QMessageBox.warning(self, "无法修改密码", str(exc))
            return
        self.accept()
