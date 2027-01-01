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

from PySide6.QtCore import QTimer

from pmdesktop.branding import APP_DISPLAY_NAME, brand_header, load_app_icon
from pmdesktop.platform.chrome import apply_window_chrome
from pmdesktop.services.auth import AuthError, AuthService
from pmdesktop.ui.layout import polish_dialog
from pmdesktop.ui.theme import current_theme


class SetupWizard(QDialog):
    def __init__(self, auth: AuthService, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.setWindowTitle(APP_DISPLAY_NAME)
        icon = load_app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.setModal(True)
        self.resize(460, 340)

        header = brand_header(APP_DISPLAY_NAME, "初始管理员设置")
        intro = QLabel("首次启动需要创建本地管理员。不会预置任何默认邮箱或密码。")
        intro.setWordWrap(True)
        intro.setObjectName("Muted")

        self.email = QLineEdit()
        self.email.setPlaceholderText("admin@example.com")
        self.display_name = QLineEdit()
        self.display_name.setPlaceholderText("管理员")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm = QLineEdit()
        self.confirm.setEchoMode(QLineEdit.EchoMode.Password)

        form = QFormLayout()
        form.addRow("邮箱", self.email)
        form.addRow("显示名", self.display_name)
        form.addRow("密码（至少 10 位）", self.password)
        form.addRow("确认密码", self.confirm)

        submit = QPushButton("创建管理员")
        submit.clicked.connect(self._submit)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(submit)

        layout = QVBoxLayout(self)
        layout.addWidget(header)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addLayout(buttons)
        polish_dialog(self)
        self.resize(480, 380)
        QTimer.singleShot(0, self._apply_chrome)

    def _apply_chrome(self) -> None:
        apply_window_chrome(self, current_theme())

    def _submit(self) -> None:
        if self.password.text() != self.confirm.text():
            QMessageBox.warning(self, "无法创建", "两次输入的密码不一致")
            return
        try:
            self.auth.complete_initial_setup(
                self.email.text(),
                self.password.text(),
                self.display_name.text(),
            )
        except AuthError as exc:
            QMessageBox.warning(self, "无法创建", str(exc))
            return
        self.accept()
