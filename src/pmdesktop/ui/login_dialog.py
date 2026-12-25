from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from pmdesktop.services.auth import AuthError, AuthService


class LoginDialog(QDialog):
    def __init__(self, auth: AuthService, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.setWindowTitle("登录")
        self.setModal(True)
        self.resize(380, 200)

        hint = QLabel("使用本地账号登录。本应用完全离线。")
        hint.setObjectName("Muted")
        self.email = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)

        form = QFormLayout()
        form.addRow("邮箱", self.email)
        form.addRow("密码", self.password)

        submit = QPushButton("登录")
        submit.clicked.connect(self._submit)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(submit)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addLayout(buttons)

    def _submit(self) -> None:
        try:
            self.auth.login(self.email.text(), self.password.text())
        except AuthError as exc:
            QMessageBox.warning(self, "登录失败", str(exc))
            return
        self.accept()
