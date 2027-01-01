from __future__ import annotations

from PySide6.QtCore import QTimer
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

from pmdesktop.branding import APP_DISPLAY_NAME, brand_header, load_app_icon
from pmdesktop.platform.chrome import apply_window_chrome
from pmdesktop.services.auth import AuthError, AuthService
from pmdesktop.ui.layout import polish_dialog
from pmdesktop.ui.theme import current_theme


class LoginDialog(QDialog):
    def __init__(self, auth: AuthService, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.setWindowTitle(APP_DISPLAY_NAME)
        icon = load_app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.setModal(True)
        self.resize(420, 280)

        header = brand_header(APP_DISPLAY_NAME, "离线登录")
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
        layout.addWidget(header)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addLayout(buttons)
        polish_dialog(self)
        self.resize(440, 320)
        QTimer.singleShot(0, self._apply_chrome)

    def _apply_chrome(self) -> None:
        apply_window_chrome(self, current_theme())

    def _submit(self) -> None:
        try:
            self.auth.login(self.email.text(), self.password.text())
        except AuthError as exc:
            QMessageBox.warning(self, "登录失败", str(exc))
            return
        self.accept()
